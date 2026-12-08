# -*- coding: utf-8 -*-
"""Impressão direta silenciosa de PDFs para impressoras do Windows via GDI/Winspool."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable, Optional

import pymupdf as fitz  # PyMuPDF
import numpy as np


ProgressCallback = Optional[Callable[[str, float], None]]

PRINTER_ENUM_LOCAL = 0x00000002
PRINTER_ENUM_CONNECTIONS = 0x00000004

HORZRES = 8
VERTRES = 10
LOGPIXELSX = 88
LOGPIXELSY = 90

HALFTONE = 4
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020
BI_RGB = 0


class PRINTER_INFO_2W(ctypes.Structure):
    _fields_ = [
        ("pServerName", wintypes.LPWSTR),
        ("pPrinterName", wintypes.LPWSTR),
        ("pShareName", wintypes.LPWSTR),
        ("pPortName", wintypes.LPWSTR),
        ("pDriverName", wintypes.LPWSTR),
        ("pComment", wintypes.LPWSTR),
        ("pLocation", wintypes.LPWSTR),
        ("pDevMode", ctypes.c_void_p),
        ("pSepFile", wintypes.LPWSTR),
        ("pPrintProcessor", wintypes.LPWSTR),
        ("pDatatype", wintypes.LPWSTR),
        ("pParameters", wintypes.LPWSTR),
        ("pSecurityDescriptor", ctypes.c_void_p),
        ("Attributes", wintypes.DWORD),
        ("Priority", wintypes.DWORD),
        ("DefaultPriority", wintypes.DWORD),
        ("StartTime", wintypes.DWORD),
        ("UntilTime", wintypes.DWORD),
        ("Status", wintypes.DWORD),
        ("cJobs", wintypes.DWORD),
        ("AveragePPM", wintypes.DWORD),
    ]


class DOCINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_int),
        ("lpszDocName", wintypes.LPCWSTR),
        ("lpszOutput", wintypes.LPCWSTR),
        ("lpszDatatype", wintypes.LPCWSTR),
        ("fwType", wintypes.DWORD),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


_winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32.dll", use_last_error=True)

_winspool.EnumPrintersW.argtypes = [
    wintypes.DWORD,
    wintypes.LPWSTR,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
]
_winspool.EnumPrintersW.restype = wintypes.BOOL

_winspool.GetDefaultPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
_winspool.GetDefaultPrinterW.restype = wintypes.BOOL

_gdi32.CreateDCW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    ctypes.c_void_p,
]
_gdi32.CreateDCW.restype = wintypes.HDC

_gdi32.DeleteDC.argtypes = [wintypes.HDC]
_gdi32.DeleteDC.restype = wintypes.BOOL

_gdi32.GetDeviceCaps.argtypes = [wintypes.HDC, ctypes.c_int]
_gdi32.GetDeviceCaps.restype = ctypes.c_int

_gdi32.StartDocW.argtypes = [wintypes.HDC, ctypes.POINTER(DOCINFOW)]
_gdi32.StartDocW.restype = ctypes.c_int

_gdi32.EndDoc.argtypes = [wintypes.HDC]
_gdi32.EndDoc.restype = ctypes.c_int

_gdi32.StartPage.argtypes = [wintypes.HDC]
_gdi32.StartPage.restype = ctypes.c_int

_gdi32.EndPage.argtypes = [wintypes.HDC]
_gdi32.EndPage.restype = ctypes.c_int

_gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
_gdi32.SetStretchBltMode.restype = ctypes.c_int

_gdi32.StretchDIBits.argtypes = [
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.POINTER(BITMAPINFO),
    wintypes.UINT,
    wintypes.DWORD,
]
_gdi32.StretchDIBits.restype = ctypes.c_int


def list_printers() -> list[str]:
    flags = PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS
    needed = wintypes.DWORD(0)
    returned = wintypes.DWORD(0)

    _winspool.EnumPrintersW(flags, None, 2, None, 0, ctypes.byref(needed), ctypes.byref(returned))
    if needed.value == 0:
        return []

    buf = ctypes.create_string_buffer(needed.value)
    ok = _winspool.EnumPrintersW(
        flags, None, 2, buf, needed.value, ctypes.byref(needed), ctypes.byref(returned)
    )
    if not ok:
        return []

    info_array = ctypes.cast(buf, ctypes.POINTER(PRINTER_INFO_2W))
    names = []
    for i in range(returned.value):
        name = info_array[i].pPrinterName
        if name:
            names.append(name)

    return sorted(set(names), key=str.casefold)


def get_default_printer() -> str:
    size = wintypes.DWORD(0)
    _winspool.GetDefaultPrinterW(None, ctypes.byref(size))
    if size.value <= 1:
        return ""
    buf = ctypes.create_unicode_buffer(size.value)
    if _winspool.GetDefaultPrinterW(buf, ctypes.byref(size)):
        return buf.value
    return ""


def _compute_target_rect(
    page_w_pt: float,
    page_h_pt: float,
    printable_w: int,
    printable_h: int,
    dpi_x: int,
    dpi_y: int,
    fit_mode: str,
) -> tuple[int, int, int, int]:
    if fit_mode == "fill":
        return 0, 0, printable_w, printable_h

    if fit_mode == "actual":
        target_w = int(round((page_w_pt / 72.0) * dpi_x))
        target_h = int(round((page_h_pt / 72.0) * dpi_y))
        if target_w > printable_w or target_h > printable_h:
            scale = min(printable_w / max(1, target_w), printable_h / max(1, target_h))
            target_w = int(round(target_w * scale))
            target_h = int(round(target_h * scale))
        dst_x = max(0, (printable_w - target_w) // 2)
        dst_y = max(0, (printable_h - target_h) // 2)
        return dst_x, dst_y, max(1, target_w), max(1, target_h)

    # Padrão: "fit" (ajusta mantendo proporção e centraliza)
    page_w_px = (page_w_pt / 72.0) * dpi_x
    page_h_px = (page_h_pt / 72.0) * dpi_y
    scale = min(printable_w / max(1.0, page_w_px), printable_h / max(1.0, page_h_px))
    target_w = max(1, int(round(page_w_px * scale)))
    target_h = max(1, int(round(page_h_px * scale)))
    dst_x = max(0, (printable_w - target_w) // 2)
    dst_y = max(0, (printable_h - target_h) // 2)
    return dst_x, dst_y, target_w, target_h


def _pixmap_to_dib_24bpp(pix: fitz.Pixmap) -> tuple[bytes, int, int]:
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    # GDI espera BGR de baixo para cima (bottom-up) quando biHeight > 0
    bgr = np.ascontiguousarray(arr[::-1, :, ::-1])
    h_img, w_img, _ = bgr.shape
    row_bytes = w_img * 3
    pad = (4 - (row_bytes % 4)) % 4
    flat_rows = bgr.reshape(h_img, row_bytes)
    if pad:
        flat_rows = np.pad(flat_rows, ((0, 0), (0, pad)), mode="constant", constant_values=0)
    return np.ascontiguousarray(flat_rows).tobytes(), w_img, h_img


def print_pdf_bytes(
    pdf_bytes: bytes,
    printer_name: str,
    copies: int = 1,
    fit_mode: str = "fit",
    doc_name: str = "ZPL2PDF - Etiquetas",
    output_file: str | None = None,
    progress_cb: ProgressCallback = None,
) -> int:
    if not printer_name:
        raise ValueError("Nenhuma impressora selecionada.")

    copies = max(1, int(copies))
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if len(doc) == 0:
        doc.close()
        raise ValueError("PDF vazio; nada para imprimir.")

    hdc = _gdi32.CreateDCW("WINSPOOL", printer_name, None, None)
    if not hdc:
        err = ctypes.get_last_error()
        doc.close()
        raise RuntimeError(f"Não foi possível abrir a impressora '{printer_name}' (código Win32 {err}).")

    doc_started = False
    printed_pages = 0
    try:
        printable_w = max(1, _gdi32.GetDeviceCaps(hdc, HORZRES))
        printable_h = max(1, _gdi32.GetDeviceCaps(hdc, VERTRES))
        dpi_x = max(72, _gdi32.GetDeviceCaps(hdc, LOGPIXELSX))
        dpi_y = max(72, _gdi32.GetDeviceCaps(hdc, LOGPIXELSY))
        render_dpi = max(203, min(300, max(dpi_x, dpi_y)))

        doc_info = DOCINFOW()
        doc_info.cbSize = ctypes.sizeof(DOCINFOW)
        doc_info.lpszDocName = doc_name
        doc_info.lpszOutput = output_file
        doc_info.lpszDatatype = None
        doc_info.fwType = 0

        job_id = _gdi32.StartDocW(hdc, ctypes.byref(doc_info))
        if job_id <= 0:
            err = ctypes.get_last_error()
            raise RuntimeError(f"StartDocW falhou ao iniciar trabalho de impressão (código {err}).")
        doc_started = True

        total_jobs = len(doc) * copies
        step = 0

        for page_idx, page in enumerate(doc):
            pix = page.get_pixmap(dpi=render_dpi, colorspace=fitz.csRGB, alpha=False)
            dib_bytes, img_w, img_h = _pixmap_to_dib_24bpp(pix)

            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = img_w
            bmi.bmiHeader.biHeight = img_h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 24
            bmi.bmiHeader.biCompression = BI_RGB
            bmi.bmiHeader.biSizeImage = len(dib_bytes)

            dst_x, dst_y, dst_w, dst_h = _compute_target_rect(
                page.rect.width,
                page.rect.height,
                printable_w,
                printable_h,
                dpi_x,
                dpi_y,
                fit_mode,
            )
            dib_ptr = ctypes.c_char_p(dib_bytes)

            for copy_idx in range(copies):
                step += 1
                if progress_cb is not None:
                    progress_cb(
                        f"Imprimindo página {page_idx + 1}/{len(doc)} (cópia {copy_idx + 1}/{copies})...",
                        step / max(1, total_jobs),
                    )

                if _gdi32.StartPage(hdc) <= 0:
                    err = ctypes.get_last_error()
                    raise RuntimeError(f"StartPage falhou na página {page_idx + 1} (código {err}).")

                _gdi32.SetStretchBltMode(hdc, HALFTONE)
                res = _gdi32.StretchDIBits(
                    hdc,
                    dst_x,
                    dst_y,
                    dst_w,
                    dst_h,
                    0,
                    0,
                    img_w,
                    img_h,
                    dib_ptr,
                    ctypes.byref(bmi),
                    DIB_RGB_COLORS,
                    SRCCOPY,
                )
                if res == 0:
                    _gdi32.EndPage(hdc)
                    err = ctypes.get_last_error()
                    raise RuntimeError(f"StretchDIBits falhou na página {page_idx + 1} (código {err}).")

                if _gdi32.EndPage(hdc) <= 0:
                    err = ctypes.get_last_error()
                    raise RuntimeError(f"EndPage falhou na página {page_idx + 1} (código {err}).")

                printed_pages += 1

        return printed_pages
    finally:
        if doc_started:
            _gdi32.EndDoc(hdc)
        _gdi32.DeleteDC(hdc)
        doc.close()
