from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from .icons import bitmap, mark, tooltip
from .theme import (BG, SURFACE, FIELD, BORDER, INK, MUTED, ACCENT, SELECT, DISABLED, PRESSED,
                    WARNING, DISPLAY, BODY, MONO, load_fonts, HOVER, SCROLL, INPUT_BORDER)

@dataclass(frozen=True)
class AppSpec:
    id: str
    title: str
    subtitle: str
    monogram: str
    factory: object
    icon: str = 'episode'

@dataclass
class Context:
    data: Path
    status: object
    home: object

def caption(parent,text,size=11,fg=MUTED,bg=BG,bold=False,*,family=None,**kwargs):
    face=family or (DISPLAY if size>=14 else BODY)
    return tk.Label(parent,text=text,fg=fg,bg=bg,font=(face,size,'bold' if bold else 'normal'),**kwargs)

BUTTON_ICONS={'Home':'home','Back':'back','Forward':'forward','Open':'open','Projects':'project',
              'Storage folder':'project','New Project':'plus','New Season':'plus','New Episode':'plus',
              'New Draft':'plus','New Loose Draft':'plus','Add':'plus','Delete':'trash','Trash':'trash',
              'Restore':'restore','Backup':'version','Import backup':'import','Rename':'edit','Edit':'edit',
              'Export outline':'export','Export full script':'export','Voiceover':'voice',
              'Save version':'version','Sound':'sound','Visuals':'visuals','Production note':'notes',
              'Bold':'bold','Italic':'italic','Underline':'underline','Align left':'left','Align center':'center',
              'Align right':'right','Justify':'justify','Bulleted list':'bullets','Numbered list':'numbers','Clear formatting':'clear'}
def button(parent,text,action,primary=False,*,text_only=False):
    w=ttk.Button(parent,text=text,command=action,style='Accent.TButton' if primary else 'TButton')
    key=None if text_only else BUTTON_ICONS.get(text)
    if key:set_button_icon(w,key)
    return w

def set_button_icon(widget,key,size=18):
    inks=(INK,DISABLED,PRESSED,ACCENT)
    normal,disabled,pressed,hover=(bitmap(widget,key,size,color) for color in inks)
    widget.configure(image=(normal,'disabled',disabled,'pressed',pressed,'active',hover),compound='image',width=3)
    tooltip(widget,widget.cget('text'))

def popup_menu(parent):
    return tk.Menu(parent,tearoff=False,bg=SURFACE,fg=INK,disabledforeground=DISABLED,
                   activebackground=SURFACE,activeforeground=ACCENT,activeborderwidth=0)

def clickable_card(tile,action):
    """Make the entire card a target, except for independent action widgets."""
    tile.configure(takefocus=1,highlightcolor=INK)
    accents=[]
    controls=(tk.Button,ttk.Button,ttk.Menubutton,tk.Entry,ttk.Entry,tk.Text)
    def paint(hover):
        for node,option,normal,hot in accents:
            if node.winfo_exists():node.configure(**{option:hot if hover else normal})
    def enter(_=None):
        paint(True)
    def leave(_=None):
        def reset():
            if not tile.winfo_exists():return
            w=tile.winfo_containing(tile.winfo_pointerx(),tile.winfo_pointery())
            while w is not None and w is not tile:
                if isinstance(w,controls):break
                w=getattr(w,'master',None)
            if w is not tile:paint(False)
        tile.after_idle(reset)
    def open_card(_=None):
        action()
        return 'break'
    def attach(w):
        if isinstance(w,controls):
            w.bind('<Enter>',lambda _:paint(False),add='+')
            return
        w.config(cursor='hand2')
        if isinstance(w,tk.Label) and w.cget('text') and w.cget('fg')==INK:accents.append((w,'fg',INK,ACCENT))
        if hasattr(w,'_hos_hover_image'):accents.append((w,'image',w.cget('image'),w._hos_hover_image))
        w.bind('<ButtonRelease-1>',open_card,add='+')
        w.bind('<Enter>',enter,add='+')
        w.bind('<Leave>',leave,add='+')
        for child in w.winfo_children():attach(child)
    attach(tile)
    tile.bind('<Return>',open_card)
    tile.bind('<space>',open_card)

