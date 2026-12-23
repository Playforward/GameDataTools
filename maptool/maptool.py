"""Builds the map tool once and gives the command that runs it, for the two build_maps.py.

The tool is here. The map format it writes is a library of BotBrain, which reads the maps while
bots play: with no BotBrain folder beside this repository, that library is downloaded to .botbrain.
"""
import io
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(HERE, 'BotBrain.MapTool')
BESIDE = os.path.join(HERE, '..', '..', 'BotBrain', 'BotBrain.Maps')
FETCHED = os.path.join(HERE, '.botbrain')
SOURCE = os.environ.get('BOTBRAIN_ZIP', 'https://github.com/Playforward/BotBrain/archive/refs/heads/main.zip')


def fetch():
    try:
        with urllib.request.urlopen(SOURCE, timeout=60) as r:
            archive = zipfile.ZipFile(io.BytesIO(r.read()))
    except OSError as e:
        if os.path.isdir(FETCHED):
            print(f'Using the BotBrain library downloaded earlier ({e}).', flush=True)
            return
        sys.exit(f'The map tool needs a library from {SOURCE}, which did not download: {e}')
    new = FETCHED + '.new'
    shutil.rmtree(new, ignore_errors=True)
    for name in archive.namelist():
        path = name.split('/', 1)[-1]    # without the archive's own top folder
        if name.endswith('/') or '..' in path or not path.startswith(('BotBrain.Maps/', 'Directory.Build.props', 'LICENSE')):
            continue
        target = os.path.join(new, *path.split('/'))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'wb') as f:
            f.write(archive.read(name))
    shutil.rmtree(FETCHED, ignore_errors=True)
    os.rename(new, FETCHED)


def command(build=True):
    """['dotnet', ...] to put the tool's own arguments behind."""
    if build:
        if shutil.which('dotnet') is None:
            sys.exit('The .NET 10 SDK is not installed: https://dotnet.microsoft.com/download/dotnet/10.0')
        if not os.path.isdir(BESIDE):
            fetch()
        r = subprocess.run(['dotnet', 'build', PROJECT, '-c', 'Release', '-v', 'q', '--nologo'], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'The map tool does not build:\n{r.stdout[-3000:]}{r.stderr}')
    return ['dotnet', 'run', '--no-build', '--project', PROJECT, '-c', 'Release', '--']
