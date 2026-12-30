"""
ui/pages_settings.py - Páginas de Configurações: Preferências (com Licença) e Sobre o Ramaju Spec.
"""

from __future__ import annotations

from tkinter import filedialog, messagebox
from typing import Any

import customtkinter as ctk

from config import (
    APP_AUTHOR,
    APP_COMPANY,
    APP_NAME,
    APP_SLOGAN,
    APP_SUBTITLE,
    APP_VERSION,
    APP_WHATSAPP_DISPLAY,
)
from hardware import HardwareSpecs
from licensing import activate_license_key, deactivate_license_key, get_license_status
from settings import save_preferences
from theme import ui_font
from ui.components import add_kv_row, add_section_header, create_card


def render_preferences_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    prefs = app.prefs
    lic = get_license_status()

    add_section_header(
        parent,
        pal,
        "Preferências",
        "Aparência, intervalo de monitoramento, notificações, privacidade e licença Ramaju Spec.",
    )

    # 1. Licença & Plano
    lic_card = create_card(
        parent,
        pal,
        "Plano e Licença Ramaju Spec",
        badge=lic.plan_label,
        badge_color=pal.success if lic.plan in ("PRO", "BUSINESS") else (pal.primary if lic.is_trial else pal.warning),
    )
    lic_card.pack(fill="x", pady=(0, 10))
    add_kv_row(lic_card, pal, "Status:", lic.message)
    add_kv_row(lic_card, pal, "Organização / Titular:", lic.organization)
    add_kv_row(lic_card, pal, "Validade:", lic.expires_at)

    key_var = ctk.StringVar(value="")
    key_row = ctk.CTkFrame(lic_card, fg_color="transparent")
    key_row.pack(fill="x", padx=16, pady=(6, 12))
    ctk.CTkEntry(
        key_row,
        textvariable=key_var,
        placeholder_text="Cole sua chave RMJ-PRO-... ou RMJ-BIZ-...",
        fg_color=pal.card_alt,
        border_color=pal.border,
        text_color=pal.text,
    ).pack(side="left", fill="x", expand=True, padx=(0, 8))

    def on_activate() -> None:
        ok, msg = activate_license_key(key_var.get())
        if ok:
            messagebox.showinfo("Licença Ativada", msg, parent=app)
            app._render_current_section()
        else:
            messagebox.showerror("Chave Inválida", msg, parent=app)

    ctk.CTkButton(
        key_row,
        text="Ativar Chave",
        fg_color=pal.primary,
        hover_color=pal.secondary,
        text_color="#0F172A",
        font=ui_font(12, "bold"),
        command=on_activate,
    ).pack(side="left", padx=(0, 6))
    if not lic.is_trial and lic.license_key_masked:
        ctk.CTkButton(
            key_row,
            text="Remover",
            width=90,
            fg_color=pal.card_alt,
            border_width=1,
            border_color=pal.danger,
            text_color=pal.danger,
            command=lambda: (deactivate_license_key(), app._render_current_section()),
        ).pack(side="left")

    # 2. Aparência e Monitoramento
    ui_card = create_card(parent, pal, "Aparência e Monitoramento")
    ui_card.pack(fill="x", pady=(0, 10))

    theme_row = ctk.CTkFrame(ui_card, fg_color="transparent")
    theme_row.pack(fill="x", padx=16, pady=6)
    ctk.CTkLabel(theme_row, text="Tema da Interface:", font=ui_font(12, "bold"), text_color=pal.text_muted, width=210, anchor="w").pack(side="left")
    theme_var = ctk.StringVar(value="Escuro (Dark Premium)" if prefs.theme == "dark" else "Claro")
    ctk.CTkSegmentedButton(
        theme_row,
        values=["Escuro (Dark Premium)", "Claro"],
        variable=theme_var,
        command=lambda v: app._apply_theme("dark" if "Escuro" in v else "light"),
        selected_color=pal.primary,
        selected_hover_color=pal.secondary,
    ).pack(side="left")

    int_row = ctk.CTkFrame(ui_card, fg_color="transparent")
    int_row.pack(fill="x", padx=16, pady=6)
    ctk.CTkLabel(int_row, text="Intervalo de Atualização:", font=ui_font(12, "bold"), text_color=pal.text_muted, width=210, anchor="w").pack(side="left")
    int_var = ctk.StringVar(value=f"{prefs.refresh_interval_sec}s")
    ctk.CTkOptionMenu(
        int_row,
        values=["2s", "3s", "5s", "10s", "15s", "30s"],
        variable=int_var,
        fg_color=pal.card_alt,
        button_color=pal.primary,
        button_hover_color=pal.secondary,
        command=lambda v: app._update_refresh_interval(int(v.replace("s", ""))),
    ).pack(side="left")

    auto_var = ctk.BooleanVar(value=prefs.auto_start_monitoring)
    ctk.CTkCheckBox(
        ui_card,
        text="Iniciar monitoramento automático ao abrir o aplicativo",
        variable=auto_var,
        fg_color=pal.primary,
        text_color=pal.text,
        command=lambda: (setattr(prefs, "auto_start_monitoring", auto_var.get()), save_preferences(prefs)),
    ).pack(anchor="w", padx=16, pady=(6, 12))

    # 3. Notificações & Privacidade
    np_card = create_card(parent, pal, "Notificações, Relatórios e Privacidade")
    np_card.pack(fill="x", pady=(0, 10))

    notif_var = ctk.BooleanVar(value=prefs.notify_alerts)
    ctk.CTkCheckBox(
        np_card,
        text="Exibir alertas inteligentes na Visão Geral (temperatura, disco, bateria, reinício)",
        variable=notif_var,
        fg_color=pal.primary,
        text_color=pal.text,
        command=lambda: (setattr(prefs, "notify_alerts", notif_var.get()), save_preferences(prefs)),
    ).pack(anchor="w", padx=16, pady=4)

    priv_var = ctk.BooleanVar(value=prefs.privacy_store_local_history)
    ctk.CTkCheckBox(
        np_card,
        text="Permitir gravação local de histórico de diagnósticos neste computador",
        variable=priv_var,
        fg_color=pal.primary,
        text_color=pal.text,
        command=lambda: (setattr(prefs, "privacy_store_local_history", priv_var.get()), save_preferences(prefs)),
    ).pack(anchor="w", padx=16, pady=4)

    rep_row = ctk.CTkFrame(np_card, fg_color="transparent")
    rep_row.pack(fill="x", padx=16, pady=(6, 12))
    rep_var = ctk.StringVar(value=prefs.reports_dir)
    ctk.CTkLabel(rep_row, text="Pasta padrão de relatórios:", font=ui_font(11, "bold"), text_color=pal.text_muted).pack(anchor="w")
    inner_rep = ctk.CTkFrame(rep_row, fg_color="transparent")
    inner_rep.pack(fill="x", pady=(4, 0))
    ctk.CTkEntry(inner_rep, textvariable=rep_var, fg_color=pal.card_alt, border_color=pal.border, text_color=pal.text).pack(side="left", fill="x", expand=True, padx=(0, 8))

    def choose_rep_dir() -> None:
        d = filedialog.askdirectory(initialdir=rep_var.get(), title="Selecionar pasta de relatórios")
        if d:
            rep_var.set(d)
            prefs.reports_dir = d
            save_preferences(prefs)

    ctk.CTkButton(inner_rep, text="Alterar", width=95, fg_color=pal.card_alt, border_width=1, border_color=pal.border, text_color=pal.text, command=choose_rep_dir).pack(side="right")


