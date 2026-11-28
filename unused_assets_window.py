"""Review and remove unused asset-catalog entries; restore earlier removals."""
import tkinter as tk
from tkinter import ttk, messagebox

import unused_assets


def open_window(studio):
    if not studio.root:
        messagebox.showinfo('Unused assets', 'Open a project first.')
        return None
    studio.save()
    root = studio.root
    unused, kept, notes = unused_assets.find_unused(root)
    win = tk.Toplevel(studio.r)
    win.title('Unused assets')
    win.geometry('820x520')
    win.transient(studio.r)
    frame = ttk.Frame(win, padding=12)
    frame.pack(fill='both', expand=True)
    summary = f'{len(unused)} unused of {kept + len(unused)} asset-catalog entries. Kept anything referenced by Swift, ' \
              'generated asset symbols, storyboards, xibs, plists or the project file.'
    ttk.Label(frame, text=summary, wraplength=780, justify='left').pack(anchor='w')
    for n in notes:
        ttk.Label(frame, text='⚠ ' + n, wraplength=780, justify='left', style='Dim.TLabel').pack(anchor='w', pady=(4, 0))
    tree = ttk.Treeview(frame, columns=('kind', 'size', 'where'), show='tree headings', selectmode='extended')
    tree.heading('#0', text='Asset')
    tree.heading('kind', text='Type')
    tree.heading('size', text='Size')
    tree.heading('where', text='Catalog')
    tree.column('kind', width=80)
    tree.column('size', width=80, anchor='e')
    tree.column('where', width=360)
    tree.pack(fill='both', expand=True, pady=8)
    for i, it in enumerate(unused):
        cat = next((p for p in it['folder'].parents if p.suffix == '.xcassets'), it['folder'].parent)
        tree.insert('', 'end', iid=str(i), text=it['name'], values=(it['kind'], _size(it['size']), str(cat.relative_to(root))))
    if unused:
        tree.selection_set([str(i) for i in range(len(unused))])
    bar = ttk.Frame(frame)
    bar.pack(fill='x')
    win.result = None

    def remove():
        chosen = [unused[int(i)] for i in tree.selection()]
        if not chosen:
            return
        total = sum(it['size'] for it in chosen)
        if not messagebox.askyesno('Remove unused assets',
                                   f'Move {len(chosen)} asset set(s) ({_size(total)}) out of the working copy?\n\n'
                                   'They are kept outside the project and can be restored from this window.', parent=win):
            return
        try:
            manifest = unused_assets.remove(root, chosen)
        except Exception as exc:
            messagebox.showerror('Remove unused assets', str(exc), parent=win)
            return
        win.result = manifest
        _refresh_files(studio)
        studio.status.set(f'Removed {len(chosen)} unused asset set(s); Analyse › Unused Assets can restore them.')
        win.destroy()

    def restore():
        rows = unused_assets.removals(root)
        if not rows:
            messagebox.showinfo('Restore assets', 'No earlier asset removals in this working copy.', parent=win)
            return
        manifest, moved = rows[0]
        if not messagebox.askyesno('Restore assets', f'Restore the most recent removal ({len(moved)} set(s))?', parent=win):
            return
        try:
            n = unused_assets.restore(root, manifest)
        except Exception as exc:
            messagebox.showerror('Restore assets', str(exc), parent=win)
            return
        _refresh_files(studio)
        studio.status.set(f'Restored {n} asset set(s).')
        win.destroy()

    ttk.Button(bar, text='Remove selected', style='Accent.TButton', command=remove).pack(side='right')
    ttk.Button(bar, text='Restore last removal', command=restore).pack(side='right', padx=6)
    ttk.Button(bar, text='Close', command=win.destroy).pack(side='left')
    win.remove, win.restore, win.tree = remove, restore, tree
    return win


def _size(n):
    for unit in ('B', 'KB', 'MB'):
        if n < 1024 or unit == 'MB':
            return f'{n:.0f} {unit}' if unit == 'B' else f'{n:.1f} {unit}'
        n /= 1024


def _refresh_files(studio):
    try:
        studio.files.delete(*studio.files.get_children())
        studio.mapping = {}
        studio.populate_files(studio.root, '')
    except Exception:
        pass
