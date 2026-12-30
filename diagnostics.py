"""
diagnostics.py - Motor de diagnóstico guiado, saúde por componente e histórico local.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from hardware import HardwareSpecs
from settings import get_app_data_dir

STATUS_NORMAL = "Normal"
STATUS_ATENCAO = "Atenção"
STATUS_CRITICO = "Crítico"
STATUS_INDISPONIVEL = "Não foi possível verificar"


@dataclass
class DiagnosticFinding:
    componente: str
    status: str
    descricao: str
    evidencia: str
    impacto: str
    recomendacao: str
    identificado_em: str


@dataclass
class ComponentHealth:
    componente: str
    status: str
    resumo: str
    criterio: str


def _parse_percent(val: Any) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val or "").replace("%", "").replace(",", ".").strip()
    try:
        return float(s)
    except Exception:
        return 0.0


def run_guided_diagnostics(specs: HardwareSpecs) -> list[DiagnosticFinding]:
    """Executa verificações objetivas baseadas exclusivamente em dados reais coletados."""
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    findings: list[DiagnosticFinding] = []

    # 1. Processador (Temperatura e Carga)
    cpu_modelo = str(specs.cpu.get("Modelo", "Processador"))
    cpu_temp_c = specs.cpu.get("Temperatura C")
    cpu_temp_str = str(specs.cpu.get("Temperatura", "Indisponível"))
    if isinstance(cpu_temp_c, (int, float)):
        if cpu_temp_c >= 90.0:
            findings.append(DiagnosticFinding(
                componente="Processador (CPU)",
                status=STATUS_CRITICO,
                descricao="Temperatura elevada do processador",
                evidencia=f"Sensor térmico registrou {cpu_temp_c:.1f} °C ({cpu_modelo}).",
                impacto="Risco de thermal throttling (redução de clock), travamentos e desligamentos.",
                recomendacao="Verificar limpeza do cooler, fluxo de ar e troca de pasta térmica.",
                identificado_em=now_str,
            ))
        elif cpu_temp_c >= 78.0:
            findings.append(DiagnosticFinding(
                componente="Processador (CPU)",
                status=STATUS_ATENCAO,
                descricao="Temperatura da CPU em nível moderado/alto",
                evidencia=f"Sensor térmico registrou {cpu_temp_c:.1f} °C ({cpu_modelo}).",
                impacto="Pode reduzir margem térmica sob carga intensa.",
                recomendacao="Monitorar sob carga e avaliar limpeza preventiva da refrigeração.",
                identificado_em=now_str,
            ))
        else:
            findings.append(DiagnosticFinding(
                componente="Processador (CPU)",
                status=STATUS_NORMAL,
                descricao="Temperatura do processador dentro da faixa esperada",
                evidencia=f"Leitura atual de {cpu_temp_c:.1f} °C ({cpu_modelo}).",
                impacto="Sem impacto térmico detectado.",
                recomendacao="Manter rotina normal de manutenção preventiva.",
                identificado_em=now_str,
            ))
    else:
        findings.append(DiagnosticFinding(
            componente="Processador (CPU)",
            status=STATUS_INDISPONIVEL,
            descricao="Sensor térmico da CPU indisponível",
            evidencia=f"Leitura retornou: {cpu_temp_str}.",
            impacto="Não é possível confirmar temperatura via WMI neste equipamento/permissão.",
            recomendacao="Executar como Administrador ou utilizar utilitário do fabricante caso suspeite de aquecimento.",
            identificado_em=now_str,
        ))

    # 2. Memória RAM
    ram_pct = _parse_percent(specs.ram.get("Percentual", 0.0))
    ram_total_bytes = float(specs.ram.get("Total Bytes") or 0.0)
    ram_total_gb = ram_total_bytes / (1024 ** 3) if ram_total_bytes > 0 else 0.0
    ram_total_str = str(specs.ram.get("Total Instalado", "N/A"))
    ram_used_str = str(specs.ram.get("Em Uso", "N/A"))
    ram_resumo = str(specs.ram_perfil.get("Resumo Curto", ""))

    if ram_pct >= 90.0:
        findings.append(DiagnosticFinding(
            componente="Memória RAM",
            status=STATUS_CRITICO,
            descricao="Consumo crítico de memória RAM",
            evidencia=f"{ram_pct:.1f}% em uso ({ram_used_str} de {ram_total_str}).",
            impacto="Uso intenso de arquivo de paginação em disco, causando lentidão severa.",
            recomendacao="Encerrar processos pesados ou avaliar expansão de memória RAM.",
            identificado_em=now_str,
        ))
    elif 0.0 < ram_total_gb < 7.5:
        findings.append(DiagnosticFinding(
            componente="Memória RAM",
            status=STATUS_ATENCAO,
            descricao="Capacidade total de RAM reduzida para cargas atuais",
            evidencia=f"Total instalado: {ram_total_str} ({ram_resumo}).",
            impacto="Multitarefa e navegadores modernos podem saturar a memória rapidamente.",
            recomendacao="Avaliar upgrade para 8 GB ou 16 GB conforme disponibilidade de slots.",
            identificado_em=now_str,
        ))
    else:
        findings.append(DiagnosticFinding(
            componente="Memória RAM",
            status=STATUS_NORMAL,
            descricao="Capacidade e uso de memória equilibrados",
            evidencia=f"{ram_total_str} instalados ({ram_pct:.1f}% em uso) • {ram_resumo}.",
            impacto="Sem gargalo imediato de memória.",
            recomendacao="Nenhuma ação imediata necessária.",
            identificado_em=now_str,
        ))

    # 3. Armazenamento (Saúde SMART + Espaço Livre)
    if not specs.discos_fisicos:
        findings.append(DiagnosticFinding(
            componente="Armazenamento",
            status=STATUS_INDISPONIVEL,
            descricao="Discos físicos não listados via WMI",
            evidencia="Consulta Win32_DiskDrive não retornou dispositivos.",
            impacto="Não foi possível auditar saúde física dos discos.",
            recomendacao="Verificar permissões do serviço WMI no Windows.",
            identificado_em=now_str,
        ))
    else:
        for d in specs.discos_fisicos:
            saude = str(d.get("Saúde", ""))
            nivel = str(d.get("Saúde Nível", "info"))
            modelo = str(d.get("Modelo", "Disco"))
            if nivel in ("err", "error", "crit"):
                findings.append(DiagnosticFinding(
                    componente=f"Armazenamento ({modelo})",
                    status=STATUS_CRITICO,
                    descricao="Alerta de saúde S.M.A.R.T. ou falha prevista",
                    evidencia=f"Status reportado: {saude} ({d.get('Detalhe S.M.A.R.T.', '')}).",
                    impacto="Alto risco de perda de dados e falha iminente da unidade.",
                    recomendacao="Realizar backup imediato e substituir a unidade de armazenamento.",
                    identificado_em=now_str,
                ))
            elif nivel == "warn":
                findings.append(DiagnosticFinding(
                    componente=f"Armazenamento ({modelo})",
                    status=STATUS_ATENCAO,
                    descricao="Atenção na verificação de saúde do disco",
                    evidencia=f"Status reportado: {saude}.",
                    impacto="Possível degradação ou necessidade de verificação com privilégio elevado.",
                    recomendacao="Acompanhar indicadores S.M.A.R.T. e manter backup atualizado.",
                    identificado_em=now_str,
                ))
            else:
                findings.append(DiagnosticFinding(
                    componente=f"Armazenamento ({modelo})",
                    status=STATUS_NORMAL,
                    descricao="Unidade de armazenamento sem alertas de falha",
                    evidencia=f"{d.get('Tipo Disco', 'Disco')} • {d.get('Tamanho', '')} • {saude}.",
                    impacto="Operação normal.",
                    recomendacao="Manter rotina regular de backup.",
                    identificado_em=now_str,
                ))

    for p in specs.particoes:
        pct = _parse_percent(p.get("Percentual", 0.0))
        dev = str(p.get("Dispositivo", "Partição"))
        if pct >= 92.0:
            findings.append(DiagnosticFinding(
                componente=f"Partição {dev}",
                status=STATUS_CRITICO,
                descricao="Espaço em disco criticamente baixo",
                evidencia=f"{pct:.1f}% ocupado ({p.get('Livre', '')} livres de {p.get('Total', '')}).",
                impacto="Pode impedir atualizações do Windows, gravação de arquivos e reduzir desempenho de SSD.",
                recomendacao="Liberar arquivos temporários/downloads ou expandir capacidade da partição.",
                identificado_em=now_str,
            ))
        elif pct >= 82.0:
            findings.append(DiagnosticFinding(
                componente=f"Partição {dev}",
                status=STATUS_ATENCAO,
                descricao="Espaço em disco próximo do limite",
                evidencia=f"{pct:.1f}% ocupado ({p.get('Livre', '')} livres de {p.get('Total', '')}).",
                impacto="Margem reduzida para atualizações e arquivos temporários.",
                recomendacao="Planejar limpeza de disco ou arquivamento de dados.",
                identificado_em=now_str,
            ))

    # 4. Bateria (Notebooks)
    eh_nb = bool(specs.equipamento.get("É Notebook", False))
    bat = specs.equipamento.get("Bateria") if isinstance(specs.equipamento.get("Bateria"), dict) else {}
    if eh_nb and bat.get("presente"):
        wear = bat.get("desgaste_percent")
        pct_bat = bat.get("percent", "N/D")
        if wear is None:
            findings.append(DiagnosticFinding(
                componente="Bateria",
                status=STATUS_INDISPONIVEL,
                descricao="Desgaste da bateria não reportado pelo firmware",
                evidencia=f"Carga atual: {pct_bat}%.",
                impacto="Não foi possível medir a capacidade restante em relação ao projeto original.",
                recomendacao="Executar `powercfg /batteryreport` caso haja queda de autonomia.",
                identificado_em=now_str,
            ))
        elif float(wear) >= 45.0:
            findings.append(DiagnosticFinding(
                componente="Bateria",
                status=STATUS_CRITICO,
                descricao="Desgaste severo da bateria",
                evidencia=f"Desgaste medido de {float(wear):.1f}% ({bat.get('saude_texto', '')}).",
                impacto="Autonomia muito reduzida e risco de desligamento repentino fora da tomada.",
                recomendacao="Avaliar substituição da bateria por peça compatível.",
                identificado_em=now_str,
            ))
        elif float(wear) >= 25.0:
            findings.append(DiagnosticFinding(
                componente="Bateria",
                status=STATUS_ATENCAO,
                descricao="Desgaste moderado da bateria",
                evidencia=f"Desgaste medido de {float(wear):.1f}%.",
                impacto="Redução perceptível no tempo de uso fora da energia AC.",
                recomendacao="Monitorar autonomia e evitar descargas profundas frequentes.",
                identificado_em=now_str,
            ))
        else:
            findings.append(DiagnosticFinding(
                componente="Bateria",
                status=STATUS_NORMAL,
                descricao="Saúde da bateria preservada",
                evidencia=f"Desgaste de {float(wear):.1f}% • Carga atual {pct_bat}%.",
                impacto="Sem impacto na autonomia.",
                recomendacao="Manter boas práticas de carregamento.",
                identificado_em=now_str,
            ))

    # 5. Sistema Operacional & Tempo Ligado
    so_nome = str(specs.sistema.get("Sistema Operacional", "Windows"))
    so_build = str(specs.sistema.get("Versão / Build", ""))
    so_nivel = str(specs.suporte_so.get("nivel", "ok"))
    if so_nivel in ("warn", "err", "eol") or specs.suporte_so.get("eh_win10"):
        findings.append(DiagnosticFinding(
            componente="Sistema Operacional",
            status=STATUS_ATENCAO,
            descricao=str(specs.suporte_so.get("badge", "Sistema sem suporte oficial")),
            evidencia=f"{so_nome} ({so_build}).",
            impacto="Ausência de correções de segurança mensais da Microsoft aumenta exposição a vulnerabilidades.",
            recomendacao=str(specs.suporte_so.get("mensagem", "Planejar atualização para versão suportada.")),
            identificado_em=now_str,
        ))
    else:
        findings.append(DiagnosticFinding(
            componente="Sistema Operacional",
            status=STATUS_NORMAL,
            descricao="Sistema operacional com suporte ativo",
            evidencia=f"{so_nome} • {so_build}.",
            impacto="Recebe atualizações de segurança normalmente.",
            recomendacao="Manter Windows Update em dia.",
            identificado_em=now_str,
        ))

    if specs.reinicializacao.get("recomendado"):
        st_reb = STATUS_CRITICO if specs.reinicializacao.get("nivel") == "crit" else STATUS_ATENCAO
        findings.append(DiagnosticFinding(
            componente="Estabilidade / Uptime",
            status=st_reb,
            descricao=str(specs.reinicializacao.get("badge", "Reinicialização recomendada")),
            evidencia=f"Tempo ligado contínuo: {specs.sistema.get('Tempo Ligado (Uptime)', 'N/D')}.",
            impacto="Acúmulo de memória, atualizações pendentes não aplicadas e possível instabilidade.",
            recomendacao=str(specs.reinicializacao.get("mensagem", "Salvar trabalhos e reiniciar o Windows.")),
            identificado_em=now_str,
        ))

    return findings


def summarize_component_health(specs: HardwareSpecs) -> list[ComponentHealth]:
    """Resumo transparente por componente com critério técnico explícito."""
    items: list[ComponentHealth] = []

    # CPU
    cpu_temp_c = specs.cpu.get("Temperatura C")
    cpu_uso = _parse_percent(specs.cpu.get("Uso Atual", 0.0))
    if isinstance(cpu_temp_c, (int, float)):
        cpu_st = STATUS_CRITICO if cpu_temp_c >= 90 else (STATUS_ATENCAO if cpu_temp_c >= 78 else STATUS_NORMAL)
        cpu_res = f"{cpu_temp_c:.1f} °C • Uso {cpu_uso:.0f}%"
    else:
        cpu_st = STATUS_ATENCAO if cpu_uso >= 90 else STATUS_NORMAL
        cpu_res = f"Uso {cpu_uso:.0f}% (sensor térmico indisponível)"
    items.append(ComponentHealth("Processador", cpu_st, cpu_res, "Critério: temperatura WMI (<78 °C Normal) e carga."))

    # Memória
    ram_pct = _parse_percent(specs.ram.get("Percentual", 0.0))
    ram_total_bytes = float(specs.ram.get("Total Bytes") or 0.0)
    ram_gb = ram_total_bytes / (1024 ** 3) if ram_total_bytes > 0 else 8.0
    ram_st = STATUS_CRITICO if ram_pct >= 90 else (STATUS_ATENCAO if ram_gb < 7.5 else STATUS_NORMAL)
    items.append(ComponentHealth(
        "Memória",
        ram_st,
        f"{specs.ram.get('Total Instalado', 'N/A')} • {ram_pct:.0f}% em uso",
        "Critério: capacidade >= 8 GB e uso < 90%.",
    ))

    # GPU
    if not specs.gpus:
        items.append(ComponentHealth("GPU", STATUS_INDISPONIVEL, "Nenhuma GPU detectada", "Critério: driver WMI Win32_VideoController."))
    else:
        gpu0 = specs.gpus[0]
        items.append(ComponentHealth(
            "GPU",
            STATUS_NORMAL,
            f"{gpu0.get('Modelo', 'GPU')} • Driver {gpu0.get('Versão do Driver', 'N/D')}",
            "Critério: adaptador e driver detectados via WMI.",
        ))

    # Armazenamento
    disk_errs = any(d.get("Saúde Nível") in ("err", "error", "crit") for d in specs.discos_fisicos)
    part_crit = any(_parse_percent(p.get("Percentual", 0)) >= 92.0 for p in specs.particoes)
    part_warn = any(_parse_percent(p.get("Percentual", 0)) >= 82.0 for p in specs.particoes)
    if not specs.discos_fisicos:
        st_disk, res_disk = STATUS_INDISPONIVEL, "Sem leitura de discos"
    elif disk_errs or part_crit:
        st_disk, res_disk = STATUS_CRITICO, "Alerta S.M.A.R.T. ou espaço crítico"
    elif part_warn:
        st_disk, res_disk = STATUS_ATENCAO, "Espaço livre reduzido em partição"
    else:
        st_disk, res_disk = STATUS_NORMAL, f"{len(specs.discos_fisicos)} disco(s) sem alertas"
    items.append(ComponentHealth("Armazenamento", st_disk, res_disk, "Critério: Status WMI/S.M.A.R.T. e espaço livre (>8% livre)."))

    # Bateria
    eh_nb = bool(specs.equipamento.get("É Notebook", False))
    bat = specs.equipamento.get("Bateria") if isinstance(specs.equipamento.get("Bateria"), dict) else {}
    if not eh_nb:
        items.append(ComponentHealth("Bateria", STATUS_NORMAL, "Não aplicável (Desktop)", "Critério: aplicável apenas a notebooks."))
    elif not bat.get("presente"):
        items.append(ComponentHealth("Bateria", STATUS_ATENCAO, "Bateria não detectada", "Critério: presença via ACPI/psutil."))
    elif bat.get("desgaste_percent") is None:
        items.append(ComponentHealth("Bateria", STATUS_INDISPONIVEL, f"Carga {bat.get('percent', 'N/D')}% (desgaste N/D)", "Critério: desgaste via root\\wmi."))
    else:
        w = float(bat["desgaste_percent"])
        bst = STATUS_CRITICO if w >= 45 else (STATUS_ATENCAO if w >= 25 else STATUS_NORMAL)
        items.append(ComponentHealth("Bateria", bst, f"Desgaste {w:.1f}% • Carga {bat.get('percent', 'N/D')}%", "Critério: desgaste <25% Normal, 25-44% Atenção, >=45% Crítico."))

    # Sistema Operacional
    so_nome = str(specs.sistema.get("Sistema Operacional", "Windows"))
    so_st = STATUS_ATENCAO if (specs.suporte_so.get("eh_win10") or specs.suporte_so.get("nivel") in ("warn", "err")) else STATUS_NORMAL
    items.append(ComponentHealth(
        "Sistema Operacional",
        so_st,
        so_nome,
        "Critério: ciclo de suporte oficial Microsoft e build atual.",
    ))

    return items


class DiagnosticHistoryStore:
    """Persiste diagnósticos e observações técnicas para consulta e comparação."""

    def __init__(self) -> None:
        self._path: Path = get_app_data_dir() / "diagnostics_history.json"

    def load_all(self) -> list[dict[str, Any]]:
        if not self._path.is_file():
            return []
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def save_run(
        self,
        specs: HardwareSpecs,
        findings: list[DiagnosticFinding],
        notes: str = "",
        client_name: str = "",
    ) -> dict[str, Any]:
        records = self.load_all()
        entry = {
            "id": datetime.now().strftime("%Y%m%d%H%M%S"),
            "timestamp": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "hostname": specs.hostname,
            "cliente": client_name.strip() or "Geral",
            "cpu": str(specs.cpu.get("Modelo", "N/A")),
            "ram": str(specs.ram.get("Total Instalado", "N/A")),
            "so": str(specs.sistema.get("Sistema Operacional", "N/A")),
            "discos": [f"{d.get('Modelo', '')} ({d.get('Tamanho', '')})" for d in specs.discos_fisicos],
            "criticos": sum(1 for f in findings if f.status == STATUS_CRITICO),
            "atencao": sum(1 for f in findings if f.status == STATUS_ATENCAO),
            "normal": sum(1 for f in findings if f.status == STATUS_NORMAL),
            "indisponiveis": sum(1 for f in findings if f.status == STATUS_INDISPONIVEL),
            "observacoes": notes.strip(),
            "findings": [asdict(f) for f in findings],
        }
        records.insert(0, entry)
        records = records[:100]
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)
        return entry

    def clear_all(self) -> None:
        if self._path.is_file():
            self._path.unlink()
