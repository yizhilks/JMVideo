"""Fetch an unmodified Windows FFmpeg program from a verified PyPI wheel."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import ssl
import sys
import tempfile
import urllib.request
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WHEEL = 'imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl'
DIGEST = 'c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7'


def install():
    target = ROOT / 'tools' / 'ffmpeg.exe'
    if target.is_file() or shutil.which('ffmpeg.exe'):
        return
    print('Preparing FFmpeg for Windows x64 from PyPI (39 MB)...')
    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen('https://pypi.org/pypi/imageio-ffmpeg/0.8.2/json',
                                timeout=30, context=ctx) as response:
        data = json.load(response)
    url = next(x['url'] for x in data['urls'] if x['filename'] == WHEEL)
    if urlsplit(url).scheme != 'https' or urlsplit(url).hostname != 'files.pythonhosted.org':
        raise ValueError('Unexpected download source')
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        wheel = Path(tmp) / WHEEL
        with urllib.request.urlopen(url, timeout=90, context=ctx) as r, wheel.open('wb') as f:
            while chunk := r.read(1024 * 512):
                f.write(chunk)
                if f.tell() > 48 * 1024**2:
                    raise ValueError('Unexpected download size')
        with wheel.open('rb') as file:
            if hashlib.file_digest(file, 'sha256').hexdigest() != DIGEST:
                raise ValueError('FFmpeg wheel checksum mismatch')
        exe = Path(tmp) / 'ffmpeg.exe'
        with zipfile.ZipFile(wheel) as z:
            name, = [n for n in z.namelist() if n.startswith('imageio_ffmpeg/binaries/ffmpeg') and n.endswith('.exe')]
            with z.open(name) as src, exe.open('wb') as output:
                shutil.copyfileobj(src, output)
        os.replace(exe, target)
    print('FFmpeg ready.')


if __name__ == '__main__':
    try:
        install()
    except Exception as e:
        print('FFmpeg setup failed:', type(e).__name__)
        print('Place your own ffmpeg.exe in tools/ and restart.')
        sys.exit(1)
