"""Offline PDF page operations; never overwrite an input or an existing output."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
from stat import S_ISREG
from tempfile import TemporaryDirectory

from .dependency import pdf_module


class PdfToolkitError(ValueError):
    """A problem that can be presented directly in the toolkit UI."""


@dataclass(frozen=True)
class PageSpec:
    path: str | Path
    index: int
    rotation: int = 0
    identity: tuple[int, int, int, int] | None = None


_ROTATIONS = {0, 90, 180, 270}
_RESERVED = re.compile(r'(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])\Z', re.IGNORECASE)
_EXCLUDE_PAGE_KEYS = (
    '/A', '/AA', '/AF', '/Annots', '/B', '/Metadata', '/PieceInfo', '/PresSteps',
)


def _engine():
    try:
        return pdf_module()
    except ValueError as exc:
        raise PdfToolkitError(str(exc)) from exc
    except (ImportError, OSError, RuntimeError) as exc:
        raise PdfToolkitError('The bundled PDF engine is unavailable. Reopen PDF Toolkit from a complete installation.') from exc


def _reader_type(engine):
    class PageOnlyReader(engine.PdfReader):
        # In pinned pypdf, this hook is called from __init__ upon finding an
        # encrypted trailer. Reject here, before its default empty-password check.
        def _handle_encryption(self, password):
            raise PdfToolkitError('Encrypted PDFs are not supported. No password was tried.')

    return PageOnlyReader


def _path(value, label):
    try:
        return Path(value).expanduser()
    except (TypeError, ValueError, RuntimeError) as exc:
        raise PdfToolkitError(f'Choose a valid {label}.') from exc


def _filename(name):
    return (bool(name) and name not in ('.', '..')
            and not name.endswith(('.', ' '))
            and not any(c in '<>:"/\\|?*' or ord(c) < 32 for c in name)
            and not _RESERVED.fullmatch(name.split('.', 1)[0]))


def _file_identity(stat_result):
    return (stat_result.st_dev, stat_result.st_ino, stat_result.st_size, stat_result.st_mtime_ns)


def input_identity(path):
    """Identify the checked source without opening its contents or hashing it."""
    path = _path(path, 'PDF file')
    try:
        state = path.stat()
        if S_ISREG(state.st_mode):
            return _file_identity(state)
    except (OSError, ValueError):
        pass
    raise PdfToolkitError(f'Choose a readable PDF file: {path.name}.')


def _unchanged(path, expected, actual):
    if expected is not None and expected != actual:
        raise PdfToolkitError(f'“{path.name}” changed. Remove and add it again before exporting.')


def _open_reader(reader_class, path, stack, identity=None):
    try:
        # Check before opening to avoid reading a directory/device/FIFO.
        if not path.is_file():
            raise PdfToolkitError(f'Choose a readable PDF file: {path.name}.')
        stream = stack.enter_context(path.open('rb'))
        state = os.fstat(stream.fileno())
        if not S_ISREG(state.st_mode):
            raise PdfToolkitError(f'Choose a regular PDF file: {path.name}.')
        opened_identity = _file_identity(state)
        _unchanged(path, identity, opened_identity)
        reader = reader_class(stream)
        reader = stack.enter_context(reader)
        if reader.is_encrypted:
            raise PdfToolkitError('Encrypted PDFs are not supported. No password was tried.')
        catalog = reader.root_object
        if '/AcroForm' in catalog or '/Perms' in catalog:
            raise PdfToolkitError(
                'PDFs with interactive forms, signatures, or document permissions are not supported. '
                'The original was not changed.'
            )
        return reader, stream, opened_identity
    except PdfToolkitError:
        raise
    except (ValueError, TypeError, KeyError, OSError, RecursionError, AssertionError) as exc:
        raise PdfToolkitError(f'Could not read “{path.name}” as a PDF.') from exc


def _count(reader, path):
    try:
        result = len(reader.pages)
    except (ValueError, TypeError, KeyError, OSError, RecursionError, AssertionError) as exc:
        raise PdfToolkitError(f'Could not read the pages in “{path.name}”.') from exc
    if result < 1:
        raise PdfToolkitError(f'“{path.name}” has no readable pages.')
    return result


def inspect_pdf(path, *, identity=None):
    """Return the page count for an unencrypted, readable PDF."""
    path = _path(path, 'PDF file')
    engine = _engine()
    with ExitStack() as stack:
        try:
            reader, stream, opened = _open_reader(_reader_type(engine), path, stack, identity)
            count = _count(reader, path)
            _unchanged(path, opened, _file_identity(os.fstat(stream.fileno())))
            _unchanged(path, opened, input_identity(path))
            return count
        except engine.errors.PyPdfError as exc:
            raise PdfToolkitError(f'Could not read “{path.name}” as a PDF.') from exc


def _plan(pages):
    try:
        pages = tuple(pages)
    except TypeError as exc:
        raise PdfToolkitError('Choose at least one PDF page.') from exc
    if not pages:
        raise PdfToolkitError('Choose at least one PDF page.')
    if any(not isinstance(page, PageSpec)
           or type(page.index) is not int or page.index < 0
           or type(page.rotation) is not int or page.rotation not in _ROTATIONS
           for page in pages):
        raise PdfToolkitError('Use a valid page index and a rotation of 0°, 90°, 180° or 270°.')
    result = []
    for page in pages:
        path = _path(page.path, 'PDF file')
        try:
            result.append(PageSpec(path.resolve(), page.index, page.rotation, page.identity))
        except (OSError, RuntimeError, ValueError) as exc:
            raise PdfToolkitError(f'Could not open “{path.name}”.') from exc
    return result


def _folder(value):
    folder = _path(value, 'output folder')
    try:
        folder = folder.resolve(strict=True)
        if folder.is_dir():
            return folder
    except (OSError, RuntimeError, ValueError):
        pass
    raise PdfToolkitError('Choose an existing output folder.')


def _check_target(target):
    try:
        # lstat also detects a dangling symlink where .exists() would not.
        target.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise PdfToolkitError(f'Cannot check the output “{target.name}”.') from exc
    raise PdfToolkitError(f'“{target.name}” already exists. Choose a different name or folder.')


def _load_pages(plan, engine, stack):
    reader_class = _reader_type(engine)
    inputs = {}
    for spec in plan:
        if spec.path not in inputs:
            try:
                reader, stream, opened = _open_reader(reader_class, spec.path, stack, spec.identity)
                inputs[spec.path] = (reader, _count(reader, spec.path), stream, opened)
            except engine.errors.PyPdfError as exc:
                raise PdfToolkitError(f'Could not read “{spec.path.name}” as a PDF.') from exc
        _unchanged(spec.path, spec.identity, inputs[spec.path][3])
        if spec.index >= inputs[spec.path][1]:
            raise PdfToolkitError(f'“{spec.path.name}” does not have a page {spec.index + 1}.')
    return inputs


def _render(engine, plan, inputs, staging):
    writer = engine.PdfWriter()
    for spec in plan:
        try:
            reader = inputs[spec.path][0]
            # Rebuild only selected pages, not their source document's catalog,
            # forms, annotations, attachments, outlines or open actions.
            page = writer.add_page(reader.pages[spec.index], excluded_keys=_EXCLUDE_PAGE_KEYS)
            if spec.rotation:
                page.rotation = (page.rotation + spec.rotation) % 360
        except (engine.errors.PyPdfError, OSError, ValueError, TypeError, KeyError,
                IndexError, RecursionError, AssertionError) as exc:
            raise PdfToolkitError(f'Could not copy page {spec.index + 1} from “{spec.path.name}”.') from exc
    try:
        with staging.open('xb') as stream:
            writer.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
    except (engine.errors.PyPdfError, OSError, ValueError, TypeError, KeyError,
            RecursionError, AssertionError) as exc:
        raise PdfToolkitError('Could not write the new PDF. Check folder access and available space.') from exc
    finally:
        writer.close()


def _publish(staging, target):
    # Windows rename is exclusive; POSIX rename overwrites, so use a same-volume
    # hard link there. Never use replace or check-then-copy to a final path.
    try:
        if os.name == 'nt':
            staging.rename(target)
        else:
            os.link(staging, target)
    except FileExistsError as exc:
        raise PdfToolkitError(f'“{target.name}” already exists. Choose a different name or folder.') from exc
    except OSError as exc:
        # Some Windows versions report an existing directory/dangling link as
        # PermissionError rather than FileExistsError.
        _check_target(target)
        raise PdfToolkitError(f'Could not save “{target.name}” in the selected folder.') from exc


def _verify_inputs(inputs):
    for path, (_, _, stream, opened) in inputs.items():
        _unchanged(path, opened, _file_identity(os.fstat(stream.fileno())))
        _unchanged(path, opened, input_identity(path))


@contextmanager
def _staged_outputs(targets):
    """Publish only after all content stages successfully; never clobber names."""
    folder = targets[0].parent
    for target in targets:
        _check_target(target)
    published = []
    try:
        with TemporaryDirectory(prefix='.pdf-toolkit-', dir=folder) as staging_folder:
            staged = [Path(staging_folder) / f'{index}{target.suffix}'
                      for index, target in enumerate(targets)]
            yield staged
            try:
                for stage, target in zip(staged, targets, strict=True):
                    identity = stage.stat()
                    _publish(stage, target)
                    published.append((target, identity))
            except (OSError, PdfToolkitError) as exc:
                failed_cleanup = False
                for target, identity in reversed(published):
                    try:
                        current = target.lstat()
                        if (S_ISREG(current.st_mode) and os.path.samestat(current, identity)
                                and _file_identity(current) == _file_identity(identity)):
                            target.unlink()
                    except FileNotFoundError:
                        pass
                    except OSError:
                        failed_cleanup = True
                if failed_cleanup:
                    raise PdfToolkitError(
                        'Export stopped. Some newly created files could not be removed; check the output folder.'
                    ) from exc
                raise
    except PdfToolkitError:
        raise
    except OSError as exc:
        raise PdfToolkitError('Could not export to the selected folder. Check folder access and available space.') from exc


def _write_pdfs(plan, batches, targets):
    with _staged_outputs(targets) as staged:
        engine = _engine()
        with ExitStack() as source_stack:
            inputs = _load_pages(plan, engine, source_stack)
            for batch, stage in zip(batches, staged, strict=True):
                _render(engine, batch, inputs, stage)
            _verify_inputs(inputs)


def export_pdf(pages, target):
    """Write all planned pages to a new PDF and return its absolute path."""
    plan = _plan(pages)
    path = _path(target, 'output PDF filename')
    if path.suffix.lower() != '.pdf' or not _filename(path.name):
        raise PdfToolkitError('Choose a valid output filename ending in .pdf.')
    destination = _folder(path.parent) / path.name
    _write_pdfs(plan, [plan], [destination])
    return destination


def split_pdf(pages, folder, stem, *, pages_per_file=1):
    """Write the planned pages to groups of one or more pages in order."""
    plan = _plan(pages)
    destination = _folder(folder)
    if not isinstance(stem, str) or not _filename(stem) or len(stem) > 200:
        raise PdfToolkitError('Enter a plain filename prefix with no folder separators.')
    if type(pages_per_file) is not int or pages_per_file < 1:
        raise PdfToolkitError('Enter a positive whole number of pages per file.')
    batches = [plan[start:start + pages_per_file] for start in range(0, len(plan), pages_per_file)]
    width = max(3, len(str(len(batches))))
    paths = [destination / f'{stem}-{index:0{width}d}.pdf' for index in range(1, len(batches) + 1)]
    _write_pdfs(plan, batches, paths)
    return paths


def _source_labels(plan):
    groups = {}
    base_names = {}
    for spec in plan:
        path = spec.path
        if path not in base_names:
            label = ' '.join(path.name.split())
            base_names[path] = label
            group = groups.setdefault(label.casefold(), {})
            group[path] = len(group) + 1
    labels = {}
    for path, label in base_names.items():
        group = groups[label.casefold()]
        labels[path] = f'{label} [source {group[path]}]' if len(group) > 1 else label
    return labels


def _extract_text(plan, engine, inputs, staged):
    labels = _source_labels(plan)
    count = 0
    with staged.open('x', encoding='utf-8', newline='\n') as stream:
        for page_number, spec in enumerate(plan, 1):
            try:
                reader = inputs[spec.path][0]
                text = (reader.pages[spec.index].extract_text() or '').rstrip()
            except (engine.errors.PyPdfError, OSError, ValueError, TypeError, KeyError,
                    IndexError, RecursionError, AssertionError) as exc:
                raise PdfToolkitError(
                    f'Could not extract text from page {spec.index + 1} of "{spec.path.name}".'
                ) from exc
            label = labels[spec.path]
            stream.write(f'--- Page {page_number} ({label}, page {spec.index + 1}) ---\n')
            if any(c.isprintable() and not c.isspace() and c != '\ufffd' for c in text):
                count += 1
                try:
                    stream.write(text)
                except UnicodeEncodeError as exc:
                    raise PdfToolkitError(
                        f'Page {spec.index + 1} of "{spec.path.name}" contains text that could not be saved as UTF-8.'
                    ) from exc
            else:
                stream.write('[No selectable text found on this page.]')
            stream.write('\n\n')
        if not count:
            raise PdfToolkitError(
                'No selectable text was found. OCR for scanned or image-only PDFs is not supported.'
            )
        stream.flush()
        os.fsync(stream.fileno())
    return count


def export_text(pages, target):
    """Extract selectable page text in planned order into a new UTF-8 file."""
    plan = _plan(pages)
    path = _path(target, 'output text filename')
    if path.suffix.lower() != '.txt' or not _filename(path.name):
        raise PdfToolkitError('Choose a valid output filename ending in .txt.')
    destination = _folder(path.parent) / path.name
    with _staged_outputs([destination]) as staged:
        engine = _engine()
        with ExitStack() as source_stack:
            inputs = _load_pages(plan, engine, source_stack)
            count = _extract_text(plan, engine, inputs, staged[0])
            _verify_inputs(inputs)
    return destination, count
