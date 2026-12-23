"""Load the pinned portable PDF dependency without a system install or network."""
from functools import lru_cache
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import sys

WHEEL = "pypdf-7.4.2-py3-none-any.whl"
SHA256 = "50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7"


@lru_cache(maxsize=1)
def pdf_module():
    wheel = Path(__file__).resolve().parent / "vendor" / WHEEL
    try:
        with wheel.open("rb") as f:
            raw = f.read(1_000_000)
    except OSError as exc:
        raise ValueError("The bundled PDF engine is missing. Keep the PDF Toolkit project files together.") from exc
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("The bundled PDF engine could not be verified.")
    path = str(wheel)
    if path not in sys.path:
        sys.path.insert(0, path)
    try:
        mod = import_module("pypdf")
    except ImportError as exc:
        raise ValueError("The bundled PDF engine could not be loaded.") from exc
    if not str(mod.__file__).casefold().startswith((path + str(Path("/"))).casefold()):
        raise ValueError("A different PDF engine is already loaded. Restart PDF Toolkit and try again.")
    return mod
