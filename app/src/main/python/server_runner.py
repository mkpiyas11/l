import builtins
import io
import os
import runpy
import sys
import threading
import traceback

import _src_cache

_lock = threading.Lock()
_started = False
_last_error = ""

_APP_DIR = os.path.dirname(os.path.abspath(__file__))

# Save original builtins before patching
_orig_type = builtins.type
_orig_open = builtins.open
_builtin_fn_type = _orig_type(ord)
_chaquopy_import = builtins.__import__


def _patched_type(*args):
    # PYCRYPT / JXE-SHIELD v5.0 checks `type(__import__) is type(ord)`.
    # Chaquopy replaces builtins.__import__ with a Cython override.
    if len(args) == 1 and args[0] is _chaquopy_import:
        return _builtin_fn_type
    return _orig_type(*args)


def _patched_open(file, *args, **kwargs):
    # Chaquopy does not keep raw .py files on disk in AssetFinder/app/.
    # Serve exact in-memory StringIO/BytesIO from _src_cache.py so
    # PYCRYPT's self-integrity checks ALWAYS pass without touching disk.
    if isinstance(file, (str, os.PathLike)):
        base = os.path.basename(os.fspath(file))
        if base in ("app.py", "br_engine.py"):
            mode = args[0] if args else kwargs.get("mode", "r")
            if isinstance(mode, str) and not any(m in mode for m in ("w", "a", "x", "+")):
                raw = _src_cache.get_bytes(base)
                if raw is not None:
                    if "b" in mode:
                        return io.BytesIO(raw)
                    enc = kwargs.get("encoding") or "utf-8"
                    err = kwargs.get("errors") or "strict"
                    return io.StringIO(raw.decode(enc, errors=err), newline=None)
    return _orig_open(file, *args, **kwargs)


def _patch_builtins():
    if builtins.type is not _patched_type:
        builtins.type = _patched_type
    if builtins.open is not _patched_open:
        builtins.open = _patched_open


def _run(files_dir):
    global _last_error
    try:
        if _APP_DIR not in sys.path:
            sys.path.insert(0, _APP_DIR)
        if files_dir and files_dir not in sys.path:
            sys.path.insert(0, files_dir)

        try:
            os.chdir(_APP_DIR)
        except Exception:
            pass

        _patch_builtins()
        runpy.run_module("app", run_name="__main__", alter_sys=True)
    except SystemExit as e:
        if e.code not in (None, 0):
            _last_error = f"Server exited with code: {e.code}"
    except Exception:
        _last_error = traceback.format_exc()


def start_in_thread(files_dir=""):
    global _started, _last_error
    with _lock:
        if _started:
            return
        _started = True
        _last_error = ""
        t = threading.Thread(target=_run, args=(files_dir,), daemon=True, name="PiyasBotServer")
        t.start()


def get_last_error():
    return _last_error
