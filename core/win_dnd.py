# -*- coding: utf-8 -*-
"""Suporte nativo a Drag & Drop de arquivos no Windows para Tkinter via Win32 SetWindowSubclass."""

from __future__ import annotations

import ctypes
import queue
from ctypes import wintypes
from pathlib import Path
from typing import Callable

WM_DROPFILES = 0x0233
WM_COPYGLOBALDATA = 0x0049
WM_COPYDATA = 0x004A
WM_NCDESTROY = 0x0082
GA_ROOT = 2
MSGFLT_ALLOW = 1

_LRESULT = ctypes.c_ssize_t
_UINT_PTR = ctypes.c_size_t
_DWORD_PTR = ctypes.c_size_t

_SUBCLASSPROC = ctypes.WINFUNCTYPE(
    _LRESULT,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    _UINT_PTR,
    _DWORD_PTR,
)

_user32 = ctypes.WinDLL("user32.dll", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32.dll", use_last_error=True)
_comctl32 = ctypes.WinDLL("comctl32.dll", use_last_error=True)

_user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetAncestor.restype = wintypes.HWND

_comctl32.SetWindowSubclass.argtypes = [
    wintypes.HWND,
    _SUBCLASSPROC,
    _UINT_PTR,
    _DWORD_PTR,
]
_comctl32.SetWindowSubclass.restype = wintypes.BOOL

_comctl32.RemoveWindowSubclass.argtypes = [
    wintypes.HWND,
    _SUBCLASSPROC,
    _UINT_PTR,
]
_comctl32.RemoveWindowSubclass.restype = wintypes.BOOL

_comctl32.DefSubclassProc.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
_comctl32.DefSubclassProc.restype = _LRESULT

_shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
_shell32.DragAcceptFiles.restype = None

_shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
_shell32.DragQueryFileW.restype = wintypes.UINT

_shell32.DragFinish.argtypes = [wintypes.HANDLE]
_shell32.DragFinish.restype = None

# Mantém referências vivas para evitar garbage collection do callback C
_ACTIVE_HOOKS: dict[int, _SUBCLASSPROC] = {}
_SUBCLASS_ID = 1001


def _allow_uipi_drop(hwnd: int) -> None:
    try:
        fn = _user32.ChangeWindowMessageFilterEx
        fn.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.DWORD, ctypes.c_void_p]
        fn.restype = wintypes.BOOL
        for msg in (WM_DROPFILES, WM_COPYDATA, WM_COPYGLOBALDATA):
            fn(hwnd, msg, MSGFLT_ALLOW, None)
    except Exception:
        pass


def enable_file_drop(tk_root, on_files_dropped: Callable[[list[Path]], None]) -> bool:
    """Habilita arrastar e soltar arquivos/pastas em qualquer lugar da janela Tkinter."""
    try:
        tk_root.update_idletasks()
        child_hwnd = int(tk_root.winfo_id())
        top_hwnd = int(_user32.GetAncestor(child_hwnd, GA_ROOT) or child_hwnd)

        if top_hwnd in _ACTIVE_HOOKS:
            return True

        _allow_uipi_drop(top_hwnd)
        _shell32.DragAcceptFiles(top_hwnd, True)

        drop_queue: queue.SimpleQueue[list[Path]] = queue.SimpleQueue()

        def _poll_drop_queue() -> None:
            try:
                while not drop_queue.empty():
                    paths = drop_queue.get_nowait()
                    on_files_dropped(paths)
            except Exception:
                pass
            try:
                if top_hwnd in _ACTIVE_HOOKS and tk_root.winfo_exists():
                    tk_root.after(120, _poll_drop_queue)
            except Exception:
                pass

        def _subclass_proc(
            hwnd: int,
            msg: int,
            wparam: int,
            lparam: int,
            uid_subclass: int,
            ref_data: int,
        ) -> int:
            try:
                if msg == WM_DROPFILES:
                    hdrop = wintypes.HANDLE(wparam)
                    paths: list[Path] = []
                    try:
                        count = _shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                        for i in range(count):
                            length = _shell32.DragQueryFileW(hdrop, i, None, 0)
                            if length > 0:
                                buf = ctypes.create_unicode_buffer(length + 1)
                                _shell32.DragQueryFileW(hdrop, i, buf, length + 1)
                                paths.append(Path(buf.value))
                    finally:
                        _shell32.DragFinish(hdrop)

                    if paths:
                        # Nunca chamar métodos Tcl/Tk diretamente de dentro do WndProc (evita reentrância de GIL no Tk)
                        drop_queue.put(paths)
                    return 0

                if msg == WM_NCDESTROY:
                    proc = _ACTIVE_HOOKS.pop(top_hwnd, None)
                    if proc is not None:
                        _comctl32.RemoveWindowSubclass(hwnd, proc, uid_subclass)
            except Exception:
                pass

            return _comctl32.DefSubclassProc(hwnd, msg, wparam, lparam)

        cb = _SUBCLASSPROC(_subclass_proc)
        ok = _comctl32.SetWindowSubclass(top_hwnd, cb, _SUBCLASS_ID, 0)
        if not ok:
            return False
        _ACTIVE_HOOKS[top_hwnd] = cb
        tk_root.after(120, _poll_drop_queue)
        return True
    except Exception:
        return False
