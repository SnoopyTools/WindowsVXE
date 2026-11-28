"""Explicit, non-executing SwiftUI preview action detection."""
import re

def static_destination(source, masked, screens):
    """Only recognise literal-label, zero-argument direct links; never infer from labels or modifiers."""
    prefix=r'\s*NavigationLink\s*\(\s*"[^"\\\n]*"\s*'
    match=re.match(prefix,source)
    if not match:return None
    tail=masked[match.end():]
    direct=re.match(r',\s*destination\s*:\s*([A-Za-z_]\w*)\s*\(\s*\)\s*\)',tail)
    closure=re.match(r'\)\s*\{\s*([A-Za-z_]\w*)\s*\(\s*\)\s*\}',tail)
    found=direct or closure
    if not found:return None
    name=found.group(1)
    return name if screens.count(name)==1 else None

def action(kind, label, source, masked, screens):
    if kind=='NavigationLink':
        target=static_destination(source,masked,screens)
        return ('screen',target) if target else ('unsupported','Dynamic or ambiguous navigation destination')
    if kind=='Button':
        calls=re.findall(r'\b(\w+)\s*\(',masked)
        return ('button', ', '.join(dict.fromkeys(c for c in calls if c!='Button')) or '(no recognised call)')
    if kind in ('Toggle','TextField','SecureField','Slider','Picker'):return ('state',kind)
    return ('none', '')
