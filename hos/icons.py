"""H OS vector-style icons, rasterized with the standard library."""
from functools import lru_cache
import base64
import struct
import tkinter as tk
import zlib
from .theme import ACCENT, BODY, BORDER, SURFACE, INK, SELECT, MUTED

STROKES = {
 'search': [[(14,14),(20,20)],[(16,10),(15,6),(12,4),(8,4),(5,6),(4,10),(5,14),(8,16),(12,16),(15,14),(16,10)]],
 'bold': [[(7,4),(7,20),(14,20),(18,18),(18,14),(15,12),(7,12)],[(7,4),(14,4),(17,6),(17,9),(14,12)]],
 'italic': [[(10,4),(19,4)],[(14,4),(9,20)],[(5,20),(14,20)]],
 'underline': [[(6,4),(6,12),(8,16),(12,17),(16,16),(18,12),(18,4)],[(5,21),(19,21)]],
 'left': [[(4,5),(20,5)],[(4,10),(14,10)],[(4,15),(20,15)],[(4,20),(14,20)]],
 'center': [[(4,5),(20,5)],[(7,10),(17,10)],[(4,15),(20,15)],[(7,20),(17,20)]],
 'right': [[(4,5),(20,5)],[(10,10),(20,10)],[(4,15),(20,15)],[(10,20),(20,20)]],
 'justify': [[(4,5),(20,5)],[(4,10),(20,10)],[(4,15),(20,15)],[(4,20),(20,20)]],
 'bullets': [[(5,5),(5.1,5)],[(5,12),(5.1,12)],[(5,19),(5.1,19)],[(9,5),(20,5)],[(9,12),(20,12)],[(9,19),(20,19)]],
 'numbers': [[(3,5),(5,3),(5,8)],[(3,12),(5,10),(7,12),(3,16),(7,16)],[(11,5),(20,5)],[(11,13),(20,13)],[(11,20),(20,20)]],
 'clear': [[(4,14),(13,5),(20,12),(12,20),(10,20),(4,14)],[(9,9),(16,16)],[(12,20),(21,20)]],

 'brand': [[(7,6),(7,18)],[(17,6),(17,18)],[(7,12),(17,12)]],
 'home': [[(3,10),(12,3),(21,10)],[(5,9),(5,20),(10,20),(10,14),(14,14),(14,20),(19,20),(19,9)]],
 'back': [[(20,12),(4,12)],[(11,5),(4,12),(11,19)]],
 'forward': [[(4,12),(20,12)],[(13,5),(20,12),(13,19)]],
 'project': [[(3,7),(3,20),(21,20),(21,8),(12,8),(10,5),(3,5),(3,7)]],
 'season': [[(4,9),(20,9),(20,21),(4,21),(4,9)],[(6,5),(18,5)],[(9,2),(15,2)]],
 'episode': [[(6,3),(14,3),(18,7),(18,21),(6,21),(6,3)],[(14,3),(14,8),(18,8)],[(9,12),(15,12)],[(9,16),(15,16)]],
 'writing': [[(5,4),(13,4),(13,8),(17,8),(17,10)],[(5,4),(5,20),(14,20)],[(8,9),(10,9)],[(8,13),(11,13)],[(14,17),(15,14),(20,9),(22,11),(17,16),(14,17)]],
 'plus': [[(12,4),(12,20)],[(4,12),(20,12)]],
 'trash': [[(4,6),(20,6)],[(8,6),(8,3),(16,3),(16,6)],[(6,6),(7,21),(17,21),(18,6)],[(10,10),(10,17)],[(14,10),(14,17)]],
 'export': [[(12,3),(12,15)],[(7,10),(12,15),(17,10)],[(4,15),(4,20),(20,20),(20,15)]],
 'import': [[(12,15),(12,3)],[(7,8),(12,3),(17,8)],[(4,15),(4,20),(20,20),(20,15)]],
 'edit': [[(4,20),(5,15),(16,4),(20,8),(9,19),(4,20)],[(14,6),(18,10)]],
 'open': [[(5,5),(11,5)],[(5,5),(5,19),(19,19),(19,13)],[(13,5),(19,5),(19,11)],[(11,13),(19,5)]],
 'sound': [[(3,10),(7,10),(11,6),(11,18),(7,14),(3,14),(3,10)],[(15,9),(17,12),(15,15)],[(18,6),(21,9),(22,12),(21,15),(18,18)]],
 'visuals': [[(3,5),(21,5),(21,19),(3,19),(3,5)],[(4,16),(9,11),(13,15),(16,12),(20,16)],[(17,8),(17.1,8.1)]],
 'notes': [[(5,4),(19,4),(19,20),(5,20),(5,4)],[(9,8),(15,8)],[(9,12),(15,12)],[(9,16),(13,16)]],
 'voice': [[(10,4),(14,4),(14,12),(12,14),(10,12),(10,4)],[(7,10),(7,13),(9,16),(12,17),(15,16),(17,13),(17,10)],[(12,17),(12,21)],[(9,21),(15,21)]],
 'version': [[(4,4),(17,4),(20,7),(20,20),(4,20),(4,4)],[(8,4),(8,10),(16,10),(16,4)],[(8,20),(8,15),(16,15),(16,20)]],
 'restore': [[(3,5),(3,11),(9,11)],[(3,11),(6,6),(11,4),(16,5),(20,9),(21,13),(19,17),(16,20),(10,20),(6,17)]],
}

