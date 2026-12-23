"""Bounded, local PDF page previews for Tk, independent of PDF exports."""
from contextlib import ExitStack
import math
import os
from pathlib import Path
from stat import S_ISREG
from threading import Lock

from .engine import PageSpec, PdfToolkitError, input_identity, inspect_pdf

_MAX_EDGE = 2048
_MAX_PIXELS = 1_600_000

# PDFium must not be called concurrently, even for different documents.
# Keep lazy loading and every native object's final close inside this lock.
_RENDER_LOCK = Lock()


def _same_source(spec, path, actual):
    if actual != spec.identity:
        raise PdfToolkitError(f'"{path.name}" changed. Remove and add it again before previewing.')


def _stream_identity(stream):
    state = os.fstat(stream.fileno())
    if not S_ISREG(state.st_mode):
        raise PdfToolkitError('Choose a regular PDF file to preview.')
    return (state.st_dev, state.st_ino, state.st_size, state.st_mtime_ns)


def _scale_for(width, height, max_width, max_height):
    if not all(math.isfinite(x) and x > 0 for x in (width, height)):
        raise PdfToolkitError('This PDF page has invalid preview dimensions.')
    width_limit = min(max_width, _MAX_EDGE)
    height_limit = min(max_height, _MAX_EDGE)
    longest = max(width, height)
    # Use ratios rather than multiplying raw PDF dimensions, which may be large.
    rel_width, rel_height = width / longest, height / longest
    span = min(width_limit / rel_width if rel_width else math.inf,
               height_limit / rel_height if rel_height else math.inf)
    # Leave a one-pixel margin for floating-point/ceil behavior in PDFium.
    span = math.nextafter(span, 0.0)
    area = math.ceil(rel_width * span) * math.ceil(rel_height * span)
    if area > _MAX_PIXELS:
        span *= math.sqrt(_MAX_PIXELS / area)
    # PDFium rounds each edge up. Verify the same predicted size before render.
    for _ in range(8):
        scale = span / longest
        if not math.isfinite(scale) or scale <= 0:
            break
        x = math.ceil(width * scale)
        y = math.ceil(height * scale)
        if 1 <= x <= width_limit and 1 <= y <= height_limit and x * y <= _MAX_PIXELS:
            return scale
        span *= 0.995
    raise PdfToolkitError('This PDF page cannot fit into a bounded preview.')


def _bitmap_ppm(bitmap, max_width, max_height):
    width, height, stride = bitmap.width, bitmap.height, bitmap.stride
    if (not 1 <= width <= min(max_width, _MAX_EDGE)
            or not 1 <= height <= min(max_height, _MAX_EDGE)
            or width * height > _MAX_PIXELS):
        raise PdfToolkitError('The PDF renderer returned an oversized preview.')
    row_bytes = width * 3
    if bitmap.mode != 'RGB' or not row_bytes <= stride <= row_bytes + 3:
        raise PdfToolkitError('The PDF renderer returned an unexpected pixel format.')
    if len(bitmap.buffer) != stride * height:
        raise PdfToolkitError('The PDF renderer returned an incomplete preview.')
    pixels = bytes(bitmap.buffer)
    if stride != row_bytes:
        pixels = b''.join(pixels[start:start + row_bytes] for start in range(0, len(pixels), stride))
    return f'P6\n{width} {height}\n255\n'.encode('ascii') + pixels


def _native_preview(spec, path, stream, max_width, max_height):
    with _RENDER_LOCK:
        _same_source(spec, path, _stream_identity(stream))
        _same_source(spec, path, input_identity(path))
        try:
            from .preview_dependency import pdfium_module
            pdfium = pdfium_module()
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise PdfToolkitError('The bundled PDF preview renderer is unavailable.') from exc
        with ExitStack() as native:
            try:
                document = pdfium.PdfDocument(stream, autoclose=False)
                native.callback(document.close)
                if spec.index >= len(document):
                    raise PdfToolkitError(f'"{path.name}" does not have a page {spec.index + 1}.')
                page = document[spec.index]
                native.callback(page.close)
                width, height = page.get_size()
                if spec.rotation in (90, 270):
                    width, height = height, width
                scale = _scale_for(width, height, max_width, max_height)
                bitmap = page.render(scale=scale, rotation=spec.rotation, draw_annots=False,
                                     may_draw_forms=False, limit_image_cache=True,
                                     force_bitmap_format=pdfium.raw.FPDFBitmap_BGR,
                                     rev_byteorder=True)
                native.callback(bitmap.close)
                return _bitmap_ppm(bitmap, max_width, max_height)
            except PdfToolkitError:
                raise
            except (pdfium.PdfiumError, IndexError, OSError, ValueError, TypeError,
                    OverflowError, RuntimeError, MemoryError) as exc:
                raise PdfToolkitError(f'Could not preview page {spec.index + 1} of "{path.name}".') from exc


def render_page(spec: PageSpec, max_width: int, max_height: int) -> bytes:
    """Rasterize a checked page, fitting both bounds and the preview pixel cap."""
    if not isinstance(spec, PageSpec) or type(spec.index) is not int or spec.index < 0:
        raise PdfToolkitError('Choose a valid PDF page to preview.')
    if type(spec.rotation) is not int or spec.rotation not in (0, 90, 180, 270):
        raise PdfToolkitError('Choose a PDF preview rotation of 0, 90, 180 or 270 degrees.')
    if (type(max_width) is not int or type(max_height) is not int
            or max_width < 1 or max_height < 1):
        raise PdfToolkitError('Choose positive whole-number preview bounds.')
    try:
        path = Path(spec.path).expanduser().resolve()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise PdfToolkitError('Choose a readable PDF file to preview.') from exc

    identity = input_identity(path) if spec.identity is None else spec.identity
    checked = PageSpec(path, spec.index, spec.rotation, identity)
    count = inspect_pdf(path, identity=identity)
    if checked.index >= count:
        raise PdfToolkitError(f'"{path.name}" does not have a page {checked.index + 1}.')

    try:
        # Hand PDFium the verified open stream, not a path it would need to reopen.
        with path.open('rb') as stream:
            ppm = _native_preview(checked, path, stream, max_width, max_height)
            _same_source(checked, path, _stream_identity(stream))
            _same_source(checked, path, input_identity(path))
            return ppm
    except OSError as exc:
        raise PdfToolkitError(f'Could not open "{path.name}" for preview.') from exc
