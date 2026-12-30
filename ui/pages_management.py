"""
ui/pages_management.py - Páginas de Gestão: Inventário, Histórico de Diagnósticos e Relatórios.
"""

from __future__ import annotations

import os
from typing import Any

import customtkinter as ctk

from hardware import HardwareSpecs
from inventory import load_schedule_config
from licensing import has_feature
from theme import ui_font
from ui.components import add_kv_row, add_section_header, create_card, show_upgrade_dialog


def render_inventory_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    cfg = load_schedule_config()
    can_multi = has_feature("inventory_multi_client")
    can_sched = has_feature("daily_schedule")

    add_section_header(
        parent,
        pal,
        "Inventário de Equipamentos",
        "Registro multi-cliente, coleta silenciosa e agendamento diário no Windows.",
    )

    # Identificação do Cliente / Técnico
    meta_card = create_card(parent, pal, "Identificação do Cliente e Observações Técnicas", badge="Multi-Cliente" if can_multi else "PRO / BIZ")
    meta_card.pack(fill="x", pady=(0, 10))

    meta_grid = ctk.CTkFrame(meta_card, fg_color="transparent")
    meta_grid.pack(fill="x", padx=16, pady=(4, 8))
    meta_grid.grid_columnconfigure(0, weight=1)
    meta_grid.grid_columnconfigure(1, weight=1)

    app.inv_vars = {
        "empresa": ctk.StringVar(value=cfg.get("empresa", "")),
        "setor": ctk.StringVar(value=cfg.get("setor", "")),
        "responsavel": ctk.StringVar(value=cfg.get("responsavel", "")),
        "obs": ctk.StringVar(value=cfg.get("observacoes", "")),
        "pasta": ctk.StringVar(value=cfg.get("pasta", "")),
        "hora": ctk.StringVar(value=cfg.get("hora", "09:00")),
        "retencao": ctk.StringVar(value=str(cfg.get("retencao_dias", 30))),
    }

    fields = [
        ("Empresa / Cliente:", "empresa", "Ex.: Cliente ABC Ltda"),
        ("Setor / Unidade:", "setor", "Ex.: Financeiro"),
        ("Responsável / Usuário:", "responsavel", "Ex.: Maria Silva"),
        ("Observações Técnicas:", "obs", "Ex.: Troca de SSD prevista"),
    ]
    for idx, (lbl, key, ph) in enumerate(fields):
        r, c = divmod(idx, 2)
        f = ctk.CTkFrame(meta_grid, fg_color="transparent")
        f.grid(row=r, column=c, sticky="ew", padx=(0 if c == 0 else 8, 0), pady=4)
        ctk.CTkLabel(f, text=lbl, font=ui_font(11, "bold"), text_color=pal.text_muted, anchor="w").pack(anchor="w")
        ctk.CTkEntry(
            f,
            textvariable=app.inv_vars[key],
            placeholder_text=ph,
            fg_color=pal.card_alt,
            border_color=pal.border,
            text_color=pal.text,
        ).pack(fill="x", pady=(2, 0))

    # Pasta de saída + Ações imediatas
    dir_card = create_card(parent, pal, "Armazenamento e Coleta Imediata")
    dir_card.pack(fill="x", pady=(0, 10))
    dir_row = ctk.CTkFrame(dir_card, fg_color="transparent")
    dir_row.pack(fill="x", padx=16, pady=(4, 10))
    ctk.CTkEntry(
        dir_row,
        textvariable=app.inv_vars["pasta"],
        fg_color=pal.card_alt,
        border_color=pal.border,
        text_color=pal.text,
    ).pack(side="left", fill="x", expand=True, padx=(0, 8))
    ctk.CTkButton(
        dir_row,
        text="Escolher Pasta",
        width=130,
        fg_color=pal.card_alt,
        hover_color=pal.nav_hover,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=app._choose_inventory_dir,
    ).pack(side="right")

    btn_row = ctk.CTkFrame(dir_card, fg_color="transparent")
    btn_row.pack(fill="x", padx=16, pady=(0, 12))
    ctk.CTkButton(
        btn_row,
        text="Registrar Coleta Agora",
        fg_color=pal.primary,
        hover_color=pal.secondary,
        text_color="#0F172A",
        font=ui_font(12, "bold"),
        command=lambda: app._run_inventory_now() if can_multi else show_upgrade_dialog(app, "Inventário Multi-Cliente", lambda: app._select_section("preferences")),
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        btn_row,
        text="Consolidar Excel do Parque",
        fg_color=pal.card_alt,
        hover_color=pal.nav_hover,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=lambda: app._consolidate_to_excel() if can_multi else show_upgrade_dialog(app, "Consolidador Excel de Parque", lambda: app._select_section("preferences")),
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        btn_row,
        text="Abrir Pasta",
        fg_color=pal.card_alt,
        hover_color=pal.nav_hover,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=app._open_inventory_folder,
    ).pack(side="left")

    # Agendamento Diário
    sched_card = create_card(parent, pal, "Coleta Automática Diária (Agendador do Windows)", badge="Business" if can_sched else "Bloqueado")
    sched_card.pack(fill="x", pady=(0, 10))
    sched_row = ctk.CTkFrame(sched_card, fg_color="transparent")
    sched_row.pack(fill="x", padx=16, pady=(4, 12))
    ctk.CTkLabel(sched_row, text="Horário (HH:MM):", font=ui_font(12), text_color=pal.text_muted).pack(side="left", padx=(0, 6))
    ctk.CTkEntry(sched_row, textvariable=app.inv_vars["hora"], width=80, fg_color=pal.card_alt, border_color=pal.border, text_color=pal.text).pack(side="left", padx=(0, 14))
    ctk.CTkLabel(sched_row, text="Retenção (dias):", font=ui_font(12), text_color=pal.text_muted).pack(side="left", padx=(0, 6))
    ctk.CTkEntry(sched_row, textvariable=app.inv_vars["retencao"], width=65, fg_color=pal.card_alt, border_color=pal.border, text_color=pal.text).pack(side="left", padx=(0, 14))
    ctk.CTkButton(
        sched_row,
        text="Ativar Agendamento",
        fg_color=pal.success,
        text_color="#FFFFFF",
        font=ui_font(12, "bold"),
        command=lambda: app._enable_daily_schedule() if can_sched else show_upgrade_dialog(app, "Agendamento Diário", lambda: app._select_section("preferences")),
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        sched_row,
        text="Desativar",
        fg_color=pal.card_alt,
        border_width=1,
        border_color=pal.border,
        text_color=pal.danger,
        command=app._disable_daily_schedule,
    ).pack(side="left")