def _dist2(x,y,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    u=min(1,max(0,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy or 1)))
    return (x-a[0]-u*dx)**2+(y-a[1]-u*dy)**2

def _chunk(tag,payload):
    return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))

@lru_cache(maxsize=120)
def png(key,size,color='#F2F0E8'):
    paths=STROKES.get(key,STROKES['episode'])
    seg=[(a,b) for p in paths for a,b in zip(p,p[1:])]
    fg=tuple(bytes.fromhex(color.strip('#')))
    mark=key=='brand'
    background=tuple(bytes.fromhex(SELECT[1:]))
    threshold=(1.37 if mark else .89)**2
    rows=[]
    for row in range(size):
        line=bytearray([0])
        for col in range(size):
            covered=0
            bgcount=0
            for oy in (.25,.75):
                for ox in (.25,.75):
                    x,y=(col+ox)*24/size,(row+oy)*24/size
                    if any(_dist2(x,y,a,b)<=threshold for a,b in seg):
                        covered+=1
                    elif mark and (x-max(5,min(19,x)))**2+(y-max(5,min(19,y)))**2<=16:
                        bgcount+=1
            total=covered+bgcount
            rgb=tuple((a*covered+b*bgcount)//total for a,b in zip(fg,background)) if total else (0,0,0)
            line.extend((*rgb,total*255//4))
        rows.append(line)
    return b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+_chunk(b'IDAT',zlib.compress(b''.join(rows)))+_chunk(b'IEND',b'')

def bitmap(widget,key,size=17,color='#F2F0E8'):
    root=widget.winfo_toplevel()
    images=getattr(root,'_hos_icons',None)
    if images is None: images=root._hos_icons={}
    token=key,size,color
    if token not in images:
        images[token]=tk.PhotoImage(master=root,data=base64.b64encode(png(key,size,color)),format='png')
    return images[token]

def mark(parent,key,size=26,bg=SURFACE,color=ACCENT):
    if key=='forward' and color==ACCENT:color=MUTED
    image=bitmap(parent,key,size,color)
    label=tk.Label(parent,image=image,bg=bg,bd=0,highlightthickness=0,padx=0,pady=0)
    if key=='forward':label._hos_hover_image=bitmap(parent,key,size,ACCENT)
    return label

def tooltip(widget,label):
    timer=None
    popup=None
    def hide(_=None):
        nonlocal timer,popup
        if timer is not None:
            widget.after_cancel(timer)
            timer=None
        if popup is not None:
            popup.destroy()
            popup=None
    def show():
        nonlocal timer,popup
        timer=None
        if not widget.winfo_ismapped():return
        popup=tk.Toplevel(widget)
        popup.wm_overrideredirect(True)
        popup.wm_geometry(f'+{widget.winfo_rootx()}+{widget.winfo_rooty()+widget.winfo_height()+5}')
        tk.Label(popup,text=label,bg=BORDER,fg=INK,padx=7,pady=4,font=(BODY,9)).pack()
    def arm(_):
        nonlocal timer
        hide()
        timer=widget.after(410,show)
    for event in ('<Enter>','<FocusIn>'):widget.bind(event,arm,add='+')
    for event in ('<Leave>','<FocusOut>','<ButtonPress>','<Destroy>'):widget.bind(event,hide,add='+')

def windows_icon():
    sizes=(16,24,32,48,64,128)
    blobs=[png('brand',s,ACCENT) for s in sizes]
    idx=[]
    offset=6+16*len(sizes)
    for size,blob in zip(sizes,blobs):
        idx.append(struct.pack('<BBBBHHII',size,size,0,0,1,32,len(blob),offset))
        offset+=len(blob)
    return struct.pack('<HHH',0,1,len(sizes))+b''.join(idx)+b''.join(blobs)
