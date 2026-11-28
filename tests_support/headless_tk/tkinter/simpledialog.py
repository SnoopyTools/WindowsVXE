def askstring(title, prompt, **kw):
    from tkinter import DIALOG_ANSWERS
    return DIALOG_ANSWERS.get('askstring')


def askfloat(title, prompt, **kw):
    from tkinter import DIALOG_ANSWERS
    return DIALOG_ANSWERS.get('askfloat')
