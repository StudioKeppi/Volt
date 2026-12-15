"""Windows identity/path helpers. No startup registration or installation."""
from pathlib import Path
import os
import sys

APP_NAME = 'VOLT'
COMPANY = 'StudioKeppi'
VERSION = '0.7.5'
STARTUP_NAME = 'VOLT'
RESOURCE_ROOT = Path(__file__).resolve().parent


def data_directory(local_appdata):
    root = Path(local_appdata)
    if not root.is_absolute():
        raise ValueError('LOCALAPPDATA must be an absolute path')
    return root / COMPANY / APP_NAME


def open_data_directory():
    directory = data_directory(os.environ['LOCALAPPDATA'])
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def panel_command(executable, frozen, entry):
    if frozen:
        return [str(executable), '--panel']
    return [str(executable), str(entry), '--panel']


def startup_matches(command, executable):
    if not isinstance(command, str):
        return False
    path = str(executable)
    if not path.lower().endswith('\\volt.exe') and Path(path).name.lower() != 'volt.exe':
        return False
    valid = {f'"{path}" --startup'.casefold()}
    if not any(c.isspace() for c in path):
        valid.add(f'{path} --startup'.casefold())
    return command.strip().casefold() in valid
