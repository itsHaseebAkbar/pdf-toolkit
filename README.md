# PDF Toolkit

**[Download Windows x64 .exe](https://github.com/itsHaseebAkbar/pdf-toolkit/releases/latest/download/PDF-Toolkit.exe)** · [Release notes and checksums](https://github.com/itsHaseebAkbar/pdf-toolkit/releases)

**Merge, split, rotate, reorder, and preview PDF pages offline on Windows.** PDF Toolkit is a desktop page organizer built with Python and Tkinter. It opens straight into the page queue. No account, cloud upload, or external PDF tool is required.

## What it does

- Mix pages from several PDFs into one ordered queue, with a preview for the selected page.
- Move, rotate, or remove queued pages. Select a range like `1,3-5` without changing the originals.
- Export the entire queue or selected pages as one document, or split them into smaller PDFs.
- Extract selectable PDF text into a text file.

## Download for Windows

Open the [GitHub Releases](https://github.com/itsHaseebAkbar/pdf-toolkit/releases) page and download the Windows x64 executable when available. Run the single `PDF-Toolkit.exe` directly. You do not need Python, VS Code, or an installer. Unsigned builds may display a Windows SmartScreen warning; verify the release checksum before opening.

## Develop from source

For development only, use Windows x64 with Python 3.11 or later and Tkinter:

```powershell
py -3 -m tkinter
py -3 -E -s -B app.pyw
```

The first command opens a Tk demo window; close it before running the second. The pinned PDF engines and fonts are already bundled. To rebuild the Windows executable, use a Windows x64 Python 3.13 environment with PyInstaller installed, and run `py -3.13 build_windows.py`. That script emits `dist/PDF-Toolkit.exe` with bundled fonts, verified raw PDF engines, and license resources. The GitHub Actions release workflow pins the build toolchain.

## Try it

Make two disposable PDFs, such as a two-page `Report.pdf` and a one-page `Appendix.pdf`, using Windows Print to PDF. Add both, preview the appendix, and rotate it if needed. Select `1,3` and choose **Selected pages** then **Export one PDF** to make a new two-page packet. The source files stay untouched, and existing output files are not overwritten.

## Limits and privacy

- PDF inputs and exports stay on your machine. The page queue is held in memory and is cleared when the app closes.
- Text extraction is not OCR. Image-only scans do not gain selectable text.
- Password-protected PDFs and PDFs with interactive forms, signatures, or document permissions are not supported. Exports contain the pages, not original annotations, bookmarks, or other document-level features.
- Keep original files, especially signed or interactive documents. Output is a new document.

## Tests and issues

```powershell
py -3 -E -s -B -m unittest discover -s tests -v
```

The tests use temporary synthetic PDFs and include a native Tk launch and preview check on Windows x64. A built executable can be checked using `PDF-Toolkit.exe --smoke-test --smoke-report smoke.json`; it renders a synthetic PDF, reorders and rotates its pages, exports a fresh file, and verifies the input remains unchanged. For a bug report, include the Windows and Python versions, steps, and the observed behavior. Share only a small synthetic PDF that reproduces the problem; do not attach private documents. For a proposed change, explain the workflow and add a regression test where practical.

## License

Original application code and documentation are available under the [MIT License](LICENSE). Anyone may use, copy, modify, distribute, or sell the original code without asking permission, provided the copyright and license notices are retained in copies or substantial portions. Created by Haseeb Akbar.

Bundled fonts remain under their own licenses; see [assets/fonts](assets/fonts). Bundled PDF engines retain their own terms and notices in [pdf_toolkit/vendor](pdf_toolkit/vendor).

### Rebuild the executable (developers only)

Use a dedicated Windows x64 Python 3.13 environment with Tk. Run:

```powershell
py -3.13 -m pip install --require-hashes --only-binary=:all: -r requirements-build.txt
py -3.13 -B build_windows.py
```

The build produces `dist/PDF-Toolkit.exe`, a SHA-256 file and third-party notices. The tag-triggered release workflow tests the source and the exact executable before publishing. The executable is unsigned; check the publisher, release checksum and your security software before opening.