def render_history_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    records = app.history_store.load_all()

    def actions(box: ctk.CTkFrame) -> None:
        if records:
            ctk.CTkButton(
                box,
                text="Limpar Histórico",
                height=32,
                fg_color=pal.card,
                border_width=1,
                border_color=pal.danger,
                text_color=pal.danger,
                command=app._clear_diagnostic_history,
            ).pack(side="left")

    add_section_header(
        parent,
        pal,
        "Histórico de Diagnósticos",
        "Consulte execuções anteriores e identifique alterações de hardware ao longo do tempo.",
        right_actions=actions,
    )

    if not records:
        empty = create_card(parent, pal, "Nenhum diagnóstico salvo")
        empty.pack(fill="x")
        ctk.CTkLabel(
            empty,
            text="Acesse a aba 'Diagnóstico' e clique em 'Salvar no Histórico' para registrar o estado atual do equipamento.",
            font=ui_font(12),
            text_color=pal.text_muted,
            wraplength=700,
        ).pack(padx=16, pady=18)
        return

    for idx, rec in enumerate(records[:20]):
        title = f"{rec.get('timestamp', '')} — {rec.get('hostname', 'PC')} ({rec.get('cliente', 'Geral')})"
        badge = f"{rec.get('criticos', 0)} Crít. | {rec.get('atencao', 0)} Aten."
        card = create_card(parent, pal, title, badge=badge, badge_color=pal.danger if rec.get("criticos", 0) > 0 else pal.primary)
        card.pack(fill="x", pady=(0, 8))
        add_kv_row(card, pal, "Hardware:", f"{rec.get('cpu', '')}  |  RAM: {rec.get('ram', '')}  |  SO: {rec.get('so', '')}")
        add_kv_row(card, pal, "Discos:", ", ".join(rec.get("discos") or ["N/D"]))
        if rec.get("observacoes"):
            add_kv_row(card, pal, "Observações:", rec["observacoes"], value_color=pal.secondary)

        # Comparação com o registro imediatamente anterior do mesmo hostname
        prev = next((r for r in records[idx + 1:] if r.get("hostname") == rec.get("hostname")), None)
        if prev:
            diffs: list[str] = []
            if prev.get("ram") != rec.get("ram"):
                diffs.append(f"RAM alterada: {prev.get('ram')} -> {rec.get('ram')}")
            if prev.get("cpu") != rec.get("cpu"):
                diffs.append(f"CPU alterada: {prev.get('cpu')} -> {rec.get('cpu')}")
            if prev.get("discos") != rec.get("discos"):
                diffs.append("Armazenamento alterado desde a coleta anterior")
            if prev.get("so") != rec.get("so"):
                diffs.append(f"SO alterado: {prev.get('so')} -> {rec.get('so')}")
            diff_text = " | ".join(diffs) if diffs else "Sem alterações de componentes em relação ao registro anterior."
            add_kv_row(card, pal, "Comparativo:", diff_text, value_color=pal.warning if diffs else pal.text_muted)
        ctk.CTkFrame(card, fg_color="transparent", height=6).pack()


