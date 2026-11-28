"""Optional syntax-only preflight for reviewed edits. No project code execution."""
from pathlib import Path
from compiler_syntax import inspect_source
import shutil


def check_changes(changes, inspector=inspect_source):
    """Return (path, status, detail) for each changed Swift file.

    Invalid existing source is distinguished from a newly introduced error.
    Tool failures are never reported as successful validation.
    """
    rows = []
    for path, (before, after) in changes.items():
        if Path(path).suffix.lower() != '.swift' or before == after:
            continue
        try:
            result = inspector(after)
            if result.ok:
                rows.append((path, 'passed', result.diagnostics))
            else:
                baseline = inspector(before)
                rows.append((path, 'failed' if baseline.ok else 'baseline-invalid', result.diagnostics))
        except Exception as exc:
            rows.append((path, 'unavailable', str(exc)))
    return rows


def approve(parent, changes, enabled):
    from tkinter import messagebox
    if not enabled or not any(Path(p).suffix.lower() == '.swift' and a != b for p, (a,b) in changes.items()):
        return True
    if not shutil.which('swiftc'):
        return messagebox.askyesno('Syntax guard unavailable', 'Swift compiler not found. Apply this edit without syntax validation?', parent=parent)
    rows = check_changes(changes)
    issues = [(p,s,d) for p,s,d in rows if s != 'passed']
    if not issues:
        return True
    detail = '\n\n'.join(f'{Path(p).name}: {s}\n{d[:1800]}' for p,s,d in issues)
    if any(s == 'failed' for _,s,_ in issues):
        messagebox.showerror('Edit blocked: new syntax error', detail, parent=parent)
        return False
    return messagebox.askyesno('Syntax not verified', detail+'\n\nApply without successful syntax validation?', parent=parent)
