"""Build the self-contained Windows x64 release; only run in a dedicated build environment."""
import hashlib
import importlib.metadata as md
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tkinter as tk
import urllib.request

BASE = Path(__file__).resolve().parent
APP = 'PDF Toolkit'
SLUG = 'pdf-toolkit'
EXE = APP.replace(' ', '-')
BUILD = BASE / 'build'
DIST = BASE / 'dist'
PACKAGES = ('pyinstaller', 'altgraph', 'packaging', 'pefile',
            'pyinstaller-hooks-contrib', 'pywin32-ctypes', 'setuptools')


def licenses():
    sections = []

    def add(name, data):
        if not data or len(data) > 2_000_000:
            raise ValueError(f'Invalid or missing notice: {name}')
        sections.append(name.encode('utf-8') + b'\n' + data + b'\n\n')

    add('Application MIT-0 license', (BASE / 'LICENSE').read_bytes())
    base = Path(sys.base_prefix)
    python_license = base / 'LICENSE.txt'
    if not python_license.is_file():
        python_license = base / 'LICENSE'
    add('Python runtime license', python_license.read_bytes())
    root = tk.Tk()
    root.withdraw()
    try:
        versions = {'tcl': str(root.tk.call('info', 'patchlevel')),
                    'tk': str(root.tk.call('package', 'require', 'Tk'))}
    finally:
        root.destroy()
    for project, version in versions.items():
        if not re.fullmatch(r'\d+\.\d+\.\d+', version):
            raise ValueError(f'Unexpected {project} version: {version}')
        local = base / 'tcl' / (project + version.rsplit('.', 1)[0]) / 'license.terms'
        if local.is_file():
            text = local.read_bytes()
        else:
            # Official matching-version license text only; no downloaded code is executed.
            tag = 'core-' + version.replace('.', '-')
            url = f'https://raw.githubusercontent.com/tcltk/{project}/{tag}/license.terms'
            with urllib.request.urlopen(url, timeout=30) as response:
                text = response.read(100000)
        if b'copyright' not in text.lower():
            raise ValueError(f'Missing {project} license')
        add(f'{project} {version} license', text)
    for directory in (BASE / 'assets', BASE / 'pdf_toolkit' / 'vendor'):
        if directory.is_dir():
            for p in sorted(directory.rglob('*')):
                name = str(p.relative_to(BASE))
                if p.is_file() and any(x in name.lower() for x in ('license', 'ofl', 'copying', 'notice')):
                    add(name, p.read_bytes())
    extra = []
    for package in PACKAGES:
        dist = md.distribution(package)
        for p in dist.files or []:
            name = str(p).lower()
            if '.dist-info' in name and any(x in name for x in ('license', 'copying', 'notice')):
                q = Path(dist.locate_file(p))
                if q.is_file():
                    extra.append((f'{package} {dist.version}: {p.name}', q.read_bytes()))
    for name, data in extra:
        add(name, data)
    notice = BUILD / 'notices' / 'THIRD-PARTY-NOTICES.txt'
    notice.parent.mkdir(parents=True, exist_ok=True)
    notice.write_bytes(b'\n'.join(sections))
    return notice


def build():
    if os.name != 'nt' or struct.calcsize('P') != 8 or sys.version_info[:2] != (3, 13):
        raise SystemExit('Build requires Windows x64 and Python 3.13 with Tk.')
    notice = licenses()
    flags = ['--noconfirm', '--clean', '--onefile', '--windowed', '--noupx',
             '--name', EXE, '--icon', str(BASE / 'assets' / (SLUG + '.ico')),
             '--distpath', str(DIST), '--workpath', str(BUILD / 'pyinstaller'),
             '--specpath', str(BUILD),
             '--add-data', str(BASE / 'assets') + ';assets',
             '--add-data', str(notice.parent) + ';licenses']
    if SLUG == 'pdf-toolkit':
        flags += ['--add-data', str(BASE / 'pdf_toolkit' / 'vendor') + ';pdf_toolkit/vendor']
        for package in ('pypdf', 'pypdfium2', 'pypdfium2_raw', 'pypdfium2_cfg', 'pypdfium2_cli'):
            flags += ['--exclude-module', package]
        # PDF engines load from verified wheel/DLL resources at runtime.
        for module in ('atexit','colorsys','concurrent.futures','contextvars','importlib','importlib.util','stringprep','types','xml.dom.expatbuilder','xml.dom.xmlbuilder','xml.parsers.expat','zipimport','zipfile','inspect','ctypes','ctypes.util','importlib.resources','importlib.metadata','importlib.resources.abc','importlib.resources.readers','importlib.resources._common','dataclasses','decimal','fractions','numbers','xml.etree.ElementTree','xml.dom.minidom','xml.sax','html','html.entities','logging','math','array','enum','weakref','contextlib','pathlib','hashlib','zlib','struct','base64','binascii','codecs','copy','collections.abc','typing','re','string','unicodedata','urllib.parse','datetime','uuid','tempfile','functools','operator','itertools','json','platform','sysconfig','shutil','argparse','subprocess','traceback','textwrap','statistics','difflib','io','warnings','heapq','bisect','secrets','random','multiprocessing','threading','queue','time','getpass','getopt','socket','ssl','http.client'):
            flags += ['--hidden-import', module]
    subprocess.run([sys.executable, '-m', 'PyInstaller', *flags, str(BASE / 'app.pyw')], cwd=BASE, check=True)
    output = DIST / (EXE + '.exe')
    if not output.is_file():
        raise RuntimeError('No executable produced.')
    shutil.copyfile(notice, DIST / notice.name)
    with output.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    (DIST / (output.name + '.sha256')).write_text(f'{digest}  {output.name}\n', encoding='ascii')
    print(f'Built {output.name} ({output.stat().st_size} bytes) SHA-256 {digest}')


if __name__ == '__main__':
    build()
