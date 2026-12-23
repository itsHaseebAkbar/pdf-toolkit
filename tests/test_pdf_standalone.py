"""Native launch smoke using a synthetic two-page PDF."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import tkinter as tk
import unittest
from unittest.mock import patch

from apps.pdf_toolkit.dependency import pdf_module


def entrypoint():
    path = Path(__file__).resolve().parents[1] / 'app.pyw'
    loader = SourceFileLoader('standalone_pdf_toolkit', str(path))
    module = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class StandalonePdfTests(unittest.TestCase):
    def test_direct_launch_add_queue_preview_and_close(self):
        tests = Path(__file__).resolve().parent
        with TemporaryDirectory(prefix='pdf-native-', dir=tests) as scratch:
            fixture = Path(scratch)
            document = fixture / 'synthetic.pdf'
            writer = pdf_module().PdfWriter()
            for width in (100, 140):
                writer.add_blank_page(width, 220)
            with document.open('xb') as target:
                writer.write(target)
            original = document.read_bytes()
            root = tk.Tk()
            try:
                view, close = entrypoint().create_window(root, fixture / 'empty-data')
                root.update()
                self.assertEqual(root.title(), 'PDF Toolkit')
                self.assertTrue(view.winfo_ismapped())
                self.assertEqual(len(view.pages), 0)
                with patch('apps.pdf_toolkit.app.filedialog.askopenfilenames',
                           return_value=(str(document),)):
                    view.add_button.invoke()
                deadline = monotonic() + 8
                while monotonic() < deadline and view.preview_displayed_position != 0:
                    root.update()
                    sleep(0.015)
                self.assertEqual(len(view.pages), 2)
                self.assertEqual(view.preview_displayed_position, 0, view._preview_message)
                self.assertIsNotNone(view.preview_image)
                self.assertEqual(document.read_bytes(), original)
                self.assertFalse((fixture / 'empty-data').exists())
                close()
            finally:
                try:
                    root.destroy()
                except tk.TclError:
                    pass
