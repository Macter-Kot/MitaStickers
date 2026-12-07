import os
import sys
import tempfile

from core import storage

APP_NAME = "MitaStickers"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _is_temp_onefile_path(path):
    """True, если путь ведёт во временную папку распаковки Nuitka --onefile."""
    try:
        norm = os.path.normcase(os.path.abspath(path))
        temp_root = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
    except (OSError, ValueError):
        return False
    return norm.startswith(temp_root) and "onefile_" in norm


def _get_original_executable():
    """Возвращает путь к настоящему exe, который запустил пользователь.

    В Nuitka --onefile sys.executable указывает на временный python.exe
    во временной папке onefile_*, которая удаляется после закрытия программы.
    Поэтому сначала пробуем Nuitka-переменную NUITKA_ONEFILE_BINARY, затем
    sys.argv[0] (это путь к исходному exe), и лишь в конце — sys.executable
    (корректно для PyInstaller).
    """
    candidates = []

    onefile_binary = os.environ.get("NUITKA_ONEFILE_BINARY")
    if onefile_binary:
        candidates.append(onefile_binary)

    if sys.argv:
        candidates.append(sys.argv[0])

    candidates.append(getattr(sys, "executable", ""))

    fallback = ""
    for candidate in candidates:
        if not candidate:
            continue
        try:
            path = os.path.abspath(candidate)
        except (OSError, ValueError):
            continue
        fallback = path
        if os.path.isfile(path) and not _is_temp_onefile_path(path):
            return path

    return fallback


def _get_command():
    # В собранном exe (PyInstaller или Nuitka) регистрируем путь к самому exe
    if storage.FROZEN:
        executable = _get_original_executable()
        return '"{}"'.format(executable)
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))
    return '"{}" "{}"'.format(sys.executable, script)


def _open_key(access):
    import winreg

    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access)


def add_to_startup():
    try:
        import winreg
    except ImportError:
        return False

    try:
        with _open_key(winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _get_command())
        return True
    except OSError:
        return False


def remove_from_startup():
    try:
        import winreg
    except ImportError:
        return False

    try:
        with _open_key(winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        return True
    except OSError:
        return False


def is_in_startup():
    try:
        import winreg
    except ImportError:
        return False

    try:
        with _open_key(winreg.KEY_QUERY_VALUE) as key:
            winreg.QueryValueEx(key, APP_NAME)
        return True
    except OSError:
        return False
