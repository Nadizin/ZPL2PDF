# -*- coding: utf-8 -*-
"""Motor eficiente de conversão ZPL -> PDF, fortalecimento e pré-visualização usando PyMuPDF."""

from __future__ import annotations

import io
import re
import time
import zipfile
from pathlib import Path
from typing import Callable, Optional

import pymupdf as fitz  # PyMuPDF
import numpy as np
import requests
from PIL import Image, ImageFilter

LABELARY_URL = "http://api.labelary.com/v1/printers/{dpmm}dpmm/labels/{width}x{height}/"
MAX_LABELS_PER_BATCH = 40
ZPL_PATTERN = re.compile(r"\^XA.*?\^XZ", flags=re.DOTALL | re.IGNORECASE)

ProgressCallback = Optional[Callable[[str, float], None]]

# LUT pré-computada para fortalecimento rápido e nítido de etiquetas térmicas
_X_LUT = np.arange(256, dtype=np.float32)
_NORM_LUT = np.clip(_X_LUT / 235.0, 0.0, 1.0)
_STRENGTH_LUT = np.where(_X_LUT >= 235.0, 255.0, np.power(_NORM_LUT, 1.85) * 255.0).astype(np.uint8)


def _emit_progress(cb: ProgressCallback, message: str, fraction: float) -> None:
    if cb is not None:
        cb(message, max(0.0, min(1.0, fraction)))


def detect_platform_from_name(name: str) -> str:
    lower = name.lower()
    if "thermal_zpl_shipping_label" in lower or "shopee" in lower:
        return "Shopee"
    if "etiqueta de envio" in lower or "mercadolivre" in lower or "ml_" in lower:
        return "MercadoLivre"
    if "correios" in lower or "plp" in lower:
        return "Correios"
    return ""


def decode_text_bytes(data: bytes) -> str:
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def split_zpl_labels(raw_text: str) -> list[str]:
    if not raw_text or not raw_text.strip():
        return []
    matches = [m.strip() for m in ZPL_PATTERN.findall(raw_text) if m.strip()]
    if matches:
        return matches
    stripped = raw_text.strip()
    return [stripped] if stripped else []


def inspect_source_file(path: Path) -> dict:
    suffix = path.suffix.lower()
    platform = detect_platform_from_name(path.name)

    if suffix in (".txt", ".zpl"):
        text = decode_text_bytes(path.read_bytes())
        labels = split_zpl_labels(text)
        return {
            "source_type": "file",
            "path": path,
            "name": path.name,
            "kind": suffix.lstrip(".").upper(),
            "platform": platform or "Genérica",
            "label_count": len(labels),
        }

    if suffix == ".pdf":
        with fitz.open(path) as doc:
            page_count = len(doc)
        return {
            "source_type": "file",
            "path": path,
            "name": path.name,
            "kind": "PDF",
            "platform": platform or "PDF",
            "label_count": page_count,
        }

    if suffix == ".zip":
        total_labels = 0
        detected_plat = platform
        with zipfile.ZipFile(path, "r") as zf:
            for member in zf.namelist():
                if member.endswith("/"):
                    continue
                m_lower = member.lower()
                if not detected_plat:
                    detected_plat = detect_platform_from_name(member)
                if m_lower.endswith((".txt", ".zpl")):
                    txt = decode_text_bytes(zf.read(member))
                    total_labels += len(split_zpl_labels(txt))
                elif m_lower.endswith(".pdf"):
                    pdf_data = zf.read(member)
                    with fitz.open(stream=pdf_data, filetype="pdf") as doc:
                        total_labels += len(doc)
        return {
            "source_type": "file",
            "path": path,
            "name": path.name,
            "kind": "ZIP",
            "platform": detected_plat or "Genérica",
            "label_count": total_labels,
        }

    raise ValueError(f"Formato não suportado: {path.suffix}")


def inspect_clipboard_zpl(raw_text: str, index: int = 1) -> dict:
    labels = split_zpl_labels(raw_text)
    if not labels:
        raise ValueError("O texto informado não contém comandos ZPL válidos.")
    return {
        "source_type": "clipboard",
        "path": None,
        "text": raw_text,
        "name": f"ZPL Colado #{index}",
        "kind": "ZPL",
        "platform": "Área de Transf.",
        "label_count": len(labels),
    }


def _request_labelary_batch(
    session: requests.Session,
    url: str,
    zpl_payload: str,
) -> bytes:
    headers = {
        "Accept": "application/pdf",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    last_exc: Optional[Exception] = None

    for attempt in range(3):
        try:
            resp = session.post(url, data=zpl_payload.encode("utf-8"), headers=headers, timeout=60)
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else (1.5 * (attempt + 1))
                last_exc = requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:200]}", response=resp)
                if attempt < 2:
                    time.sleep(delay)
                    continue
                resp.raise_for_status()

            resp.raise_for_status()
            content = resp.content
            if not content.startswith(b"%PDF"):
                raise ValueError(
                    "Labelary não retornou PDF válido.\nTrecho:\n"
                    + content[:200].decode(errors="ignore")
                )
            return content
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise

    raise RuntimeError(f"Falha ao consultar Labelary: {last_exc}")