def create_control(parent,label,action=None,entries=()):
    """A single plus button: an immediate command or a contextual menu."""
    control=button(parent,label,lambda:None,True)
    set_button_icon(control,'plus',20)
    if action:
        control.configure(command=action)
    else:
        def populate(menu,items):
            for title,value in items:
                if callable(value):menu.add_command(label=title,command=value)
                else:
                    child=popup_menu(menu)
                    populate(child,value);menu.add_cascade(label=title,menu=child)
        menu=popup_menu(control)
        populate(menu,entries)
        def show():
            try:menu.tk_popup(control.winfo_rootx(),control.winfo_rooty()+control.winfo_height()+3)
            finally:menu.grab_release()
        control.configure(command=show)
        control.bind('<Down>',lambda e:show())
        control.creation_menu=menu
    return control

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
    style.configure('TNotebook',background=BG,borderwidth=0,lightcolor=BG,darkcolor=BG)
    style.configure('TNotebook.Tab',background=SURFACE,foreground=MUTED,padding=(9,7),
                    bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER)
    style.map('TNotebook.Tab',background=[('disabled',SURFACE),('selected',SELECT),('!selected',SURFACE)],
              foreground=[('disabled',DISABLED),('selected',INK),('active',ACCENT)],
              bordercolor=edge(BORDER),lightcolor=edge(BORDER),darkcolor=edge(BORDER))
    style.configure('Desk.Treeview',background=SURFACE,fieldbackground=SURFACE,foreground=INK,rowheight=31,
                    bordercolor=INPUT_BORDER,lightcolor=INPUT_BORDER,darkcolor=INPUT_BORDER)
    style.map('Desk.Treeview',background=[('selected',SELECT)],foreground=[('selected',INK)],
              bordercolor=edge(INPUT_BORDER),lightcolor=edge(INPUT_BORDER),darkcolor=edge(INPUT_BORDER))
    style.configure('Desk.Treeview.Heading',background=BG,foreground=INK,padding=6,
                    bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,relief='flat')
    style.map('Desk.Treeview.Heading',background=[('active',BG),('pressed',BG)],foreground=[('active',INK)])
    style.configure('Desk.Toolbutton',padding=(6,7),background=SURFACE,foreground=INK,font=(BODY,9),
                    bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER)
    style.map('Desk.Toolbutton',background=[('disabled',SURFACE),('selected',SELECT),('!selected',SURFACE)],
              foreground=[('disabled',DISABLED),('pressed',PRESSED),('selected',INK),('active',ACCENT)],
              bordercolor=edge(BORDER),lightcolor=edge(BORDER),darkcolor=edge(BORDER))


def hover_rows(table):
    """Highlight the pointed row without changing its keyboard selection."""
    hovered=None
    tag='hos-hover'
    table.tag_configure(tag,background=HOVER)
    def update(row):
        nonlocal hovered
        if row==hovered:return
        if hovered and table.exists(hovered):
            table.item(hovered,tags=tuple(t for t in table.item(hovered,'tags') if t!=tag))
        if row:table.item(row,tags=(*table.item(row,'tags'),tag))
        hovered=row
    # Item IDs can be reused when a desk query refreshes the rows.
    def motion(e):
        row=table.identify_row(e.y)
        if row and row==hovered and tag not in table.item(row,'tags'):
            update(None)
        update(row)
    table.bind('<Motion>',motion,add='+')
    table.bind('<Leave>',lambda _:update(None),add='+')


def focus_surface(entry,frame,base=INPUT_BORDER):
    entry.bind('<FocusIn>',lambda _:frame.configure(highlightbackground=INK),add='+')
    entry.bind('<FocusOut>',lambda _:frame.configure(highlightbackground=base),add='+')

