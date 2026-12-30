"""
ui/pages_primary.py - Páginas principais: Visão Geral, Diagnóstico e Monitoramento.
"""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from diagnostics import (
    STATUS_ATENCAO,
    STATUS_CRITICO,
    STATUS_INDISPONIVEL,
    STATUS_NORMAL,
    run_guided_diagnostics,
    summarize_component_health,
)
from hardware import HardwareSpecs
from ui.components import (
    LineChartCanvas,
    add_alert_banner,
    add_kv_row,
    add_section_header,
    create_card,
    status_color,
)
from theme import ui_font


def _parse_pct(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val or "").replace("%", "").replace(",", ".").strip())
    except Exception:
        return 0.0


def render_overview_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal

    def actions(box: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            box,
            text=f"Última atualização: {specs.coletado_em or 'Agora'}",
            font=ui_font(11),
            text_color=pal.text_muted,
        ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            box,
            text="Atualizar Dados",
            height=34,
            corner_radius=6,
            fg_color=pal.card,
            hover_color=pal.nav_hover,
            border_width=1,
            border_color=pal.border,
            text_color=pal.text,
            font=ui_font(12, "bold"),
            command=app._start_hardware_scan,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            box,
            text="Gerar Relatório",
            height=34,
            corner_radius=6,
            fg_color=pal.primary,
            hover_color=pal.secondary,
            text_color="#0F172A",
            font=ui_font(12, "bold"),
            command=app._export_pdf,
        ).pack(side="left")

    add_section_header(
        parent,
        pal,
        "Visão Geral",
        "Resumo do equipamento e indicadores de desempenho.",
        right_actions=actions,
    )

    # Área de Alertas Inteligentes (baseados nos dados reais)
    alerts_rendered = 0
    if app.prefs.notify_alerts:
        if app.prefs.notify_reboot and specs.reinicializacao.get("recomendado"):
            add_alert_banner(
                parent,
                pal,
                specs.reinicializacao.get("nivel", "atenção"),
                specs.reinicializacao.get("badge", "Reinicialização recomendada"),
                specs.reinicializacao.get("mensagem", ""),
            )
            alerts_rendered += 1

        cpu_temp_c = specs.cpu.get("Temperatura C")
        if app.prefs.notify_temp and isinstance(cpu_temp_c, (int, float)) and cpu_temp_c >= 78.0:
            lvl = "crítico" if cpu_temp_c >= 90.0 else "atenção"
            add_alert_banner(
                parent,
                pal,
                lvl,
                f"Temperatura da CPU elevada ({cpu_temp_c:.1f} °C)",
                "Recomenda-se verificar ventilação, poeira no cooler e pasta térmica.",
            )
            alerts_rendered += 1

        if app.prefs.notify_storage:
            for p in specs.particoes:
                pct = _parse_pct(p.get("Percentual", 0))
                if pct >= 85.0:
                    lvl = "crítico" if pct >= 92.0 else "atenção"
                    add_alert_banner(
                        parent,
                        pal,
                        lvl,
                        f"Armazenamento com pouco espaço em {p.get('Dispositivo', '')} ({pct:.0f}%)",
                        f"Restam apenas {p.get('Livre', 'N/A')} livres de {p.get('Total', 'N/A')}.",
                    )
                    alerts_rendered += 1

        bat = specs.equipamento.get("Bateria") if isinstance(specs.equipamento.get("Bateria"), dict) else {}
        if app.prefs.notify_battery and specs.equipamento.get("É Notebook") and bat.get("presente"):
            wear = bat.get("desgaste_percent")
            if isinstance(wear, (int, float)) and wear >= 25.0:
                lvl = "crítico" if wear >= 45.0 else "atenção"
                add_alert_banner(
                    parent,
                    pal,
                    lvl,
                    f"Saúde da bateria reduzida ({wear:.1f}% de desgaste)",
                    f"Capacidade remanescente reduzida ({bat.get('saude_texto', '')}).",
                )
                alerts_rendered += 1

        if specs.suporte_so.get("eh_win10") or specs.suporte_so.get("nivel") in ("warn", "err"):
            add_alert_banner(
                parent,
                pal,
                "atenção",
                specs.suporte_so.get("badge", "Alerta de suporte do Sistema Operacional"),
                specs.suporte_so.get("mensagem", ""),
            )
            alerts_rendered += 1

    if alerts_rendered > 0:
        ctk.CTkFrame(parent, fg_color="transparent", height=6).pack()

    # 4 Cards principais de monitoramento (2x2)
    grid = ctk.CTkFrame(parent, fg_color="transparent")
    grid.pack(fill="x", pady=(0, 10))
    grid.grid_columnconfigure(0, weight=1, uniform="m4")
    grid.grid_columnconfigure(1, weight=1, uniform="m4")

    # 1. CPU Card
    cpu_card = create_card(grid, pal, "Processador (CPU)", badge=specs.cpu.get("Uso Atual", "0%"))
    cpu_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 10))
    cpu_pct = _parse_pct(specs.cpu.get("Uso Atual", 0))
    cpu_pb = ctk.CTkProgressBar(cpu_card, height=8, progress_color=pal.primary, fg_color=pal.progress_track)
    cpu_pb.set(max(0.0, min(1.0, cpu_pct / 100.0)))
    cpu_pb.pack(fill="x", padx=16, pady=(2, 8))
    cpu_val_lbl = ctk.CTkLabel(
        cpu_card,
        text=f"{specs.cpu.get('Modelo', 'N/D')}\nFreq: {specs.cpu.get('Frequência Atual', 'N/A')}  |  Temp: {specs.cpu.get('Temperatura', 'N/D')}",
        font=ui_font(11),
        text_color=pal.text_muted,
        anchor="w",
        justify="left",
        wraplength=360,
    )
    cpu_val_lbl.pack(fill="x", padx=16, pady=(0, 12))
    app.live_widgets["ov_cpu_pb"] = cpu_pb
    app.live_widgets["ov_cpu_lbl"] = cpu_val_lbl

    # 2. RAM Card
    ram_pct = _parse_pct(specs.ram.get("Percentual", 0))
    ram_card = create_card(grid, pal, "Memória RAM", badge=f"{ram_pct:.0f}%")
    ram_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 10))
    ram_pb = ctk.CTkProgressBar(ram_card, height=8, progress_color=pal.secondary, fg_color=pal.progress_track)
    ram_pb.set(max(0.0, min(1.0, ram_pct / 100.0)))
    ram_pb.pack(fill="x", padx=16, pady=(2, 8))
    ram_lbl = ctk.CTkLabel(
        ram_card,
        text=f"Em uso: {specs.ram.get('Em Uso', 'N/A')} de {specs.ram.get('Total Instalado', 'N/A')}\nDisponível: {specs.ram.get('Disponível', 'N/A')}  |  {specs.ram_perfil.get('Resumo Curto', '')}",
        font=ui_font(11),
        text_color=pal.text_muted,
        anchor="w",
        justify="left",
        wraplength=360,
    )
    ram_lbl.pack(fill="x", padx=16, pady=(0, 12))
    app.live_widgets["ov_ram_pb"] = ram_pb
    app.live_widgets["ov_ram_lbl"] = ram_lbl

    # 3. GPU Card
    gpu0 = specs.gpus[0] if specs.gpus else {}
    gpu_card = create_card(grid, pal, "Placa de Vídeo (GPU)", badge=gpu0.get("VRAM Dedicada", "N/D"))
    gpu_card.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
    ctk.CTkLabel(
        gpu_card,
        text=f"{gpu0.get('Modelo', 'Nenhuma GPU dedicada/integrada listada')}\nDriver: {gpu0.get('Versão do Driver', 'N/D')}  |  Uso/Temp: Indisponível via WMI",
        font=ui_font(11),
        text_color=pal.text_muted,
        anchor="w",
        justify="left",
        wraplength=360,
    ).pack(fill="x", padx=16, pady=(2, 12))

    # 4. Armazenamento Card
    part0 = specs.particoes[0] if specs.particoes else {}
    disk0 = specs.discos_fisicos[0] if specs.discos_fisicos else {}
    disk_pct = _parse_pct(part0.get("Percentual", 0))
    disk_card = create_card(
        grid,
        pal,
        "Armazenamento Principal",
        badge=disk0.get("Saúde", "OK"),
        badge_color=status_color(disk0.get("Saúde", "ok"), pal),
    )
    disk_card.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
    disk_pb = ctk.CTkProgressBar(disk_card, height=8, progress_color=pal.success if disk_pct < 82 else pal.warning, fg_color=pal.progress_track)
    disk_pb.set(max(0.0, min(1.0, disk_pct / 100.0)))
    disk_pb.pack(fill="x", padx=16, pady=(2, 8))
    ctk.CTkLabel(
        disk_card,
        text=f"{disk0.get('Modelo', 'Disco')} ({disk0.get('Tipo Disco', 'Disco')})\nPartição {part0.get('Dispositivo', '')}: {part0.get('Usado', 'N/A')} usados / {part0.get('Livre', 'N/A')} livres ({disk_pct:.0f}%)",
        font=ui_font(11),
        text_color=pal.text_muted,
        anchor="w",
        justify="left",
        wraplength=360,
    ).pack(fill="x", padx=16, pady=(0, 12))

    # Identificação do Equipamento
    eq = specs.equipamento
    id_card = create_card(parent, pal, "Identificação do Equipamento", badge=eq.get("Tipo", "PC"))
    id_card.pack(fill="x", pady=(0, 10))
    add_kv_row(id_card, pal, "Fabricante / Modelo:", f"{eq.get('Fabricante', 'N/D')} — {eq.get('Modelo', 'N/D')}")
    add_kv_row(id_card, pal, "Processador:", specs.cpu.get("Modelo", "N/D"))
    add_kv_row(id_card, pal, "Memória Instalada:", f"{specs.ram.get('Total Instalado', 'N/D')} ({specs.ram_perfil.get('Resumo Curto', '')})")
    add_kv_row(id_card, pal, "Placa de Vídeo:", gpu0.get("Modelo", "N/D"))
    add_kv_row(id_card, pal, "Placa-mãe:", f"{specs.placa_mae.get('Fabricante', '')} {specs.placa_mae.get('Modelo', 'N/D')}".strip())
    add_kv_row(id_card, pal, "Sistema Operacional:", f"{specs.sistema.get('Sistema Operacional', 'Windows')} ({specs.sistema.get('Versão / Build', '')})")
    add_kv_row(id_card, pal, "Armazenamento Principal:", f"{disk0.get('Modelo', 'N/D')} — {disk0.get('Tamanho', '')}".strip(" —"))
    uptime_lbl = add_kv_row(id_card, pal, "Tempo Ligado:", specs.sistema.get("Tempo Ligado (Uptime)", "N/D"))
    app.live_widgets["ov_uptime"] = uptime_lbl
    bat = eq.get("Bateria") if isinstance(eq.get("Bateria"), dict) else {}
    if eq.get("É Notebook") and bat.get("presente"):
        add_kv_row(id_card, pal, "Bateria:", f"Carga {bat.get('percent', 'N/D')}% • {bat.get('saude_texto', 'N/D')}")
    ctk.CTkFrame(id_card, fg_color="transparent", height=8).pack()

    # Saúde do Equipamento (6 indicadores individuais com critérios)
    health_card = create_card(parent, pal, "Saúde do Equipamento", badge="Critérios Transparentes", badge_color=pal.card_alt)
    health_card.pack(fill="x", pady=(0, 10))
    for item in summarize_component_health(specs):
        row = ctk.CTkFrame(health_card, fg_color=pal.card_alt, corner_radius=6, border_width=1, border_color=pal.border)
        row.pack(fill="x", padx=16, pady=4)
        top = ctk.CTkFrame(row, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(7, 2))
        ctk.CTkLabel(top, text=item.componente, font=ui_font(12, "bold"), text_color=pal.text).pack(side="left")
        st_c = status_color(item.status, pal)
        ctk.CTkLabel(
            top,
            text=f"  {item.status}  ",
            font=ui_font(10, "bold"),
            text_color="#FFFFFF",
            fg_color=st_c,
            corner_radius=4,
            height=20,
        ).pack(side="right")
        ctk.CTkLabel(
            row,
            text=f"{item.resumo}  —  {item.criterio}",
            font=ui_font(11),
            text_color=pal.text_muted,
            anchor="w",
            wraplength=740,
            justify="left",
        ).pack(fill="x", padx=12, pady=(0, 7))
    ctk.CTkFrame(health_card, fg_color="transparent", height=8).pack()