def render_reports_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    can_pdf = has_feature("pdf_reports")
    can_csv = has_feature("csv_excel_export")

    add_section_header(
        parent,
        pal,
        "Relatórios Profissionais",
        "Exporte laudos técnicos completos para envio a clientes por WhatsApp ou e-mail.",
    )

    pdf_card = create_card(parent, pal, "Relatório Comercial em PDF (Ramaju Spec)", badge="Disponível" if can_pdf else "PRO")
    pdf_card.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(
        pdf_card,
        text="Inclui resumo executivo, indicadores de desempenho, achados de diagnóstico, recomendações e especificações completas.",
        font=ui_font(12),
        text_color=pal.text_muted,
        wraplength=740,
        justify="left",
    ).pack(anchor="w", padx=16, pady=(2, 10))
    ctk.CTkButton(
        pdf_card,
        text="Gerar Relatório PDF",
        fg_color=pal.primary,
        hover_color=pal.secondary,
        text_color="#0F172A",
        font=ui_font(12, "bold"),
        command=app._export_pdf,
    ).pack(anchor="w", padx=16, pady=(0, 14))

    exp_card = create_card(parent, pal, "Planilhas, Texto e Compartilhamento Rápido")
    exp_card.pack(fill="x", pady=(0, 10))
    row = ctk.CTkFrame(exp_card, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=(4, 14))
    ctk.CTkButton(
        row,
        text="Exportar CSV",
        fg_color=pal.card_alt,
        hover_color=pal.nav_hover,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=lambda: app._export_csv() if can_csv else show_upgrade_dialog(app, "Exportação CSV", lambda: app._select_section("preferences")),
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        row,
        text="Exportar Excel (.xlsx)",
        fg_color=pal.card_alt,
        hover_color=pal.nav_hover,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=lambda: app._export_excel() if can_csv else show_upgrade_dialog(app, "Exportação Excel", lambda: app._select_section("preferences")),
    ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        row,
        text="Exportar TXT",
        fg_color=pal.card_alt,
        hover_color=pal.nav_hover,
        border_width=1,
        border_color=pal.border,
        text_color=pal.text,
        command=app._export_txt,
    ).pack(side="left", padx=(0, 8))
    wa_btn = ctk.CTkButton(
        row,
        text="Copiar p/ WhatsApp",
        fg_color=pal.success,
        text_color="#FFFFFF",
        font=ui_font(12, "bold"),
        command=app._copy_whatsapp,
    )
    wa_btn.pack(side="left")
    app.live_widgets["reports_wa_btn"] = wa_btn
