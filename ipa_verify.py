"""Local IPA structural inspection; never claim cryptographic signature validity on Windows."""
import hashlib, plistlib, re, stat, zipfile
from pathlib import Path


def sha256(path):
    with Path(path).open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        return h.hexdigest()


def inspect_ipa(path, bundle=''):
    with zipfile.ZipFile(path) as z:
        names=set(); folded=set(); total=0
        for entry in z.infolist():
            name=entry.filename; parts=name.rstrip('/').split('/')
            if not name or '\\' in name or any(p in ('','.','..') or ':' in p for p in parts):
                raise ValueError('Unsafe IPA entry')
            key=name.rstrip('/').casefold()
            if key in folded: raise ValueError('Duplicate IPA entry')
            folded.add(key); names.add(name); total+=entry.file_size
            if stat.S_IFMT(entry.external_attr >> 16) not in (0,stat.S_IFREG,stat.S_IFDIR):
                raise ValueError('Unsupported IPA entry type')
            if total>8*1024**3 or len(names)>100000: raise ValueError('IPA exceeds inspection limits')
        apps=[n for n in names if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist',n)]
        if len(apps)!=1: raise ValueError('Expected exactly one top-level app')
        if z.getinfo(apps[0]).file_size>4*1024**2: raise ValueError('Oversized Info.plist')
        info=plistlib.loads(z.read(apps[0])); prefix=apps[0].rsplit('/',1)[0]+'/'
        identifier=info.get('CFBundleIdentifier'); executable=info.get('CFBundleExecutable')
        if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',identifier): raise ValueError('Invalid bundle identifier')
        if bundle and identifier!=bundle: raise ValueError('Unexpected bundle identifier')
        if not isinstance(executable,str) or not executable or '/' in executable or '\\' in executable or prefix+executable not in names: raise ValueError('Missing app executable')
        with z.open(prefix+executable) as stream: magic=stream.read(4)
        if magic not in {bytes.fromhex(x) for x in ('feedface','cefaedfe','feedfacf','cffaedfe','cafebabe','bebafeca','cafebabf','bfbafeca')}: raise ValueError('Executable is not Mach-O')
        if z.testzip() is not None: raise ValueError('Corrupt IPA member')
        return {'bundle_id':identifier,'executable':executable,'version':str(info.get('CFBundleShortVersionString','')),'build':str(info.get('CFBundleVersion','')),'signature_files_present':prefix+'_CodeSignature/CodeResources' in names,'embedded_profile_present':prefix+'embedded.mobileprovision' in names,'sha256':sha256(path),'signature_verified_locally':False}