def zpl_labels_to_pdf_bytes(
    labels: list[str],
    w: float,
    h: float,
    dpmm: int,
    progress_cb: ProgressCallback = None,
) -> bytes:
    if not labels:
        raise ValueError("Nenhuma etiqueta ZPL para converter.")

    url = LABELARY_URL.format(dpmm=dpmm, width=w, height=h)
    batches = [
        labels[i : i + MAX_LABELS_PER_BATCH]
        for i in range(0, len(labels), MAX_LABELS_PER_BATCH)
    ]

    merged_doc = fitz.open()
    try:
        with requests.Session() as session:
            total_batches = len(batches)
            for idx, batch in enumerate(batches, start=1):
                _emit_progress(
                    progress_cb,
                    f"Convertendo ZPL via Labelary (lote {idx}/{total_batches})...",
                    0.05 + 0.55 * ((idx - 1) / total_batches),
                )
                payload = "\n".join(batch)
                batch_pdf = _request_labelary_batch(session, url, payload)
                with fitz.open(stream=batch_pdf, filetype="pdf") as batch_doc:
                    merged_doc.insert_pdf(batch_doc)

        return merged_doc.tobytes(deflate=True)
    finally:
        merged_doc.close()


def strengthen_pdf_bytes(
    pdf_bytes: bytes,
    dpi: int = 300,
    remove_blank: bool = False,
    progress_cb: ProgressCallback = None,
) -> bytes:
    src_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    out_doc = fitz.open()
    try:
        total_pages = len(src_doc)
        if total_pages == 0:
            raise ValueError("O PDF não possui páginas.")

        kept_pages = 0
        fallback_first_page: Optional[tuple[fitz.Rect, bytes]] = None
        scale = dpi / 72.0
        matrix = fitz.Matrix(scale, scale)

        for idx, page in enumerate(src_doc):
            _emit_progress(
                progress_cb,
                f"Fortalecendo etiqueta {idx + 1}/{total_pages}...",
                0.60 + 0.35 * (idx / max(1, total_pages)),
            )
            pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csGRAY, alpha=False)
            gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)

            non_white_ratio = float(np.count_nonzero(gray < 245)) / float(gray.size)
            enhanced = _STRENGTH_LUT[gray]

            pil_img = Image.fromarray(enhanced, mode="L")
            pil_img = pil_img.filter(ImageFilter.UnsharpMask(radius=1.0, percent=140, threshold=2))

            buf = io.BytesIO()
            pil_img.save(buf, format="PNG", optimize=True)
            img_bytes = buf.getvalue()

            if idx == 0:
                fallback_first_page = (page.rect, img_bytes)

            if remove_blank and non_white_ratio < 0.0008:
                continue

            new_page = out_doc.new_page(width=page.rect.width, height=page.rect.height)
            new_page.insert_image(new_page.rect, stream=img_bytes)
            kept_pages += 1

        if kept_pages == 0 and fallback_first_page is not None:
            rect, img_bytes = fallback_first_page
            new_page = out_doc.new_page(width=rect.width, height=rect.height)
            new_page.insert_image(new_page.rect, stream=img_bytes)

        return out_doc.tobytes(deflate=True)
    finally:
        src_doc.close()
        out_doc.close()


def _extract_segments_from_item(item: dict) -> list[tuple[str, object]]:
    """Retorna segmentos ordenados ('zpl', list[str]) ou ('pdf', bytes) para um item."""
    if item.get("source_type") == "clipboard":
        labels = split_zpl_labels(item.get("text", ""))
        return [("zpl", labels)] if labels else []

    path = Path(item["path"])
    suffix = path.suffix.lower()

    if suffix in (".txt", ".zpl"):
        labels = split_zpl_labels(decode_text_bytes(path.read_bytes()))
        return [("zpl", labels)] if labels else []

    if suffix == ".pdf":
        return [("pdf", path.read_bytes())]

    if suffix == ".zip":
        segments: list[tuple[str, object]] = []
        with zipfile.ZipFile(path, "r") as zf:
            for member in sorted(zf.namelist()):
                if member.endswith("/"):
                    continue
                m_lower = member.lower()
                if m_lower.endswith((".txt", ".zpl")):
                    labels = split_zpl_labels(decode_text_bytes(zf.read(member)))
                    if labels:
                        segments.append(("zpl", labels))
                elif m_lower.endswith(".pdf"):
                    segments.append(("pdf", zf.read(member)))
        return segments

    return []


