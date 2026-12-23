"""Load the portable, local PDFium dependency when a preview is first requested."""
from functools import lru_cache
from hashlib import file_digest
from importlib import import_module
import os
from pathlib import Path
import struct
import sys


@lru_cache(maxsize=1)
def pdfium_module():
    base = (Path(__file__).resolve().parent / 'vendor' / 'pdfium').resolve()
    if os.name != 'nt' or struct.calcsize('P') != 8:
        raise ValueError('In-app PDF preview is available in the PDF Toolkit Windows x64 build.')
    dll = base / 'pypdfium2_raw' / 'pdfium.dll'
    if not (base / 'pypdfium2' / '__init__.py').is_file() or not dll.is_file():
        raise ValueError('The bundled PDF preview engine is missing. Keep the PDF Toolkit project files together.')
    try:
        with dll.open('rb') as stream:
            digest = file_digest(stream, 'sha256').hexdigest()
    except OSError as exc:
        raise ValueError('The bundled PDF preview engine could not be read.') from exc
    if digest != '8ce04d95762c702e1ca4ad22dc32cb3fbc196db80d77dfc9b5682059cb127eaa':
        raise ValueError('The bundled PDF preview engine could not be verified.')
    for name in ('pypdfium2', 'pypdfium2_raw'):
        existing = sys.modules.get(name)
        if existing is not None:
            origin = getattr(existing, '__file__', None)
            if not origin or not Path(origin).resolve().is_relative_to(base):
                raise ValueError('A different PDF preview engine is loaded. Restart PDF Toolkit and try again.')
    sys.path.insert(0, str(base))
    try:
        mod = import_module('pypdfium2')
    except (ImportError, OSError, RuntimeError) as exc:
        raise ValueError('The bundled PDF preview engine could not be loaded.') from exc
    finally:
        sys.path.remove(str(base))
    return mod