def render_diagnostics_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    findings = app.last_findings if app.last_findings is not None else run_guided_diagnostics(specs)

    def actions(box: ctk.CTkFrame) -> None:
        ctk.CTkButton(
            box,
            text="Iniciar Diagnóstico Guiado",
            height=34,
            corner_radius=6,
            fg_color=pal.primary,
            hover_color=pal.secondary,
            text_color="#0F172A",
            font=ui_font(12, "bold"),
            command=app._run_guided_diagnostic_action,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            box,
            text="Salvar no Histórico",
            height=34,
            corner_radius=6,
            fg_color=pal.card,
            hover_color=pal.nav_hover,
            border_width=1,
            border_color=pal.border,
            text_color=pal.text,
            font=ui_font(12, "bold"),
            command=lambda: app._save_diagnostic_to_history(findings),
        ).pack(side="left")

    add_section_header(
        parent,
        pal,
        "Diagnóstico Inteligente",
        "Verificações objetivas baseadas em evidências reais de hardware e sistema.",
        right_actions=actions,
    )

    # Contadores por criticidade
    counts = {
        STATUS_NORMAL: sum(1 for f in findings if f.status == STATUS_NORMAL),
        STATUS_ATENCAO: sum(1 for f in findings if f.status == STATUS_ATENCAO),
        STATUS_CRITICO: sum(1 for f in findings if f.status == STATUS_CRITICO),
        STATUS_INDISPONIVEL: sum(1 for f in findings if f.status == STATUS_INDISPONIVEL),
    }
    summary_row = ctk.CTkFrame(parent, fg_color="transparent")
    summary_row.pack(fill="x", pady=(0, 12))
    for idx, (label, cnt) in enumerate(counts.items()):
        summary_row.grid_columnconfigure(idx, weight=1, uniform="diag_cnt")
        c = status_color(label, pal)
        box = ctk.CTkFrame(summary_row, fg_color=pal.card, corner_radius=8, border_width=1, border_color=c)
        box.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0))
        ctk.CTkLabel(box, text=str(cnt), font=ui_font(22, "bold"), text_color=c).pack(pady=(10, 0))
        ctk.CTkLabel(box, text=label, font=ui_font(11), text_color=pal.text_muted).pack(pady=(0, 10))

    # Lista de achados
    for f in findings:
        c = status_color(f.status, pal)
        card = create_card(parent, pal, f"{f.componente} — {f.descricao}", badge=f.status, badge_color=c)
        card.pack(fill="x", pady=(0, 8))
        add_kv_row(card, pal, "Evidência encontrada:", f.evidencia)
        add_kv_row(card, pal, "Impacto potencial:", f.impacto)
        add_kv_row(card, pal, "Recomendação:", f.recomendacao, value_color=pal.primary)
        add_kv_row(card, pal, "Identificado em:", f.identificado_em)
        ctk.CTkFrame(card, fg_color="transparent", height=6).pack()

    # Recomendações de Upgrade
    if specs.sugestoes_upgrade:
        up_card = create_card(parent, pal, "Sugestões de Melhoria e Upgrade")
        up_card.pack(fill="x", pady=(6, 10))
        for sug in specs.sugestoes_upgrade:
            add_kv_row(
                up_card,
                pal,
                f"[{sug.get('prioridade', 'INFO')}] {sug.get('titulo', '')}:",
                sug.get("descricao", ""),
            )
        ctk.CTkFrame(up_card, fg_color="transparent", height=6).pack()


