"""
ui/components.py - Componentes reutilizáveis do Design System Ramaju Spec.
"""

from __future__ import annotations

import tkinter as tk
from typing import Any, Callable

import customtkinter as ctk

from config import APP_WHATSAPP_URL
from theme import ThemePalette, ui_font


def status_color(status: str, pal: ThemePalette) -> str:
    s = (status or "").lower()
    if any(k in s for k in ("crítico", "critico", "err", "falha", "alto")):
        return pal.danger
    if any(k in s for k in ("atenção", "atencao", "warn", "eol", "moderado")):
        return pal.warning
    if any(k in s for k in ("normal", "ok", "saudável", "saudavel", "ativo")):
        return pal.success
    return pal.text_muted


def create_card(
    parent: Any,
    pal: ThemePalette,
    title: str = "",
    badge: str | None = None,
    badge_color: str | None = None,
    alt: bool = False,
) -> ctk.CTkFrame:
    card = ctk.CTkFrame(
        parent,
        fg_color=pal.card_alt if alt else pal.card,
        corner_radius=8,
        border_width=1,
        border_color=pal.border,
    )
    if title:
        hdr = ctk.CTkFrame(card, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            hdr,
            text=title,
            font=ui_font(14, "bold"),
            text_color=pal.primary,
            anchor="w",
        ).pack(side="left")
        if badge:
            b_fg = badge_color or pal.primary
            ctk.CTkLabel(
                hdr,
                text=f"  {badge}  ",
                font=ui_font(11, "bold"),
                text_color="#FFFFFF",
                fg_color=b_fg,
                corner_radius=5,
                height=22,
            ).pack(side="right")
    return card


def add_kv_row(
    parent: Any,
    pal: ThemePalette,
    label: str,
    value: Any,
    value_color: str | None = None,
    key_width: int = 190,
) -> ctk.CTkLabel:
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=3)
    ctk.CTkLabel(
        row,
        text=label,
        font=ui_font(12, "bold"),
        text_color=pal.text_muted,
        width=key_width,
        anchor="w",
    ).pack(side="left", anchor="n")
    val_lbl = ctk.CTkLabel(
        row,
        text=str(value),
        font=ui_font(12),
        text_color=value_color or pal.text,
        anchor="w",
        justify="left",
        wraplength=560,
    )
    val_lbl.pack(side="left", fill="x", expand=True)
    return val_lbl


