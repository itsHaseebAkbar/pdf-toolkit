"""Portfolio typography and colors for all H OS modules."""
import atexit
import os
from pathlib import Path

BG='#000000'
SURFACE='#0B0B0B'
HOVER='#171A19'
SCROLL='#535855'
FIELD='#000000'
BORDER='#343634'
INPUT_BORDER='#626664'
INK='#FDFFFC'
MUTED='#B4B7B3'
DISABLED='#81847F'
PRESSED='#9EEAE1'
ACCENT='#2EC4B6'
SELECT='#123D39'
WARNING='#EAD2B9'
DISPLAY='Space Grotesk'
BODY='Inter'
MONO='JetBrains Mono'
_loaded=[]

def load_fonts():
    """Register bundled faces privately. No system installation or network."""
    if os.name!='nt' or _loaded:
        return len(_loaded)
    import ctypes
    from ctypes import wintypes
    gdi=ctypes.WinDLL('gdi32',use_last_error=True)
    add=gdi.AddFontResourceExW
    remove=gdi.RemoveFontResourceExW
    add.argtypes=remove.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p]
    add.restype=ctypes.c_int
    remove.restype=wintypes.BOOL
    private=0x10
    directory=Path(__file__).resolve().parents[1]/'assets'/'fonts'
    for file in sorted(directory.glob('*.ttf')):
        if add(str(file),private,None)>0:
            _loaded.append(str(file))
    def unload():
        for path in reversed(_loaded):remove(path,private,None)
        _loaded.clear()
    if _loaded:atexit.register(unload)
    return len(_loaded)
