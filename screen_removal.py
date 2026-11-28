"""Conservative review of unreferenced, private, top-level SwiftUI views."""
import re

def candidates(files, end_group):
    rows=[]
    for p,(s,m) in files.items():
        if re.search(r'(?m)^\s*#(?:if|elseif|else|endif)\b',m): continue
        for a in re.finditer(r'(?m)^private[ \t]+struct[ \t]+([A-Za-z_]\w*)[ \t]*:[ \t]*(?:SwiftUI\.)?View[ \t]*\{',m):
            name=a.group(1)
            if m[:a.start()].count('{') != m[:a.start()].count('}'): continue
            if m[:a.start()].rstrip().split('\n')[-1].strip().startswith('@'): continue
            end=end_group(m,a.end()-1)
            if end is None: continue
            if m[end:].split('\n',1)[0].strip(): continue
            # Raw references include comments, string names, and interpolations.
            if sum(len(re.findall(r'\b'+re.escape(name)+r'\b',src)) for src,_ in files.values()) != 1: continue
            rows.append((p,a.start(),end,name))
    return rows
