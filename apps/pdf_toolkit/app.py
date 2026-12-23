"""PDF Toolkit: a local page composer; the original files are never edited."""
from dataclasses import replace
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, ttk

from hos.shell import AppSpec, button, caption, hover_rows
from hos.theme import BG, BODY, BORDER, FIELD, INK, MUTED, SELECT, SURFACE, WARNING
from .engine import PageSpec, PdfToolkitError, _filename, export_pdf, export_text as extract_pdf_text, input_identity, inspect_pdf, split_pdf
from .ranges import parse_queue_range


class PdfToolkit(tk.Frame):
    def __init__(self, parent, ctx):
        super().__init__(parent, bg=BG)
        self.ctx = ctx
        self.pages = []
        self.skipped_files = []
        self.busy = False
        self.scope = tk.StringVar(self, value='all')
        self.feedback_text = 'Add one or more PDFs to start.'
        self.feedback_error = False
        self.preview_image = None
        self.preview_position = None
        self.preview_displayed_position = None
        self._preview_image_page = None
        self._preview_message = 'Add PDFs to preview a page here.'
        self._preview_key = None
        self._preview_generation = 0
        self._preview_running = False
        self._preview_waiting = None
        self._preview_timer = None
        self._preview_poll = None
        self._preview_close_waiting = False

        outer = tk.Frame(self, bg=BG, padx=25, pady=17)
        outer.pack(fill='both', expand=True)
        head = tk.Frame(outer, bg=BG)
        head.pack(fill='x')
        caption(head, 'PDF Toolkit', 26, INK, bold=True).pack(side='left')
        self.add_button = button(head, 'Add PDFs…', self.add_pdfs, primary=True, text_only=True)
        self.add_button.pack(side='right')
        caption(outer, 'Arrange pages in export order. Export text reads selectable text only (no OCR).',
                10, MUTED, anchor='w').pack(fill='x', pady=(3, 8))

        controls = tk.Frame(outer, bg=BG)
        controls.pack(fill='x', pady=(0, 7))
        self.up_button = button(controls, 'Move up', lambda: self.move(-1), text_only=True)
        self.down_button = button(controls, 'Move down', lambda: self.move(1), text_only=True)
        self.left_button = button(controls, 'Rotate left', lambda: self.rotate(-90), text_only=True)
        self.right_button = button(controls, 'Rotate right', lambda: self.rotate(90), text_only=True)
        for control in (self.up_button, self.down_button, self.left_button, self.right_button):
            control.pack(side='left', padx=(0, 5))
        remove_row = tk.Frame(outer, bg=BG)
        remove_row.pack(fill='x', pady=(0, 7))
        self.remove_button = button(remove_row, 'Remove from queue', self.remove_selected, text_only=True)
        self.remove_button.pack(side='left', padx=(0, 7))
        self.range_button = button(remove_row, 'Select range\u2026', self.select_range, text_only=True)
        self.range_button.pack(side='left', padx=(0, 7))
        self.details_button = button(remove_row, 'Show skipped files…', self.show_skipped_files, text_only=True)
        self.details_button.pack(side='left')
        self.details_button.pack_forget()

        footer = tk.Frame(outer, bg=BG)
        footer.pack(side='bottom', fill='x', pady=(8, 0))
        scopes = tk.Frame(footer, bg=BG)
        scopes.pack(fill='x')
        caption(scopes, 'Export scope:', 10, INK).pack(side='left', padx=(0, 7))
        self.scope_buttons = []
        for value, label in [('all', 'All pages'), ('selected', 'Selected pages')]:
            radio = ttk.Radiobutton(scopes, text=label, value=value, variable=self.scope,
                                    command=self.update_controls, takefocus=True)
            radio.pack(side='left', padx=(0, 8))
            self.scope_buttons.append(radio)
        self.scope_buttons[0].bind('<Right>', lambda _: self._choose_scope('selected', 1))
        self.scope_buttons[1].bind('<Left>', lambda _: self._choose_scope('all', 0))
        self.scope_buttons[0].bind('<Down>', lambda _: self._choose_scope('selected', 1))
        self.scope_buttons[1].bind('<Up>', lambda _: self._choose_scope('all', 0))
        self.count = caption(scopes, '', 9, MUTED, anchor='e')
        self.count.pack(side='right')
        outputs = tk.Frame(footer, bg=BG)
        outputs.pack(fill='x', pady=(5, 4))
        self.export_button = button(outputs, 'Export one PDF…', self.export, primary=True, text_only=True)
        self.split_button = button(outputs, 'Split PDF\u2026', self.split, text_only=True)
        self.export_button.pack(side='left', padx=(0, 6))
        self.split_button.pack(side='left', padx=(0, 6))
        self.text_button = button(outputs, 'Export text\u2026', self.export_text, text_only=True)
        self.text_button.pack(side='left')
        self.feedback = caption(footer, '', 9, MUTED, anchor='w', justify='left', wraplength=580)
        self.feedback.pack(fill='x')
        footer.bind('<Configure>', lambda e: self.feedback.configure(wraplength=max(120, e.width - 4)))

        workspace = tk.Frame(outer, bg=BG)
        workspace.pack(fill='both', expand=True)
        workspace.grid_columnconfigure(0, weight=3, minsize=310)
        workspace.grid_columnconfigure(1, weight=2, minsize=180)
        workspace.grid_rowconfigure(0, weight=1)

        queue = tk.Frame(workspace, bg=BG)
        queue.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        queue.grid_columnconfigure(0, weight=1)
        queue.grid_rowconfigure(1, weight=1)
        caption(queue, 'Page queue', 12, INK, bold=True).grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 4))
        self.table = ttk.Treeview(queue, columns=('position', 'name', 'page', 'rotation', 'folder'), show='headings',
                                  selectmode='extended', style='Desk.Treeview', height=3, takefocus=True)
        for key, label, width, minimum, stretch in [
            ('position', 'Queue #', 78, 74, False), ('name', 'Source PDF', 160, 95, True),
            ('page', 'Source page', 106, 100, False), ('rotation', 'Rotation', 84, 66, False),
            ('folder', 'Folder', 155, 90, True)
        ]:
            self.table.heading(key, text=label, anchor='w')
            self.table.column(key, width=width, minwidth=minimum, stretch=stretch, anchor='w')
        scroll = ttk.Scrollbar(queue, orient='vertical', command=self.table.yview)
        scroll.grid(row=1, column=1, sticky='ns')
        sideways = ttk.Scrollbar(queue, orient='horizontal', command=self.table.xview)
        sideways.grid(row=2, column=0, sticky='ew')
        self.table.configure(yscrollcommand=scroll.set, xscrollcommand=sideways.set)
        self.table.grid(row=1, column=0, sticky='nsew')

        preview = tk.Frame(workspace, bg=SURFACE, padx=7, pady=5,
                           highlightthickness=1, highlightbackground=BORDER)
        preview.grid(row=0, column=1, sticky='nsew')
        caption(preview, 'Page preview', 12, INK, SURFACE, bold=True).pack(anchor='w')
        self.preview_caption = caption(preview, 'No page selected', 9, MUTED, SURFACE, anchor='w')
        self.preview_caption.pack(fill='x', pady=(1, 4))
        self.preview_canvas = tk.Canvas(preview, background=FIELD, width=1, height=1,
                                        highlightthickness=0, borderwidth=0, takefocus=False)
        self.preview_canvas.pack(fill='both', expand=True)
        self.preview_canvas.bind('<Configure>', self._preview_resized)
        hover_rows(self.table)
        self.table.bind('<<TreeviewSelect>>', self._preview_selection)
        self.table.bind('<Control-a>', self._select_all)
        self.table.bind('<Control-g>', self._select_range_shortcut)
        self.table.bind('<Alt-Up>', lambda _: self._keyboard_move(-1))
        self.table.bind('<Alt-Down>', lambda _: self._keyboard_move(1))
        self.table.bind('<Delete>', self._keyboard_remove)

        self.update_controls()
        self._report(self.feedback_text)
        self._draw_preview()

    def show_status(self):
        self.ctx.status(self.feedback_text, self.feedback_error)
        self._queue_preview()

    def _preview_selection(self, _event=None):
        self.update_controls()
        self._queue_preview()

    def _preview_resized(self, _event=None):
        self._draw_preview()
        self._queue_preview(delay=140)

    def _draw_preview(self):
        canvas = self.preview_canvas
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        canvas.delete('all')
        if self.preview_image is not None:
            canvas.create_image(width // 2, height // 2, image=self.preview_image)
        else:
            canvas.create_text(width // 2, height // 2, text=self._preview_message,
                               fill=MUTED, justify='center', width=max(20, width - 16), font=(BODY, 9))

    def _clear_preview(self, message):
        self.preview_image = None
        self.preview_displayed_position = None
        self._preview_image_page = None
        self._preview_message = message
        self._draw_preview()

    def _queue_preview(self, delay=25):
        selected = self._indices()
        lead = self.table.focus()
        chosen = int(lead) if lead.isdecimal() and int(lead) in selected else (selected[0] if selected else None)
        self.preview_position = chosen
        if chosen is None:
            key = None
            self.preview_caption.configure(text='No page selected')
        else:
            spec = self.pages[chosen]
            self.preview_caption.configure(text=f'Queue {chosen + 1} / Source page {spec.index + 1}')
            w = min(1200, self.preview_canvas.winfo_width() - 10)
            h = min(1200, self.preview_canvas.winfo_height() - 10)
            key = (chosen, spec, w, h)

        if key == self._preview_key:
            self._draw_preview()
            return
        self._preview_key = key
        self._preview_close_waiting = False
        self._preview_generation += 1
        if self._preview_timer is not None:
            self.after_cancel(self._preview_timer)
            self._preview_timer = None
        self._preview_waiting = None
        if key is None:
            message = 'Select a queued page to preview it.' if self.pages else 'Add PDFs to preview a page here.'
            self._clear_preview(message)
            return
        chosen, spec, w, h = key
        if min(w, h) < 24:
            self._clear_preview('More room is needed to preview this page.')
            return
        if self._preview_image_page != (chosen, spec):
            self._clear_preview('Rendering page preview\u2026')
        self._preview_waiting = (self._preview_generation, chosen, spec, w, h)
        self._preview_timer = self.after(delay, self._start_preview)

    def _start_preview(self):
        self._preview_timer = None
        if self._preview_running or self._preview_waiting is None:
            return
        generation, position, spec, w, h = self._preview_waiting
        self._preview_waiting = None
        self._preview_running = True
        results = SimpleQueue()

        def render():
            try:
                from .preview import render_page
                results.put((True, render_page(spec, w, h)))
            except (PdfToolkitError, ValueError, OSError) as exc:
                results.put((False, ' '.join(str(exc).split())[:220]))
            except Exception:
                results.put((False, 'The PDF renderer could not preview this page.'))

        def poll():
            self._preview_poll = None
            try:
                ok, result = results.get_nowait()
            except Empty:
                self._preview_poll = self.after(35, poll)
                return

            self._preview_running = False
            if generation == self._preview_generation:
                if ok:
                    try:
                        image = tk.PhotoImage(master=self, data=result, format='PPM')
                    except tk.TclError:
                        self._clear_preview('The rendered page could not be displayed.')
                    else:
                        self.preview_image = image
                        self.preview_displayed_position = position
                        self._preview_image_page = (position, spec)
                        self._draw_preview()
                else:
                    self._clear_preview(result or 'Preview unavailable.')
            if self._preview_close_waiting:
                self._preview_close_waiting = False
                self._clear_preview('Preview paused. Select another queue page to preview it.')
                self._report('The preview has finished. You can close PDF Toolkit now.')
            elif self._preview_timer is None:
                self._start_preview()

        Thread(target=render, name='hos-pdf-preview').start()
        self._preview_poll = self.after(35, poll)

    def on_close(self):
        for after_id in (self._preview_timer, self._preview_poll):
            if after_id is not None:
                self.after_cancel(after_id)
        self._preview_timer = self._preview_poll = None
        self._preview_waiting = None

    def can_close(self):
        if self.busy:
            self._report('Wait for the current PDF operation to finish before closing PDF Toolkit.')
            return False
        if self._preview_timer is not None:
            self.after_cancel(self._preview_timer)
            self._preview_timer = None
            self._preview_key = None
        self._preview_waiting = None
        if self._preview_running:
            self._preview_generation += 1
            self._preview_close_waiting = True
            self._preview_key = None
            self._report('Wait for the current page preview to finish, then close PDF Toolkit again.')
            return False
        return True

    def _report(self, message, error=False):
        self.feedback_text = message
        self.feedback_error = error
        self.feedback.configure(text=message, fg=WARNING if error else MUTED)
        self.ctx.status(message, error)

    def _indices(self):
        return sorted(int(iid) for iid in self.table.selection())

    def update_controls(self):
        selected = self._indices()
        total = len(self.pages)
        single = len(selected) == 1
        ready = not self.busy and total > 0
        self.count.configure(text=f'{len(selected)} of {total} pages selected')
        self.add_button.configure(state='disabled' if self.busy else 'normal')
        self.range_button.configure(state='normal' if ready else 'disabled')
        self.up_button.configure(state='normal' if ready and single and selected[0] > 0 else 'disabled')
        self.down_button.configure(state='normal' if ready and single and selected[0] < total - 1 else 'disabled')
        for control in (self.left_button, self.right_button, self.remove_button):
            control.configure(state='normal' if ready and selected else 'disabled')
        for radio in self.scope_buttons:
            radio.configure(state='normal' if ready else 'disabled')
        output = ready and (self.scope.get() == 'all' or bool(selected))
        for control in (self.export_button, self.split_button, self.text_button):
            control.configure(state='normal' if output else 'disabled')

    def _choose_scope(self, scope, index):
        if not self.busy:
            self.scope.set(scope)
            self.scope_buttons[index].focus_set()
            self.update_controls()
        return 'break'

    def _redraw(self, selected=()):
        self.table.delete(*self.table.get_children())
        for i, spec in enumerate(self.pages):
            p = Path(spec.path)
            rotation = f'+{spec.rotation}°' if spec.rotation else '0°'
            self.table.insert('', 'end', iid=str(i), values=(i + 1, p.name, spec.index + 1, rotation, str(p.parent)))
        if selected:
            self.table.selection_set(tuple(str(i) for i in selected))
            key = str(selected[0])
            self.table.focus(key)
            self.table.see(key)
        elif self.pages:
            self.table.focus('0')
        self._preview_selection()

    def _select_all(self, _event):
        self.table.selection_set(self.table.get_children())
        self._preview_selection()
        return 'break'

    def _select_range_shortcut(self, _event):
        self.select_range()
        return 'break'

    def apply_range(self, text):
        """Select positions in the current composed queue, not source page numbers."""
        if self.busy:
            return []
        positions = parse_queue_range(text, len(self.pages))
        self.table.selection_set(tuple(str(index) for index in positions))
        first = str(positions[0])
        self.table.focus(first)
        self.table.see(first)
        self.scope.set('selected')
        self._preview_selection()
        self.table.focus_set()
        self._report(f'Selected {len(positions)} page(s) by queue position. Export uses Selected pages.')
        return positions

    def select_range(self):
        if self.busy or not self.pages:
            return

        def validate(values):
            parse_queue_range(values['range'], len(self.pages))
            return values['range']

        count = len(self.pages)
        example = '1' if count == 1 else '1, 2' if count == 2 else '1, 2-3' if count < 5 else '1, 3-5'
        if count >= 8:
            example += ', 8'
        expression = self._ask_options(
            'Select by queue position',
            f'Enter positions from 1 to {count}. Example: {example}.',
            [('range', 'Queue positions', '', None)],
            'Select pages', validate,
        )
        if expression is not None:
            self.apply_range(expression)

    def _keyboard_move(self, offset):
        self.move(offset)
        return 'break'

    def _keyboard_remove(self, _event):
        self.remove_selected()
        return 'break'

    def move(self, direction):
        if self.busy or direction not in (-1, 1):
            return
        selected = self._indices()
        if len(selected) != 1:
            return
        a = selected[0]
        b = a + direction
        if not 0 <= b < len(self.pages):
            return
        self.pages[a], self.pages[b] = self.pages[b], self.pages[a]
        self._redraw((b,))
        self.table.focus_set()

    def rotate(self, degrees):
        if self.busy or degrees not in (-90, 90):
            return
        selected = self._indices()
        if not selected:
            return
        for i in selected:
            self.pages[i] = replace(self.pages[i], rotation=(self.pages[i].rotation + degrees) % 360)
        self._redraw(selected)
        self.table.focus_set()

    def remove_selected(self):
        if self.busy:
            return
        selected = self._indices()
        if not selected:
            return
        removed = set(selected)
        self.pages[:] = [page for i, page in enumerate(self.pages) if i not in removed]
        remaining = (min(selected[0], len(self.pages) - 1),) if self.pages else ()
        self._redraw(remaining)
        label = 'page' if len(removed) == 1 else 'pages'
        self._report(f'{len(removed)} {label} removed from the queue. The source files are unchanged.')
        (self.table if self.pages else self.add_button).focus_set()

    def _start(self, message, work, done):
        if self.busy:
            return
        self.busy = True
        self.update_controls()
        self._report(message)
        results = SimpleQueue()

        def background():
            try:
                results.put((True, work()))
            except (PdfToolkitError, OSError, ValueError) as exc:
                results.put((False, str(exc)))
            except Exception:
                results.put((False, 'Could not finish this PDF operation. No queue changes were made.'))

        def poll():
            try:
                ok, value = results.get_nowait()
            except Empty:
                self.after(40, poll)
                return
            self.busy = False
            self.update_controls()
            if ok:
                done(value)
            else:
                self._report(value, True)

        Thread(target=background, name='hos-pdf-task').start()
        self.after(40, poll)

    def add_pdfs(self):
        if self.busy:
            return
        files = filedialog.askopenfilenames(parent=self, title='Add source PDFs',
                                            filetypes=[('PDF files', '*.pdf')])
        if not files:
            return

        def work():
            additions = []
            errors = []
            source_count = 0
            for name in files:
                try:
                    path = Path(name).resolve()
                    identity = input_identity(path)
                    total = inspect_pdf(path, identity=identity)
                    if total < 1:
                        raise PdfToolkitError('This PDF has no pages.')
                    additions.extend(PageSpec(path, i, identity=identity) for i in range(total))
                    source_count += 1
                except (OSError, ValueError) as exc:
                    errors.append((Path(name).name, str(exc)))
            return additions, errors, source_count

        def done(result):
            additions, errors, source_count = result
            if additions:
                first = len(self.pages)
                self.pages.extend(additions)
                self._redraw((first,))
                self.table.focus_set()
            # Keep the queue and status compact at the minimum window size.
            limit = 12
            self.skipped_files = ([(name[:120], ' '.join(detail.split())[:240])
                                   for name, detail in errors[:limit]], max(0, len(errors) - limit))
            summary = f'Added {len(additions)} page(s) from {source_count} PDF file(s).'
            if errors:
                summary += f' Skipped {len(errors)}. Select Show skipped files for details.'
                self.details_button.pack(side='left')
            else:
                self.details_button.pack_forget()
            self._report(summary, bool(errors))

        self._start('Reading PDF pages…', work, done)

    def show_skipped_files(self):
        if not self.skipped_files:
            return
        entries, remaining = self.skipped_files
        if not entries:
            return
        dialog = tk.Toplevel(self)
        dialog.transient(self.winfo_toplevel())
        dialog.title('Skipped PDF files')
        dialog.configure(bg=BG)
        dialog.geometry('600x365')
        dialog.minsize(380, 250)
        body = tk.Frame(dialog, bg=BG, padx=16, pady=13)
        body.pack(fill='both', expand=True)
        caption(body, 'Skipped PDF files', 18, INK, bold=True).pack(anchor='w', pady=(0, 8))
        close = button(body, 'Close', dialog.destroy, text_only=True)
        close.pack(side='bottom', anchor='w', pady=(8, 0))
        details = tk.Text(body, wrap='word', bg=FIELD, fg=INK, font=(BODY, 10),
                          selectbackground=SELECT, selectforeground=INK, padx=7, pady=5)
        scroll = ttk.Scrollbar(body, orient='vertical', command=details.yview)
        scroll.pack(side='right', fill='y')
        details.configure(yscrollcommand=scroll.set)
        details.pack(fill='both', expand=True)
        text = '\n\n'.join(name + '\n' + detail for name, detail in entries)
        if remaining:
            text += f'\n\n{remaining} more file(s) skipped. Add those files in smaller groups for details.'
        details.insert('1.0', text)
        details.configure(state='disabled')
        dialog.bind('<Escape>', lambda _: dialog.destroy())
        close.focus_set()

    def _output_plan(self, all_pages):
        if self.busy:
            return ()
        use_all = self.scope.get() == 'all' if all_pages is None else all_pages
        return tuple(self.pages) if use_all else tuple(self.pages[i] for i in self._indices())

    def export(self, all_pages=None):
        plan = self._output_plan(all_pages)
        if not plan:
            return
        target = filedialog.asksaveasfilename(parent=self, title=f'Export {len(plan)} page(s) as one PDF',
                                              defaultextension='.pdf', initialfile='combined.pdf',
                                              filetypes=[('PDF files', '*.pdf')])
        if not target:
            return
        self._start(
            f'Writing {len(plan)} page(s) to a new PDF…',
            lambda: export_pdf(plan, Path(target)),
            lambda path: self._report(f'Exported {len(plan)} page(s) to {Path(path).name}.'),
        )

    def _ask_options(self, title, description, fields, label, validate):
        dialog = tk.Toplevel(self)
        dialog.transient(self.winfo_toplevel())
        dialog.title(title)
        dialog.configure(bg=BG)
        dialog.minsize(420, 190)
        body = tk.Frame(dialog, bg=BG, padx=16, pady=13)
        body.pack(fill='both', expand=True)
        caption(body, title, 18, INK, bold=True).pack(anchor='w')
        caption(body, description, 10, MUTED, anchor='w', justify='left', wraplength=395).pack(fill='x', pady=(3, 6))
        inputs = {}
        for key, name, default, limit in fields:
            caption(body, name, 10, INK).pack(anchor='w', pady=(5, 2))
            field = ttk.Entry(body)
            if limit is not None:
                style = ttk.Style(body)
                style.configure('Pdf.TSpinbox', **(style.configure('TEntry') or {}))
                style.map('Pdf.TSpinbox', **style.map('TEntry'))
                field = ttk.Spinbox(body, from_=1, to=limit, increment=1, width=10, style='Pdf.TSpinbox')
            field.insert(0, default)
            field.pack(fill='x', expand=True)
            inputs[key] = field
        warning = caption(body, '', 9, WARNING, anchor='w', justify='left', wraplength=395)
        warning.pack(fill='x', pady=(4, 0))
        result = None

        def submit(_event=None):
            nonlocal result
            try:
                result = validate({key: field.get().strip() for key, field in inputs.items()})
            except ValueError as exc:
                warning.configure(text=str(exc))
                return 'break'
            dialog.destroy()
            return 'break'

        bar = tk.Frame(body, bg=BG)
        bar.pack(fill='x', pady=(6, 0))
        button(bar, label, submit, primary=True, text_only=True).pack(side='left', padx=(0, 6))
        button(bar, 'Cancel', dialog.destroy, text_only=True).pack(side='left')
        dialog.bind('<Return>', submit)
        dialog.bind('<Escape>', lambda _: dialog.destroy())
        dialog.grab_set()
        next(iter(inputs.values())).focus_set()
        self.wait_window(dialog)
        return result

    def split_options(self, count):
        def validate(values):
            prefix = values['prefix']
            number = values['size']
            if not _filename(prefix) or len(prefix) > 200:
                raise ValueError('Enter a valid file name prefix without folders or reserved names.')
            if not number.isascii() or not number.isdecimal() or len(number) > 9 or int(number) < 1:
                raise ValueError('Pages per file must be a whole number of 1 or more.')
            return prefix, int(number)

        return self._ask_options(
            'Split into PDFs',
            f'Group {count} page(s) in queue order. For example, "page" creates page-001.pdf.',
            [('prefix', 'File name prefix', 'page', None),
             ('size', 'Pages per file', '1', max(1, count))],
            'Save PDFs', validate,
        )

    def export_text(self, all_pages=None):
        plan = self._output_plan(all_pages)
        if not plan:
            return
        target = filedialog.asksaveasfilename(parent=self, title=f'Export selectable text from {len(plan)} page(s)',
                                              defaultextension='.txt', initialfile='extracted.txt',
                                              filetypes=[('Text files', '*.txt')])
        if not target:
            return

        def done(result):
            path, text_pages = result
            self._report(f'Saved {Path(path).name}: {text_pages} of {len(plan)} page(s) had selectable text. '
                         'Scanned pages are not converted (no OCR).')

        self._start(
            f'Reading selectable text from {len(plan)} page(s). No OCR.',
            lambda: extract_pdf_text(plan, Path(target)),
            done,
        )

    def split(self, all_pages=None):
        plan = self._output_plan(all_pages)
        if not plan:
            return
        folder = filedialog.askdirectory(parent=self, title=f'Choose output folder for {len(plan)} page(s)',
                                         mustexist=True)
        if not folder:
            return
        options = self.split_options(len(plan))
        if options is None:
            return
        stem, size = options
        files = (len(plan) + size - 1) // size
        self._start(
            f'Writing {len(plan)} page(s) across {files} PDF file(s)\u2026',
            lambda: split_pdf(plan, Path(folder), stem, pages_per_file=size),
            lambda paths: self._report(f'Saved {len(plan)} page(s) across {len(paths)} PDF file(s) in {Path(folder)}.'),
        )


APP = AppSpec('pdf-toolkit', 'PDF Toolkit', 'Arrange, merge, rotate, and split PDF pages locally.',
              'PT', PdfToolkit, 'episode')
