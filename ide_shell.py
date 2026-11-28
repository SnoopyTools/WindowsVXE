"""IDE workspace helpers, independent from Swift parsing."""
from pathlib import Path

def screen_rows(symbols, root, query=''):
    q=query.casefold().strip()
    return [s for s in symbols if s[0]=='screen' and q in (s[1]+' '+str(s[2].relative_to(root))).casefold()]

def file_matches(mapping, root, query):
    q=query.casefold().strip()
    return [(i,p) for i,p in mapping.items() if q in str(p.relative_to(root)).casefold()]
