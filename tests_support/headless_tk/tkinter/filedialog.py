def _none(*a, **k):
    from tkinter import DIALOG_ANSWERS
    return DIALOG_ANSWERS.get('file', '')


askopenfilename = askdirectory = asksaveasfilename = _none
