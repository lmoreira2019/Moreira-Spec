"""
ui/pages_hardware.py - Páginas individuais de Hardware: CPU, RAM, GPU, Placa-mãe e Armazenamento.
"""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from hardware import HardwareSpecs
from theme import ui_font
from ui.components import add_kv_row, add_section_header, create_card, status_color


def _parse_pct(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val or "").replace("%", "").replace(",", ".").strip())
    except Exception:
        return 0.0


def render_cpu_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    add_section_header(parent, pal, "Processador (CPU)", "Especificações detalhadas, geração, núcleos, cache e utilização.")

    use_card = create_card(parent, pal, "Utilização e Temperatura em Tempo Real", badge=specs.cpu.get("Uso Atual", "0%"))
    use_card.pack(fill="x", pady=(0, 10))
    cpu_pct = _parse_pct(specs.cpu.get("Uso Atual", 0))
    pb = ctk.CTkProgressBar(use_card, height=10, progress_color=pal.primary, fg_color=pal.progress_track)
    pb.set(max(0.0, min(1.0, cpu_pct / 100.0)))
    pb.pack(fill="x", padx=16, pady=(4, 8))
    app.live_widgets["cpu_pb"] = pb
    freq_lbl = add_kv_row(use_card, pal, "Frequência Atual:", specs.cpu.get("Frequência Atual", "N/A"))
    app.live_widgets["cpu_freq"] = freq_lbl
    add_kv_row(use_card, pal, "Temperatura:", specs.cpu.get("Temperatura", "Indisponível"))
    ctk.CTkFrame(use_card, fg_color="transparent", height=6).pack()

    spec_card = create_card(parent, pal, "Arquitetura e Especificações", badge=specs.cpu.get("Geração", "CPU"))
    spec_card.pack(fill="x", pady=(0, 10))
    for key in (
        "Fabricante", "Modelo", "Geração", "Arquitetura",
        "Núcleos Físicos", "Threads (Lógicos)", "Frequência Máxima",
        "Socket", "Cache L2 / L3", "Compatível Windows 11",
    ):
        if key in specs.cpu:
            add_kv_row(spec_card, pal, f"{key}:", specs.cpu[key])
    ctk.CTkFrame(spec_card, fg_color="transparent", height=6).pack()


def render_ram_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    p = specs.ram_perfil
    add_section_header(parent, pal, "Memória RAM", "Capacidade, perfil DDR, slots ocupados/disponíveis e módulos físicos.")

    ram_pct = _parse_pct(specs.ram.get("Percentual", 0))
    use_card = create_card(parent, pal, "Consumo de Memória", badge=f"{ram_pct:.1f}%")
    use_card.pack(fill="x", pady=(0, 10))
    pb = ctk.CTkProgressBar(use_card, height=10, progress_color=pal.secondary, fg_color=pal.progress_track)
    pb.set(max(0.0, min(1.0, ram_pct / 100.0)))
    pb.pack(fill="x", padx=16, pady=(4, 8))
    app.live_widgets["ram_pb"] = pb
    app.live_widgets["ram_used"] = add_kv_row(use_card, pal, "Em Uso:", specs.ram.get("Em Uso", "N/A"))
    app.live_widgets["ram_avail"] = add_kv_row(use_card, pal, "Disponível:", specs.ram.get("Disponível", "N/A"))
    add_kv_row(use_card, pal, "Capacidade Total:", specs.ram.get("Total Instalado", "N/A"))
    ctk.CTkFrame(use_card, fg_color="transparent", height=6).pack()

    prof_card = create_card(parent, pal, "Perfil de Memória e Slots", badge=p.get("Tipo Principal", "RAM"))
    prof_card.pack(fill="x", pady=(0, 10))
    for key in (
        "Tipo Principal", "Velocidade Atual", "Velocidade Nominal",
        "Canal", "Formato", "Slots Totais", "Slots Ocupados", "Slots Livres", "Capacidade Máxima",
    ):
        if key in p:
            add_kv_row(prof_card, pal, f"{key}:", p[key])
    if p.get("Alerta Frequência"):
        add_kv_row(prof_card, pal, "Observação:", p["Alerta Frequência"], value_color=pal.warning)
    ctk.CTkFrame(prof_card, fg_color="transparent", height=6).pack()

    mod_card = create_card(parent, pal, f"Módulos Instalados ({len(specs.ram_modulos)})")
    mod_card.pack(fill="x", pady=(0, 10))
    if not specs.ram_modulos:
        add_kv_row(mod_card, pal, "Módulos:", "Detalhes físicos não expostos pelo SMBIOS/WMI.")
    else:
        for idx, mod in enumerate(specs.ram_modulos, start=1):
            sub = ctk.CTkFrame(mod_card, fg_color=pal.card_alt, corner_radius=6, border_width=1, border_color=pal.border)
            sub.pack(fill="x", padx=16, pady=4)
            ctk.CTkLabel(
                sub,
                text=f"Slot {idx}: {mod.get('Slot', 'DIMM')} — {mod.get('Capacidade', 'N/A')} ({mod.get('Tipo', '')} {mod.get('Velocidade', '')})",
                font=ui_font(12, "bold"),
                text_color=pal.text,
                anchor="w",
            ).pack(fill="x", padx=12, pady=(6, 2))
            ctk.CTkLabel(
                sub,
                text=f"Fabricante: {mod.get('Fabricante', 'N/D')}  |  Part Number: {mod.get('Part Number', 'N/D')}",
                font=ui_font(11),
                text_color=pal.text_muted,
                anchor="w",
            ).pack(fill="x", padx=12, pady=(0, 6))
    ctk.CTkFrame(mod_card, fg_color="transparent", height=6).pack()