def build_combined_pdf(
    items: list[dict],
    w: float,
    h: float,
    dpmm: int,
    strengthen: bool = True,
    remove_blank: bool = False,
    progress_cb: ProgressCallback = None,
) -> tuple[bytes, int]:
    if not items:
        raise ValueError("Nenhum arquivo ou ZPL na fila.")

    _emit_progress(progress_cb, "Lendo arquivos da fila...", 0.02)

    # Coleta segmentos agrupando ZPL consecutivos para minimizar requisições ao Labelary
    grouped_segments: list[tuple[str, object]] = []
    for item in items:
        for seg_type, seg_data in _extract_segments_from_item(item):
            if seg_type == "zpl":
                if grouped_segments and grouped_segments[-1][0] == "zpl":
                    grouped_segments[-1][1].extend(seg_data)  # type: ignore[union-attr]
                else:
                    grouped_segments.append(("zpl", list(seg_data)))  # type: ignore[arg-type]
            else:
                grouped_segments.append((seg_type, seg_data))

    if not grouped_segments:
        raise ValueError("Nenhum conteúdo ZPL ou PDF válido encontrado nos itens selecionados.")

    combined_doc = fitz.open()
    try:
        for seg_type, seg_data in grouped_segments:
            if seg_type == "zpl":
                pdf_chunk = zpl_labels_to_pdf_bytes(
                    seg_data,  # type: ignore[arg-type]
                    w,
                    h,
                    dpmm,
                    progress_cb=progress_cb,
                )
                with fitz.open(stream=pdf_chunk, filetype="pdf") as chunk_doc:
                    combined_doc.insert_pdf(chunk_doc)
            elif seg_type == "pdf":
                with fitz.open(stream=seg_data, filetype="pdf") as pdf_doc:  # type: ignore[arg-type]
                    combined_doc.insert_pdf(pdf_doc)

        raw_pdf = combined_doc.tobytes(deflate=True)
    finally:
        combined_doc.close()

    if strengthen or remove_blank:
        final_pdf = strengthen_pdf_bytes(
            raw_pdf,
            dpi=300,
            remove_blank=remove_blank,
            progress_cb=progress_cb,
        )
    else:
        final_pdf = raw_pdf

    with fitz.open(stream=final_pdf, filetype="pdf") as final_doc:
        total_pages = len(final_doc)

    _emit_progress(progress_cb, "PDF pronto.", 1.0)
    return final_pdf, total_pages


def render_page_preview(
    pdf_bytes: bytes,
    page_index: int = 0,
    max_size: tuple[int, int] = (380, 520),
) -> tuple[Image.Image, int]:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        total = len(doc)
        if total == 0:
            raise ValueError("PDF vazio.")
        safe_idx = max(0, min(page_index, total - 1))
        page = doc[safe_idx]
        pix = page.get_pixmap(dpi=150, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        return img, total


def parse_page_selection(spec: str, total_pages: int) -> list[int]:
    """Converte especificação como 'Todas', '1, 3-5' em índices 0-based ordenados."""
    if total_pages <= 0:
        return []
    cleaned = (spec or "").strip()
    if not cleaned or cleaned.lower() in ("todas", "all", "*"):
        return list(range(total_pages))

    selected: set[int] = set()
    for part in cleaned.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            bounds = token.split("-", 1)
            if len(bounds) != 2 or not bounds[0].strip().isdigit() or not bounds[1].strip().isdigit():
                raise ValueError(f"Intervalo de páginas inválido: '{token}'")
            start = int(bounds[0].strip())
            end = int(bounds[1].strip())
            if start > end:
                start, end = end, start
            for p in range(max(1, start), min(total_pages, end) + 1):
                selected.add(p - 1)
        else:
            if not token.isdigit():
                raise ValueError(f"Número de página inválido: '{token}'")
            p = int(token)
            if 1 <= p <= total_pages:
                selected.add(p - 1)

    if not selected:
        raise ValueError(f"Nenhuma página válida selecionada (total: {total_pages}).")
    return sorted(selected)


def format_page_ranges(indices_0based: list[int], total_pages: int) -> str:
    """Formata índices 0-based como 'Todas' ou '1, 3-5'."""
    if not indices_0based:
        return "Nenhuma"
    if len(indices_0based) == total_pages and indices_0based == list(range(total_pages)):
        return "Todas"
    pages = sorted(set(i + 1 for i in indices_0based if 0 <= i < total_pages))
    if not pages:
        return "Nenhuma"

    ranges: list[str] = []
    start = prev = pages[0]
    for p in pages[1:]:
        if p == prev + 1:
            prev = p
        else:
            ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
            start = prev = p
    ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
    return ", ".join(ranges)


def filter_pdf_pages(pdf_bytes: bytes, keep_indices: list[int]) -> tuple[bytes, int]:
    """Retorna um novo PDF contendo apenas os índices 0-based em keep_indices."""
    src_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    out_doc = fitz.open()
    try:
        total = len(src_doc)
        valid = [i for i in keep_indices if 0 <= i < total]
        if not valid:
            raise ValueError("Nenhuma página selecionada para manter.")
        if len(valid) == total and valid == list(range(total)):
            return pdf_bytes, total
        for idx in valid:
            out_doc.insert_pdf(src_doc, from_page=idx, to_page=idx)
        return out_doc.tobytes(deflate=True), len(out_doc)
    finally:
        src_doc.close()
        out_doc.close()
