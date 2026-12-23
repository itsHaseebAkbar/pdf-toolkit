"""Native PDF Toolkit widgets and styling."""
import tkinter as tk
from tkinter import ttk
from .theme import (BG, SURFACE, FIELD, BORDER, INK, MUTED, ACCENT, SELECT, DISABLED, PRESSED,
                    DISPLAY, BODY, load_fonts, HOVER, SCROLL, INPUT_BORDER)

def caption(parent,text,size=11,fg=MUTED,bg=BG,bold=False,*,family=None,**kwargs):
    face=family or (DISPLAY if size>=14 else BODY)
    return tk.Label(parent,text=text,fg=fg,bg=bg,font=(face,size,'bold' if bold else 'normal'),**kwargs)

def button(parent, text, action, primary=False):
    return ttk.Button(parent, text=text, command=action,
                      style='Accent.TButton' if primary else 'TButton')


def configure(root):
    load_fonts()
    root.option_add('*Menu.font',(BODY,10))
    root.option_add('*Menu.background',SURFACE)
    root.option_add('*Menu.foreground',INK)
    root.option_add('*Menu.activeBackground',SURFACE)
    root.option_add('*Menu.activeForeground',ACCENT)
    # Combobox popdowns use a Tk Listbox, not the ttk Combobox style.
    root.option_add('*TCombobox*Listbox.background',SURFACE)
    root.option_add('*TCombobox*Listbox.foreground',INK)
    root.option_add('*TCombobox*Listbox.selectBackground',SELECT)
    root.option_add('*TCombobox*Listbox.selectForeground',INK)
    root.option_add('*TCombobox*Listbox.font',(BODY,10))
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('.',font=(BODY,10),background=BG,foreground=INK,focuscolor=INK,
                    selectbackground=SELECT,selectforeground=INK)
    foreground=[('disabled',DISABLED),('pressed',PRESSED),('active',ACCENT)]
    surfaces=[('disabled',SURFACE),('pressed',SURFACE),('active',SURFACE)]
    def edge(neutral):
        return [('disabled',BORDER),('focus',INK),('!focus',neutral)]
    for control,border,padding in [('TButton',BORDER,(12,7)),('Accent.TButton',ACCENT,(12,7)),
                                   ('TMenubutton',BORDER,(10,7))]:
        style.configure(control,background=SURFACE,foreground=INK,padding=padding,
                        bordercolor=border,lightcolor=border,darkcolor=border,relief='flat',arrowcolor=INK)
        style.map(control,background=surfaces,foreground=foreground,arrowcolor=foreground,
                  bordercolor=edge(border),lightcolor=edge(border),darkcolor=edge(border))
    for control in ('TEntry','TCombobox'):
        style.configure(control,fieldbackground=FIELD,background=SURFACE,foreground=INK,
                        insertcolor=INK,arrowcolor=INK,bordercolor=INPUT_BORDER,lightcolor=INPUT_BORDER,
                        darkcolor=INPUT_BORDER,padding=6,selectbackground=SELECT,selectforeground=INK)
        style.map(control,fieldbackground=[('disabled',SURFACE),('!disabled',FIELD)],
                  background=surfaces,foreground=foreground[:1]+[('!disabled',INK)],
                  arrowcolor=foreground,bordercolor=edge(INPUT_BORDER),lightcolor=edge(INPUT_BORDER),
                  darkcolor=edge(INPUT_BORDER),selectbackground=[('!disabled',SELECT)],
                  selectforeground=[('!disabled',INK)])
    for direction in ('Vertical','Horizontal'):
        style.configure(direction+'.TScrollbar',background=SCROLL,troughcolor=BG,arrowcolor=INK,
                        bordercolor=BORDER,lightcolor=SCROLL,darkcolor=SCROLL)
        style.map(direction+'.TScrollbar',background=[('disabled',BORDER),('pressed',SELECT),('active',SCROLL)],
                  arrowcolor=foreground)
    style.configure('Pdf.Treeview',background=SURFACE,fieldbackground=SURFACE,foreground=INK,rowheight=31,
                    bordercolor=INPUT_BORDER,lightcolor=INPUT_BORDER,darkcolor=INPUT_BORDER)
    style.map('Pdf.Treeview',background=[('selected',SELECT)],foreground=[('selected',INK)],
              bordercolor=edge(INPUT_BORDER),lightcolor=edge(INPUT_BORDER),darkcolor=edge(INPUT_BORDER))
    style.configure('Pdf.Treeview.Heading',background=BG,foreground=INK,padding=6,
                    bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,relief='flat')
    style.map('Pdf.Treeview.Heading',background=[('active',BG),('pressed',BG)],foreground=[('active',INK)])


def hover_rows(table):
    """Highlight the pointed row without changing its keyboard selection."""
    hovered=None
    tag='pdf-hover'
    table.tag_configure(tag,background=HOVER)
    def update(row):
        nonlocal hovered
        if row==hovered:return
        if hovered and table.exists(hovered):
            table.item(hovered,tags=tuple(t for t in table.item(hovered,'tags') if t!=tag))
        if row:table.item(row,tags=(*table.item(row,'tags'),tag))
        hovered=row
    # Item IDs can be reused when a page queue refreshes the rows.
    def motion(e):
        row=table.identify_row(e.y)
        if row and row==hovered and tag not in table.item(row,'tags'):
            update(None)
        update(row)
    table.bind('<Motion>',motion,add='+')
    table.bind('<Leave>',lambda _:update(None),add='+')
