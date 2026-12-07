import os
import sys
import tempfile
import traceback

from core import storage

APP_NAME = "MitaStickers"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# Лог диагностики автозапуска (в той же папке, что и данные пользователя)
DEBUG_LOG = os.path.join(storage.DATA_DIR, "autostart.log")

# Последняя ошибка (для показа в UI)
last_error = None


def _log(message):
    try:
        os.makedirs(storage.DATA_DIR, exist_ok=True)
        with open(DEBUG_LOG, "a", encoding="utf-8") as file:
            file.write(message + "\n")
    except Exception:
        pass


def _set_error(message):
    global last_error
    last_error = message
    _log("ERROR: " + message)


def clear_error():
    global last_error
    last_error = None


def get_last_error():
    return last_error


def _is_pyinstaller():
    return bool(getattr(sys, "frozen", False))


def _is_nuitka():
    if "__compiled__" in globals():
        return True
    return hasattr(sys.modules.get(__name__), "__compiled__")


def _is_temp_onefile_path(path):
    """True, если путь ведёт во временную папку распаковки сборки.

    Nuitka --onefile использует папку вида onefile_*, PyInstaller — _MEI*.
    """
    try:
        norm = os.path.normcase(os.path.abspath(path))
        temp_root = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
    except (OSError, ValueError):
        return False

    if not norm.startswith(temp_root):
        return False

    lowered = norm.lower()
    return "onefile_" in lowered or "{}_mei".format(os.sep) in lowered or "/_mei" in lowered


def _get_original_executable():
    """Возвращает путь к настоящему exe, который запустил пользователь.

    * PyInstaller: sys.executable уже указывает на оригинальный exe — доверяем ему.
    * Nuitka --onefile: sys.executable указывает на временный python.exe,
      поэтому берём NUITKA_ONEFILE_BINARY, затем sys.argv[0].
    """
    # PyInstaller: самый надёжный источник — sys.executable
    if _is_pyinstaller():
        exe = getattr(sys, "executable", "")
        if exe:
            try:
                path = os.path.abspath(exe)
            except (OSError, ValueError):
                path = exe
            if path:
                return path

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
        if not fallback:
            fallback = path
        if os.path.isfile(path) and not _is_temp_onefile_path(path):
            return path

    return fallback


def _get_command():
    # В собранном exe (PyInstaller или Nuitka) регистрируем путь к самому exe
    if storage.FROZEN:
        executable = _get_original_executable()
        if not executable:
            raise RuntimeError("Не удалось определить путь к исполняемому файлу")
        return '"{}"'.format(executable)
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))
    return '"{}" "{}"'.format(sys.executable, script)


def _open_key(access):
    import winreg

    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access)


def add_to_startup():
    clear_error()
    try:
        import winreg
    except ImportError as error:
        _set_error("Не удалось импортировать winreg: {!r}".format(error))
        return False

    try:
        command = _get_command()
    except Exception as error:
        _set_error("Не удалось сформировать команду запуска: {!r}".format(error))
        return False

    _log("add_to_startup -> {}".format(command))
    try:
        with _open_key(winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        _log("registry write OK")
        return True
    except Exception as error:
        _set_error(
            "Не удалось записать в реестр: {!r}\n{}".format(error, traceback.format_exc())
        )
        return False


def remove_from_startup():
    clear_error()
    try:
        import winreg
    except ImportError as error:
        _set_error("Не удалось импортировать winreg: {!r}".format(error))
        return False

    _log("remove_from_startup")
    try:
        with _open_key(winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, APP_NAME)
                _log("registry delete OK")
            except FileNotFoundError:
                _log("registry value already absent")
        return True
    except Exception as error:
        _set_error(
            "Не удалось удалить запись из реестра: {!r}\n{}".format(error, traceback.format_exc())
        )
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
    except FileNotFoundError:
        return False
    except Exception as error:
        _log("is_in_startup error: {!r}".format(error))
        return False


def log_debug_info():
    """Пишет в autostart.log окружение и итоговую команду автозапуска."""
    _log("=== autostart debug ===")
    _log(debug_info())
    _log("=== end autostart debug ===")


def debug_info():
    """Строка с диагностикой — удобно писать в лог/показывать при отладке."""
    try:
        command = _get_command()
    except Exception as error:
        command = "<ошибка: {!r}>".format(error)
    return (
        "FROZEN={!r} pyinstaller={!r} nuitka={!r}\n"
        "sys.executable={!r}\n"
        "sys.argv[0]={!r}\n"
        "temp={!r}\n"
        "command={!r}\n"
        "in_startup={!r}\n"
        "last_error={!r}"
    ).format(
        storage.FROZEN,
        _is_pyinstaller(),
        _is_nuitka(),
        getattr(sys, "executable", None),
        sys.argv[0] if sys.argv else None,
        tempfile.gettempdir(),
        command,
        is_in_startup(),
        last_error,
    )
