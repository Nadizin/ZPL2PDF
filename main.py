# -*- coding: utf-8 -*-
"""ZPL2PDF Pro - Conversor e Impressão Direta de Etiquetas Térmicas."""

from __future__ import annotations

import ctypes
import sys
import threading
import tkinter as tk
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Optional

from PIL import Image, ImageTk

# Evita que o PyMuPDF carregue pymupdf.layout / ONNX na inicialização (deixa o boot instantâneo)
sys.modules.setdefault("pymupdf.layout", None)  # type: ignore[arg-type]

from core.config import load_config, save_config
from core.printer import get_default_printer, list_printers, print_pdf_bytes
from core.win_dnd import enable_file_drop
from core.zpl_engine import (
    build_combined_pdf,
    filter_pdf_pages,
    format_page_ranges,
    inspect_clipboard_zpl,
    inspect_source_file,
    parse_page_selection,
    render_page_preview,
)

APP_TITLE = "ZPL2PDF — Etiquetas & Impressão Direta"
SUPPORTED_EXTS = (".txt", ".zpl", ".zip", ".pdf")

COLORS = {
    "bg": "#0F172A",
    "card": "#1E293B",
    "card_border": "#334155",
    "input": "#0B1220",
    "text": "#F8FAFC",
    "muted": "#94A3B8",
    "emerald": "#10B981",
    "emerald_hover": "#059669",
    "blue": "#3B82F6",
    "blue_hover": "#2563EB",
    "neutral": "#334155",
    "neutral_hover": "#475569",
    "danger": "#EF4444",
    "danger_hover": "#DC2626",
    "amber": "#F59E0B",
    "amber_hover": "#D97706",
}

FIT_OPTIONS = [
    ("Ajustar à página", "fit"),
    ("Preencher área", "fill"),
    ("Tamanho real", "actual"),
]
FIT_LABEL_TO_CODE = dict(FIT_OPTIONS)
FIT_CODE_TO_LABEL = {code: label for label, code in FIT_OPTIONS}


def resource_path(rel_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel_path


def _set_windows_app_id() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("D4nzx.ZPL2PDF.2")
    except Exception:
        pass


class FlatButton(tk.Button):
    """Botão plano com efeito hover consistente."""

    def __init__(
        self,
        master: tk.Misc,
        bg: str,
        hover_bg: str,
        fg: str = COLORS["text"],
        **kwargs: Any,
    ) -> None:
        self._base_bg = bg
        self._hover_bg = hover_bg
        super().__init__(
            master,
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground=fg,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            highlightthickness=0,
            **kwargs,
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _event: tk.Event) -> None:
        if str(self["state"]) != tk.DISABLED:
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _event: tk.Event) -> None:
        self.configure(bg=self._base_bg)

    def set_colors(self, bg: str, hover_bg: str) -> None:
        self._base_bg = bg
        self._hover_bg = hover_bg
        self.configure(bg=bg, activebackground=hover_bg)