def render_gpu_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    add_section_header(parent, pal, "Placa de Vídeo (GPU)", "Adaptadores gráficos, memória dedicada, driver e resolução.")

    if not specs.gpus:
        c = create_card(parent, pal, "Adaptadores Gráficos")
        c.pack(fill="x")
        add_kv_row(c, pal, "Status:", "Nenhuma GPU detectada via WMI.")
        return

    for idx, gpu in enumerate(specs.gpus, start=1):
        card = create_card(parent, pal, f"GPU #{idx} — {gpu.get('Modelo', 'Adaptador Gráfico')}", badge=gpu.get("VRAM Dedicada", "N/D"))
        card.pack(fill="x", pady=(0, 10))
        add_kv_row(card, pal, "Modelo:", gpu.get("Modelo", "N/D"))
        add_kv_row(card, pal, "VRAM Dedicada:", gpu.get("VRAM Dedicada", "N/D"))
        add_kv_row(card, pal, "Versão do Driver:", gpu.get("Versão do Driver", "N/D"))
        add_kv_row(card, pal, "Data do Driver:", gpu.get("Data do Driver", "N/D"))
        add_kv_row(card, pal, "Resolução Atual:", gpu.get("Resolução Atual", "N/D"))
        add_kv_row(card, pal, "Uso / Temperatura GPU:", "Não exposto via WMI padrão neste adaptador", value_color=pal.text_muted)
        ctk.CTkFrame(card, fg_color="transparent", height=6).pack()


def render_motherboard_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    add_section_header(parent, pal, "Placa-mãe e BIOS", "Identificação da placa-mãe, chipset, versão e data do firmware BIOS.")

    mb_card = create_card(parent, pal, "Placa-mãe")
    mb_card.pack(fill="x", pady=(0, 10))
    for k, v in specs.placa_mae.items():
        add_kv_row(mb_card, pal, f"{k}:", v)
    ctk.CTkFrame(mb_card, fg_color="transparent", height=6).pack()

    bios_card = create_card(parent, pal, "Firmware / BIOS")
    bios_card.pack(fill="x", pady=(0, 10))
    for k, v in specs.bios.items():
        add_kv_row(bios_card, pal, f"{k}:", v)
    ctk.CTkFrame(bios_card, fg_color="transparent", height=6).pack()


def render_storage_page(app: Any, parent: Any, specs: HardwareSpecs) -> None:
    pal = app.pal
    add_section_header(parent, pal, "Armazenamento", "Discos físicos, tipo (SSD/NVMe/HDD), saúde S.M.A.R.T. e partições.")

    phys_card = create_card(parent, pal, f"Discos Físicos ({len(specs.discos_fisicos)})")
    phys_card.pack(fill="x", pady=(0, 10))
    if not specs.discos_fisicos:
        add_kv_row(phys_card, pal, "Discos:", "Nenhum disco físico listado via WMI.")
    else:
        for d in specs.discos_fisicos:
            saude = str(d.get("Saúde", "OK"))
            c = status_color(d.get("Saúde Nível", "ok"), pal)
            sub = ctk.CTkFrame(phys_card, fg_color=pal.card_alt, corner_radius=6, border_width=1, border_color=pal.border)
            sub.pack(fill="x", padx=16, pady=4)
            top = ctk.CTkFrame(sub, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(7, 2))
            ctk.CTkLabel(
                top,
                text=f"{d.get('Modelo', 'Disco')} ({d.get('Tamanho', 'N/A')})",
                font=ui_font(12, "bold"),
                text_color=pal.text,
            ).pack(side="left")
            ctk.CTkLabel(
                top,
                text=f"  {saude}  ",
                font=ui_font(10, "bold"),
                text_color="#FFFFFF",
                fg_color=c,
                corner_radius=4,
                height=20,
            ).pack(side="right")
            ctk.CTkLabel(
                sub,
                text=f"Tipo: {d.get('Tipo Disco', 'N/D')}  |  Interface: {d.get('Interface', 'N/D')}  |  S.M.A.R.T.: {d.get('Detalhe S.M.A.R.T.', 'N/D')}",
                font=ui_font(11),
                text_color=pal.text_muted,
                anchor="w",
                wraplength=740,
            ).pack(fill="x", padx=12, pady=(0, 7))
    ctk.CTkFrame(phys_card, fg_color="transparent", height=6).pack()

    part_card = create_card(parent, pal, f"Partições Lógicas ({len(specs.particoes)})")
    part_card.pack(fill="x", pady=(0, 10))
    for p in specs.particoes:
        pct = _parse_pct(p.get("Percentual", 0))
        sub = ctk.CTkFrame(part_card, fg_color="transparent")
        sub.pack(fill="x", padx=16, pady=6)
        hdr = ctk.CTkFrame(sub, fg_color="transparent")
        hdr.pack(fill="x")
        ctk.CTkLabel(
            hdr,
            text=f"{p.get('Dispositivo', '')} ({p.get('Sistema de Arquivos', '')})",
            font=ui_font(12, "bold"),
            text_color=pal.text,
        ).pack(side="left")
        ctk.CTkLabel(
            hdr,
            text=f"{p.get('Usado', '')} usados / {p.get('Livre', '')} livres ({pct:.1f}%)",
            font=ui_font(11),
            text_color=pal.text_muted,
        ).pack(side="right")
        pb = ctk.CTkProgressBar(
            sub,
            height=8,
            progress_color=pal.danger if pct >= 92 else (pal.warning if pct >= 82 else pal.success),
            fg_color=pal.progress_track,
        )
        pb.set(max(0.0, min(1.0, pct / 100.0)))
        pb.pack(fill="x", pady=(4, 0))
    ctk.CTkFrame(part_card, fg_color="transparent", height=8).pack()
