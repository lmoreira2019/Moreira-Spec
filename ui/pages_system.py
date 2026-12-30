"""
ui/pages_system.py - Páginas de Sistema: Sistema Operacional, Drivers e Processos.
"""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from hardware import HardwareSpecs
from theme import ui_font
from ui.components import add_alert_banner, add_kv_row, add_section_header, create_card


def render_os_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    add_section_header(parent, pal, "Sistema Operacional", "Edição do Windows, build, ciclo de suporte, usuário e rede local.")

    if specs.suporte_so.get("eh_win10") or specs.suporte_so.get("nivel") in ("warn", "err"):
        add_alert_banner(
            parent,
            pal,
            "atenção",
            specs.suporte_so.get("badge", "Alerta de Suporte"),
            specs.suporte_so.get("mensagem", ""),
        )

    os_card = create_card(parent, pal, "Informações do Sistema")
    os_card.pack(fill="x", pady=(4, 10))
    for k, v in specs.sistema.items():
        add_kv_row(os_card, pal, f"{k}:", v)
    ctk.CTkFrame(os_card, fg_color="transparent", height=6).pack()

    if specs.rede_interfaces:
        net_card = create_card(parent, pal, f"Interfaces de Rede ({len(specs.rede_interfaces)})")
        net_card.pack(fill="x", pady=(0, 10))
        for nic in specs.rede_interfaces:
            add_kv_row(
                net_card,
                pal,
                f"{nic.get('Interface', 'Adaptador')}:",
                f"IPv4: {nic.get('IPv4', 'N/D')}  |  MAC: {nic.get('MAC', 'N/D')}  |  Status: {nic.get('Status', 'N/D')}",
            )
        ctk.CTkFrame(net_card, fg_color="transparent", height=6).pack()


def render_drivers_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal

    def actions(box: ctk.CTkFrame) -> None:
        ctk.CTkButton(
            box,
            text="Carregar / Atualizar Drivers",
            height=34,
            corner_radius=6,
            fg_color=pal.primary,
            hover_color=pal.secondary,
            text_color="#0F172A",
            font=ui_font(12, "bold"),
            command=app._load_drivers_async,
        ).pack(side="left")

    add_section_header(
        parent,
        pal,
        "Drivers e Dispositivos",
        "Drivers assinados instalados no Windows (via Win32_PnPSignedDriver).",
        right_actions=actions,
    )

    if app.drivers_loading:
        card = create_card(parent, pal, "Consultando drivers...")
        card.pack(fill="x")
        ctk.CTkLabel(card, text="Lendo drivers assinados do Windows em segundo plano...", font=ui_font(12), text_color=pal.text_muted).pack(padx=16, pady=16)
        return

    if app.drivers_cache is None:
        card = create_card(parent, pal, "Drivers do Sistema")
        card.pack(fill="x")
        ctk.CTkLabel(
            card,
            text="Clique em 'Carregar / Atualizar Drivers' para consultar os drivers instalados sem impactar a inicialização.",
            font=ui_font(12),
            text_color=pal.text_muted,
            wraplength=700,
        ).pack(padx=16, pady=16)
        return

    filter_var = ctk.StringVar(value="")
    search_row = ctk.CTkFrame(parent, fg_color="transparent")
    search_row.pack(fill="x", pady=(0, 8))
    search_entry = ctk.CTkEntry(
        search_row,
        textvariable=filter_var,
        placeholder_text="Filtrar driver por dispositivo, fabricante ou classe...",
        fg_color=pal.card,
        border_color=pal.border,
        text_color=pal.text,
    )
    search_entry.pack(fill="x")

    list_card = create_card(parent, pal, f"Drivers Encontrados ({len(app.drivers_cache)})")
    list_card.pack(fill="x")
    rows_holder = ctk.CTkFrame(list_card, fg_color="transparent")
    rows_holder.pack(fill="x", padx=12, pady=(0, 12))

    def render_rows(*_args: Any) -> None:
        for w in rows_holder.winfo_children():
            w.destroy()
        q = filter_var.get().strip().lower()
        filtered = [
            d for d in (app.drivers_cache or [])
            if not q or q in d["Dispositivo"].lower() or q in d["Fabricante"].lower() or q in d["Classe"].lower()
        ]
        if not filtered:
            ctk.CTkLabel(rows_holder, text="Nenhum driver correspondente ao filtro.", font=ui_font(12), text_color=pal.text_muted).pack(pady=12)
            return
        for d in filtered[:50]:
            r = ctk.CTkFrame(rows_holder, fg_color=pal.card_alt, corner_radius=6, border_width=1, border_color=pal.border)
            r.pack(fill="x", pady=3)
            ctk.CTkLabel(
                r,
                text=f"{d['Dispositivo']}  [{d['Classe']}]",
                font=ui_font(11, "bold"),
                text_color=pal.text,
                anchor="w",
            ).pack(fill="x", padx=10, pady=(5, 1))
            ctk.CTkLabel(
                r,
                text=f"Fabricante: {d['Fabricante']}  |  Versão: {d['Versão']}  |  Data: {d['Data']}",
                font=ui_font(10),
                text_color=pal.text_muted,
                anchor="w",
            ).pack(fill="x", padx=10, pady=(0, 5))

    filter_var.trace_add("write", render_rows)
    render_rows()


def render_processes_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal

    def actions(box: ctk.CTkFrame) -> None:
        ctk.CTkButton(
            box,
            text="Atualizar Processos",
            height=34,
            corner_radius=6,
            fg_color=pal.primary,
            hover_color=pal.secondary,
            text_color="#0F172A",
            font=ui_font(12, "bold"),
            command=app._load_processes_async,
        ).pack(side="left")

    add_section_header(
        parent,
        pal,
        "Processos e Desempenho",
        "Principais processos ativos ordenados por consumo de memória RAM.",
        right_actions=actions,
    )

    procs = app.processes_cache
    if procs is None:
        app._load_processes_async()
        card = create_card(parent, pal, "Carregando processos...")
        card.pack(fill="x")
        ctk.CTkLabel(card, text="Lendo processos ativos do Windows...", font=ui_font(12), text_color=pal.text_muted).pack(padx=16, pady=16)
        return

    card = create_card(parent, pal, f"Top {len(procs)} Processos por Memória")
    card.pack(fill="x")
    for p in procs:
        r = ctk.CTkFrame(card, fg_color=pal.card_alt, corner_radius=6, border_width=1, border_color=pal.border)
        r.pack(fill="x", padx=14, pady=3)
        ctk.CTkLabel(
            r,
            text=f"{p['nome']} (PID {p['pid']})",
            font=ui_font(12, "bold"),
            text_color=pal.text,
            anchor="w",
        ).pack(side="left", padx=12, pady=7)
        ctk.CTkLabel(
            r,
            text=f"RAM: {p['ram_mb']:.1f} MB   |   CPU: {p['cpu']:.1f}%   |   {p['status']}",
            font=ui_font(11),
            text_color=pal.primary,
            anchor="e",
        ).pack(side="right", padx=12, pady=7)
    ctk.CTkFrame(card, fg_color="transparent", height=8).pack()
