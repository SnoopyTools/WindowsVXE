LOG = []


def _log(kind):
    def f(title='', message='', **kw):
        LOG.append((kind, title, message))
        from tkinter import DIALOG_ANSWERS
        return DIALOG_ANSWERS.get(kind, True)
    return f


showinfo = _log('showinfo')
showerror = _log('showerror')
showwarning = _log('showwarning')
askyesno = _log('askyesno')
askokcancel = _log('askokcancel')