def add_section_header(
    parent: Any,
    pal: ThemePalette,
    title: str,
    subtitle: str,
    right_actions: Callable[[ctk.CTkFrame], None] | None = None,
) -> ctk.CTkFrame:
    bar = ctk.CTkFrame(parent, fg_color="transparent")
    bar.pack(fill="x", pady=(0, 12))
    left = ctk.CTkFrame(bar, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(
        left,
        text=title,
        font=ui_font(22, "bold"),
        text_color=pal.text,
        anchor="w",
    ).pack(anchor="w")
    ctk.CTkLabel(
        left,
        text=subtitle,
        font=ui_font(12),
        text_color=pal.text_muted,
        anchor="w",
    ).pack(anchor="w", pady=(2, 0))
    if right_actions is not None:
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", anchor="e")
        right_actions(right)
    return bar


def add_alert_banner(
    parent: Any,
    pal: ThemePalette,
    level: str,
    title: str,
    message: str,
) -> ctk.CTkFrame:
    color = status_color(level, pal)
    banner = ctk.CTkFrame(
        parent,
        fg_color=pal.card_alt,
        corner_radius=6,
        border_width=1,
        border_color=color,
    )
    banner.pack(fill="x", pady=4)
    inner = ctk.CTkFrame(banner, fg_color="transparent")
    inner.pack(fill="x", padx=14, pady=9)
    ctk.CTkLabel(
        inner,
        text=title,
        font=ui_font(12, "bold"),
        text_color=color,
        anchor="w",
    ).pack(anchor="w")
    ctk.CTkLabel(
        inner,
        text=message,
        font=ui_font(11),
        text_color=pal.text_muted,
        anchor="w",
        justify="left",
        wraplength=760,
    ).pack(anchor="w", pady=(2, 0))
    return banner


class LineChartCanvas(ctk.CTkFrame):
    """Gráfico de linha leve em Canvas nativo para histórico da sessão."""

    def __init__(
        self,
        parent: Any,
        pal: ThemePalette,
        title: str,
        unit: str = "%",
        max_y: float = 100.0,
        line_color: str | None = None,
        height: int = 135,
    ) -> None:
        super().__init__(
            parent,
            fg_color=pal.card,
            corner_radius=8,
            border_width=1,
            border_color=pal.border,
        )
        self.pal = pal
        self.title = title
        self.unit = unit
        self.max_y = max_y
        self.line_color = line_color or pal.primary

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=14, pady=(10, 4))
        ctk.CTkLabel(
            hdr,
            text=title,
            font=ui_font(13, "bold"),
            text_color=pal.text,
            anchor="w",
        ).pack(side="left")
        self.value_label = ctk.CTkLabel(
            hdr,
            text="--",
            font=ui_font(13, "bold"),
            text_color=self.line_color,
            anchor="e",
        )
        self.value_label.pack(side="right")

        self.canvas = tk.Canvas(
            self,
            height=height,
            bg=pal.card_alt,
            highlightthickness=0,
        )
        self.canvas.pack(fill="x", padx=14, pady=(0, 12))
        self._last_values: list[float] = []
        self._last_labels: list[str] = []
        self.canvas.bind("<Configure>", lambda _e: self._redraw())

    def update_series(self, values: list[float], labels: list[str], unavailable_text: str = "") -> None:
        self._last_values = values
        self._last_labels = labels
        if unavailable_text:
            self.value_label.configure(text=unavailable_text, text_color=self.pal.text_muted)
        elif values:
            self.value_label.configure(text=f"{values[-1]:.1f} {self.unit}".strip(), text_color=self.line_color)
        else:
            self.value_label.configure(text="Aguardando amostras...", text_color=self.pal.text_muted)
        self._redraw(unavailable_text)

    def _redraw(self, unavailable_text: str = "") -> None:
        c = self.canvas
        c.delete("all")
        w = max(200, c.winfo_width())
        h = max(80, c.winfo_height())
        pad_l, pad_r, pad_t, pad_b = 36, 12, 10, 18
        plot_w = max(10, w - pad_l - pad_r)
        plot_h = max(10, h - pad_t - pad_b)

        # Grid horizontal
        for frac in (0.0, 0.5, 1.0):
            y = pad_t + plot_h * (1.0 - frac)
            c.create_line(pad_l, y, w - pad_r, y, fill=self.pal.border, dash=(2, 3))
            lbl_val = int(round(self.max_y * frac))
            c.create_text(
                pad_l - 6, y,
                text=f"{lbl_val}",
                fill=self.pal.text_muted,
                font=("Segoe UI", 8),
                anchor="e",
            )

        vals = self._last_values
        if unavailable_text or len(vals) < 1:
            msg = unavailable_text or "Coletando amostras da sessão..."
            c.create_text(
                w / 2, h / 2,
                text=msg,
                fill=self.pal.text_muted,
                font=("Segoe UI", 9),
            )
            return

        y_max = max(self.max_y, max(vals) * 1.15) if self.max_y <= 0 else max(self.max_y, max(vals))
        n = len(vals)
        pts: list[float] = []
        for idx, v in enumerate(vals):
            x = pad_l + (plot_w * idx / max(1, n - 1)) if n > 1 else pad_l + plot_w / 2
            ratio = max(0.0, min(1.0, v / max(1e-6, y_max)))
            y = pad_t + plot_h * (1.0 - ratio)
            pts.extend([x, y])

        if len(pts) >= 4:
            c.create_line(*pts, fill=self.line_color, width=2, smooth=True)
        elif len(pts) == 2:
            c.create_oval(pts[0] - 3, pts[1] - 3, pts[0] + 3, pts[1] + 3, fill=self.line_color, outline="")

        if self._last_labels:
            c.create_text(pad_l, h - 6, text=self._last_labels[0], fill=self.pal.text_muted, font=("Segoe UI", 8), anchor="w")
            c.create_text(w - pad_r, h - 6, text=self._last_labels[-1], fill=self.pal.text_muted, font=("Segoe UI", 8), anchor="e")


def show_upgrade_dialog(parent: Any, feature_name: str, on_open_preferences: Callable[[], None]) -> None:
    import webbrowser
    from tkinter import messagebox

    resp = messagebox.askyesno(
        "Recurso Profissional — Ramaju Spec",
        f"'{feature_name}' faz parte dos planos Ramaju Spec Pro / Business.\n\n"
        "Seu período de avaliação gratuita de 7 dias foi encerrado.\n"
        "Deseja abrir Preferências para inserir uma chave de licença ou falar com a Ramaju Sistemas?",
        parent=parent,
    )
    if resp:
        on_open_preferences()
    else:
        if messagebox.askyesno("Contratar Licença", "Abrir WhatsApp da Ramaju Sistemas para adquirir sua licença?", parent=parent):
            webbrowser.open(APP_WHATSAPP_URL)
