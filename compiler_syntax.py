"""Optional Swift compiler syntax inspection; never builds or executes project code."""
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class SyntaxResult:
    ok: bool
    tree: str
    diagnostics: str


def inspect_source(source, compiler=None, timeout=30):
    executable = compiler or shutil.which('swiftc')
    if not executable:
        raise RuntimeError('Swift compiler not found. Install the Swift toolchain for Windows and restart Studio.')
    with tempfile.TemporaryDirectory(prefix='vxs-syntax-') as tmp:
        p = Path(tmp)/'Source.swift'
        p.write_text(source, encoding='utf-8')
        result = subprocess.run([executable, '-frontend', '-dump-parse', str(p)], cwd=tmp,
                                capture_output=True, encoding='utf-8', errors='replace', timeout=timeout)
        return SyntaxResult(result.returncode == 0, result.stdout.replace(str(p), 'Source.swift'), result.stderr.replace(str(p), 'Source.swift'))


def tree_rows(dump):
    """Extract display rows from compiler dump. The dump format is not a stable API."""
    for line in dump.splitlines():
        m = re.match(r'^(\s*)\(([a-z_]+)\b(.*)', line)
        if not m: continue
        indent, kind, detail = m.groups()
        loc = re.search(r'range=\[.*?:(\d+):(\d+)\s+-', detail)
        yield len(indent), kind, detail.strip(), int(loc[1]) if loc else None
