"""PDF Toolkit verification against synthetic, non-sensitive local documents."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from apps.pdf_toolkit.dependency import pdf_module
from apps.pdf_toolkit.ranges import parse_queue_range
from apps.pdf_toolkit.preview import render_page

from apps.pdf_toolkit.engine import (
    PageSpec, PdfToolkitError, export_pdf, export_text, input_identity, inspect_pdf, split_pdf,
)


class PdfToolkitTests(unittest.TestCase):
    def setUp(self):
        tests = Path(__file__).resolve().parent
        scratch = self.enterContext(TemporaryDirectory(prefix='hos-pdf-tests-', dir=tests))
        self.root = Path(scratch).resolve()
        self.assertTrue(self.root.is_relative_to(tests))
        self.enterContext(patch('socket.create_connection', side_effect=AssertionError('Network disabled')))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('Network disabled')))
        self.first = self.make_pdf('first.pdf', [(201, 0), (202, 90), (203, 0)])
        self.second = self.make_pdf('second.pdf', [(301, 0), (302, 0)])
        self.originals = {file: file.read_bytes() for file in (self.first, self.second)}

    def tearDown(self):
        for file, expected in self.originals.items():
            self.assertEqual(file.read_bytes(), expected, f'{file.name} changed during export')

    def make_pdf(self, name, dimensions):
        file = self.root / name
        writer = pdf_module().PdfWriter()
        for width, rotation in dimensions:
            page = writer.add_blank_page(width=width, height=400)
            if rotation:
                page.rotate(rotation)
        with file.open('xb') as stream:
            writer.write(stream)
        return file

    def page_shapes(self, file):
        with file.open('rb') as stream:
            reader = pdf_module().PdfReader(stream)
            return [(int(page.mediabox.width), page.rotation) for page in reader.pages]

    def synthetic_art(self):
        module = pdf_module()
        writer = module.PdfWriter()
        g = module.generic
        for coordinate, rotation in (((4, 4), 0), ((56, 92), 0), ((4, 4), 90)):
            page = writer.add_blank_page(width=72, height=108)
            stream = g.DecodedStreamObject()
            stream.set_data(f'0 0 0 rg {coordinate[0]} {coordinate[1]} 12 12 re f'.encode('ascii'))
            page[g.NameObject('/Contents')] = writer._add_object(stream)
            if rotation:
                page.rotate(rotation)
        out = self.root / 'synthetic-preview.pdf'
        with out.open('xb') as target:
            writer.write(target)
        self.originals[out] = out.read_bytes()
        return out

    def ppm_mark(self, image):
        magic, dimensions, maximum, pixels = image.split(b'\n', 3)
        self.assertEqual(magic, b'P6')
        self.assertEqual(maximum, b'255')
        width, height = map(int, dimensions.split())
        self.assertEqual(len(pixels), 3 * width * height)
        points = [(offset // 3 % width, offset // 3 // width)
                  for offset in range(0, len(pixels), 3)
                  if max(pixels[offset:offset + 3]) < 32]
        self.assertGreater(len(points), 10)
        self.assertLess(len(points), (width * height) / 4)
        xs, ys = zip(*points)
        x, y = sum(xs) / len(xs), sum(ys) / len(ys)
        return width, height, ('left' if x < width / 2 else 'right'), ('top' if y < height / 2 else 'bottom')

    def test_preview_draws_the_selected_page_and_respects_fit_and_rotation(self):
        source = self.synthetic_art()
        identity = input_identity(source)
        first = self.ppm_mark(render_page(PageSpec(source, 0, identity=identity), 200, 108))
        other = self.ppm_mark(render_page(PageSpec(source, 1, identity=identity), 200, 108))
        rotated = self.ppm_mark(render_page(PageSpec(source, 0, 90, identity), 200, 72))
        small = self.ppm_mark(render_page(PageSpec(source, 0, identity=identity), 36, 60))
        self.assertEqual(first, (72, 108, 'left', 'bottom'))
        self.assertEqual(other, (72, 108, 'right', 'top'))
        self.assertEqual(rotated, (108, 72, 'left', 'top'))
        self.assertEqual(small, (36, 54, 'left', 'bottom'))
        saved_rotation = self.ppm_mark(render_page(PageSpec(source, 2, identity=identity), 200, 72))
        unrotated = self.ppm_mark(render_page(PageSpec(source, 2, 270, identity), 200, 108))
        self.assertEqual(saved_rotation, rotated)
        self.assertEqual(unrotated, first)
        combined = self.ppm_mark(render_page(PageSpec(source, 2, 90, identity), 200, 108))
        self.assertEqual(combined, (72, 108, 'right', 'top'))

    def test_preview_refuses_a_replaced_source_without_rewriting_it(self):
        source = self.make_pdf('preview-source.pdf', [(451, 0)])
        identity = input_identity(source)
        replacement = self.make_pdf('preview-replacement.pdf', [(852, 0)])
        replacement.replace(source)
        before = source.read_bytes()
        with self.assertRaises(PdfToolkitError):
            render_page(PageSpec(source, 0, identity=identity), 200, 108)
        self.assertEqual(source.read_bytes(), before)

    def test_merge_and_manual_order_across_two_files(self):
        self.assertEqual(inspect_pdf(self.first), 3)
        self.assertEqual(inspect_pdf(self.second), 2)
        target = self.root / 'ordered.pdf'
        pages = [PageSpec(self.second, 1), PageSpec(self.first, 2), PageSpec(self.first, 0)]
        self.assertEqual(export_pdf(pages, target), target)
        self.assertEqual(self.page_shapes(target), [(302, 0), (203, 0), (201, 0)])

    def test_extract_and_rotate_with_original_rotation_preserved(self):
        target = self.root / 'extracted.pdf'
        reused = [PageSpec(self.first, 1, 90), PageSpec(self.first, 1, 270),
                  PageSpec(self.first, 2, 270)]
        export_pdf(reused, target)
        self.assertEqual(self.page_shapes(target), [(202, 180), (202, 0), (203, 270)])
        self.assertEqual(self.page_shapes(self.first), [(201, 0), (202, 90), (203, 0)])

    def test_split_allocates_fresh_files_in_plan_order(self):
        directory = self.root / 'split'
        directory.mkdir()
        files = split_pdf([PageSpec(self.second, 0, 90), PageSpec(self.first, 1),
                           PageSpec(self.second, 1, 180)], directory, 'leaf')
        self.assertEqual([file.name for file in files], ['leaf-001.pdf', 'leaf-002.pdf', 'leaf-003.pdf'])
        self.assertEqual([self.page_shapes(file) for file in files],
                         [[(301, 90)], [(202, 90)], [(302, 180)]])

    def test_conflicts_do_not_overwrite_or_leave_partial_outputs(self):
        existing = self.make_pdf('keep.pdf', [(888, 0)])
        before = existing.read_bytes()
        with self.assertRaises(PdfToolkitError):
            export_pdf([PageSpec(self.first, 0)], existing)
        self.assertEqual(existing.read_bytes(), before)
        with self.assertRaises(PdfToolkitError):
            export_pdf([PageSpec(self.first, 0)], self.first)

        directory = self.root / 'conflicts'
        directory.mkdir()
        untouched = directory / 'leaf-002.pdf'
        untouched.write_bytes(before)
        with self.assertRaises(PdfToolkitError):
            split_pdf([PageSpec(self.first, 0), PageSpec(self.first, 1), PageSpec(self.second, 0)],
                      directory, 'leaf')
        self.assertEqual(list(directory.iterdir()), [untouched])
        self.assertEqual(untouched.read_bytes(), before)

    def test_replacing_a_queued_source_with_another_pdf_refuses_export(self):
        queued = self.make_pdf('queued.pdf', [(451, 0)])
        identity = input_identity(queued)
        self.assertEqual(inspect_pdf(queued, identity=identity), 1)
        page = PageSpec(queued, 0, identity=identity)
        replacement = self.make_pdf('replacement.pdf', [(852, 0)])
        replacement.replace(queued)
        self.assertEqual(inspect_pdf(queued), 1)
        self.assertNotEqual(input_identity(queued), identity)
        target = self.root / 'must-not-exist.pdf'
        with self.assertRaises(PdfToolkitError):
            export_pdf([page], target)
        self.assertFalse(target.exists())
        self.assertEqual(self.page_shapes(queued), [(852, 0)])

    def test_corrupt_document_and_invalid_page_leave_no_output(self):
        invalid = self.root / 'not-a-document.pdf'
        invalid.write_text('This benign fixture is plain text, not a PDF.', encoding='utf-8')
        with self.assertRaises(PdfToolkitError):
            inspect_pdf(invalid)
        target = self.root / 'not-created.pdf'
        for plan in ([PageSpec(self.first, 0), PageSpec(invalid, 0)], [PageSpec(self.first, 999)]):
            with self.subTest(plan=plan):
                with self.assertRaises(PdfToolkitError):
                    export_pdf(plan, target)
                self.assertFalse(target.exists())


    def test_split_five_planned_pages_into_two_two_and_one(self):
        directory = self.root / 'grouped'
        directory.mkdir()
        pages = [PageSpec(self.second, 1), PageSpec(self.first, 2), PageSpec(self.first, 0),
                 PageSpec(self.second, 0), PageSpec(self.first, 1, 90)]
        files = split_pdf(pages, directory, 'part', pages_per_file=2)
        self.assertEqual([f.name for f in files], ['part-001.pdf', 'part-002.pdf', 'part-003.pdf'])
        self.assertEqual([self.page_shapes(f) for f in files],
                         [[(302, 0), (203, 0)], [(201, 0), (301, 0)], [(202, 180)]])
        before = {f: f.read_bytes() for f in files}
        with self.assertRaises(PdfToolkitError):
            split_pdf(pages, directory, 'part', pages_per_file=2)
        self.assertEqual({f: f.read_bytes() for f in directory.iterdir()}, before)

        collision = self.root / 'grouped-collision'
        collision.mkdir()
        middle = collision / 'part-002.pdf'
        middle.write_bytes(before[files[1]])
        with self.assertRaises(PdfToolkitError):
            split_pdf(pages, collision, 'part', pages_per_file=2)
        self.assertEqual(list(collision.iterdir()), [middle])
        self.assertEqual(middle.read_bytes(), before[files[1]])

    def test_split_rejects_nonpositive_or_noninteger_group_counts(self):
        for group in (0, -2, 1.5, True):
            with self.subTest(group=group):
                with self.assertRaises(PdfToolkitError):
                    split_pdf([PageSpec(self.first, 0)], self.root, 'invalid', pages_per_file=group)
        self.assertFalse(list(self.root.glob('invalid*.pdf')))

    def make_text_pdf(self, folder=None, labels=('Page Alpha', '', 'Page Omega')):
        module = pdf_module()
        writer = module.PdfWriter()
        g = module.generic
        def n(name):
            return g.NameObject(name)
        font = writer._add_object(g.DictionaryObject({
            n('/Type'): n('/Font'), n('/Subtype'): n('/Type1'), n('/BaseFont'): n('/Helvetica'),
        }))
        for label in labels:
            page = writer.add_blank_page(width=210, height=400)
            if not label:
                continue
            page[n('/Resources')] = g.DictionaryObject({
                n('/Font'): g.DictionaryObject({n('/F1'): font}),
            })
            stream = g.DecodedStreamObject()
            stream.set_data(f'BT /F1 12 Tf 32 340 Td ({label}) Tj ET'.encode('ascii'))
            page[n('/Contents')] = writer._add_object(stream)
        file = (self.root if folder is None else folder) / 'synthetic-text.pdf'
        with file.open('xb') as sink:
            writer.write(sink)
        self.originals[file] = file.read_bytes()
        return file

    def test_text_export_orders_pages_and_marks_skipped_content(self):
        pdf = self.make_text_pdf()
        out = self.root / 'words.txt'
        plan = [PageSpec(pdf, 2), PageSpec(pdf, 1), PageSpec(pdf, 0)]
        path, found = export_text(plan, out)
        self.assertEqual(path, out)
        self.assertEqual(found, 2)
        content = out.read_text(encoding='utf-8')
        self.assertLess(content.index('Page Omega'), content.lower().index('no selectable text'))
        self.assertLess(content.lower().index('no selectable text'), content.index('Page Alpha'))
        original = out.read_bytes()
        with self.assertRaises(PdfToolkitError):
            export_text([PageSpec(pdf, 0)], out)
        self.assertEqual(out.read_bytes(), original)

    def test_duplicate_pdf_names_are_attributed_without_revealing_paths(self):
        left = self.root / 'left-private-folder'
        right = self.root / 'right-private-folder'
        left.mkdir()
        right.mkdir()
        first = self.make_text_pdf(left, ['First source'])
        second = self.make_text_pdf(right, ['Second source'])
        out = self.root / 'identities.txt'
        _, found = export_text([PageSpec(first, 0), PageSpec(second, 0), PageSpec(first, 0)], out)
        self.assertEqual(found, 3)
        content = out.read_text(encoding='utf-8')
        self.assertIn('Page 1 (synthetic-text.pdf [source 1], page 1)', content)
        self.assertIn('Page 2 (synthetic-text.pdf [source 2], page 1)', content)
        self.assertIn('Page 3 (synthetic-text.pdf [source 1], page 1)', content)
        self.assertNotIn(left.name, content)
        self.assertNotIn(right.name, content)

    def test_no_text_export_is_refused_without_a_file(self):
        out = self.root / 'blank.txt'
        with self.assertRaisesRegex(PdfToolkitError, '(?i)OCR'):
            export_text([PageSpec(self.first, 0), PageSpec(self.second, 1)], out)
        self.assertFalse(out.exists())


class PdfQueueRangeTests(unittest.TestCase):
    def test_ranges_are_one_based_and_return_sorted_unique_queue_indices(self):
        self.assertEqual(parse_queue_range('1,3-5,8', 8), [0, 2, 3, 4, 7])
        self.assertEqual(parse_queue_range(' 8, 2 - 4, 4, 2, 8 ', 8), [1, 2, 3, 7])
        self.assertEqual(parse_queue_range('1-1', 1), [0])

    def test_rejects_empty_out_of_bounds_and_malformed_ranges(self):
        for raw in ('', '   ', '0', '9', '2-9', '5-3', '-1', '1-', '1,,3', ',3',
                    '1,', '1.5', '1;3', '1-2-3', 'all'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parse_queue_range(raw, 8)


if __name__ == '__main__':
    unittest.main()
