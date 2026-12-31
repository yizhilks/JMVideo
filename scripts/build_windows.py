"""Run on Windows with 64-bit CPython 3.13. The optional FFmpeg setup runs on the user's machine."""
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if sys.platform != 'win32' or sys.version_info[:2] != (3,13) or sys.maxsize < 2**32:
    raise SystemExit('Use Windows x64 and Python 3.13')
version = '.'.join(map(str, sys.version_info[:3]))
url = f'https://www.python.org/ftp/python/{version}/python-{version}-embed-amd64.zip'
with tempfile.TemporaryDirectory() as path:
    runtime = Path(path)/'runtime'
    archive = Path(path)/'embed.zip'
    urllib.request.urlretrieve(url, archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(runtime)
    verify = """$s=Get-AuthenticodeSignature -FilePath .\\python.exe
if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Python Software Foundation'){exit 1}"""
    subprocess.run(['pwsh.exe','-NoProfile','-Command',verify],cwd=runtime,check=True)
    (runtime/'python313._pth').write_text('python313.zip\n.\npackages\n..\n',encoding='ascii')
    subprocess.run([sys.executable,'-m','pip','install','--only-binary=:all:', '--no-compile',
                    '--target', str(runtime/'packages'),'-r','requirements.txt'],check=True,cwd=ROOT)
    subprocess.run([sys.executable,'scripts/package.py','--runtime',str(runtime)],check=True,cwd=ROOT)
    with zipfile.ZipFile(ROOT/'dist'/'JMVideo-v1.1.0-Windows-x64.zip') as z:
        z.extractall(Path(path)/'test')
    app = Path(path)/'test'/'JMVideo'
    exe = str(app/'runtime/python.exe')
    subprocess.run([exe,'-B','deploy/windows/service.py','--check'],cwd=app,check=True)
    subprocess.run([exe,'-B','scripts/get_ffmpeg.py'],cwd=app,check=True)
    subprocess.run([exe,'-B','-m','unittest','discover','-s','tests'],cwd=app,check=True)