def render_about_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    add_section_header(parent, pal, f"Sobre o {APP_NAME}", f"{APP_COMPANY} — {APP_SLOGAN}")

    hero = create_card(parent, pal, f"{APP_NAME} v{APP_VERSION}", badge=APP_COMPANY)
    hero.pack(fill="x", pady=(0, 10))
    if app.logo_image is not None:
        ctk.CTkLabel(hero, image=app.logo_image, text="").pack(anchor="w", padx=16, pady=(8, 6))
    add_kv_row(hero, pal, "Descrição:", APP_SUBTITLE)
    add_kv_row(hero, pal, "Empresa:", APP_COMPANY)
    add_kv_row(hero, pal, "Desenvolvimento:", APP_AUTHOR)
    add_kv_row(hero, pal, "Suporte / Licenças WhatsApp:", APP_WHATSAPP_DISPLAY)

    act_row = ctk.CTkFrame(hero, fg_color="transparent")
    act_row.pack(fill="x", padx=16, pady=(10, 14))
    ctk.CTkButton(
        act_row,
        text="Verificar Atualizações",
        fg_color=pal.primary,
        hover_color=pal.secondary,
        text_color="#0F172A",
        font=ui_font(12, "bold"),
        command=app._check_for_updates,
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        act_row,
        text="Falar com Ramaju (WhatsApp)",
        fg_color=pal.success,
        text_color="#FFFFFF",
        font=ui_font(12, "bold"),
        command=app._open_whatsapp_contact,
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        act_row,
        text="Manual de Uso",
        fg_color=pal.card_alt,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=app._open_manual,
    ).pack(side="left")