def render_monitoring_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal

    def actions(box: ctk.CTkFrame) -> None:
        win_var = ctk.StringVar(value=f"{app.monitor_window_sec // 60} min")
        ctk.CTkSegmentedButton(
            box,
            values=["1 min", "5 min", "15 min"],
            variable=win_var,
            command=app._on_monitor_window_change,
            selected_color=pal.primary,
            selected_hover_color=pal.secondary,
            text_color=pal.text,
        ).pack(side="left", padx=(0, 10))
        auto_btn = ctk.CTkButton(
            box,
            text="Pausar Auto" if app.monitoring_enabled else "Retomar Auto",
            height=32,
            corner_radius=6,
            fg_color=pal.card,
            hover_color=pal.nav_hover,
            border_width=1,
            border_color=pal.border,
            text_color=pal.text,
            command=app._toggle_monitoring,
        )
        auto_btn.pack(side="left")

    add_section_header(
        parent,
        pal,
        "Monitoramento em Tempo Real",
        f"Histórico da sessão ({app.monitor_store.count} amostras coletadas a cada {app.prefs.refresh_interval_sec}s).",
        right_actions=actions,
    )

    grid = ctk.CTkFrame(parent, fg_color="transparent")
    grid.pack(fill="x")
    grid.grid_columnconfigure(0, weight=1, uniform="mon2")
    grid.grid_columnconfigure(1, weight=1, uniform="mon2")

    cpu_chart = LineChartCanvas(grid, pal, "Uso da CPU (%)", "%", 100.0, pal.primary)
    cpu_chart.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 10))

    ram_chart = LineChartCanvas(grid, pal, "Uso da Memória RAM (%)", "%", 100.0, pal.secondary)
    ram_chart.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 10))

    temp_chart = LineChartCanvas(grid, pal, "Temperatura da CPU (°C)", "°C", 100.0, pal.warning)
    temp_chart.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 10))

    disk_chart = LineChartCanvas(grid, pal, "Atividade dos Discos (MB/s)", "MB/s", 50.0, pal.success)
    disk_chart.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 10))

    gpu_chart = LineChartCanvas(grid, pal, "Uso / Temperatura da GPU", "%", 100.0, pal.text_muted)
    gpu_chart.grid(row=2, column=0, columnspan=2, sticky="nsew")

    app.live_widgets["mon_charts"] = {
        "cpu": cpu_chart,
        "ram": ram_chart,
        "temp": temp_chart,
        "disk": disk_chart,
        "gpu": gpu_chart,
    }
    app._refresh_monitor_charts()