class ZPL2PDFApp:
    """Aplicação principal ZPL2PDF."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.cfg = load_config()
        self.items: list[dict[str, Any]] = []
        self.clipboard_counter = 0
        self.busy = False

        # Cache de PDF gerado para evitar chamadas repetidas ao Labelary
        self._cached_sig: Optional[tuple] = None
        self._cached_pdf: Optional[bytes] = None
        self._cached_pages = 0

        # Preview atual
        self.preview_pdf: Optional[bytes] = None
        self.preview_page_idx = 0
        self.preview_total_pages = 0
        self.excluded_pages: set[int] = set()
        self._preview_photo: Optional[ImageTk.PhotoImage] = None
        self._header_icon: Optional[ImageTk.PhotoImage] = None
        self._window_icon: Optional[ImageTk.PhotoImage] = None

        # Monitoramento de pasta (Watch Folder)
        self.watch_active = False
        self.watch_dir: Optional[Path] = Path(self.cfg["watch_dir"]) if self.cfg.get("watch_dir") else None
        self._watch_seen: set[str] = set()
        self._watch_after_id: Optional[str] = None
        self._watch_busy = False

        # Variáveis de UI
        self.size_preset_var = tk.StringVar(value=self.cfg.get("size", "4x6") if self.cfg.get("size") in ("4x6", "4x4", "4x2") else "Custom")
        self.size_var = tk.StringVar(value=self.cfg.get("size", "4x6"))
        self.dpmm_var = tk.StringVar(value=self.cfg.get("dpmm", "8"))
        self.strengthen_var = tk.BooleanVar(value=bool(self.cfg.get("strengthen", True)))
        self.remove_blank_var = tk.BooleanVar(value=bool(self.cfg.get("remove_blank", False)))
        self.printer_var = tk.StringVar(value=self.cfg.get("printer_name", ""))
        self.copies_var = tk.IntVar(value=max(1, int(self.cfg.get("copies", 1))))
        fit_code = self.cfg.get("fit_mode", "fit")
        self.fit_label_var = tk.StringVar(value=FIT_CODE_TO_LABEL.get(fit_code, "Ajustar à página"))
        self.save_copy_var = tk.BooleanVar(value=bool(self.cfg.get("save_copy_on_print", False)))
        self.pages_spec_var = tk.StringVar(value="Todas")
        self.status_var = tk.StringVar(value="Pronto. Adicione arquivos ou cole um ZPL para começar.")
        self.queue_summary_var = tk.StringVar(value="0 arquivos · 0 etiquetas")
        self.page_info_var = tk.StringVar(value="Sem pré-visualização")
        self.watch_label_var = tk.StringVar(value="Monitorar Pasta: Desligado")

        self._action_buttons: list[tk.Button] = []

        self._configure_window()
        self._configure_styles()
        self._build_ui()
        self._bind_shortcuts()
        enable_file_drop(self.root, self._on_files_dropped)
        self.refresh_printers(initial=True)
        self._log("Aplicativo iniciado. Impressão direta pronta.")

    def _configure_window(self) -> None:
        self.root.title(APP_TITLE)
        self.root.configure(bg=COLORS["bg"])
        self.root.minsize(920, 600)

        win_w, win_h = 1120, 720
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        pos_x = max(0, (screen_w - win_w) // 2)
        pos_y = max(0, (screen_h - win_h) // 2)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")

        ico_path = resource_path("assets/app_icon.ico")
        png_path = resource_path("assets/app_icon.png")
        try:
            if ico_path.exists():
                self.root.iconbitmap(str(ico_path))
        except Exception:
            pass
        try:
            if png_path.exists():
                img = Image.open(png_path)
                self._window_icon = ImageTk.PhotoImage(img)
                self.root.iconphoto(True, self._window_icon)
                header_img = img.resize((38, 38), Image.Resampling.LANCZOS)
                self._header_icon = ImageTk.PhotoImage(header_img)
        except Exception:
            pass

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Dark.Treeview",
            background=COLORS["input"],
            foreground=COLORS["text"],
            fieldbackground=COLORS["input"],
            borderwidth=0,
            rowheight=28,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=COLORS["card"],
            foreground=COLORS["muted"],
            relief="flat",
            borderwidth=0,
            font=("Segoe UI Semibold", 9),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", "#1D4ED8")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.map(
            "Dark.Treeview.Heading",
            background=[("active", COLORS["neutral"])],
        )

        style.configure(
            "Dark.TCombobox",
            fieldbackground=COLORS["input"],
            background=COLORS["neutral"],
            foreground=COLORS["text"],
            arrowcolor=COLORS["text"],
            bordercolor=COLORS["card_border"],
            lightcolor=COLORS["card_border"],
            darkcolor=COLORS["card_border"],
            padding=5,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", COLORS["input"])],
            selectbackground=[("readonly", COLORS["input"])],
            selectforeground=[("readonly", COLORS["text"])],
        )

        style.configure(
            "Emerald.Horizontal.TProgressbar",
            troughcolor=COLORS["input"],
            background=COLORS["emerald"],
            bordercolor=COLORS["card_border"],
            lightcolor=COLORS["emerald"],
            darkcolor=COLORS["emerald"],
            thickness=8,
        )

        style.configure(
            "Dark.Vertical.TScrollbar",
            background=COLORS["neutral"],
            troughcolor=COLORS["input"],
            bordercolor=COLORS["input"],
            arrowcolor=COLORS["muted"],
        )

    def _make_card(self, parent: tk.Misc, title: str) -> tk.Frame:
        outer = tk.Frame(
            parent,
            bg=COLORS["card"],
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            bd=0,
        )
        header = tk.Frame(outer, bg=COLORS["card"])
        header.pack(fill=tk.X, padx=14, pady=(10, 6))
        tk.Label(
            header,
            text=title,
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=("Segoe UI Semibold", 10),
        ).pack(side=tk.LEFT)
        body = tk.Frame(outer, bg=COLORS["card"])
        body.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 12))
        outer._body = body  # type: ignore[attr-defined]
        return outer

    def _build_ui(self) -> None:
        # Cabeçalho
        header = tk.Frame(self.root, bg=COLORS["bg"])
        header.pack(fill=tk.X, padx=18, pady=(14, 10))

        left_head = tk.Frame(header, bg=COLORS["bg"])
        left_head.pack(side=tk.LEFT)
        if self._header_icon is not None:
            tk.Label(left_head, image=self._header_icon, bg=COLORS["bg"]).pack(side=tk.LEFT, padx=(0, 12))

        title_box = tk.Frame(left_head, bg=COLORS["bg"])
        title_box.pack(side=tk.LEFT)
        tk.Label(
            title_box,
            text="ZPL2PDF",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("Segoe UI Bold", 16),
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="Conversor de etiquetas térmicas + impressão direta sem abrir PDF",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        badge = tk.Label(
            header,
            textvariable=self.queue_summary_var,
            bg=COLORS["card"],
            fg=COLORS["emerald"],
            font=("Segoe UI Semibold", 9),
            padx=12,
            pady=6,
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
        )
        badge.pack(side=tk.RIGHT, anchor="center")

        # Área principal dividida em 2 colunas
        main_area = tk.Frame(self.root, bg=COLORS["bg"])
        main_area.pack(fill=tk.BOTH, expand=True, padx=18, pady=0)
        main_area.grid_columnconfigure(0, weight=13, minsize=560)
        main_area.grid_columnconfigure(1, weight=10, minsize=380)
        main_area.grid_rowconfigure(0, weight=1)

        left_col = tk.Frame(main_area, bg=COLORS["bg"])
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        right_col = tk.Frame(main_area, bg=COLORS["bg"])
        right_col.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        # --- COLUNA ESQUERDA: Card Fila de Arquivos ---
        queue_card = self._make_card(left_col, "Fila de Etiquetas (Arraste arquivos/pastas aqui · TXT, ZPL, ZIP, PDF)")
        queue_card.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        q_body = queue_card._body  # type: ignore[attr-defined]

        toolbar = tk.Frame(q_body, bg=COLORS["card"])
        toolbar.pack(fill=tk.X, pady=(0, 8))

        btn_specs = [
            ("+ Arquivos", COLORS["blue"], COLORS["blue_hover"], self.add_files_dialog),
            ("+ Pasta", COLORS["neutral"], COLORS["neutral_hover"], self.add_folder_dialog),
            ("Colar ZPL", COLORS["neutral"], COLORS["neutral_hover"], self.paste_zpl_dialog),
            ("▲", COLORS["neutral"], COLORS["neutral_hover"], lambda: self.move_selected(-1)),
            ("▼", COLORS["neutral"], COLORS["neutral_hover"], lambda: self.move_selected(1)),
            ("Remover", COLORS["neutral"], COLORS["danger_hover"], self.remove_selected),
            ("Limpar", COLORS["neutral"], COLORS["danger_hover"], self.clear_queue),
        ]
        for label, bg, hov, cmd in btn_specs:
            b = FlatButton(
                toolbar,
                text=label,
                bg=bg,
                hover_bg=hov,
                command=cmd,
                font=("Segoe UI Semibold", 9),
                padx=9,
                pady=5,
            )
            b.pack(side=tk.LEFT, padx=(0, 5))
            self._action_buttons.append(b)

        tree_wrap = tk.Frame(q_body, bg=COLORS["input"], highlightbackground=COLORS["card_border"], highlightthickness=1)
        tree_wrap.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(
            tree_wrap,
            columns=("name", "platform", "kind", "count"),
            show="headings",
            style="Dark.Treeview",
            selectmode="extended",
        )
        self.tree.heading("name", text="Arquivo / Origem", anchor="w")
        self.tree.heading("platform", text="Plataforma", anchor="center")
        self.tree.heading("kind", text="Tipo", anchor="center")
        self.tree.heading("count", text="Etiquetas", anchor="center")
        self.tree.column("name", width=265, anchor="w")
        self.tree.column("platform", width=110, anchor="center")
        self.tree.column("kind", width=60, anchor="center")
        self.tree.column("count", width=75, anchor="center")

        tree_scroll = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.tree.yview, style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # --- COLUNA ESQUERDA: Card Configurações da Etiqueta ---
        cfg_card = self._make_card(left_col, "Configurações da Etiqueta")
        cfg_card.pack(fill=tk.X, pady=(0, 10))
        c_body = cfg_card._body  # type: ignore[attr-defined]

        row1 = tk.Frame(c_body, bg=COLORS["card"])
        row1.pack(fill=tk.X, pady=(0, 8))

        tk.Label(row1, text="Formato:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        preset_cb = ttk.Combobox(
            row1,
            textvariable=self.size_preset_var,
            values=("4x6", "4x4", "4x2", "Custom"),
            state="readonly",
            width=8,
            style="Dark.TCombobox",
        )
        preset_cb.pack(side=tk.LEFT, padx=(6, 10))
        preset_cb.bind("<<ComboboxSelected>>", self._on_preset_change)

        tk.Label(row1, text="Tamanho (pol):", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.size_entry = tk.Entry(
            row1,
            textvariable=self.size_var,
            width=8,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief=tk.FLAT,
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            font=("Segoe UI", 9),
        )
        self.size_entry.pack(side=tk.LEFT, padx=(6, 12), ipady=3)

        tk.Label(row1, text="DPMM:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        dpmm_cb = ttk.Combobox(
            row1,
            textvariable=self.dpmm_var,
            values=("8", "12", "6", "24"),
            width=5,
            style="Dark.TCombobox",
        )
        dpmm_cb.pack(side=tk.LEFT, padx=(6, 4))
        tk.Label(row1, text="(8 ≈ 203dpi, 12 ≈ 300dpi)", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 8)).pack(side=tk.LEFT)

        row2 = tk.Frame(c_body, bg=COLORS["card"])
        row2.pack(fill=tk.X)

        tk.Checkbutton(
            row2,
            text="Fortalecer texto e código de barras (alta nitidez)",
            variable=self.strengthen_var,
            bg=COLORS["card"],
            fg=COLORS["text"],
            selectcolor=COLORS["input"],
            activebackground=COLORS["card"],
            activeforeground=COLORS["text"],
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(0, 14))

        tk.Checkbutton(
            row2,
            text="Remover páginas em branco",
            variable=self.remove_blank_var,
            bg=COLORS["card"],
            fg=COLORS["text"],
            selectcolor=COLORS["input"],
            activebackground=COLORS["card"],
            activeforeground=COLORS["text"],
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)

        # --- COLUNA ESQUERDA: Card Impressão Direta ---
        prt_card = self._make_card(left_col, "Impressão Direta em Segundo Plano (Sem abrir PDF)")
        prt_card.pack(fill=tk.X)
        p_body = prt_card._body  # type: ignore[attr-defined]

        p_row1 = tk.Frame(p_body, bg=COLORS["card"])
        p_row1.pack(fill=tk.X, pady=(0, 8))

        tk.Label(p_row1, text="Impressora:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.printer_cb = ttk.Combobox(
            p_row1,
            textvariable=self.printer_var,
            state="readonly",
            style="Dark.TCombobox",
        )
        self.printer_cb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 8))

        refresh_btn = FlatButton(
            p_row1,
            text="Atualizar",
            bg=COLORS["neutral"],
            hover_bg=COLORS["neutral_hover"],
            command=self.refresh_printers,
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
        )
        refresh_btn.pack(side=tk.RIGHT)

        p_row2 = tk.Frame(p_body, bg=COLORS["card"])
        p_row2.pack(fill=tk.X)

        tk.Label(p_row2, text="Cópias:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        copies_spin = tk.Spinbox(
            p_row2,
            from_=1,
            to=99,
            textvariable=self.copies_var,
            width=4,
            bg=COLORS["input"],
            fg=COLORS["text"],
            buttonbackground=COLORS["neutral"],
            insertbackground=COLORS["text"],
            relief=tk.FLAT,
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            font=("Segoe UI", 9),
        )
        copies_spin.pack(side=tk.LEFT, padx=(6, 12), ipady=2)

        tk.Label(p_row2, text="Ajuste:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        fit_cb = ttk.Combobox(
            p_row2,
            textvariable=self.fit_label_var,
            values=[label for label, _ in FIT_OPTIONS],
            state="readonly",
            width=15,
            style="Dark.TCombobox",
        )
        fit_cb.pack(side=tk.LEFT, padx=(6, 12))

        tk.Checkbutton(
            p_row2,
            text="Salvar cópia PDF",
            variable=self.save_copy_var,
            bg=COLORS["card"],
            fg=COLORS["text"],
            selectcolor=COLORS["input"],
            activebackground=COLORS["card"],
            activeforeground=COLORS["text"],
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)

        self.watch_btn = FlatButton(
            p_row2,
            textvariable=self.watch_label_var,
            bg=COLORS["neutral"],
            hover_bg=COLORS["amber_hover"],
            command=self.toggle_watch_folder,
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
        )
        self.watch_btn.pack(side=tk.RIGHT)

        p_row3 = tk.Frame(p_body, bg=COLORS["card"])
        p_row3.pack(fill=tk.X, pady=(8, 0))

        tk.Label(p_row3, text="Páginas:", bg=COLORS["card"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.pages_entry = tk.Entry(
            p_row3,
            textvariable=self.pages_spec_var,
            width=18,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief=tk.FLAT,
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            font=("Segoe UI", 9),
        )
        self.pages_entry.pack(side=tk.LEFT, padx=(6, 8), ipady=3)
        tk.Label(
            p_row3,
            text="(Ex: Todas, 1, 3-5 — ou exclua páginas na pré-visualização)",
            bg=COLORS["card"],
            fg="#64748B",
            font=("Segoe UI", 8),
        ).pack(side=tk.LEFT)

        # --- COLUNA DIREITA: Card Pré-visualização ---
        prev_card = self._make_card(right_col, "Pré-visualização da Etiqueta")
        prev_card.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        pv_body = prev_card._body  # type: ignore[attr-defined]

        self.preview_canvas = tk.Canvas(
            pv_body,
            bg=COLORS["input"],
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            bd=0,
        )
        self.preview_canvas.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        self.preview_canvas.bind("<Configure>", lambda _e: self._redraw_preview_canvas())

        nav_bar = tk.Frame(pv_body, bg=COLORS["card"])
        nav_bar.pack(fill=tk.X)

        self.prev_page_btn = FlatButton(
            nav_bar,
            text="◀ Anterior",
            bg=COLORS["neutral"],
            hover_bg=COLORS["neutral_hover"],
            command=lambda: self._step_preview(-1),
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
        )
        self.prev_page_btn.pack(side=tk.LEFT)

        tk.Label(
            nav_bar,
            textvariable=self.page_info_var,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=("Segoe UI Semibold", 9),
        ).pack(side=tk.LEFT, expand=True)

        self.next_page_btn = FlatButton(
            nav_bar,
            text="Próxima ▶",
            bg=COLORS["neutral"],
            hover_bg=COLORS["neutral_hover"],
            command=lambda: self._step_preview(1),
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
        )
        self.next_page_btn.pack(side=tk.RIGHT)

        page_act_bar = tk.Frame(pv_body, bg=COLORS["card"])
        page_act_bar.pack(fill=tk.X, pady=(6, 0))

        self.toggle_exclude_btn = FlatButton(
            page_act_bar,
            text="🗑 Excluir esta página",
            bg=COLORS["neutral"],
            hover_bg=COLORS["danger_hover"],
            command=self._toggle_exclude_current_page,
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
        )
        self.toggle_exclude_btn.pack(side=tk.LEFT)

        self.only_this_btn = FlatButton(
            page_act_bar,
            text="🎯 Só esta",
            bg=COLORS["neutral"],
            hover_bg=COLORS["blue_hover"],
            command=self._keep_only_current_page,
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
        )
        self.only_this_btn.pack(side=tk.LEFT, padx=(6, 0))

        self.restore_all_btn = FlatButton(
            page_act_bar,
            text="Restaurar todas",
            bg=COLORS["neutral"],
            hover_bg=COLORS["emerald_hover"],
            command=self._restore_all_pages,
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
        )
        self.restore_all_btn.pack(side=tk.RIGHT)

        # --- COLUNA DIREITA: Mini Log da Sessão ---
        log_card = self._make_card(right_col, "Atividade da Sessão")
        log_card.pack(fill=tk.X)
        l_body = log_card._body  # type: ignore[attr-defined]

        self.log_text = tk.Text(
            l_body,
            height=5,
            bg=COLORS["input"],
            fg=COLORS["muted"],
            font=("Consolas", 9),
            relief=tk.FLAT,
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            state=tk.DISABLED,
            wrap=tk.WORD,
        )
        self.log_text.pack(fill=tk.X)

        # --- RODAPÉ: Progresso + Botões de Ação Principais ---
        footer = tk.Frame(self.root, bg=COLORS["bg"])
        footer.pack(fill=tk.X, padx=18, pady=(10, 14))

        status_row = tk.Frame(footer, bg=COLORS["bg"])
        status_row.pack(fill=tk.X, pady=(0, 8))

        tk.Label(
            status_row,
            textvariable=self.status_var,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)

        self.progress = ttk.Progressbar(
            status_row,
            mode="determinate",
            maximum=100,
            style="Emerald.Horizontal.TProgressbar",
            length=240,
        )
        self.progress.pack(side=tk.RIGHT)

        actions_row = tk.Frame(footer, bg=COLORS["bg"])
        actions_row.pack(fill=tk.X)

        tk.Label(
            actions_row,
            text="Atalhos: Ctrl+O Adicionar · Ctrl+V Colar ZPL · Ctrl+P Imprimir Direto · Ctrl+S Salvar PDF",
            bg=COLORS["bg"],
            fg="#64748B",
            font=("Segoe UI", 8),
        ).pack(side=tk.LEFT, anchor="center")

        self.print_btn = FlatButton(
            actions_row,
            text="🖨  Imprimir Direto",
            bg=COLORS["emerald"],
            hover_bg=COLORS["emerald_hover"],
            command=self.print_direct,
            font=("Segoe UI Bold", 11),
            padx=20,
            pady=9,
        )
        self.print_btn.pack(side=tk.RIGHT, padx=(8, 0))
        self._action_buttons.append(self.print_btn)

        self.save_btn = FlatButton(
            actions_row,
            text="💾  Salvar PDF",
            bg=COLORS["blue"],
            hover_bg=COLORS["blue_hover"],
            command=self.save_pdf_action,
            font=("Segoe UI Semibold", 10),
            padx=16,
            pady=9,
        )
        self.save_btn.pack(side=tk.RIGHT, padx=(8, 0))
        self._action_buttons.append(self.save_btn)

        self.preview_btn = FlatButton(
            actions_row,
            text="👁  Pré-visualizar",
            bg=COLORS["neutral"],
            hover_bg=COLORS["neutral_hover"],
            command=self.preview_action,
            font=("Segoe UI Semibold", 10),
            padx=14,
            pady=9,
        )
        self.preview_btn.pack(side=tk.RIGHT)
        self._action_buttons.append(self.preview_btn)

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda _e: self.add_files_dialog())
        self.root.bind("<Control-p>", lambda _e: self.print_direct())
        self.root.bind("<Control-s>", lambda _e: self.save_pdf_action())
        self.root.bind("<Delete>", lambda _e: self._on_delete_key())
        self.root.bind("<Control-v>", self._on_ctrl_v)

    def _on_delete_key(self) -> None:
        if isinstance(self.root.focus_get(), (tk.Entry, tk.Spinbox, tk.Text)):
            return
        self.remove_selected()

    def _on_ctrl_v(self, _event: tk.Event) -> None:
        if isinstance(self.root.focus_get(), (tk.Entry, tk.Spinbox, tk.Text)):
            return
        try:
            clip = self.root.clipboard_get()
        except Exception:
            return
        if clip and ("^XA" in clip.upper() or "^FO" in clip.upper()):
            try:
                self._add_clipboard_zpl(clip)
            except Exception:
                pass

    def _on_preset_change(self, _event: tk.Event) -> None:
        preset = self.size_preset_var.get()
        if preset != "Custom":
            self.size_var.set(preset)

    def _log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"[{ts}] {msg}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _set_busy(self, is_busy: bool, status_text: Optional[str] = None) -> None:
        self.busy = is_busy
        state = tk.DISABLED if is_busy else tk.NORMAL
        for btn in self._action_buttons:
            btn.configure(state=state)
        if status_text is not None:
            self.status_var.set(status_text)

    def _update_progress(self, msg: str, fraction: float) -> None:
        self.root.after(
            0,
            lambda: (
                self.status_var.set(msg),
                self.progress.configure(value=int(round(fraction * 100))),
            ),
        )

    def _update_queue_summary(self) -> None:
        total_files = len(self.items)
        total_labels = sum(int(item.get("label_count", 0)) for item in self.items)
        f_word = "item" if total_files == 1 else "itens"
        l_word = "etiqueta" if total_labels == 1 else "etiquetas"
        self.queue_summary_var.set(f"{total_files} {f_word} · {total_labels} {l_word}")

    def _rebuild_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for idx, item in enumerate(self.items):
            self.tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    item["name"],
                    item["platform"],
                    item["kind"],
                    item["label_count"],
                ),
            )
        self._update_queue_summary()

    def _invalidate_cache(self) -> None:
        self._cached_sig = None
        self._cached_pdf = None
        self._cached_pages = 0
        self.excluded_pages.clear()
        self.pages_spec_var.set("Todas")

    def _add_paths(self, paths: list[Path]) -> int:
        added = 0
        for p in paths:
            if not p.is_file() or p.suffix.lower() not in SUPPORTED_EXTS:
                continue
            try:
                info = inspect_source_file(p)
                self.items.append(info)
                added += 1
            except Exception as exc:
                self._log(f"Ignorado {p.name}: {exc}")
        if added:
            self._invalidate_cache()
            self._rebuild_tree()
            self._log(f"{added} arquivo(s) adicionado(s) à fila.")
        return added

    def _on_files_dropped(self, dropped_paths: list[Path]) -> None:
        if self.busy:
            self._log("Aguarde a tarefa atual terminar antes de soltar novos arquivos.")
            return
        expanded: list[Path] = []
        for p in dropped_paths:
            if p.is_dir():
                expanded.extend(
                    sorted(
                        [f for f in p.iterdir() if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS],
                        key=lambda x: x.name.lower(),
                    )
                )
            elif p.is_file():
                expanded.append(p)
        added = self._add_paths(expanded)
        if added > 0:
            self.status_var.set(f"{added} arquivo(s) adicionado(s) por arrastar e soltar.")
        else:
            self._log("Nenhum arquivo suportado (.txt, .zpl, .zip, .pdf) nos itens soltos.")

    def _add_clipboard_zpl(self, raw_text: str) -> None:
        self.clipboard_counter += 1
        info = inspect_clipboard_zpl(raw_text, self.clipboard_counter)
        self.items.append(info)
        self._invalidate_cache()
        self._rebuild_tree()
        self._log(f"ZPL colado ({info['label_count']} etiqueta(s)).")

    def add_files_dialog(self) -> None:
        if self.busy:
            return
        init_dir = self.cfg.get("last_dir") or None
        paths = filedialog.askopenfilenames(
            title="Selecionar etiquetas",
            initialdir=init_dir,
            filetypes=[("Etiquetas (TXT, ZPL, ZIP, PDF)", "*.txt;*.zpl;*.zip;*.pdf")],
        )
        if not paths:
            return
        path_objs = [Path(p) for p in paths]
        self.cfg["last_dir"] = str(path_objs[0].parent)
        self._add_paths(path_objs)

    def add_folder_dialog(self) -> None:
        if self.busy:
            return
        init_dir = self.cfg.get("last_dir") or None
        folder = filedialog.askdirectory(title="Selecionar pasta com etiquetas", initialdir=init_dir)
        if not folder:
            return
        folder_path = Path(folder)
        self.cfg["last_dir"] = str(folder_path)
        files = sorted(
            [p for p in folder_path.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS],
            key=lambda x: x.name.lower(),
        )
        added = self._add_paths(files)
        if added == 0:
            messagebox.showinfo("Pasta vazia", "Nenhum arquivo TXT, ZPL, ZIP ou PDF encontrado na pasta.")

    def paste_zpl_dialog(self) -> None:
        if self.busy:
            return
        dlg = tk.Toplevel(self.root)
        dlg.title("Colar código ZPL")
        dlg.configure(bg=COLORS["bg"])
        dlg.geometry("580x400")
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(
            dlg,
            text="Cole abaixo o código ZPL (^XA ... ^XZ):",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("Segoe UI Semibold", 10),
        ).pack(anchor="w", padx=14, pady=(12, 6))

        txt = tk.Text(
            dlg,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            font=("Consolas", 10),
            relief=tk.FLAT,
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
        )
        txt.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 10))
        try:
            clip = self.root.clipboard_get()
            if clip and "^XA" in clip.upper():
                txt.insert("1.0", clip)
        except Exception:
            pass
        txt.focus_set()

        btn_row = tk.Frame(dlg, bg=COLORS["bg"])
        btn_row.pack(fill=tk.X, padx=14, pady=(0, 12))

        def confirm() -> None:
            content = txt.get("1.0", tk.END).strip()
            if not content:
                messagebox.showwarning("Aviso", "Cole algum código ZPL primeiro.", parent=dlg)
                return
            try:
                self._add_clipboard_zpl(content)
                dlg.destroy()
            except Exception as exc:
                messagebox.showerror("Erro", str(exc), parent=dlg)

        FlatButton(
            btn_row,
            text="Adicionar à Fila",
            bg=COLORS["emerald"],
            hover_bg=COLORS["emerald_hover"],
            command=confirm,
            font=("Segoe UI Semibold", 10),
            padx=14,
            pady=6,
        ).pack(side=tk.RIGHT)

        FlatButton(
            btn_row,
            text="Cancelar",
            bg=COLORS["neutral"],
            hover_bg=COLORS["neutral_hover"],
            command=dlg.destroy,
            font=("Segoe UI", 10),
            padx=12,
            pady=6,
        ).pack(side=tk.RIGHT, padx=(0, 8))

    def move_selected(self, direction: int) -> None:
        if self.busy:
            return
        sel = [int(i) for i in self.tree.selection()]
        if len(sel) != 1:
            return
        idx = sel[0]
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.items):
            return
        self.items[idx], self.items[new_idx] = self.items[new_idx], self.items[idx]
        self._invalidate_cache()
        self._rebuild_tree()
        self.tree.selection_set(str(new_idx))

    def remove_selected(self) -> None:
        if self.busy:
            return
        sel = sorted([int(i) for i in self.tree.selection()], reverse=True)
        if not sel:
            return
        for idx in sel:
            self.items.pop(idx)
        self._invalidate_cache()
        self._rebuild_tree()

    def clear_queue(self) -> None:
        if self.busy or not self.items:
            return
        self.items.clear()
        self._invalidate_cache()
        self._rebuild_tree()
        self.preview_pdf = None
        self.preview_total_pages = 0
        self.preview_page_idx = 0
        self.page_info_var.set("Sem pré-visualização")
        self.preview_canvas.delete("all")
        self._log("Fila limpa.")

    def refresh_printers(self, initial: bool = False) -> None:
        printers = list_printers()
        default_prt = get_default_printer()
        self.printer_cb["values"] = printers

        saved = self.cfg.get("printer_name", "")
        if saved and saved in printers:
            self.printer_var.set(saved)
        elif default_prt and default_prt in printers:
            self.printer_var.set(default_prt)
        elif printers:
            self.printer_var.set(printers[0])
        else:
            self.printer_var.set("")

        if not initial:
            self._log(f"Impressoras atualizadas ({len(printers)} encontrada(s)).")

    def _parse_params(self) -> tuple[float, float, int, bool, bool]:
        raw_size = self.size_var.get().lower().replace(",", ".").strip()
        parts = raw_size.split("x")
        if len(parts) != 2:
            raise ValueError("Tamanho inválido. Use o formato LxA (ex: 4x6).")
        w, h = float(parts[0]), float(parts[1])
        if w <= 0 or h <= 0:
            raise ValueError("Largura e altura devem ser maiores que zero.")
        dpmm = int(self.dpmm_var.get().strip())
        if dpmm <= 0:
            raise ValueError("DPMM deve ser positivo.")
        return w, h, dpmm, bool(self.strengthen_var.get()), bool(self.remove_blank_var.get())

    def _compute_signature(
        self,
        items: list[dict[str, Any]],
        w: float,
        h: float,
        dpmm: int,
        strengthen: bool,
        remove_blank: bool,
    ) -> tuple:
        item_keys = []
        for it in items:
            if it["source_type"] == "clipboard":
                item_keys.append(("clip", it.get("text", "")))
            else:
                p: Path = it["path"]
                mtime = p.stat().st_mtime if p.exists() else 0
                item_keys.append(("file", str(p), mtime))
        return (tuple(item_keys), w, h, dpmm, strengthen, remove_blank)

    def _get_or_build_pdf(
        self,
        items: list[dict[str, Any]],
        w: float,
        h: float,
        dpmm: int,
        strengthen: bool,
        remove_blank: bool,
    ) -> tuple[bytes, int]:
        sig = self._compute_signature(items, w, h, dpmm, strengthen, remove_blank)
        if self._cached_sig == sig and self._cached_pdf is not None:
            self._update_progress("Usando etiqueta já processada em cache...", 0.95)
            return self._cached_pdf, self._cached_pages

        pdf_bytes, total_pages = build_combined_pdf(
            items,
            w,
            h,
            dpmm,
            strengthen=strengthen,
            remove_blank=remove_blank,
            progress_cb=self._update_progress,
        )
        self._cached_sig = sig
        self._cached_pdf = pdf_bytes
        self._cached_pages = total_pages
        return pdf_bytes, total_pages

    def _suggest_filename(self) -> str:
        today = datetime.now().strftime("%Y-%m-%d_%H%M")
        platform = "Etiquetas"
        for it in self.items:
            plat = it.get("platform", "")
            if plat and plat not in ("Genérica", "PDF", "Área de Transf."):
                platform = plat
                break
        return f"{platform}_{today}.pdf"

    def _save_current_config(self) -> None:
        self.cfg["size"] = self.size_var.get().strip() or "4x6"
        self.cfg["dpmm"] = self.dpmm_var.get().strip() or "8"
        self.cfg["strengthen"] = bool(self.strengthen_var.get())
        self.cfg["remove_blank"] = bool(self.remove_blank_var.get())
        self.cfg["printer_name"] = self.printer_var.get()
        try:
            self.cfg["copies"] = max(1, int(self.copies_var.get()))
        except Exception:
            self.cfg["copies"] = 1
        self.cfg["fit_mode"] = FIT_LABEL_TO_CODE.get(self.fit_label_var.get(), "fit")
        self.cfg["save_copy_on_print"] = bool(self.save_copy_var.get())
        self.cfg["watch_dir"] = str(self.watch_dir) if self.watch_dir else ""
        save_config(self.cfg)

    def preview_action(self) -> None:
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning("Aviso", "Adicione pelo menos um arquivo ou cole um ZPL.")
            return
        try:
            w, h, dpmm, strengthen, remove_blank = self._parse_params()
        except Exception as exc:
            messagebox.showerror("Parâmetros inválidos", str(exc))
            return

        snapshot_items = list(self.items)
        self._set_busy(True, "Gerando pré-visualização...")
        self.progress.configure(value=5)

        def worker() -> None:
            try:
                pdf_bytes, total_pages = self._get_or_build_pdf(
                    snapshot_items, w, h, dpmm, strengthen, remove_blank
                )
                self.root.after(0, lambda: self._on_preview_ready(pdf_bytes, total_pages))
            except Exception as exc:
                traceback.print_exc()
                self.root.after(0, lambda: self._on_worker_error("Falha ao gerar pré-visualização", exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_preview_ready(self, pdf_bytes: bytes, total_pages: int) -> None:
        self.preview_pdf = pdf_bytes
        self.preview_total_pages = total_pages
        self.preview_page_idx = 0
        self._redraw_preview_canvas()
        self._set_busy(False, f"Pré-visualização pronta ({total_pages} página(s)).")
        self.progress.configure(value=100)
        self._log(f"Pré-visualização carregada: {total_pages} página(s).")

    def _step_preview(self, delta: int) -> None:
        if not self.preview_pdf or self.preview_total_pages <= 0:
            return
        new_idx = max(0, min(self.preview_total_pages - 1, self.preview_page_idx + delta))
        if new_idx != self.preview_page_idx:
            self.preview_page_idx = new_idx
            self._redraw_preview_canvas()

    def _sync_pages_spec_from_excluded(self) -> None:
        if self.preview_total_pages <= 0:
            self.pages_spec_var.set("Todas")
            return
        included = [i for i in range(self.preview_total_pages) if i not in self.excluded_pages]
        self.pages_spec_var.set(format_page_ranges(included, self.preview_total_pages))

    def _toggle_exclude_current_page(self) -> None:
        if not self.preview_pdf or self.preview_total_pages <= 0:
            return
        idx = self.preview_page_idx
        if idx in self.excluded_pages:
            self.excluded_pages.remove(idx)
            self._log(f"Página {idx + 1} restaurada.")
        else:
            if len(self.excluded_pages) + 1 >= self.preview_total_pages:
                messagebox.showwarning("Aviso", "Pelo menos 1 página deve permanecer ativa.")
                return
            self.excluded_pages.add(idx)
            self._log(f"Página {idx + 1} excluída da impressão/PDF.")
        self._sync_pages_spec_from_excluded()
        self._redraw_preview_canvas()

    def _keep_only_current_page(self) -> None:
        if not self.preview_pdf or self.preview_total_pages <= 0:
            return
        idx = self.preview_page_idx
        self.excluded_pages = {i for i in range(self.preview_total_pages) if i != idx}
        self._sync_pages_spec_from_excluded()
        self._redraw_preview_canvas()
        self._log(f"Selecionada apenas a página {idx + 1}.")

    def _restore_all_pages(self) -> None:
        if not self.preview_pdf or self.preview_total_pages <= 0:
            return
        self.excluded_pages.clear()
        self.pages_spec_var.set("Todas")
        self._redraw_preview_canvas()
        self._log("Todas as páginas restauradas.")

    def _redraw_preview_canvas(self) -> None:
        if not self.preview_pdf:
            return
        cw = max(200, self.preview_canvas.winfo_width() - 20)
        ch = max(240, self.preview_canvas.winfo_height() - 20)
        try:
            pil_img, total = render_page_preview(self.preview_pdf, self.preview_page_idx, (cw, ch))
            self.preview_total_pages = total
            self._preview_photo = ImageTk.PhotoImage(pil_img)
            self.preview_canvas.delete("all")
            w_can = self.preview_canvas.winfo_width()
            h_can = self.preview_canvas.winfo_height()
            self.preview_canvas.create_image(
                w_can // 2,
                h_can // 2,
                image=self._preview_photo,
                anchor=tk.CENTER,
            )

            is_excluded = self.preview_page_idx in self.excluded_pages
            if is_excluded:
                self.preview_canvas.create_rectangle(
                    12, 12, max(180, w_can - 12), 42,
                    fill=COLORS["danger"], outline=""
                )
                self.preview_canvas.create_text(
                    w_can // 2, 27,
                    text="PÁGINA EXCLUÍDA (NÃO SERÁ IMPRESSA)",
                    fill="#FFFFFF",
                    font=("Segoe UI Bold", 9),
                )
                self.toggle_exclude_btn.configure(text="↩ Restaurar pág.")
                self.toggle_exclude_btn.set_colors(COLORS["amber"], COLORS["emerald_hover"])
            else:
                self.toggle_exclude_btn.configure(text="🗑 Excluir esta página")
                self.toggle_exclude_btn.set_colors(COLORS["neutral"], COLORS["danger_hover"])

            active_count = total - len([i for i in self.excluded_pages if 0 <= i < total])
            status_suffix = f" ({active_count} ativa(s))" if self.excluded_pages else ""
            self.page_info_var.set(f"Página {self.preview_page_idx + 1} / {total}{status_suffix}")
        except Exception as exc:
            self.page_info_var.set("Erro no preview")
            self._log(f"Erro ao renderizar preview: {exc}")

    def save_pdf_action(self) -> None:
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning("Aviso", "Adicione pelo menos um arquivo ou cole um ZPL.")
            return
        try:
            w, h, dpmm, strengthen, remove_blank = self._parse_params()
        except Exception as exc:
            messagebox.showerror("Parâmetros inválidos", str(exc))
            return

        out_path = filedialog.asksaveasfilename(
            title="Salvar PDF",
            defaultextension=".pdf",
            initialdir=self.cfg.get("last_dir") or None,
            initialfile=self._suggest_filename(),
            filetypes=[("PDF", "*.pdf")],
        )
        if not out_path:
            return

        target = Path(out_path)
        self.cfg["last_dir"] = str(target.parent)
        self._save_current_config()

        page_spec = self.pages_spec_var.get().strip()
        snapshot_items = list(self.items)
        self._set_busy(True, "Gerando PDF...")
        self.progress.configure(value=5)

        def worker() -> None:
            try:
                pdf_bytes, total_pages = self._get_or_build_pdf(
                    snapshot_items, w, h, dpmm, strengthen, remove_blank
                )
                keep_indices = parse_page_selection(page_spec, total_pages)
                out_bytes, out_pages = filter_pdf_pages(pdf_bytes, keep_indices)
                target.write_bytes(out_bytes)
                self.root.after(0, lambda: self._on_save_done(target, pdf_bytes, total_pages, out_pages))
            except Exception as exc:
                traceback.print_exc()
                self.root.after(0, lambda: self._on_worker_error("Falha ao salvar PDF", exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_save_done(self, target: Path, pdf_bytes: bytes, total_pages: int, saved_pages: int) -> None:
        self.preview_pdf = pdf_bytes
        self.preview_total_pages = total_pages
        self.preview_page_idx = min(self.preview_page_idx, max(0, total_pages - 1))
        self._redraw_preview_canvas()
        self._set_busy(False, f"PDF salvo com {saved_pages} página(s): {target.name}")
        self.progress.configure(value=100)
        self._log(f"PDF salvo: {target} ({saved_pages} de {total_pages} pág.)")
        messagebox.showinfo("Concluído", f"PDF salvo com sucesso ({saved_pages} página(s)):\n{target}")

    def print_direct(self) -> None:
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning("Aviso", "Adicione pelo menos um arquivo ou cole um ZPL.")
            return

        printer_name = self.printer_var.get().strip()
        if not printer_name:
            messagebox.showwarning("Impressora", "Selecione uma impressora antes de imprimir.")
            return

        try:
            w, h, dpmm, strengthen, remove_blank = self._parse_params()
            copies = max(1, int(self.copies_var.get()))
        except Exception as exc:
            messagebox.showerror("Parâmetros inválidos", str(exc))
            return

        fit_mode = FIT_LABEL_TO_CODE.get(self.fit_label_var.get(), "fit")
        save_copy = bool(self.save_copy_var.get())
        copy_target: Optional[Path] = None
        if save_copy:
            chosen = filedialog.asksaveasfilename(
                title="Onde salvar a cópia em PDF?",
                defaultextension=".pdf",
                initialdir=self.cfg.get("last_dir") or None,
                initialfile=self._suggest_filename(),
                filetypes=[("PDF", "*.pdf")],
            )
            if not chosen:
                return
            copy_target = Path(chosen)
            self.cfg["last_dir"] = str(copy_target.parent)

        self._save_current_config()
        page_spec = self.pages_spec_var.get().strip()
        snapshot_items = list(self.items)
        self._set_busy(True, f"Preparando impressão para {printer_name}...")
        self.progress.configure(value=5)

        def worker() -> None:
            try:
                pdf_bytes, total_pages = self._get_or_build_pdf(
                    snapshot_items, w, h, dpmm, strengthen, remove_blank
                )
                keep_indices = parse_page_selection(page_spec, total_pages)
                print_bytes, _ = filter_pdf_pages(pdf_bytes, keep_indices)
                if copy_target is not None:
                    copy_target.write_bytes(print_bytes)

                printed = print_pdf_bytes(
                    print_bytes,
                    printer_name=printer_name,
                    copies=copies,
                    fit_mode=fit_mode,
                    doc_name="ZPL2PDF - Etiquetas",
                    progress_cb=lambda msg, frac: self._update_progress(msg, 0.70 + 0.30 * frac),
                )
                self.root.after(
                    0,
                    lambda: self._on_print_done(printer_name, printed, total_pages, pdf_bytes, copy_target),
                )
            except Exception as exc:
                traceback.print_exc()
                self.root.after(0, lambda: self._on_worker_error("Falha na impressão direta", exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_print_done(
        self,
        printer_name: str,
        printed_pages: int,
        total_pages: int,
        pdf_bytes: bytes,
        copy_target: Optional[Path],
    ) -> None:
        self.preview_pdf = pdf_bytes
        self.preview_total_pages = total_pages
        self.preview_page_idx = 0
        self._redraw_preview_canvas()
        self._set_busy(False, f"Enviado para {printer_name}: {printed_pages} página(s).")
        self.progress.configure(value=100)
        extra = f" | Cópia: {copy_target.name}" if copy_target else ""
        self._log(f"Impresso em '{printer_name}' ({printed_pages} pág.){extra}")

    def _on_worker_error(self, title: str, exc: Exception) -> None:
        self._set_busy(False, f"Erro: {exc}")
        self.progress.configure(value=0)
        self._log(f"ERRO - {title}: {exc}")
        messagebox.showerror(title, str(exc))

    # --- Monitoramento de Pasta (Auto-Imprimir) ---
    def toggle_watch_folder(self) -> None:
        if self.watch_active:
            self.watch_active = False
            if self._watch_after_id is not None:
                self.root.after_cancel(self._watch_after_id)
                self._watch_after_id = None
            self.watch_label_var.set("Monitorar Pasta: Desligado")
            self.watch_btn.set_colors(COLORS["neutral"], COLORS["amber_hover"])
            self._log("Monitoramento de pasta desativado.")
            return

        printer_name = self.printer_var.get().strip()
        if not printer_name:
            messagebox.showwarning("Impressora", "Selecione uma impressora antes de ativar o monitoramento.")
            return

        init_dir = str(self.watch_dir) if self.watch_dir and self.watch_dir.exists() else (self.cfg.get("last_dir") or None)
        chosen = filedialog.askdirectory(title="Escolha a pasta para auto-impressão", initialdir=init_dir)
        if not chosen:
            return

        self.watch_dir = Path(chosen)
        self._save_current_config()
        self._watch_seen = {
            str(p) for p in self.watch_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
        }
        self.watch_active = True
        self.watch_label_var.set("Monitorar Pasta: ATIVO")
        self.watch_btn.set_colors(COLORS["amber"], COLORS["amber_hover"])
        self._log(f"Monitorando novos arquivos em: {self.watch_dir}")
        self._schedule_watch_poll()

    def _schedule_watch_poll(self) -> None:
        if not self.watch_active:
            return
        self._watch_after_id = self.root.after(2000, self._poll_watch_folder)

    def _poll_watch_folder(self) -> None:
        if not self.watch_active or not self.watch_dir or not self.watch_dir.exists():
            return

        if not self.busy and not self._watch_busy:
            new_files = sorted(
                [
                    p
                    for p in self.watch_dir.iterdir()
                    if p.is_file()
                    and p.suffix.lower() in SUPPORTED_EXTS
                    and str(p) not in self._watch_seen
                ],
                key=lambda x: x.stat().st_mtime,
            )
            if new_files:
                for nf in new_files:
                    self._watch_seen.add(str(nf))
                self._auto_print_files(new_files)
                return

        self._schedule_watch_poll()

    def _auto_print_files(self, new_files: list[Path]) -> None:
        printer_name = self.printer_var.get().strip()
        if not printer_name:
            self._schedule_watch_poll()
            return
        try:
            w, h, dpmm, strengthen, remove_blank = self._parse_params()
            copies = max(1, int(self.copies_var.get()))
            fit_mode = FIT_LABEL_TO_CODE.get(self.fit_label_var.get(), "fit")
        except Exception as exc:
            self._log(f"Auto-impressão abortada (parâmetros): {exc}")
            self._schedule_watch_poll()
            return

        self._watch_busy = True
        self._log(f"Auto-impressão detectou {len(new_files)} novo(s) arquivo(s)...")

        def worker() -> None:
            try:
                batch_items = [inspect_source_file(p) for p in new_files]
                pdf_bytes, total_pages = build_combined_pdf(
                    batch_items, w, h, dpmm, strengthen=strengthen, remove_blank=remove_blank
                )
                printed = print_pdf_bytes(
                    pdf_bytes,
                    printer_name=printer_name,
                    copies=copies,
                    fit_mode=fit_mode,
                    doc_name="ZPL2PDF - Auto",
                )
                self.root.after(
                    0,
                    lambda: (
                        self._log(f"Auto-impresso '{printer_name}': {printed} pág. ({total_pages} etiq.)."),
                        self.status_var.set(f"Auto-impresso {printed} página(s) em {printer_name}."),
                    ),
                )
            except Exception as exc:
                self.root.after(0, lambda: self._log(f"Erro na auto-impressão: {exc}"))
            finally:
                def finish() -> None:
                    self._watch_busy = False
                    self._schedule_watch_poll()

                self.root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def _on_close(self) -> None:
        self.watch_active = False
        if self._watch_after_id is not None:
            try:
                self.root.after_cancel(self._watch_after_id)
            except Exception:
                pass
        self._save_current_config()
        self.root.destroy()


def main() -> None:
    _set_windows_app_id()
    root = tk.Tk()
    ZPL2PDFApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        input("Erro inesperado. Pressione Enter para sair...")
