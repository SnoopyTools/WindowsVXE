"""Undo history that survives restarts, and crash recovery of unsaved editor text.

Undo entries keep the exact before/after bytes, and Studio's undo refuses to
apply unless the files still match, so a persisted step can never overwrite
work done since. Drafts are written a moment after typing stops and cleared on
save; after a crash the next open offers the unsaved text back.
"""
from tkinter import messagebox

from source_buffer import normalized


class History(list):
    def __init__(self, items, saver):
        super().__init__(items)
        self._saver = saver

    def _save(self):
        try:
            self._saver(self)
        except Exception:
            pass                     # persistence is best effort; in-memory undo still works

    def append(self, item):
        super().append(item)
        self._save()

    def pop(self, *a):
        v = super().pop(*a)
        self._save()
        return v

    def clear(self):
        super().clear()
        self._save()


def attach_history(studio):
    store = getattr(studio, 'store', None)
    if not store or not studio.root:
        return 0
    root = studio.root
    try:
        items = store.load_history(root)
    except Exception:
        items = []
    studio.history = History(items, lambda h: store.save_history(root, h))
    return len(items)


def schedule_draft(studio):
    if not getattr(studio, 'store', None):
        return
    job = getattr(studio, '_draft_job', None)
    if job:
        try:
            studio.r.after_cancel(job)
        except Exception:
            pass
    studio._draft_job = studio.r.after(1500, lambda: write_draft(studio))


def write_draft(studio):
    studio._draft_job = None
    store = getattr(studio, 'store', None)
    if not store or not studio.root or not studio.path or studio.loaded_bytes is None:
        return
    try:
        text = studio.source()
        if text != normalized(studio.loaded_bytes):
            store.save_draft(studio.root, studio.path, studio.loaded_bytes, text)
        else:
            store.clear_draft(studio.root, studio.path)
    except Exception:
        pass


def clear_draft(studio):
    store = getattr(studio, 'store', None)
    if store and studio.root and studio.path:
        try:
            store.clear_draft(studio.root, studio.path)
        except Exception:
            pass


def offer_draft(studio, raw):
    """After a file loads: offer unsaved text left by a crash."""
    store = getattr(studio, 'store', None)
    if not store or not studio.root or not studio.path:
        return False
    try:
        found = store.draft_for(studio.root, studio.path, raw)
    except Exception:
        found = None
    if not found:
        return False
    text, same_base = found
    note = '' if same_base else '\n\nThe file has changed since that edit; review before saving.'
    if messagebox.askyesno('Recover unsaved changes',
                           f'{studio.path.name} has unsaved changes from a previous session that did not close normally.'
                           f'\n\nRestore them into the editor?{note}', parent=studio.r):
        studio.editor.delete('1.0', 'end')
        studio.editor.insert('1.0', text)
        studio.status.set(f'Restored unsaved changes to {studio.path.name}. Save to keep them.')
        return True
    clear_draft(studio)
    return False