class Shell:
    def __init__(self,root,base,modules):
        self.root=root
        self.base=base
        self.apps={}
        self.views={}
        self.active=None
        self.navigation=[None]
        self.cursor=0
        root.title('H OS')
        root.iconphoto(True,bitmap(root,'brand',48,ACCENT),bitmap(root,'brand',24,ACCENT))
        root.configure(bg=BG)
        root.geometry('1150x760')
        root.minsize(780,540)
        configure(root)
        top=tk.Frame(root,bg=SURFACE,padx=18,pady=10)
        top.pack(fill='x')
        mark(top,'brand',32).pack(side='left',padx=(0,15))
        button(top,'Home',lambda:self.go(None)).pack(side='left',padx=3)
        self.back=button(top,'Back',lambda:self.move(-1));self.back.pack(side='left',padx=3)
        self.forward=button(top,'Forward',lambda:self.move(1));self.forward.pack(side='left',padx=3)
        self.location=caption(top,'Apps',11,MUTED,SURFACE,family=MONO);self.location.pack(side='right')
        self.body=tk.Frame(root,bg=BG);self.body.pack(fill='both',expand=True)
        self.status_line=caption(root,'Local workspace',9,MUTED,SURFACE,family=MONO,anchor='w',padx=18,pady=7)
        self.status_line.pack(fill='x',side='bottom')
        for name in modules:
            self.register(import_module(name).APP)
        self.launcher=tk.Frame(self.body,bg=BG,padx=35,pady=32)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.launcher_view()
        self.show()

    def register(self,spec):
        if not spec.id or not spec.id.isascii() or not spec.id.replace('-','').isalnum() or spec.id in self.apps:
            raise ValueError('Invalid or duplicate H OS app ID.')
        self.apps[spec.id]=spec

    def set_status(self,text,error=False):
        self.status_line.config(text=text,fg=WARNING if error else MUTED)

    def launcher_view(self):
        hero=tk.Frame(self.launcher,bg=SURFACE,padx=23,pady=19,highlightthickness=1,highlightbackground=BORDER)
        hero.pack(fill='x',pady=(0,18))
        caption(hero,'Apps',34,INK,SURFACE,True).pack(anchor='w')
        caption(hero,'Local workspace',11,MUTED,SURFACE).pack(anchor='w')
        grid=tk.Frame(self.launcher,bg=BG);grid.pack(fill='x')
        for col in range(3):grid.grid_columnconfigure(col,weight=1,uniform='apps')
        for index,spec in enumerate(self.apps.values()):
            tile=tk.Frame(grid,bg=SURFACE,padx=19,pady=17,highlightthickness=1,highlightbackground=BORDER)
            tile.grid(row=index//3,column=index%3,sticky='nsew',padx=(0,12),pady=(0,12))
            tile_top=tk.Frame(tile,bg=SURFACE);tile_top.pack(fill='x')
            mark(tile_top,spec.icon,32).pack(side='left')
            mark(tile_top,'forward',18).pack(side='right')
            caption(tile,spec.title,18,INK,SURFACE,True).pack(anchor='w',pady=(6,4))
            caption(tile,spec.subtitle,10,MUTED,SURFACE,wraplength=230,justify='left').pack(anchor='w',pady=(0,12))
            clickable_card(tile,lambda app=spec.id:self.go(app))

    def go(self,app):
        if app==self.active:return
        if not self.open_view(app):return
        self.navigation=self.navigation[:self.cursor+1]+[app]
        self.cursor+=1
        self.show()

    def move(self,direction):
        n=self.cursor+direction
        if 0<=n<len(self.navigation) and self.open_view(self.navigation[n]):
            self.cursor=n
            self.show()

    def open_view(self,app):
        if app is None or app in self.views:return True
        spec=self.apps[app]
        try:
            self.views[app]=spec.factory(self.body,Context(self.base/'storage'/spec.id,lambda text,error=False: self.set_status(text,error) if self.active==app else None,lambda:self.go(None)))
            return True
        except Exception as exc:
            messagebox.showerror('Could not open '+spec.title,str(exc),parent=self.root)
            return False

    def show(self):
        self.launcher.pack_forget()
        for view in self.views.values():view.pack_forget()
        self.active=self.navigation[self.cursor]
        self.back.config(state='normal' if self.cursor else 'disabled')
        self.forward.config(state='normal' if self.cursor<len(self.navigation)-1 else 'disabled')
        self.location.config(text='Apps' if self.active is None else self.apps[self.active].title)
        if self.active is None:
            self.launcher.pack(fill='both',expand=True)
            self.set_status('Local workspace')
        else:
            view=self.views[self.active]
            view.pack(fill='both',expand=True)
            status=getattr(view,'show_status',None)
            if status:status()

    def close(self):
        for view in self.views.values():
            can_close=getattr(view,'can_close',None)
            if can_close and not can_close():return
        for view in self.views.values():
            on_close=getattr(view,'on_close',None)
            if on_close:on_close()
        self.root.destroy()
