"""Embed resign_ipa.py into signed_workflow.yml (the workflow is the only file copied to user repos).
Run after editing resign_ipa.py: python tools/embed_resign.py"""
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
BEGIN, END = "cat > \"$WORK/resign_ipa.py\" <<'PYEOF'", 'PYEOF'


def embedded(yaml_text):
    m = re.search(re.escape(BEGIN) + r'\n(.*?)\n[ ]*' + END + r'\n', yaml_text, re.S)
    if not m:
        return None
    lines = m.group(1).split('\n')
    indent = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
    return '\n'.join(l[indent:] for l in lines) + '\n'


def embed(yaml_text, indent):
    script = (BASE / 'resign_ipa.py').read_text(encoding='utf-8').rstrip('\n')
    body = '\n'.join((' ' * indent + l) if l else '' for l in script.split('\n'))
    block = ' ' * indent + BEGIN + '\n' + body + '\n' + ' ' * indent + END + '\n'
    pat = re.compile(r'^[ ]*' + re.escape(BEGIN) + r'\n(?:.*?\n)?[ ]*' + END + r'\n', re.S | re.M)
    return pat.sub(lambda _: block, yaml_text, count=1)


if __name__ == '__main__':
    p = BASE / 'signed_workflow.yml'
    t = p.read_text(encoding='utf-8')
    p.write_text(embed(t, 10), encoding='utf-8')
    print('embedded', len(embedded(p.read_text(encoding='utf-8')) or ''), 'chars')
