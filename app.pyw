"""Direct Windows entry point for PDF Toolkit."""
import argparse
import json
import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

RESOURCE_ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))

from pdf_toolkit.app import PdfToolkit
from pdf_toolkit.controls import configure
from pdf_toolkit.theme import BG


def create_window(root):
    """Mount PDF Toolkit directly, retaining the app's normal close guards."""
    root.title('PDF Toolkit')
    root.configure(bg=BG)
    root.geometry('1150x760')
    root.minsize(780, 540)
    icon = RESOURCE_ROOT / 'assets' / 'pdf-toolkit.ico'
    root.iconbitmap(default=str(icon))
    configure(root)

    def set_status(text, error=False):
        # The Toolkit displays its own accessible, wrapping feedback line.
        root.pdf_status = (text, error)

    def close():
        if view.can_close():
            view.on_close()
            root.destroy()

    view = PdfToolkit(root, set_status)
    view.pack(fill='both', expand=True)
    root.protocol('WM_DELETE_WINDOW', close)
    view.show_status()
    return view, close


def smoke_test(workspace=None):
    """Offline end-to-end check with a synthetic PDF and a real native window."""
    from tempfile import TemporaryDirectory
    from time import monotonic, sleep
    from pdf_toolkit.dependency import pdf_module
    from pdf_toolkit.engine import PageSpec, export_pdf, input_identity, inspect_pdf
    from pdf_toolkit.preview import render_page

    def require(condition, detail):
        if not condition:
            raise RuntimeError(detail)

    require((RESOURCE_ROOT / 'assets' / 'fonts' / 'Inter-Regular.ttf').is_file(),
            'Bundled font resources are missing.')
    if workspace is not None:
        workspace = Path(workspace)
        require(workspace.is_absolute() and not workspace.is_symlink(), 'Use an absolute, non-symlink smoke-test workspace.')
        workspace.mkdir(parents=True, exist_ok=True)
        require(workspace.is_dir() and not any(workspace.iterdir()), 'Smoke-test workspace must be empty.')
    with TemporaryDirectory(prefix='pdf-toolkit-smoke-', dir=workspace) as scratch:
        fixture = Path(scratch)
        source = fixture / 'synthetic.pdf'
        target = fixture / 'reordered.pdf'
        module = pdf_module()
        writer = module.PdfWriter()
        for width in (100, 140):
            page = writer.add_blank_page(width, 220)
            stream = module.generic.DecodedStreamObject()
            stream.set_data(b'0 0 0 rg 4 4 12 12 re f')
            page[module.generic.NameObject('/Contents')] = writer._add_object(stream)
        with source.open('xb') as stream:
            writer.write(stream)
        before = source.read_bytes()
        identity = input_identity(source)
        require(inspect_pdf(source, identity=identity) == 2, 'PDF reader failed.')

        def mark(image, expected_size, corner):
            magic, dimensions, maximum, pixels = image.split(b'\n', 3)
            w, h = map(int, dimensions.split())
            require(magic == b'P6' and maximum == b'255' and (w, h) == expected_size
                    and len(pixels) == 3*w*h, 'PDFium produced invalid or cropped output.')
            points = [(offset//3 % w, offset//3//w) for offset in range(0, len(pixels), 3)
                      if max(pixels[offset:offset+3]) < 32]
            require(10 < len(points) < w*h/4, 'PDFium did not render the synthetic mark.')
            x = sum(point[0] for point in points)/len(points)
            y = sum(point[1] for point in points)/len(points)
            actual = ('left' if x < w/2 else 'right', 'top' if y < h/2 else 'bottom')
            require(actual == corner, 'PDFium preview orientation failed.')

        mark(render_page(PageSpec(source, 0, identity=identity), 100, 220),
             (100, 220), ('left', 'bottom'))
        mark(render_page(PageSpec(source, 0, 90, identity), 220, 100),
             (220, 100), ('left', 'top'))
        mark(render_page(PageSpec(source, 0, identity=identity), 50, 110),
             (50, 110), ('left', 'bottom'))
        root = tk.Tk()
        try:
            view, close = create_window(root)
            root.update()
            require(view.winfo_ismapped(), 'Native toolkit window did not open.')
            view.pages.extend(PageSpec(source, i, identity=identity) for i in range(2))
            view._redraw((0,))
            deadline = monotonic() + 10
            while monotonic() < deadline and view.preview_displayed_position != 0:
                root.update()
                sleep(0.015)
            require(view.preview_displayed_position == 0 and view.preview_image is not None,
                    'Native PDF preview did not render: ' + view._preview_message)
            view.move(1)
            view.rotate(90)
            require([page.index for page in view.pages] == [1, 0], 'Queue reordering failed.')
            export_pdf(view.pages, target)
            with target.open('rb') as stream:
                result = pdf_module().PdfReader(stream)
                shapes = [(int(page.mediabox.width), page.rotation) for page in result.pages]
            require(shapes == [(140, 0), (100, 90)], 'PDF export verification failed.')
            require(source.read_bytes() == before, 'Original PDF changed.')
            deadline = monotonic() + 10
            while not view.can_close():
                if monotonic() >= deadline:
                    raise RuntimeError('Preview did not finish.')
                root.update()
                sleep(0.015)
            close()
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


def main(argv=None):
    parser = argparse.ArgumentParser(description='Offline PDF page toolkit')
    parser.add_argument('--smoke-test', action='store_true', help='Run a synthetic native smoke test and exit')
    parser.add_argument('--smoke-report', type=Path, help='Write a new JSON smoke-test report (requires --smoke-test)')
    parser.add_argument('--workspace', type=Path, help='Empty absolute directory for disposable smoke fixtures (requires --smoke-test)')
    args = parser.parse_args(argv)
    if (args.smoke_report or args.workspace) and not args.smoke_test:
        parser.error('--smoke-report and --workspace require --smoke-test')
    if args.smoke_test:
        try:
            smoke_test(args.workspace)
        except Exception as exc:
            result = {'ok': False, 'error': str(exc)}
        else:
            result = {'ok': True}
        if args.smoke_report:
            with args.smoke_report.open('x', encoding='utf-8') as stream:
                json.dump(result, stream)
        elif sys.stdout:
            print(json.dumps(result))
        return 0 if result['ok'] else 1
    root = tk.Tk()
    try:
        create_window(root)
    except Exception as exc:
        root.withdraw()
        messagebox.showerror('PDF Toolkit startup', str(exc), parent=root)
        root.destroy()
        return 1
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
