"""Conservative non-Swift reference protection; not a runtime reachability proof."""
import os
import plistlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

RESOURCE_SUFFIXES={'.storyboard','.xib','.plist','.m','.mm','.h','.c','.cpp','.hpp','.cc', '.strings','.stringsdict','.entitlements','.pbxproj','.xcscheme','.xcconfig','.xml','.intentdefinition','.xcdatamodel','.xcmappingmodel'}
EXCLUDED={'.git','.build','DerivedData'}


def _plist_strings(value):
    if isinstance(value,str): yield value
    elif isinstance(value,dict):
        for k,v in value.items():
            yield from _plist_strings(k)
            yield from _plist_strings(v)
    elif isinstance(value,list):
        for v in value: yield from _plist_strings(v)


def _texts(path):
    raw=path.read_bytes()
    if raw.startswith(b'bplist00'):
        yield from _plist_strings(plistlib.loads(raw)); return
    text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    if '\x00' in text: raise ValueError('Unexpected NUL')
    yield text
    # XML decoding exposes references hidden behind numeric/entity escapes.
    if text.lstrip().startswith('<') and path.suffix.lower() not in {'.h','.c','.cpp','.cc','.hpp','.m','.mm'}:
        if re.search(r"<!DOCTYPE[^>]*\[",text,re.I): raise ValueError("Unsupported internal DTD")
        tree=ET.fromstring(text)
        for node in tree.iter():
            yield from node.attrib.values()
            if node.text: yield node.text
            if node.tail: yield node.tail
    if path.suffix.lower() in {'.strings','.pbxproj'}:
        # OpenStep Unicode escapes, including localized resource references.
        yield re.sub(r'\\[uU]([0-9a-fA-F]{4})',lambda m:chr(int(m[1],16)),text)


def check_resources(root,names):
    names=set(names)
    if not names:return
    root=Path(root).resolve(); hits=[]
    patterns={n:re.compile(r'(?<!\w)'+re.escape(n)+r'(?!\w)') for n in sorted(names)}
    def walk_error(error): raise ValueError('Cannot inspect resource directory') from error
    for folder,dirs,files in os.walk(root,onerror=walk_error):
        dirs[:]=sorted(d for d in dirs if d not in EXCLUDED)
        for d in dirs:
            p=Path(folder)/d
            if p.is_symlink() or not p.resolve().is_relative_to(root):raise ValueError('Resource outside working copy: '+str(p))
        for name in sorted(files):
            p=Path(folder)/name
            if p.suffix.lower() not in RESOURCE_SUFFIXES and not (name=='contents' and p.parent.suffix in {'.xcdatamodel','.xcmappingmodel'}):continue
            if p.is_symlink() or not p.resolve().is_relative_to(root):raise ValueError('Resource outside working copy: '+str(p))
            try:
                if not p.is_file():raise ValueError('Not a regular file')
                found=set()
                for s in _texts(p):
                    found.update(n for n,pattern in patterns.items() if pattern.search(s))
            except (OSError,UnicodeError,ValueError,ET.ParseError,plistlib.InvalidFileException) as e:raise ValueError('Cannot inspect resource '+str(p.relative_to(root))) from e
            hits.extend(f'{n} — {p.relative_to(root)}' for n in sorted(found))
    if hits:raise ValueError('Potential non-Swift references; retain these declarations or review manually:\n'+'\n'.join(hits[:20]))
