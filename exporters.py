"""
exporters.py - Exportadores de inventário em Excel (.xlsx) e Texto (.txt) para o Moreira Spec V2.

Inclui:
- Exportação individual estilizada em Excel (.xlsx) com 3 abas (Resumo, Memória & Discos, Diagnóstico).
- Consolidação multi-máquinas em uma única planilha Excel (.xlsx) — ideal para pendrive ou pasta de rede.
- Exportação em relatório texto (.txt) limpo e organizado para chamados e documentação.
- Proteção contra Excel/CSV Formula Injection e gravação atômica.
"""

from __future__ import annotations

import os
import re
import tempfile
from typing import Any

from config import APP_AUTHOR, APP_NAME, APP_VERSION
from hardware import HardwareSpecs

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
RESERVED_WINDOWS_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_filename(name: str, fallback: str = "PC") -> str:
    """Remove caracteres inválidos e nomes reservados do Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (name or "").strip()).strip(" .")[:64]
    if not cleaned or cleaned.upper() in RESERVED_WINDOWS_NAMES:
        return fallback
    return cleaned


def sanitize_excel_value(value: Any) -> str:
    """Protege células Excel contra Formula Injection (DDE/fórmulas maliciosas)."""
    text = str(value if value is not None else "")
    text = text.replace("\x00", "").replace("\r", " ").strip()
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def default_excel_filename(hostname: str) -> str:
    return f"RamajuSpec_{sanitize_filename(hostname)}.xlsx"


def default_txt_filename(hostname: str) -> str:
    return f"RamajuSpec_{sanitize_filename(hostname)}.txt"


def default_csv_filename(hostname: str) -> str:
    return f"RamajuSpec_{sanitize_filename(hostname)}.csv"


def _atomic_save_workbook(wb: Any, dest_path: str) -> None:
    """Salva planilha .xlsx atomicamente via arquivo temporário + os.replace."""
    parent = os.path.dirname(os.path.abspath(dest_path)) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".ms_xlsx_", suffix=".xlsx", dir=parent)
    os.close(fd)
    try:
        wb.save(tmp_path)
        os.replace(tmp_path, dest_path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def _atomic_write_txt(dest_path: str, content: str) -> None:
    parent = os.path.dirname(os.path.abspath(dest_path)) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".ms_txt_", suffix=".txt", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        os.replace(tmp_path, dest_path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def _auto_fit_columns(ws: Any, min_w: int = 12, max_w: int = 58) -> None:
    """Ajusta automaticamente a largura das colunas com base no conteúdo."""
    from openpyxl.utils import get_column_letter

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in col_cells:
            val = str(cell.value or "")
            longest_line = max((len(line) for line in val.splitlines()), default=0)
            if longest_line > max_len:
                max_len = longest_line
        ws.column_dimensions[get_column_letter(col_idx)].width = max(min_w, min(max_w, max_len + 4))


def exportar_excel_maquina(
    specs: HardwareSpecs,
    caminho_arquivo: str,
    inventario_meta: dict[str, str] | None = None,
) -> str:
    """Gera um arquivo Excel (.xlsx) completo e formatado para uma máquina."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    meta = inventario_meta or {}
    wb = Workbook()

    navy_fill = PatternFill("solid", fgColor="0F172A")
    slate_fill = PatternFill("solid", fgColor="1E293B")
    purple_fill = PatternFill("solid", fgColor="6D28D9")
    alt_fill = PatternFill("solid", fgColor="F1F5F9")
    warn_fill = PatternFill("solid", fgColor="FEF3C7")
    danger_fill = PatternFill("solid", fgColor="FEE2E2")
    ok_fill = PatternFill("solid", fgColor="DCFCE7")

    title_font = Font(name="Segoe UI", size=14, bold=True, color="38BDF8")
    subtitle_font = Font(name="Segoe UI", size=10, color="CBD5E1")
    sec_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    hdr_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    key_font = Font(name="Segoe UI", size=10, bold=True, color="1E293B")
    val_font = Font(name="Segoe UI", size=10, color="0F172A")

    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # ---------------- ABA 1: Resumo & Inventário ----------------
    ws1 = wb.active
    ws1.title = "Resumo e Inventário"
    ws1.views.sheetView[0].showGridLines = True

    ws1.merge_cells("A1:B1")
    ws1["A1"] = f"{APP_NAME.upper()} v{APP_VERSION} — Levantamento de Inventário"
    ws1["A1"].font = title_font
    ws1["A1"].fill = navy_fill
    ws1["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws1.row_dimensions[1].height = 28

    ws1.merge_cells("A2:B2")
    ws1["A2"] = f"Máquina: {specs.hostname}  |  Coletado em: {specs.coletado_em}  |  {APP_AUTHOR}"
    ws1["A2"].font = subtitle_font
    ws1["A2"].fill = navy_fill
    ws1["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws1.row_dimensions[2].height = 20

    row_i = 4

    def _add_kv_section(ws: Any, section_title: str, items: list[tuple[str, Any]]) -> None:
        nonlocal row_i
        ws.merge_cells(start_row=row_i, start_column=1, end_row=row_i, end_column=2)
        c = ws.cell(row=row_i, column=1, value=sanitize_excel_value(section_title))
        c.font = sec_font
        c.fill = slate_fill
        c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[row_i].height = 22
        row_i += 1

        for idx, (k, v) in enumerate(items):
            c1 = ws.cell(row=row_i, column=1, value=sanitize_excel_value(k))
            c2 = ws.cell(row=row_i, column=2, value=sanitize_excel_value(v))
            c1.font = key_font
            c2.font = val_font
            c1.border = border
            c2.border = border
            c1.alignment = Alignment(vertical="center")
            c2.alignment = Alignment(vertical="center", wrap_text=True)
            if idx % 2 == 0:
                c1.fill = alt_fill
                c2.fill = alt_fill
            ws.row_dimensions[row_i].height = 20
            row_i += 1
        row_i += 1

    inv_items = [
        ("Cliente / Empresa", meta.get("cliente") or "Não informado"),
        ("Setor / Local", meta.get("setor") or "Não informado"),
        ("Patrimônio / Etiqueta", meta.get("patrimonio") or "Não informado"),
        ("Responsável / Obs.", meta.get("responsavel") or "Não informado"),
    ]
    _add_kv_section(ws1, "Identificação do Inventário", inv_items)

    eq = specs.equipamento
    eq_items = [
        ("Tipo de Equipamento", eq.get("Tipo", "N/A")),
        ("Fabricante", eq.get("Fabricante", "N/A")),
        ("Modelo", eq.get("Modelo", "N/A")),
        ("Versão / Linha Comercial", eq.get("Versão / Linha", "N/A")),
        ("Número de Série (Service Tag)", eq.get("Número de Série (Service Tag)", "N/A")),
        ("Usuário Atual", eq.get("Usuário Atual", "N/A")),
        ("Domínio / Grupo", eq.get("Domínio / Grupo", "N/A")),
    ]
    batt = eq.get("Bateria") or {}
    if batt.get("Presente"):
        eq_items.append(("Bateria", f"{batt.get('Nível', 'N/A')} — {batt.get('Status', '')} | Saúde: {batt.get('Saúde Estimada', 'N/A')}"))
    _add_kv_section(ws1, "Equipamento (Notebook / Desktop)", eq_items)

    cpu_items = [
        (k, f"{v:.1f}%" if k == "Uso Atual" and isinstance(v, (int, float)) else v)
        for k, v in specs.cpu.items()
        if k not in ("Temperatura C", "Faixa Idade")
    ]
    _add_kv_section(ws1, "Processador (CPU) e Geração", cpu_items)

    _add_kv_section(ws1, "Placa-Mãe e BIOS", list(specs.placa_mae.items()) + list(specs.bios.items()))

    ram_items = [
        ("Total Instalado", specs.ram.get("Total Instalado", "N/A")),
        ("Em Uso", specs.ram.get("Em Uso", "N/A")),
        ("Disponível", specs.ram.get("Disponível", "N/A")),
        ("Slots Totais / Ocupados / Livres", f"{specs.ram_perfil.get('Slots Totais', 'N/A')} / {specs.ram_perfil.get('Slots Ocupados', 'N/A')} / {specs.ram_perfil.get('Slots Livres', 'N/A')}"),
        ("Capacidade Máxima Suportada", specs.ram_perfil.get("Capacidade Máxima", "N/A")),
        ("Tipo / Formato", f"{specs.ram_perfil.get('Tipo Principal', 'N/A')} — {specs.ram_perfil.get('Formato', 'N/A')}"),
        ("Configuração de Canal", specs.ram_perfil.get("Canal", "N/A")),
        ("Velocidade Atual / Nominal", f"{specs.ram_perfil.get('Velocidade Atual', 'N/A')} / {specs.ram_perfil.get('Velocidade Nominal', 'N/A')}"),
    ]
    _add_kv_section(ws1, "Perfil de Memória RAM", ram_items)

    sys_items = [(k, v) for k, v in specs.sistema.items() if k != "Endereço IP Local"]
    sys_items.append(("Status de Reinicialização", specs.reinicializacao.get("badge", "N/A")))
    if (specs.suporte_so or {}).get("eh_win10"):
        sys_items.append(("Alerta de Segurança SO", specs.suporte_so.get("mensagem", "")))
    _add_kv_section(ws1, "Sistema Operacional e Uptime", sys_items)
    _auto_fit_columns(ws1, min_w=24, max_w=75)

    # ---------------- ABA 2: Memória, GPUs & Discos ----------------
    ws2 = wb.create_sheet("Memória, GPU e Discos")
    r2 = 1

    def _add_table(ws: Any, title: str, headers: list[str], rows: list[list[Any]]) -> None:
        nonlocal r2
        ws.merge_cells(start_row=r2, start_column=1, end_row=r2, end_column=max(1, len(headers)))
        tcell = ws.cell(row=r2, column=1, value=sanitize_excel_value(title))
        tcell.font = sec_font
        tcell.fill = slate_fill
        ws.row_dimensions[r2].height = 22
        r2 += 1

        for ci, h in enumerate(headers, start=1):
            hc = ws.cell(row=r2, column=ci, value=sanitize_excel_value(h))
            hc.font = hdr_font
            hc.fill = purple_fill
            hc.border = border
            hc.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[r2].height = 20
        r2 += 1

        if not rows:
            c = ws.cell(row=r2, column=1, value="Nenhum item detectado.")
            c.font = val_font
            r2 += 2
            return

        for idx, row_vals in enumerate(rows):
            for ci, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=r2, column=ci, value=sanitize_excel_value(val))
                cell.font = val_font
                cell.border = border
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if idx % 2 == 0:
                    cell.fill = alt_fill
            ws.row_dimensions[r2].height = 20
            r2 += 1
        r2 += 1

    _add_table(
        ws2,
        "Módulos Físicos de Memória RAM",
        ["Slot", "Capacidade", "Tipo", "Formato", "Velocidade", "Fabricante", "Part Number"],
        [
            [m.get("Slot"), m.get("Capacidade"), m.get("Tipo"), m.get("Formato"), m.get("Velocidade"), m.get("Fabricante"), m.get("Part Number")]
            for m in specs.ram_modulos
        ],
    )
    _add_table(
        ws2,
        "Placas de Vídeo (GPU)",
        ["Modelo", "VRAM Dedicada", "Versão do Driver", "Data do Driver", "Resolução Atual"],
        [
            [g.get("Modelo"), g.get("VRAM Dedicada"), g.get("Versão do Driver"), g.get("Data do Driver"), g.get("Resolução Atual")]
            for g in specs.gpus
        ],
    )
    _add_table(
        ws2,
        "Discos Físicos e Saúde S.M.A.R.T.",
        ["Modelo", "Tipo (HDD/SSD/NVMe)", "Tamanho", "Interface", "Saúde", "Detalhe S.M.A.R.T."],
        [
            [d.get("Modelo"), d.get("Tipo Disco"), d.get("Tamanho"), d.get("Interface"), d.get("Saúde"), d.get("Detalhe S.M.A.R.T.")]
            for d in specs.discos_fisicos
        ],
    )
    _add_table(
        ws2,
        "Partições e Espaço em Disco",
        ["Unidade", "Sistema de Arquivos", "Total", "Usado", "Livre", "Uso %"],
        [
            [p.get("Dispositivo"), p.get("Sistema de Arquivos"), p.get("Total"), p.get("Usado"), p.get("Livre"), f"{p.get('Percentual', 0):.1f}%"]
            for p in specs.particoes
        ],
    )
    _auto_fit_columns(ws2, min_w=14, max_w=48)

    # ---------------- ABA 3: Diagnóstico & Sugestões de Upgrade ----------------
    ws3 = wb.create_sheet("Diagnóstico e Upgrades")
    ws3.merge_cells("A1:D1")
    ws3["A1"] = "Diagnóstico Automático, Sugestões de Upgrade e Manutenção"
    ws3["A1"].font = sec_font
    ws3["A1"].fill = navy_fill
    ws3.row_dimensions[1].height = 26

    headers3 = ["Prioridade", "Categoria", "Recomendação", "Detalhes Técnicos"]
    for ci, h in enumerate(headers3, start=1):
        hc = ws3.cell(row=2, column=ci, value=h)
        hc.font = hdr_font
        hc.fill = purple_fill
        hc.border = border
    ws3.row_dimensions[2].height = 20

    for idx, sug in enumerate(specs.sugestoes_upgrade, start=3):
        prio = sug.get("prioridade", "INFO")
        row_vals = [prio, sug.get("categoria", ""), sug.get("titulo", ""), sug.get("detalhe", "")]
        fill = danger_fill if prio == "ALTA" else (warn_fill if prio == "MÉDIA" else (ok_fill if prio == "INFO" else alt_fill))
        for ci, val in enumerate(row_vals, start=1):
            cell = ws3.cell(row=idx, column=ci, value=sanitize_excel_value(val))
            cell.font = key_font if ci in (1, 3) else val_font
            cell.border = border
            cell.fill = fill if ci == 1 else (alt_fill if idx % 2 == 1 else PatternFill(fill_type=None))
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws3.row_dimensions[idx].height = 28

    _auto_fit_columns(ws3, min_w=14, max_w=64)

    _atomic_save_workbook(wb, caminho_arquivo)
    return caminho_arquivo


CONSOLIDATED_HEADERS = [
    "Data_Hora",
    "Cliente",
    "Setor",
    "Patrimonio",
    "Responsavel",
    "Computador",
    "Tipo_Equipamento",
    "Fabricante_Modelo",
    "Versao_Linha",
    "Service_Tag",
    "Usuario",
    "Sistema_Operacional",
    "Processador",
    "Geracao_CPU",
    "Win11_Compativel",
    "Temperatura_CPU",
    "RAM_Total",
    "RAM_Uso_Pct",
    "Perfil_RAM_Slots",
    "GPU",
    "Discos_Tipo",
    "Saude_Discos",
    "Maior_Uso_Disco_Pct",
    "Bateria",
    "Uptime",
    "Sugestao_Reiniciar",
    "Sugestoes_Upgrade",
]


def build_consolidated_record(
    specs: HardwareSpecs,
    inventario_meta: dict[str, str] | None = None,
) -> dict[str, str]:
    """Monta registro padronizado de 1 linha por máquina para planilha consolidada."""
    meta = inventario_meta or {}
    eq = specs.equipamento

    max_disk_pct = max((float(p.get("Percentual", 0.0) or 0.0) for p in specs.particoes), default=0.0)
    if specs.discos_fisicos:
        discos_tipo = " | ".join(
            f"{d.get('Modelo', 'Disco')} [{d.get('Tipo Disco', 'Disco')}] ({d.get('Tamanho', 'N/A')})"
            for d in specs.discos_fisicos
        )
        saude_discos = " | ".join(f"{d.get('Modelo', 'Disco')}: {d.get('Saúde', 'N/A')}" for d in specs.discos_fisicos)
    elif specs.particoes:
        discos_tipo = " | ".join(f"{p.get('Dispositivo', '')} ({p.get('Total', 'N/A')})" for p in specs.particoes)
        saude_discos = "N/A"
    else:
        discos_tipo = "N/A"
        saude_discos = "N/A"

    batt = eq.get("Bateria") or {}
    batt_str = f"{batt.get('Nível', 'N/A')} ({batt.get('Saúde Estimada', 'N/A')})" if batt.get("Presente") else "Desktop / Sem bateria"

    sugs = [f"[{s['prioridade']}] {s['titulo']}" for s in specs.sugestoes_upgrade if s.get("prioridade") != "INFO"]
    sugs_str = " | ".join(sugs) if sugs else "Nenhum upgrade urgente"

    raw = {
        "Data_Hora": specs.coletado_em,
        "Cliente": meta.get("cliente", ""),
        "Setor": meta.get("setor", ""),
        "Patrimonio": meta.get("patrimonio", ""),
        "Responsavel": meta.get("responsavel", ""),
        "Computador": specs.hostname,
        "Tipo_Equipamento": eq.get("Tipo", "N/A"),
        "Fabricante_Modelo": f"{eq.get('Fabricante', '')} {eq.get('Modelo', '')}".strip(),
        "Versao_Linha": eq.get("Versão / Linha", "N/A"),
        "Service_Tag": eq.get("Número de Série (Service Tag)", "N/A"),
        "Usuario": eq.get("Usuário Atual", "N/A"),
        "Sistema_Operacional": specs.sistema.get("Sistema Operacional", "N/A"),
        "Processador": specs.cpu.get("Modelo", "N/A"),
        "Geracao_CPU": specs.cpu.get("Geração", "N/A"),
        "Win11_Compativel": specs.cpu.get("Compatível Windows 11", "N/A"),
        "Temperatura_CPU": specs.cpu.get("Temperatura", "N/A"),
        "RAM_Total": str(specs.ram.get("Total Instalado", "N/A")),
        "RAM_Uso_Pct": f"{float(specs.ram.get('Percentual', 0.0) or 0.0):.1f}%",
        "Perfil_RAM_Slots": specs.ram_perfil.get("Resumo Curto", "N/A"),
        "GPU": " | ".join(g.get("Modelo", "N/A") for g in specs.gpus),
        "Discos_Tipo": discos_tipo,
        "Saude_Discos": saude_discos,
        "Maior_Uso_Disco_Pct": f"{max_disk_pct:.1f}%",
        "Bateria": batt_str,
        "Uptime": specs.sistema.get("Tempo Ligado (Uptime)", "N/A"),
        "Sugestao_Reiniciar": specs.reinicializacao.get("badge", "OK"),
        "Sugestoes_Upgrade": sugs_str,
    }
    return {k: sanitize_excel_value(v) for k, v in raw.items()}


def consolidar_excel_inventario(
    specs: HardwareSpecs,
    caminho_xlsx: str,
    inventario_meta: dict[str, str] | None = None,
) -> tuple[str, int]:
    """
    Adiciona ou atualiza a máquina atual em uma planilha Excel consolidada (.xlsx) de inventário.
    Ideal para ir de máquina em máquina com pendrive ou apontar para uma pasta de rede/nuvem.
    Retorna (caminho, total_de_maquinas_na_planilha).
    """
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    novo_reg = build_consolidated_record(specs, inventario_meta)
    rows_by_key: dict[str, dict[str, str]] = {}

    if os.path.isfile(caminho_xlsx):
        try:
            old_wb = load_workbook(caminho_xlsx, data_only=True)
            ws_old = old_wb.active
            header_row = [str(c.value or "").strip() for c in next(ws_old.iter_rows(min_row=1, max_row=1))]
            for row in ws_old.iter_rows(min_row=2, values_only=True):
                if not any(row):
                    continue
                item = {h: sanitize_excel_value(v) for h, v in zip(header_row, row) if h}
                key = (item.get("Computador") or "").strip().lower()
                if key:
                    rows_by_key[key] = {h: item.get(h, "") for h in CONSOLIDATED_HEADERS}
            old_wb.close()
        except Exception:
            rows_by_key = {}

    cur_key = novo_reg["Computador"].strip().lower()
    rows_by_key[cur_key] = novo_reg

    wb = Workbook()
    ws = wb.active
    ws.title = "Inventário Consolidado"
    ws.freeze_panes = "A2"

    hdr_fill = PatternFill("solid", fgColor="0F172A")
    alt_fill = PatternFill("solid", fgColor="F1F5F9")
    hdr_font = Font(name="Segoe UI", size=10, bold=True, color="38BDF8")
    val_font = Font(name="Segoe UI", size=10, color="0F172A")
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for ci, h in enumerate(CONSOLIDATED_HEADERS, start=1):
        c = ws.cell(row=1, column=ci, value=h.replace("_", " "))
        c.font = hdr_font
        c.fill = hdr_fill
        c.border = border
        c.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24

    for r_idx, key in enumerate(sorted(rows_by_key.keys()), start=2):
        rec = rows_by_key[key]
        for ci, h in enumerate(CONSOLIDATED_HEADERS, start=1):
            c = ws.cell(row=r_idx, column=ci, value=sanitize_excel_value(rec.get(h, "")))
            c.font = val_font
            c.border = border
            c.alignment = Alignment(vertical="center")
            if r_idx % 2 == 0:
                c.fill = alt_fill
        ws.row_dimensions[r_idx].height = 20

    ws.auto_filter.ref = ws.dimensions
    _auto_fit_columns(ws, min_w=14, max_w=46)
    _atomic_save_workbook(wb, caminho_xlsx)
    return caminho_xlsx, len(rows_by_key)


def gerar_texto_relatorio(
    specs: HardwareSpecs,
    inventario_meta: dict[str, str] | None = None,
) -> str:
    """Formata relatório completo em texto puro (.txt) limpo e bem alinhado."""
    meta = inventario_meta or {}
    sep = "=" * 72
    sub = "-" * 72
    eq = specs.equipamento
    lines: list[str] = [
        sep,
        f"  {APP_NAME.upper()} v{APP_VERSION} — RELATÓRIO DE INVENTÁRIO E DIAGNÓSTICO",
        f"  Máquina: {specs.hostname}  |  Coletado em: {specs.coletado_em}",
        sep,
        "",
    ]

    if any(meta.values()):
        lines.append("[ IDENTIFICAÇÃO DO INVENTÁRIO ]")
        lines.append(sub)
        if meta.get("cliente"):
            lines.append(f"  Cliente / Empresa : {meta['cliente']}")
        if meta.get("setor"):
            lines.append(f"  Setor / Local     : {meta['setor']}")
        if meta.get("patrimonio"):
            lines.append(f"  Patrimônio        : {meta['patrimonio']}")
        if meta.get("responsavel"):
            lines.append(f"  Responsável / Obs.: {meta['responsavel']}")
        lines.append("")

    lines.extend([
        "[ 1. EQUIPAMENTO (NOTEBOOK / DESKTOP) ]",
        sub,
        f"  Tipo              : {eq.get('Tipo', 'N/A')}",
        f"  Fabricante        : {eq.get('Fabricante', 'N/A')}",
        f"  Modelo            : {eq.get('Modelo', 'N/A')}",
        f"  Versão / Linha    : {eq.get('Versão / Linha', 'N/A')}",
        f"  Service Tag/Série : {eq.get('Número de Série (Service Tag)', 'N/A')}",
        f"  Usuário / Domínio : {eq.get('Usuário Atual', 'N/A')} ({eq.get('Domínio / Grupo', 'N/A')})",
    ])
    batt = eq.get("Bateria") or {}
    if batt.get("Presente"):
        lines.append(f"  Bateria           : {batt.get('Nível', 'N/A')} | {batt.get('Status', '')} | Saúde: {batt.get('Saúde Estimada', 'N/A')}")
    lines.append("")

    lines.extend(["[ 2. PROCESSADOR (CPU) E GERAÇÃO ]", sub])
    for k, v in specs.cpu.items():
        if k in ("Temperatura C", "Faixa Idade"):
            continue
        val_txt = f"{v:.1f}%" if k == "Uso Atual" and isinstance(v, (int, float)) else str(v)
        lines.append(f"  {k:<22}: {val_txt}")
    lines.append("")

    lines.extend(["[ 3. PLACA-MÃE & BIOS ]", sub])
    for k, v in list(specs.placa_mae.items()) + list(specs.bios.items()):
        lines.append(f"  {k:<22}: {v}")
    lines.append("")

    p = specs.ram_perfil
    lines.extend([
        "[ 4. PERFIL DE MEMÓRIA RAM ]",
        sub,
        f"  Total Instalado       : {specs.ram.get('Total Instalado', 'N/A')}",
        f"  Em Uso / Disponível   : {specs.ram.get('Em Uso', 'N/A')} | Livre: {specs.ram.get('Disponível', 'N/A')}",
        f"  Slots (Tot/Ocup/Liv)  : {p.get('Slots Totais', 'N/A')} / {p.get('Slots Ocupados', 'N/A')} / {p.get('Slots Livres', 'N/A')}",
        f"  Capacidade Máxima     : {p.get('Capacidade Máxima', 'N/A')}",
        f"  Tipo / Formato        : {p.get('Tipo Principal', 'N/A')} — {p.get('Formato', 'N/A')}",
        f"  Canal / Velocidade    : {p.get('Canal', 'N/A')} | {p.get('Velocidade Atual', 'N/A')} (Nominal: {p.get('Velocidade Nominal', 'N/A')})",
    ])
    if specs.ram_modulos:
        lines.append("  Módulos Físicos:")
        for idx, m in enumerate(specs.ram_modulos, start=1):
            lines.append(
                f"    #{idx} {m.get('Slot')} | {m.get('Capacidade')} | {m.get('Tipo')} | {m.get('Formato')} | "
                f"{m.get('Velocidade')} | {m.get('Fabricante')} ({m.get('Part Number')})"
            )
    lines.append("")

    lines.extend(["[ 5. PLACA DE VÍDEO (GPU) ]", sub])
    for idx, g in enumerate(specs.gpus, start=1):
        lines.append(
            f"  GPU #{idx}: {g.get('Modelo')} | VRAM: {g.get('VRAM Dedicada')} | "
            f"Driver: {g.get('Versão do Driver')} | Res: {g.get('Resolução Atual')}"
        )
    lines.append("")

    lines.extend(["[ 6. ARMAZENAMENTO & SAÚDE ]", sub])
    if specs.discos_fisicos:
        for idx, d in enumerate(specs.discos_fisicos, start=1):
            lines.append(
                f"  Disco #{idx}: {d.get('Modelo')} [{d.get('Tipo Disco')}] | {d.get('Tamanho')} | "
                f"Saúde: {d.get('Saúde')} ({d.get('Detalhe S.M.A.R.T.')})"
            )
    else:
        lines.append("  Discos físicos: Nenhum retornado via WMI.")
    for part in specs.particoes:
        lines.append(
            f"  Partição {part.get('Dispositivo')} ({part.get('Sistema de Arquivos')}): "
            f"Total {part.get('Total')} | Usado {part.get('Usado')} ({part.get('Percentual', 0):.1f}%) | Livre {part.get('Livre')}"
        )
    lines.append("")

    lines.extend(["[ 7. SISTEMA OPERACIONAL & UPTIME ]", sub])
    for k, v in specs.sistema.items():
        if k == "Endereço IP Local":
            continue
        lines.append(f"  {k:<22}: {v}")
    lines.append(f"  {'Reinicialização':<22}: {specs.reinicializacao.get('badge', 'OK')}")
    lines.append("")

    lines.extend(["[ 8. DIAGNÓSTICO & SUGESTÕES DE UPGRADE ]", sub])
    for s in specs.sugestoes_upgrade:
        lines.append(f"  [{s.get('prioridade', 'INFO')}] ({s.get('categoria', '')}) {s.get('titulo', '')}")
        lines.append(f"       -> {s.get('detalhe', '')}")
    lines.extend([
        "",
        sep,
        f"  Gerado por {APP_NAME} v{APP_VERSION} | Criado por {APP_AUTHOR}",
        sep,
    ])
    return "\n".join(lines)


def exportar_txt_relatorio(
    specs: HardwareSpecs,
    caminho_arquivo: str,
    inventario_meta: dict[str, str] | None = None,
) -> str:
    """Salva o relatório em texto (.txt) atomicamente em UTF-8."""
    conteudo = gerar_texto_relatorio(specs, inventario_meta)
    _atomic_write_txt(caminho_arquivo, conteudo)
    return caminho_arquivo


def exportar_csv_maquina(
    specs: HardwareSpecs,
    caminho_arquivo: str,
    inventario_meta: dict[str, str] | None = None,
) -> str:
    """Exporta um resumo estruturado em CSV (UTF-8 BOM, separador ';') para a máquina."""
    import csv
    import io

    row = build_consolidated_record(specs, inventario_meta)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", lineterminator="\n")
    writer.writerow(list(row.keys()))
    writer.writerow([sanitize_excel_value(v) for v in row.values()])
    _atomic_write_txt(caminho_arquivo, "\ufeff" + buf.getvalue())
    return caminho_arquivo
