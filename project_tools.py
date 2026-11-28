"""Project discovery, local assets and safe release command construction."""
from pathlib import Path
import json, re, zipfile

_RESERVED=re.compile(r'^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])$',re.I)


def _long_tempdir():
    """Windows may report TEMP in 8.3 form (C:\\Users\\RUNNER~1\\...). Path safety checks compare
    paths with their resolved form, so use the resolved, long form for every temporary folder."""
    import tempfile
    try:
        long = str(Path(tempfile.gettempdir()).resolve())
        if long != tempfile.gettempdir():
            tempfile.tempdir = long
    except OSError:
        pass


_long_tempdir()

def portable_component(p):
    return bool(p and p not in ('.','..') and not p.endswith(('.', ' ')) and not _RESERVED.fullmatch(p.split('.')[0].rstrip()) and not any(ord(c)<32 or c in '<>:"|?*\\' for c in p))

def link_like(p):
    # Python 3.10/3.11 do not provide Path.is_junction.
    return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0) & 0x400)


def discover(root):
    root=Path(root)
    projects=sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_dir() and p.suffix in ('.xcodeproj','.xcworkspace') and not any(x.endswith('.xcodeproj') for x in p.relative_to(root).parts[:-1]))
    schemes=sorted({p.stem for p in root.rglob('*.xcscheme') if 'xcshareddata' in p.parts})
    return projects, schemes

def asset(root,name):
    if not root or not name or '/' in name or '\\' in name:return None
    root=Path(root).resolve(); found=[]
    for folder in root.rglob('*.imageset'):
        if folder.name!=name+'.imageset' or not folder.resolve().is_relative_to(root) or link_like(folder):continue
        try:
            data=json.loads((folder/'Contents.json').read_text(encoding='utf-8'))
            if not isinstance(data,dict) or not isinstance(data.get('images'),list):continue
            for row in data['images']:
                if not isinstance(row,dict):continue
                filename=row.get('filename','')
                if not isinstance(filename,str) or not filename or '/' in filename or '\\' in filename:continue
                p=(folder/filename).resolve()
                if p.is_relative_to(folder.resolve()) and p.is_relative_to(root) and p.is_file() and p.suffix.lower() in ('.png','.gif'):
                    found.append(p);break
        except (OSError,ValueError,TypeError):continue
    return found[0] if len(found)==1 else None

def release_args(repo,tag,filename):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):raise ValueError('Invalid repository')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',tag):raise ValueError('Invalid release tag')
    p=Path(filename).resolve()
    if p.suffix.lower()!='.ipa' or not p.is_file():raise ValueError('Select an IPA file')
    with zipfile.ZipFile(p) as z:
        if not any(re.fullmatch(r'Payload/[^/]+\.app/Info\.plist',n) for n in z.namelist()):raise ValueError('IPA does not contain an app Info.plist')
    return ['release','create',tag,str(p),'--repo',repo,'--verify-tag','--draft','--title',tag,'--notes','IPA package; signing status not verified.']

def safe_extract(z,root):
    """Validate the entire archive before writing; use portable Windows-safe paths."""
    import shutil, stat
    root=Path(root).resolve(); entries=[]; kinds={}; spellings={}; explicit=set(); total=0
    for i in z.infolist():
        name=i.filename
        if '\\' in getattr(i,'orig_filename',name):raise ValueError('Unsafe ZIP path: '+i.orig_filename)
        parts=name.rstrip('/').split('/')
        if not name or any(not portable_component(p) for p in parts):
            raise ValueError('Unsafe ZIP path: '+name)
        mode=stat.S_IFMT(i.external_attr>>16)
        if mode not in (0,stat.S_IFREG,stat.S_IFDIR):raise ValueError('Unsupported ZIP entry type')
        key='/'.join(parts).casefold()
        if key in explicit:raise ValueError('Duplicate ZIP path')
        explicit.add(key); total+=i.file_size
        if total>4*1024**3 or len(explicit)>100000:raise ValueError('ZIP exceeds import limits')
        for n in range(1,len(parts)+1):
            spelling='/'.join(parts[:n]); k=spelling.casefold(); kind='dir' if n<len(parts) or i.is_dir() else 'file'
            if k in kinds and (kinds[k]!=kind or spellings[k]!=spelling):raise ValueError('Conflicting ZIP paths')
            kinds[k]=kind; spellings[k]=spelling
        target=root.joinpath(*parts)
        if not target.resolve().is_relative_to(root):raise ValueError('Unsafe ZIP destination')
        entries.append((i,target))
    if root.exists() and any(root.iterdir()):raise ValueError('ZIP destination must be empty')
    root.mkdir(parents=True,exist_ok=True)
    for i,target in entries:
        if i.is_dir():target.mkdir(parents=True,exist_ok=True)
        else:
            target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as source,target.open('xb') as output:shutil.copyfileobj(source,output)


def working_copy(source, parent_dir=None):
    """Stage a new project before replacing any active editor state."""
    import shutil, tempfile
    source=Path(source)
    if link_like(source):raise ValueError('Cannot import a symbolic link or junction')
    if source.is_file() and not portable_component(source.name):raise ValueError('Unsupported Windows filename: '+source.name)
    parent=Path(tempfile.mkdtemp(prefix='vxs-work-', dir=parent_dir)); root=parent/'project'
    try:
        if source.is_file():
            root.mkdir();shutil.copy2(source,root/source.name)
        else:
            if root.is_relative_to(source.resolve()):raise ValueError('Cannot copy a folder into itself')
            def ignore(folder,names):
                omitted={n for n in names if n.casefold() in {'.git','deriveddata','.build','__macosx'} or link_like(Path(folder)/n)}
                seen=set()
                for n in names:
                    if n in omitted:continue
                    if not portable_component(n):raise ValueError('Unsupported Windows filename: '+n)
                    if n.casefold() in seen:raise ValueError('Conflicting case-insensitive folder paths: '+n)
                    seen.add(n.casefold())
                    if not ((Path(folder)/n).is_dir() or (Path(folder)/n).is_file()):raise ValueError('Unsupported file type: '+n)
                return omitted
            shutil.copytree(source,root,ignore=ignore)
        return root
    except Exception:
        shutil.rmtree(parent,ignore_errors=True)
        raise
