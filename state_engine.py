"""Literal SwiftUI binding simulation. Never executes Swift code."""
import re
from source_tools import mask

def binding(fragment, kind):
    arg={'Toggle':'isOn','TextField':'text','SecureField':'text','Slider':'value'}.get(kind)
    if not arg:return None
    m=re.search(r'\b'+arg+r'\s*:\s*\$([A-Za-z_]\w*)\b(?!\s*\.)',mask(fragment))
    return m[1] if m else None

def initial(source,name):
    m=re.search(r'@State\s+(?:(?:private|fileprivate)\s+)?var\s+'+re.escape(name)+r'\s*(?::\s*(?:Bool|String|Double|Float|Int))?\s*=\s*',mask(source))
    if not m:return None
    # Mask blanks strings, so locate the equals sign rather than match end.
    pos=source.find('=',m.start(),m.end())+1
    raw=source[pos:].lstrip()
    v=re.match(r'(true|false)\b|(-?\d+(?:\.\d+)?)(?![\w.])|"([^"\\\n]*)"',raw)
    if not v:return None
    if v[1]:return v[1]=='true'
    if v[2]:return float(v[2])
    return v[3]

def state_key(path,scope,offset,fragment,kind):
    name=binding(fragment,kind)
    return (path,scope,name) if name else (path,offset)

def constant(fragment):
    return bool(re.search(r'\.constant\s*\(',mask(fragment)))

def slider_range(fragment):
    m=re.search(r'\bin\s*:\s*(-?\d+(?:\.\d+)?)\s*\.\.\.\s*(-?\d+(?:\.\d+)?)',mask(fragment))
    if m and float(m[1])<float(m[2]):return float(m[1]),float(m[2])
    return 0.0,1.0

def display(value,kind):
    if kind=='Toggle':return 'On' if value else 'Off'
    if kind=='SecureField':return '•'*len(str(value))
    return str(value)
