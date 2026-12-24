"""Build "Mio Setup.exe" in dist/ from the committed sources and the models listed in installer/models.json.

    python installer/build_package.py --check     list what would be packed, build nothing
    python installer/build_package.py             build (Python 3.11, Windows, .NET Framework 4 compiler)
    python installer/build_package.py --uncommitted   build the files as they are now, to try an installer before committing

The package holds the files known to Git, so personal settings made by running Mio from the sources can never be
shipped: the build refuses sources that differ from the last commit. Voice samples, databases and logs are ignored by
Git and stay out as well. Models are too large for Git; models.json gives their folders and where they come from.
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALLER = ROOT / 'installer'
WORK = ROOT / 'build'
OUTPUT = ROOT / 'dist/Mio Setup.exe'
PACKED = ('src', 'vendor', 'scripts/check_installation.py', 'installer/models.json', 'requirements-unified.txt', 'README.md',
          'LICENSE', 'USER-GUIDE.md', 'VOICE-COMMANDS.md', 'images/examples/mio-voice-commands.png')
LARGEST_PROGRAM = 4 * 1024 ** 3 - 64 * 1024 ** 2  # Windows does not start a larger .exe
ICON = ROOT / 'images/branding/mio.ico'
REFERENCES = ('System.Windows.Forms', 'System.Drawing', 'System.Core', 'System.Web.Extensions', 'Microsoft.CSharp',
              'System.IO.Compression', 'System.IO.Compression.FileSystem')


def git(*arguments):
    return subprocess.run(['git', '-C', str(ROOT), *arguments], check=True, capture_output=True, text=True,
                          encoding='utf-8').stdout


def sources(uncommitted=False):
    """Committed files of the application, or its present files for a trial."""
    if uncommitted:
        names = git('ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', *PACKED).split('\0')
        return [ROOT / name for name in dict.fromkeys(names) if name and (ROOT / name).is_file()]
    changed = git('status', '--porcelain', '--', *PACKED)
    if changed:
        raise SystemExit('Commit or undo these changes before building:\n' + changed)
    return [ROOT / name for name in git('ls-files', '-z', '--', *PACKED).split('\0') if name]


def models():
    """Model files, kept out of Git."""
    found = []
    for name in json.loads((INSTALLER / 'models.json').read_text(encoding='utf-8')):
        path = ROOT / name
        files = [path] if path.is_file() else [item for item in path.rglob('*') if item.is_file()]
        if not files:
            raise SystemExit('Model missing: ' + name)
        found += [item for item in files if '.cache' not in item.parts and '__pycache__' not in item.parts]
    return found


def contents(uncommitted=False):
    """Every file of the package, once: {path in the package: file}."""
    return {path.relative_to(ROOT).as_posix(): path for path in (*sources(uncommitted), *models())}


def compile_program(name, *files, resources=()):
    """Compile a Windows program with the compiler included in Windows."""
    compiler = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    program = WORK / name
    subprocess.run([str(compiler), '/nologo', '/target:winexe', '/platform:x64', '/optimize',
                    *(f'/reference:{reference}.dll' for reference in REFERENCES),
                    *(f'/resource:{path},{key}' for path, key in resources),
                    f'/win32icon:{ICON}', f'/out:{program}', *(str(INSTALLER / file) for file in files)], check=True)
    return program


def digest(path, start=0):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        stream.seek(start)
        while block := stream.read(8 * 1024 ** 2):
            value.update(block)
    return value.digest()


def append_package(target, archive):
    """Put the archive at the end of a file, followed by its position, size and SHA-256 (read by EmbeddedPackage.cs)."""
    offset = target.stat().st_size if target.exists() else 0
    with target.open('ab') as output, archive.open('rb') as package:
        shutil.copyfileobj(package, output, 8 * 1024 ** 2)
        output.write(b'MIOZIP01' + struct.pack('<qq', offset, archive.stat().st_size) + digest(archive))


def build(files):
    package = OUTPUT.with_suffix('.package')
    for path in (OUTPUT, package):
        if path.exists():
            raise SystemExit(f'{path} already exists. Move it before building another version.')
    WORK.mkdir(exist_ok=True)
    OUTPUT.parent.mkdir(exist_ok=True)
    programs = [compile_program('Mio.exe', 'MioLauncher.cs'),
                compile_program('Uninstall Mio.exe', 'MioUninstall.cs', 'Installation.cs')]
    setup = compile_program('Mio Setup.exe', 'MioSetup.cs', 'EmbeddedPackage.cs', 'Installation.cs', 'PythonEnvironment.cs', 'VisualCpp.cs',
                            resources=[(ROOT / 'images/branding/mio.png', 'MioArtwork')])
    archive = WORK / 'application.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=4) as output:
        for program in programs:
            output.write(program, program.name)
        for name, path in files.items():
            output.write(path, name)
    single = setup.stat().st_size + archive.stat().st_size < LARGEST_PROGRAM
    append_package(setup if single else package, archive)
    setup.replace(OUTPUT)
    archive.unlink()
    results = [OUTPUT] if single else [OUTPUT, package]
    (OUTPUT.parent / 'SHA256SUMS.txt').write_text(
        ''.join(f'{digest(path).hex()}  {path.name}\n' for path in results), encoding='utf-8')
    for path in results:
        print(f'{path.name}: {path.stat().st_size / 1e9:.2f} GB')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Build the Mio installer.')
    parser.add_argument('--check', action='store_true', help='list the contents, build nothing')
    parser.add_argument('--uncommitted', action='store_true', help='trial: pack the files as they are now')
    options = parser.parse_args()
    selected = contents(options.uncommitted)
    print(f'{len(selected)} files, {sum(path.stat().st_size for path in selected.values()) / 1e9:.2f} GB before compression')
    if options.check:
        print('\n'.join(name for name, path in selected.items() if path.suffix in ('.py', '.json', '.txt') and 'models' not in path.parts))
    else:
        build(selected)
