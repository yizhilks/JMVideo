"""Bundle tracked project files only. Pass --runtime to include Windows x64."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist'
VERSION = '1.1.0'
PREFIX = 'JMVideo-v' + VERSION
FORBIDDEN = re.compile(r'(^|/)(config\.json|\.env.*|logs|temp|data|backup|\.git|__pycache__)(/|$)|\.(pem|key|pfx|crt|pyc|log)$', re.I)


def tracked():
    result = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    paths = [Path(name.decode()) for name in result.split(b'\0') if name]
    if not paths:
        raise ValueError('No tracked files')
    for path in paths:
        if FORBIDDEN.search(path.as_posix()) or (ROOT/path).is_symlink():
            raise ValueError(f'Unexpected file {path}')
    return paths


def bundle(kind, entries):
    target = OUT / f'{PREFIX}-{kind}.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path, name in sorted(entries, key=lambda pair: str(pair[1])):
            data = path.read_bytes()
            if path.suffix in ('.bat', '.ps1'):
                data = data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
            if name.as_posix() == 'config.json' or name.is_absolute() or '..' in name.parts:
                raise ValueError(name)
            archive.writestr(name.as_posix(), data)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip():
            raise ValueError('ZIP validation failed')
    print(target.name, target.stat().st_size)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime', type=Path, help='Prepared Windows embeddable runtime directory')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    source = tracked()
    base = Path('JMVideo')
    common = [(ROOT/p,base/p) for p in source if p.parts[0] not in
              ('.github','.gitignore','.gitattributes','docs','Dockerfile','docker-compose.yml','.dockerignore')
              and p.name not in ('package.py','build_windows.py','browser_smoke.py')]
    common.extend((ROOT/p,base/p) for p in source if p.parts[0]=='docs')
    packages = [
        bundle('Source',[(ROOT/p,base/p) for p in source]),
        bundle('Frontend',[(ROOT/p,p.relative_to('frontend')) for p in source if p.parts[0]=='frontend']),
        bundle('Server',[(f,p) for f,p in common if f.suffix!='.bat' and 'windows' not in p.parts]),
    ]
    if args.runtime:
        runtime = args.runtime.resolve()
        for f in ('python.exe','pythonw.exe','python313.dll','python313._pth','LICENSE.txt',
                  'packages/yt_dlp/__init__.py','packages/fastapi/__init__.py'):
            if not (runtime/f).is_file():
                raise FileNotFoundError(f)
        files = []
        for path in runtime.rglob('*'):
            relative = path.relative_to(runtime)
            if path.is_symlink():
                raise ValueError(relative)
            if not path.is_file() or '__pycache__' in relative.parts or path.suffix in ('.pyc','.pyo'):
                continue
            if path.name in ('direct_url.json','config.json','.env') or path.suffix in ('.key','.pfx','.log'):
                raise ValueError(relative)
            files.append((path, base/'runtime'/relative))
        packages.append(bundle('Windows-x64',common+files))
    with (OUT/'SHA256SUMS.txt').open('w',encoding='ascii',newline='\n') as sums:
        for path in packages:
            with path.open('rb') as f:
                sums.write(f'{hashlib.file_digest(f,"sha256").hexdigest()}  {path.name}\n')


if __name__ == '__main__':
    main()
