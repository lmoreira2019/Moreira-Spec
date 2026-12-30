"""
hardware.py - Módulo de coleta e análise inteligente de hardware (Moreira Spec V2).

Coleta e analisa:
- Equipamento: Notebook vs. Desktop vs. All-in-One, modelo comercial, versão, Service Tag e bateria.
- Processador: modelo, fabricante, geração (Intel 1ª-14ª/Ultra, AMD Ryzen), uso e temperatura ACPI.
- Placa-Mãe & BIOS: fabricante, modelo, número de série, versão e data.
- Perfil de Memória RAM: slots totais/ocupados/livres, capacidade máxima, DIMM/SODIMM,
  Single/Dual Channel, alerta de frequência e detalhamento de cada pente físico.
- GPU: todas as GPUs detectadas, VRAM 64-bit real (Registro do Windows) e driver.
- Armazenamento: discos físicos (NVMe/SSD/HDD via MSFT_PhysicalDisk + WMI), saúde S.M.A.R.T. e partições.
- Diagnóstico & Upgrades: sugestões priorizadas de upgrade + recomendação de reinicialização (uptime).
"""

from __future__ import annotations

import base64
import getpass
import json
import platform
import re
import socket
import time
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import psutil

try:
    import pythoncom
    HAS_PYTHONCOM = True
except Exception:
    pythoncom = None
    HAS_PYTHONCOM = False

try:
    import winreg
    HAS_WINREG = True
except Exception:
    winreg = None
    HAS_WINREG = False


# Mapeamento SMBIOSMemoryType (padrão DMTF SMBIOS 3.x) -> nome legível
SMBIOS_MEMORY_TYPES: dict[int, str] = {
    0: "Desconhecido",
    1: "Outro",
    2: "DRAM",
    3: "DRAM Síncrona",
    4: "DRAM Cache",
    5: "EDO",
    6: "EDRAM",
    7: "VRAM",
    8: "SRAM",
    9: "RAM",
    10: "ROM",
    11: "Flash",
    12: "EEPROM",
    13: "FEPROM",
    14: "EPROM",
    15: "CDRAM",
    16: "3DRAM",
    17: "SDRAM",
    18: "SGRAM",
    19: "RDRAM",
    20: "DDR",
    21: "DDR2",
    22: "DDR2 FB-DIMM",
    24: "DDR3",
    25: "FBD2",
    26: "DDR4",
    27: "LPDDR",
    28: "LPDDR2",
    29: "LPDDR3",
    30: "LPDDR4",
    31: "Memória Não-Volátil",
    32: "HBM",
    33: "HBM2",
    34: "DDR5",
    35: "LPDDR5",
    36: "HBM3",
}

LEGACY_MEMORY_TYPES: dict[int, str] = {
    20: "DDR",
    21: "DDR2",
    22: "DDR2 FB-DIMM",
    24: "DDR3",
    26: "DDR4",
    34: "DDR5",
}

MEMORY_FORM_FACTORS: dict[int, str] = {
    8: "DIMM (Desktop)",
    12: "SODIMM (Notebook)",
    13: "RIMM",
    11: "RIMM",
    0: "Integrada / Desconhecido",
}

CHASSIS_NOTEBOOK_CODES = {8, 9, 10, 11, 14, 30, 31, 32}
CHASSIS_DESKTOP_CODES = {3, 4, 5, 6, 7, 15, 16, 35, 36}
CHASSIS_AIO_CODES = {13}
CHASSIS_SERVER_CODES = {17, 23, 28, 29}

CPU_VENDOR_NAMES: dict[str, str] = {
    "GenuineIntel": "Intel (GenuineIntel)",
    "AuthenticAMD": "AMD (AuthenticAMD)",
    "CentaurHauls": "VIA / Centaur",
    "ARM": "ARM",
}

INVALID_OEM_MARKERS = {
    "",
    "none",
    "default string",
    "to be filled by o.e.m.",
    "not specified",
    "not available",
    "system serial number",
    "system product name",
    "system version",
    "system manufacturer",
    "00000000",
    "0",
    "n/a",
}

INTEL_GEN_CODENAMES: dict[int, str] = {
    1: "Nehalem / Westmere",
    2: "Sandy Bridge",
    3: "Ivy Bridge",
    4: "Haswell",
    5: "Broadwell",
    6: "Skylake",
    7: "Kaby Lake",
    8: "Coffee / Whiskey Lake",
    9: "Coffee Lake Refresh",
    10: "Comet / Ice Lake",
    11: "Tiger / Rocket Lake",
    12: "Alder Lake",
    13: "Raptor Lake",
    14: "Raptor Lake Refresh",
}

RYZEN_SERIES_ARCH: dict[int, str] = {
    1: "Série 1000 (Zen)",
    2: "Série 2000 (Zen / Zen+)",
    3: "Série 3000 (Zen 2)",
    4: "Série 4000 (Zen 2)",
    5: "Série 5000 (Zen 3)",
    6: "Série 6000 (Zen 3+)",
    7: "Série 7000 (Zen 4)",
    8: "Série 8000 (Zen 4)",
    9: "Série 9000 (Zen 5)",
}


def _clean_str(value: Any, fallback: str = "Não disponível") -> str:
    """Converte valor em string limpa, removendo caracteres de controle ASCII."""
    if value is None:
        return fallback
    raw = str(value).replace("\x00", "")
    sanitized = "".join(ch if ord(ch) >= 32 and ord(ch) != 127 else " " for ch in raw)
    text = " ".join(sanitized.strip().split())
    return text if text else fallback


def _clean_oem_field(value: Any, fallback: str = "Não disponível") -> str:
    """Limpa valores genéricos de OEM (To be filled by O.E.M., Default string, etc.)."""
    text = _clean_str(value, "")
    if text.lower() in INVALID_OEM_MARKERS:
        return fallback
    return text


def _format_bytes_gb(num_bytes: int | float | None, decimals: int = 2) -> str:
    """Formata bytes em GB (ou TB quando >= 1024 GB)."""
    if not num_bytes or num_bytes <= 0:
        return "Não disponível"
    gb = num_bytes / (1024 ** 3)
    if gb >= 1024:
        return f"{gb / 1024:.{decimals}f} TB ({gb:.0f} GB)"
    return f"{gb:.{decimals}f} GB"


def _format_disk_size(num_bytes: int | float | None) -> str:
    """Formata tamanho de disco físico em GB/TB."""
    if not num_bytes or num_bytes <= 0:
        return "Não disponível"
    gb_bin = num_bytes / (1024 ** 3)
    if gb_bin >= 1024:
        return f"{gb_bin / 1024:.2f} TB ({gb_bin:.0f} GB)"
    return f"{gb_bin:.1f} GB"


def format_uptime(seconds: float) -> str:
    """Converte segundos em formato legível (ex: 1d 04h 22m 15s)."""
    total_seconds = max(0, int(seconds))
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts: list[str] = []
    if days > 0:
        parts.append(f"{days}d")
    parts.append(f"{hours:02d}h")
    parts.append(f"{minutes:02d}m")
    parts.append(f"{secs:02d}s")
    return " ".join(parts)


def _format_wmi_date(raw_date: Any) -> str:
    """Formata datas WMI (YYYYMMDD...) para DD/MM/AAAA."""
    text = _clean_str(raw_date, "")
    if len(text) >= 8 and text[:8].isdigit():
        return f"{text[6:8]}/{text[4:6]}/{text[0:4]}"
    return "Não disponível"


def _read_reg_str(root: int, path: str, value_name: str) -> str:
    """Lê uma string do Registro do Windows de forma segura."""
    if not HAS_WINREG or platform.system() != "Windows":
        return ""
    try:
        with winreg.OpenKey(root, path) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return _clean_str(val, "")
    except OSError:
        return ""


def identificar_geracao_cpu(modelo: str) -> dict[str, Any]:
    """
    Identifica a geração/série do processador a partir do nome oficial (Intel/AMD/ARM).
    Retorna geração legível, compatibilidade aproximada com Windows 11 e faixa etária.
    """
    nome = _clean_str(modelo, "")
    upper = nome.upper()

    # 1. Intel Core Ultra (Série 1 / 2)
    m = re.search(r"CORE(?:\(TM\))?\s+ULTRA\s+[579]\s+(1|2)\d{2}", upper)
    if m:
        serie = int(m.group(1))
        codename = "Meteor Lake" if serie == 1 else "Lunar / Arrow Lake"
        return {
            "geracao": f"Core Ultra — Série {serie} ({codename})",
            "win11_compativel": "Sim (Oficial)",
            "faixa_idade": "moderna",
        }

    # 2. Intel Core 3/5/7 Série 1 (1xxU)
    m = re.search(r"CORE(?:\(TM\))?\s+[357]\s+(1)\d{2}[A-Z]?", upper)
    if m and "I3" not in upper and "I5" not in upper and "I7" not in upper:
        return {
            "geracao": "Intel Core — Série 1 (Raptor Lake-U)",
            "win11_compativel": "Sim (Oficial)",
            "faixa_idade": "moderna",
        }

    # 3. Intel Core i3/i5/i7/i9 (10ª a 14ª geração: i5-1135G7, i7-14700K, i3-10100)
    m = re.search(r"I[3579]-(1[0-4])\d{2,3}", upper)
    if m:
        gen = int(m.group(1))
        cod = INTEL_GEN_CODENAMES.get(gen, "")
        return {
            "geracao": f"{gen}ª Geração ({cod})" if cod else f"{gen}ª Geração",
            "win11_compativel": "Sim (Oficial)",
            "faixa_idade": "moderna" if gen >= 11 else "intermediaria",
        }

    # 4. Intel Core i3/i5/i7/i9 (2ª a 9ª geração: i5-8250U, i7-4790)
    m = re.search(r"I[3579]-([2-9])\d{3}", upper)
    if m:
        gen = int(m.group(1))
        cod = INTEL_GEN_CODENAMES.get(gen, "")
        win11 = "Sim (Oficial)" if gen >= 8 else "Não (Geração antiga)"
        idade = "intermediaria" if gen >= 8 else "antiga"
        return {
            "geracao": f"{gen}ª Geração ({cod})" if cod else f"{gen}ª Geração",
            "win11_compativel": win11,
            "faixa_idade": idade,
        }

    # 5. Intel Core i3/i5/i7 1ª geração (3 dígitos: i5-520M, i7-920)
    if re.search(r"I[357]-\d{3}[A-Z]?\b", upper):
        return {
            "geracao": "1ª Geração (Nehalem / Westmere)",
            "win11_compativel": "Não (Geração antiga)",
            "faixa_idade": "antiga",
        }

    # 6. Intel N-Series modernos (N95, N97, N100, N200, N305)
    m = re.search(r"\b(N95|N97|N100|N150|N200|N300|N305)\b", upper)
    if m:
        return {
            "geracao": f"Intel Série N ({m.group(1)} / Alder Lake-N)",
            "win11_compativel": "Sim (Oficial)",
            "faixa_idade": "moderna",
        }

    # 7. AMD Ryzen AI Série 300
    m = re.search(r"RYZEN\s+AI\s+[579]\s+(?:HX\s+)?(3)\d{2}", upper)
    if m:
        return {
            "geracao": "Ryzen AI Série 300 (Zen 5)",
            "win11_compativel": "Sim (Oficial)",
            "faixa_idade": "moderna",
        }

    # 8. AMD Ryzen 3/5/7/9 (Séries 1000 a 9000)
    m = re.search(r"RYZEN\s+[3579]\s+(?:PRO\s+)?([1-9])\d{3}", upper)
    if m:
        serie = int(m.group(1))
        desc = RYZEN_SERIES_ARCH.get(serie, f"Série {serie}000")
        win11 = "Sim (Oficial)" if serie >= 2 else "Não (1ª geração Ryzen)"
        if serie >= 5:
            idade = "moderna"
        elif serie >= 3:
            idade = "intermediaria"
        else:
            idade = "antiga"
        return {
            "geracao": f"AMD Ryzen {desc}",
            "win11_compativel": win11,
            "faixa_idade": idade,
        }

    # 9. Linhas de entrada / servidor / legado
    if "XEON" in upper:
        return {"geracao": "Intel Xeon (Workstation / Servidor)", "win11_compativel": "Verificar", "faixa_idade": "intermediaria"}
    if "CELERON" in upper or "PENTIUM" in upper:
        is_modern = bool(re.search(r"\b[NJ][4-6]\d{3}\b|\b8505\b|\b7505\b", upper))
        return {
            "geracao": "Intel Linha de Entrada (Celeron / Pentium)",
            "win11_compativel": "Sim (Oficial)" if is_modern else "Verificar / Antiga",
            "faixa_idade": "intermediaria" if is_modern else "antiga",
        }
    if "ATHLON" in upper or "FX-" in upper or "A4-" in upper or "A6-" in upper or "A8-" in upper or "A10-" in upper:
        return {"geracao": "AMD Linha de Entrada / Legado", "win11_compativel": "Verificar / Antiga", "faixa_idade": "antiga"}
    if "CORE 2" in upper or "DUAL-CORE" in upper:
        return {"geracao": "Legado (Pré-Core i)", "win11_compativel": "Não (Geração antiga)", "faixa_idade": "antiga"}
    if "SNAPDRAGON" in upper or "QUALCOMM" in upper:
        return {"geracao": "ARM / Snapdragon", "win11_compativel": "Sim (Windows ARM)", "faixa_idade": "moderna"}

    return {"geracao": "Não identificada", "win11_compativel": "Verificar", "faixa_idade": "intermediaria"}


def avaliar_reinicializacao(uptime_seconds: float) -> dict[str, Any]:
    """Avalia se a máquina está ligada há muito tempo e recomenda reinicialização."""
    dias = max(0.0, uptime_seconds / 86400.0)
    dias_int = int(dias)

    if dias >= 7.0:
        return {
            "nivel": "critico",
            "dias": round(dias, 1),
            "recomendado": True,
            "badge": f"Reiniciar Urgente ({dias_int}d ligado)",
            "mensagem": (
                f"Esta máquina está ligada há {dias_int} dias sem reiniciar. "
                "Recomenda-se clicar em 'Reiniciar' (não apenas 'Desligar', devido à Inicialização Rápida do Windows) "
                "para limpar o kernel, liberar memória e aplicar atualizações pendentes."
            ),
        }
    if dias >= 3.0:
        return {
            "nivel": "atencao",
            "dias": round(dias, 1),
            "recomendado": True,
            "badge": f"Recomendado Reiniciar ({dias_int}d ligado)",
            "mensagem": (
                f"Máquina ligada há {dias_int} dias. Recomenda-se reiniciar em breve "
                "(use a opção 'Reiniciar' do Windows) para manter desempenho e estabilidade."
            ),
        }
    return {
        "nivel": "ok",
        "dias": round(dias, 1),
        "recomendado": False,
        "badge": "Tempo ligado saudável",
        "mensagem": "A máquina foi reiniciada recentemente (< 3 dias). Nenhuma ação necessária.",
    }


def _read_cpu_temperature(root_wmi_conn: Any) -> tuple[str, float | None]:
    """Lê temperatura via MSAcpi_ThermalZoneTemperature (root\\wmi) de forma segura."""
    fallback_msg = "Indisponível (requer Admin/sensor compatível)"
    if root_wmi_conn is None:
        return fallback_msg, None

    temps_c: list[float] = []
    try:
        for zone in root_wmi_conn.MSAcpi_ThermalZoneTemperature():
            try:
                raw_temp = getattr(zone, "CurrentTemperature", None)
                if raw_temp is not None:
                    celsius = (float(raw_temp) / 10.0) - 273.15
                    if 0.0 < celsius < 130.0:
                        temps_c.append(celsius)
            except Exception:
                continue
    except Exception:
        return fallback_msg, None

    if not temps_c:
        return fallback_msg, None

    temp_val = max(temps_c)
    return f"{temp_val:.1f} °C", temp_val


def _read_battery_info(root_wmi_conn: Any) -> dict[str, Any]:
    """Coleta informações de bateria (para notebooks) incluindo estimativa de saúde/desgaste."""
    info: dict[str, Any] = {
        "Presente": False,
        "Nível": "Não possui bateria",
        "Status": "N/A",
        "Saúde Estimada": "N/A",
        "Saúde Pct": None,
    }
    try:
        batt = psutil.sensors_battery()
        if batt is not None:
            info["Presente"] = True
            info["Nível"] = f"{batt.percent:.0f}%"
            info["Status"] = "Conectada à energia (Carregando / AC)" if batt.power_plugged else "Usando bateria"
    except Exception:
        pass

    # Tenta ler saúde/desgaste via root\wmi (BatteryStaticData vs BatteryFullChargedCapacity)
    if info["Presente"] and root_wmi_conn is not None:
        try:
            designed = 0
            full_charged = 0
            for st in root_wmi_conn.BatteryStaticData():
                val = getattr(st, "DesignedCapacity", None)
                if val and int(val) > 0:
                    designed = int(val)
                    break
            for fc in root_wmi_conn.BatteryFullChargedCapacity():
                val = getattr(fc, "FullChargedCapacity", None)
                if val and int(val) > 0:
                    full_charged = int(val)
                    break
            if designed > 0 and full_charged > 0:
                health_pct = min(100.0, (full_charged / designed) * 100.0)
                wear_pct = max(0.0, 100.0 - health_pct)
                info["Saúde Pct"] = round(health_pct, 1)
                info["Saúde Estimada"] = f"{health_pct:.0f}% da capacidade original ({wear_pct:.0f}% desgaste)"
        except Exception:
            pass

    return info


def _read_smart_predict_status(root_wmi_conn: Any) -> tuple[bool, list[dict[str, Any]]]:
    """Lê MSStorageDriver_FailurePredictStatus no namespace root\\wmi (requer Admin)."""
    if root_wmi_conn is None:
        return False, []

    entries: list[dict[str, Any]] = []
    try:
        for item in root_wmi_conn.MSStorageDriver_FailurePredictStatus():
            try:
                instance = _clean_str(getattr(item, "InstanceName", None), "").upper()
                predict_failure = bool(getattr(item, "PredictFailure", False))
                reason = int(getattr(item, "Reason", 0) or 0)
                entries.append({"instance": instance, "predict_failure": predict_failure, "reason": reason})
            except Exception:
                continue
        return len(entries) > 0, entries
    except Exception:
        return False, []


def _read_msft_physical_disks(storage_wmi_conn: Any) -> dict[str, dict[str, str]]:
    """
    Lê MSFT_PhysicalDisk (root\\Microsoft\\Windows\\Storage) para distinguir com precisão
    NVMe SSD, SSD SATA e HD Mecânico (HDD), além do HealthStatus sem precisar de Admin.
    """
    result: dict[str, dict[str, str]] = {}
    if storage_wmi_conn is None:
        return result

    media_map = {3: "HD Mecânico (HDD)", 4: "SSD", 5: "SCM"}
    bus_map = {7: "USB", 8: "RAID", 11: "SATA", 17: "NVMe"}
    health_map = {0: "Healthy", 1: "Warning", 2: "Unhealthy"}

    try:
        for disk in storage_wmi_conn.MSFT_PhysicalDisk():
            try:
                fname = _clean_str(getattr(disk, "FriendlyName", None), "").lower()
                if not fname:
                    continue
                mtype = int(getattr(disk, "MediaType", 0) or 0)
                btype = int(getattr(disk, "BusType", 0) or 0)
                hstat = getattr(disk, "HealthStatus", None)

                media_str = media_map.get(mtype, "")
                bus_str = bus_map.get(btype, "")

                if bus_str == "NVMe":
                    tipo_final = "SSD NVMe"
                elif media_str == "SSD" and bus_str:
                    tipo_final = f"SSD {bus_str}"
                elif media_str:
                    tipo_final = media_str
                elif bus_str:
                    tipo_final = bus_str
                else:
                    tipo_final = "Desconhecido"

                health_str = health_map.get(int(hstat), "") if hstat is not None else ""
                result[fname] = {"tipo": tipo_final, "health": health_str}
            except Exception:
                continue
    except Exception:
        pass

    return result


def _infer_disk_type(modelo: str, interface: str, msft_info: dict[str, str] | None) -> str:
    """Determina se o disco é SSD NVMe, SSD SATA ou HD Mecânico (HDD)."""
    if msft_info and msft_info.get("tipo") and msft_info["tipo"] != "Desconhecido":
        return msft_info["tipo"]

    upper = f"{modelo} {interface}".upper()
    if "NVME" in upper or "PCIE" in upper:
        return "SSD NVMe"
    if "SSD" in upper or "SOLID STATE" in upper or "M.2" in upper or "EVO" in upper or "SA400" in upper or "BX500" in upper:
        return "SSD"
    if "USB" in upper:
        return "Disco Externo (USB)"
    if any(k in upper for k in ("BARRACUDA", "WD BLUE", "WDC WD", "TOSHIBA MQ", "HDD", "ST1000", "ST2000", "ST500")):
        return "HD Mecânico (HDD)"
    return "Não identificado"


def _evaluate_disk_health(
    wmi_status: str,
    pnp_device_id: str,
    disk_index: int,
    smart_available: bool,
    smart_entries: list[dict[str, Any]],
    msft_health: str = "",
) -> tuple[str, str, str]:
    """Avalia a saúde de um disco combinando Win32_DiskDrive, MSFT_PhysicalDisk e S.M.A.R.T."""
    status_norm = wmi_status.strip().lower()
    warn_keywords = ("pred fail", "degraded", "error", "stressed", "nonrecover", "lost comm")
    is_wmi_warn = any(k in status_norm for k in warn_keywords) or msft_health in ("Warning", "Unhealthy")
    is_wmi_ok = status_norm == "ok" or msft_health == "Healthy"

    matched_smart: dict[str, Any] | None = None
    if smart_available and smart_entries:
        pnp_norm = pnp_device_id.strip().upper()
        if pnp_norm:
            for entry in smart_entries:
                inst = entry["instance"]
                if pnp_norm in inst or (len(pnp_norm) > 12 and pnp_norm[:20] in inst):
                    matched_smart = entry
                    break
        if matched_smart is None and disk_index < len(smart_entries):
            matched_smart = smart_entries[disk_index]

    if matched_smart is not None:
        if matched_smart["predict_failure"]:
            return "Atenção", "warn", "S.M.A.R.T.: Alerta de falha prevista"
        if is_wmi_warn:
            return "Atenção", "warn", f"WMI: {wmi_status or msft_health} | S.M.A.R.T.: OK"
        return "Saudável / OK", "ok", "S.M.A.R.T.: Saudável"

    if is_wmi_warn:
        return "Atenção", "warn", f"Status: {wmi_status or msft_health} | Execute como Admin para S.M.A.R.T."
    if is_wmi_ok:
        return "Saudável / OK", "ok", "Execute como Admin para S.M.A.R.T."
    return "Execute como Admin para S.M.A.R.T.", "unknown", "Execute como Admin para S.M.A.R.T."


def _get_registry_gpu_vram() -> dict[str, int]:
    """Lê a VRAM 64-bit das GPUs no Registro do Windows (evita limite de 4 GB do AdapterRAM)."""
    vram_map: dict[str, int] = {}
    if not HAS_WINREG or platform.system() != "Windows":
        return vram_map

    base_path = r"SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as root_key:
            index = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(root_key, index)
                    index += 1
                except OSError:
                    break
                if not subkey_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root_key, subkey_name) as gpu_key:
                        try:
                            desc, _ = winreg.QueryValueEx(gpu_key, "DriverDesc")
                        except OSError:
                            continue
                        vram_bytes = 0
                        for reg_val in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                val, _ = winreg.QueryValueEx(gpu_key, reg_val)
                                if isinstance(val, int) and val > 0:
                                    vram_bytes = val
                                    break
                                if isinstance(val, bytes) and len(val) >= 4:
                                    vram_bytes = int.from_bytes(val[:8], "little", signed=False)
                                    if vram_bytes > 0:
                                        break
                            except OSError:
                                continue
                        if desc and vram_bytes > 0:
                            vram_map[_clean_str(desc, "").lower()] = vram_bytes
                except OSError:
                    continue
    except OSError:
        pass
    return vram_map


def _get_local_ip() -> str:
    """Obtém o endereço IPv4 local principal da máquina."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    try:
        for _, addrs in psutil.net_if_addrs().items():
            for addr in addrs:
                if addr.family == socket.AF_INET and not addr.address.startswith(("127.", "169.254.")):
                    return addr.address
    except Exception:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return "Não disponível"


def _get_network_interfaces() -> list[dict[str, str]]:
    """Lista adaptadores de rede com endereço IPv4 (reservado para versões futuras)."""
    interfaces: list[dict[str, str]] = []
    try:
        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        for iface_name, addr_list in addrs.items():
            iface_stat = stats.get(iface_name)
            is_up = bool(iface_stat and iface_stat.isup)
            ipv4 = ""
            mac = ""
            for addr in addr_list:
                if addr.family == socket.AF_INET and not addr.address.startswith("127."):
                    ipv4 = addr.address
                elif getattr(psutil, "AF_LINK", -1) == addr.family:
                    mac = addr.address
            if ipv4:
                speed = f"{iface_stat.speed} Mbps" if iface_stat and iface_stat.speed > 0 else "N/A"
                interfaces.append({
                    "Adaptador": iface_name,
                    "Status": "Ativo" if is_up else "Inativo",
                    "IPv4": ipv4,
                    "MAC": mac or "N/A",
                    "Velocidade": speed,
                })
    except Exception:
        pass
    return interfaces


def get_live_metrics(
    need_cpu: bool = True,
    need_ram: bool = True,
    need_uptime: bool = True,
) -> dict[str, Any]:
    """Coleta apenas as métricas rápidas necessárias para a aba visível."""
    metrics: dict[str, Any] = {}

    if need_cpu:
        cpu_percent = 0.0
        cpu_freq_current = "N/A"
        try:
            cpu_percent = psutil.cpu_percent(interval=None)
        except Exception:
            pass
        try:
            freq = psutil.cpu_freq()
            if freq and freq.current:
                cpu_freq_current = f"{freq.current:.0f} MHz ({freq.current / 1000:.2f} GHz)"
        except Exception:
            pass
        metrics["cpu_percent"] = cpu_percent
        metrics["cpu_freq_current"] = cpu_freq_current

    if need_ram:
        ram_percent = 0.0
        ram_used_gb = "N/A"
        ram_avail_gb = "N/A"
        try:
            vm = psutil.virtual_memory()
            ram_percent = vm.percent
            ram_used_gb = _format_bytes_gb(vm.used)
            ram_avail_gb = _format_bytes_gb(vm.available)
        except Exception:
            pass
        metrics["ram_percent"] = ram_percent
        metrics["ram_used_gb"] = ram_used_gb
        metrics["ram_avail_gb"] = ram_avail_gb

    if need_uptime:
        uptime_str = "N/A"
        uptime_secs = 0.0
        try:
            uptime_secs = max(0.0, time.time() - psutil.boot_time())
            uptime_str = format_uptime(uptime_secs)
        except Exception:
            pass
        metrics["uptime"] = uptime_str
        metrics["uptime_seconds"] = uptime_secs

    try:
        io = psutil.disk_io_counters()
        if io:
            metrics["disk_io_bytes"] = int(io.read_bytes) + int(io.write_bytes)
    except Exception:
        pass

    return metrics


@dataclass
class HardwareSpecs:
    """Estrutura consolidada V2 de todas as especificações e diagnósticos."""
    coletado_em: str = ""
    hostname: str = ""
    equipamento: dict[str, Any] = field(default_factory=dict)
    resumo: dict[str, str] = field(default_factory=dict)
    cpu: dict[str, Any] = field(default_factory=dict)
    placa_mae: dict[str, str] = field(default_factory=dict)
    bios: dict[str, str] = field(default_factory=dict)
    ram: dict[str, Any] = field(default_factory=dict)
    ram_perfil: dict[str, Any] = field(default_factory=dict)
    ram_modulos: list[dict[str, str]] = field(default_factory=list)
    gpus: list[dict[str, str]] = field(default_factory=list)
    discos_fisicos: list[dict[str, str]] = field(default_factory=list)
    particoes: list[dict[str, Any]] = field(default_factory=list)
    sistema: dict[str, str] = field(default_factory=dict)
    rede_interfaces: list[dict[str, str]] = field(default_factory=list)
    uptime_seconds: float = 0.0
    reinicializacao: dict[str, Any] = field(default_factory=dict)
    suporte_so: dict[str, Any] = field(default_factory=dict)
    sugestoes_upgrade: list[dict[str, str]] = field(default_factory=list)


def avaliar_suporte_so(
    os_nome: str,
    os_versao: str = "",
    os_build: str = "",
    win11_compativel: str = "Verificar",
) -> dict[str, Any]:
    """
    Avalia o ciclo de vida e risco de segurança do Sistema Operacional.
    O Windows 10 encerrou o suporte oficial gratuito em 14/10/2025.
    """
    nome_upper = (os_nome or "").upper()
    is_ltsc = "LTSC" in nome_upper or "LTSB" in nome_upper
    build_num = 0
    for source in (os_build, os_versao):
        m = re.search(r"\b(1\d{4}|2\d{4})\b", str(source or ""))
        if m:
            build_num = int(m.group(1))
            break

    is_win10 = ("WINDOWS 10" in nome_upper) or (10240 <= build_num <= 19045 and "WINDOWS 11" not in nome_upper)

    if is_win10 and not is_ltsc:
        if "SIM" in (win11_compativel or "").upper():
            acao_cpu = "O processador é compatível com Windows 11 — recomenda-se atualizar o sistema."
        else:
            acao_cpu = (
                "O processador não tem suporte oficial ao Windows 11 — "
                "recomenda-se planejar substituição do equipamento ou migração para sistema com suporte ativo."
            )
        return {
            "eh_win10": True,
            "nivel": "critico",
            "badge": "Windows 10 — Fim de Suporte (Risco de Segurança)",
            "mensagem": (
                "O suporte oficial do Windows 10 encerrou em 14/10/2025. "
                "Sem atualizações de segurança da Microsoft, este computador fica vulnerável a ataques, "
                f"ransomware e falhas críticas. {acao_cpu}"
            ),
        }

    if is_win10 and is_ltsc:
        return {
            "eh_win10": True,
            "nivel": "atencao",
            "badge": "Windows 10 LTSC — Verificar ciclo de suporte",
            "mensagem": (
                "Edição LTSC/LTSB detectada. Verifique se a licença possui suporte estendido ativo "
                "e mantenha as atualizações de segurança corporativas em dia."
            ),
        }

    return {
        "eh_win10": False,
        "nivel": "ok",
        "badge": "Sistema com suporte ativo",
        "mensagem": "Sistema operacional dentro do ciclo de suporte de segurança.",
    }


def gerar_sugestoes_upgrade(specs: HardwareSpecs) -> list[dict[str, str]]:
    """
    Gera recomendações técnicas priorizadas de upgrade e manutenção a partir dos dados reais.
    """
    sugestoes: list[dict[str, str]] = []

    # 0. Risco de Segurança — Windows 10 Fim de Suporte (Prioridade ALTA)
    sup_so = specs.suporte_so or {}
    if sup_so.get("eh_win10"):
        sugestoes.append({
            "prioridade": "ALTA" if sup_so.get("nivel") == "critico" else "MÉDIA",
            "categoria": "Segurança / SO",
            "titulo": sup_so.get("badge", "Windows 10 — Fim de Suporte"),
            "detalhe": sup_so.get("mensagem", ""),
        })

    # 1. Saúde S.M.A.R.T. dos discos (Prioridade ALTA)
    for d in specs.discos_fisicos:
        if d.get("Saúde Nível") == "warn":
            sugestoes.append({
                "prioridade": "ALTA",
                "categoria": "Armazenamento",
                "titulo": f"Substituição preventiva do disco ({d.get('Modelo', 'Disco')})",
                "detalhe": (
                    "O disco apresentou alerta de saúde WMI/S.M.A.R.T. "
                    "Faça backup imediato dos dados e planeje a troca por um SSD novo."
                ),
            })

    # 2. Disco mecânico HDD detectado (Prioridade ALTA)
    hdds = [d for d in specs.discos_fisicos if "HDD" in str(d.get("Tipo Disco", "")).upper()]
    ssds = [d for d in specs.discos_fisicos if "SSD" in str(d.get("Tipo Disco", "")).upper() or "NVME" in str(d.get("Tipo Disco", "")).upper()]
    if hdds and not ssds:
        sugestoes.append({
            "prioridade": "ALTA",
            "categoria": "Armazenamento",
            "titulo": "Trocar HD Mecânico por SSD (ganho imediato de velocidade)",
            "detalhe": (
                f"Detectado apenas HD mecânico ({hdds[0].get('Modelo', 'HDD')}). "
                "Migrar o sistema operacional para um SSD SATA ou NVMe é o upgrade de melhor custo-benefício."
            ),
        })

    # 3. Partições quase cheias
    for p in specs.particoes:
        pct = float(p.get("Percentual", 0.0) or 0.0)
        if pct >= 90.0:
            sugestoes.append({
                "prioridade": "ALTA",
                "categoria": "Armazenamento",
                "titulo": f"Unidade {p.get('Dispositivo', '')} com espaço crítico ({pct:.1f}% usado)",
                "detalhe": f"Apenas {p.get('Livre', 'N/A')} livres de {p.get('Total', 'N/A')}. Faça limpeza ou amplie o armazenamento.",
            })
        elif pct >= 82.0:
            sugestoes.append({
                "prioridade": "MÉDIA",
                "categoria": "Armazenamento",
                "titulo": f"Unidade {p.get('Dispositivo', '')} ficando cheia ({pct:.1f}% usado)",
                "detalhe": f"Restam {p.get('Livre', 'N/A')} livres. Monitore ou considere expansão de disco.",
            })

    # 4. Memória RAM (quantidade + perfil de slots/formato/canal)
    ram_total_bytes = int(specs.ram.get("Total Bytes", 0) or 0)
    ram_gb = ram_total_bytes / (1024 ** 3) if ram_total_bytes > 0 else 0.0
    ram_pct = float(specs.ram.get("Percentual", 0.0) or 0.0)
    perfil = specs.ram_perfil or {}
    slots_livres = perfil.get("Slots Livres Num")
    tipo_ram = perfil.get("Tipo Principal", "DDR4")
    formato_ram = perfil.get("Formato", "")
    vel_ram = perfil.get("Velocidade Atual", "")
    e_notebook = bool(specs.equipamento.get("É Notebook"))
    formato_dica = formato_ram if formato_ram and "Desconhecido" not in formato_ram else ("SODIMM (Notebook)" if e_notebook else "DIMM (Desktop)")
    spec_pente = " ".join(x for x in (tipo_ram if tipo_ram != "Desconhecido" else "", vel_ram if vel_ram != "N/A" else "", formato_dica) if x)

    if 0 < ram_gb <= 4.5:
        dica_slot = (
            f"Há {slots_livres} slot(s) livre(s) — adicione módulo {spec_pente}."
            if isinstance(slots_livres, int) and slots_livres > 0
            else f"Verifique os slots disponíveis para instalar pelo menos 8 GB ou 16 GB ({spec_pente})."
        )
        sugestoes.append({
            "prioridade": "ALTA",
            "categoria": "Memória RAM",
            "titulo": f"Memória RAM insuficiente ({ram_gb:.1f} GB) — Upgrade recomendado para 8 GB ou 16 GB",
            "detalhe": f"Com {ram_gb:.1f} GB o Windows 10/11 sofre gargalo constante. {dica_slot}",
        })
    elif 4.5 < ram_gb <= 8.5:
        prio = "ALTA" if ram_pct >= 80.0 else "MÉDIA"
        if isinstance(slots_livres, int) and slots_livres > 0:
            dica_slot = (
                f"Há {slots_livres} slot(s) livre(s): basta adicionar +1 pente de 8 GB ({spec_pente}) "
                "para chegar a 16 GB e ativar Dual Channel."
            )
        elif isinstance(slots_livres, int) and slots_livres == 0:
            dica_slot = f"Todos os slots estão ocupados: será necessário substituir os pentes atuais por kit 2x8 GB ({spec_pente})."
        else:
            dica_slot = f"Recomendado expandir para 16 GB ({spec_pente}) para multitarefa fluida e uso corporativo."
        sugestoes.append({
            "prioridade": prio,
            "categoria": "Memória RAM",
            "titulo": f"Upgrade de RAM para 16 GB recomendado (atual: {ram_gb:.1f} GB | uso: {ram_pct:.0f}%)",
            "detalhe": dica_slot,
        })
    elif ram_pct >= 88.0:
        sugestoes.append({
            "prioridade": "MÉDIA",
            "categoria": "Memória RAM",
            "titulo": f"Alto consumo de memória RAM ({ram_pct:.1f}% em uso)",
            "detalhe": f"Mesmo com {ram_gb:.0f} GB instalados, o uso atual está elevado. Avalie programas abertos ou expansão para 32 GB.",
        })

    if perfil.get("Alerta Frequência"):
        sugestoes.append({
            "prioridade": "BAIXA",
            "categoria": "Memória RAM",
            "titulo": "Memória operando abaixo da velocidade nominal",
            "detalhe": str(perfil["Alerta Frequência"]),
        })

    # 5. Recomendação de reinicialização (Uptime)
    reinit = specs.reinicializacao or {}
    if reinit.get("recomendado"):
        sugestoes.append({
            "prioridade": "ALTA" if reinit.get("nivel") == "critico" else "MÉDIA",
            "categoria": "Reinicialização",
            "titulo": reinit.get("badge", "Recomendado reiniciar a máquina"),
            "detalhe": reinit.get("mensagem", "Reinicie o computador para manter estabilidade."),
        })

    # 6. Temperatura da CPU
    temp_c = specs.cpu.get("Temperatura C")
    if isinstance(temp_c, (int, float)) and temp_c >= 82.0:
        sugestoes.append({
            "prioridade": "ALTA",
            "categoria": "Temperatura",
            "titulo": f"Temperatura da CPU elevada ({temp_c:.1f} °C)",
            "detalhe": "Recomenda-se verificar limpeza interna do cooler/saídas de ar e troca de pasta térmica.",
        })

    # 7. Idade / Geração do Processador
    if specs.cpu.get("Faixa Idade") == "antiga":
        sugestoes.append({
            "prioridade": "MÉDIA",
            "categoria": "Processador",
            "titulo": f"Plataforma antiga ({specs.cpu.get('Geração', 'CPU legada')})",
            "detalhe": (
                f"Compatibilidade Windows 11: {specs.cpu.get('Compatível Windows 11', 'Verificar')}. "
                "Avalie o custo-benefício antes de investir alto em peças — pode compensar planejar renovação do equipamento."
            ),
        })

    # 8. Saúde da bateria (apenas notebooks)
    batt = specs.equipamento.get("Bateria") or {}
    batt_health = batt.get("Saúde Pct")
    if batt.get("Presente") and isinstance(batt_health, (int, float)) and batt_health < 60.0:
        sugestoes.append({
            "prioridade": "MÉDIA",
            "categoria": "Bateria",
            "titulo": f"Bateria com desgaste acentuado ({batt_health:.0f}% da capacidade original)",
            "detalhe": "A autonomia fora da tomada está reduzida. Considere a substituição da bateria do notebook.",
        })

    if not sugestoes:
        sugestoes.append({
            "prioridade": "INFO",
            "categoria": "Geral",
            "titulo": "Equipamento bem equilibrado!",
            "detalhe": "Nenhum gargalo crítico ou manutenção urgente foi identificado no momento.",
        })
    else:
        # Se houver apenas alertas operacionais (ex.: Reiniciar) sem necessidade de hardware,
        # informa explicitamente que o hardware principal está bem dimensionado.
        hardware_cats = {"Armazenamento", "Memória RAM", "Processador", "Segurança / SO"}
        has_hw_upgrade = any(
            s.get("categoria") in hardware_cats and s.get("prioridade") in ("ALTA", "MÉDIA")
            for s in sugestoes
        )
        if not has_hw_upgrade:
            if "Single Channel" in str(perfil.get("Canal", "")) and ram_gb >= 8.0:
                sugestoes.append({
                    "prioridade": "BAIXA",
                    "categoria": "Memória RAM",
                    "titulo": "Memória operando em Single Channel (expansão opcional)",
                    "detalhe": (
                        f"Apesar de ter {ram_gb:.0f} GB, há apenas 1 módulo instalado. "
                        f"Adicionar um 2º módulo ({spec_pente}) ativa o Dual Channel e melhora o desempenho gráfico/multitarefa."
                    ),
                })
            sugestoes.append({
                "prioridade": "INFO",
                "categoria": "Hardware",
                "titulo": "Hardware principal bem dimensionado (sem gargalos críticos)",
                "detalhe": (
                    f"CPU ({specs.cpu.get('Geração', 'moderna')}) e RAM ({ram_gb:.1f} GB) atendem bem ao uso diário e corporativo. "
                    "Upgrade para 32 GB só é necessário em cargas pesadas (VMs, edição de vídeo, CAD)."
                ),
            })

    return sugestoes


def avaliar_checklist_diagnostico(specs: HardwareSpecs) -> list[dict[str, str]]:
    """Retorna um checklist técnico objetivo dos 5 pilares avaliados na máquina."""
    items: list[dict[str, str]] = []

    # 1. Sistema Operacional
    sup = specs.suporte_so or {}
    if sup.get("eh_win10"):
        items.append({
            "pilar": "Sistema Operacional",
            "status": "CRÍTICO" if sup.get("nivel") == "critico" else "ATENÇÃO",
            "resumo": str(sup.get("badge", "Windows 10 — Fim de Suporte")),
        })
    else:
        items.append({
            "pilar": "Sistema Operacional",
            "status": "OK",
            "resumo": f"{specs.sistema.get('Sistema Operacional', 'Windows')} — Suporte ativo",
        })

    # 2. Processador
    idade = specs.cpu.get("Faixa Idade", "intermediaria")
    gen = specs.cpu.get("Geração", "Não identificada")
    win11 = specs.cpu.get("Compatível Windows 11", "Verificar")
    items.append({
        "pilar": "Processador (CPU)",
        "status": "ATENÇÃO" if idade == "antiga" else "OK",
        "resumo": f"{gen}  •  Win 11: {win11}",
    })

    # 3. Memória RAM
    ram_bytes = int(specs.ram.get("Total Bytes", 0) or 0)
    ram_gb = ram_bytes / (1024 ** 3) if ram_bytes > 0 else 0.0
    ram_pct = float(specs.ram.get("Percentual", 0.0) or 0.0)
    if 0 < ram_gb <= 4.5 or (ram_gb <= 8.5 and ram_pct >= 80.0):
        ram_st = "CRÍTICO"
    elif ram_gb <= 8.5 or ram_pct >= 88.0:
        ram_st = "ATENÇÃO"
    else:
        ram_st = "OK"
    slots_livres = (specs.ram_perfil or {}).get("Slots Livres", "N/A")
    items.append({
        "pilar": "Memória RAM",
        "status": ram_st,
        "resumo": f"{specs.ram.get('Total Instalado', 'N/A')} ({ram_pct:.0f}% em uso)  •  Slots livres: {slots_livres}",
    })

    # 4. Armazenamento
    has_warn_disk = any(d.get("Saúde Nível") == "warn" for d in specs.discos_fisicos)
    hdds = [d for d in specs.discos_fisicos if "HDD" in str(d.get("Tipo Disco", "")).upper()]
    ssds = [d for d in specs.discos_fisicos if "SSD" in str(d.get("Tipo Disco", "")).upper() or "NVME" in str(d.get("Tipo Disco", "")).upper()]
    max_part = max((float(p.get("Percentual", 0.0) or 0.0) for p in specs.particoes), default=0.0)
    if has_warn_disk or max_part >= 90.0 or (hdds and not ssds):
        arm_st = "CRÍTICO"
    elif max_part >= 82.0:
        arm_st = "ATENÇÃO"
    else:
        arm_st = "OK"
    if specs.discos_fisicos:
        arm_desc = ", ".join(f"{d.get('Tipo Disco', 'Disco')} ({d.get('Tamanho', 'N/A')})" for d in specs.discos_fisicos[:2])
    elif specs.particoes:
        arm_desc = f"Partição principal {max_part:.0f}% usada ({specs.particoes[0].get('Livre', 'N/A')} livres)"
    else:
        arm_desc = "Sem leitura de disco"
    items.append({
        "pilar": "Armazenamento",
        "status": arm_st,
        "resumo": arm_desc,
    })

    # 5. Reinicialização
    reinit = specs.reinicializacao or {}
    r_niv = reinit.get("nivel", "ok")
    items.append({
        "pilar": "Reinicialização (Uptime)",
        "status": "CRÍTICO" if r_niv == "critico" else ("ATENÇÃO" if r_niv == "atencao" else "OK"),
        "resumo": str(reinit.get("badge", "Tempo ligado saudável")),
    })

    return items


def coletar_especificacoes() -> HardwareSpecs:
    """
    Coleta todas as especificações de hardware, perfil de memória, tipo/versão do equipamento,
    geração do processador, saúde de discos e recomendações de upgrade.
    """
    specs = HardwareSpecs(
        coletado_em=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        hostname=socket.gethostname(),
    )

    com_initialized = False
    wmi_conn = None
    root_wmi_conn = None
    storage_wmi_conn = None

    if platform.system() == "Windows":
        if HAS_PYTHONCOM:
            try:
                pythoncom.CoInitialize()
                com_initialized = True
            except Exception:
                pass
        try:
            import wmi  # Importação tardia para não bloquear abertura da janela
            wmi_conn = wmi.WMI()
            try:
                root_wmi_conn = wmi.WMI(namespace=r"root\wmi")
            except Exception:
                root_wmi_conn = None
            try:
                storage_wmi_conn = wmi.WMI(namespace=r"root\Microsoft\Windows\Storage")
            except Exception:
                storage_wmi_conn = None
        except Exception:
            wmi_conn = None

    try:
        # --------------------------------------------------------------
        # 0. Equipamento (Notebook vs. Desktop, Modelo/Versão, Service Tag, Bateria)
        # --------------------------------------------------------------
        eq_fabricante = "Não disponível"
        eq_modelo = "Não disponível"
        eq_versao = "Não disponível"
        eq_familia = "Não disponível"
        eq_serial = "Não disponível"
        eq_dominio = "Não disponível"
        eq_usuario = "Não disponível"
        chassis_codes: list[int] = []

        try:
            eq_usuario = getpass.getuser()
        except Exception:
            pass

        if wmi_conn is not None:
            try:
                for cs in wmi_conn.query("SELECT Manufacturer, Model, Domain, UserName, SystemFamily FROM Win32_ComputerSystem"):
                    eq_fabricante = _clean_oem_field(getattr(cs, "Manufacturer", None))
                    eq_modelo = _clean_oem_field(getattr(cs, "Model", None))
                    eq_dominio = _clean_oem_field(getattr(cs, "Domain", None))
                    eq_familia = _clean_oem_field(getattr(cs, "SystemFamily", None))
                    u = _clean_str(getattr(cs, "UserName", None), "")
                    if u:
                        eq_usuario = u
                    break
            except Exception:
                pass

            try:
                for prod in wmi_conn.query("SELECT Vendor, Name, Version, IdentifyingNumber FROM Win32_ComputerSystemProduct"):
                    if eq_fabricante == "Não disponível":
                        eq_fabricante = _clean_oem_field(getattr(prod, "Vendor", None))
                    prod_name = _clean_oem_field(getattr(prod, "Name", None))
                    if eq_modelo == "Não disponível" and prod_name != "Não disponível":
                        eq_modelo = prod_name
                    eq_versao = _clean_oem_field(getattr(prod, "Version", None))
                    eq_serial = _clean_oem_field(getattr(prod, "IdentifyingNumber", None))
                    break
            except Exception:
                pass

            try:
                for enc in wmi_conn.query("SELECT ChassisTypes, SerialNumber FROM Win32_SystemEnclosure"):
                    raw_types = getattr(enc, "ChassisTypes", None)
                    if raw_types:
                        chassis_codes = [int(c) for c in raw_types]
                    if eq_serial == "Não disponível":
                        eq_serial = _clean_oem_field(getattr(enc, "SerialNumber", None))
                    break
            except Exception:
                pass

        # Fallback via Registro do Windows para dados do equipamento (funciona mesmo sem WMI)
        if platform.system() == "Windows" and HAS_WINREG:
            bios_reg = r"HARDWARE\DESCRIPTION\System\BIOS"
            if eq_fabricante == "Não disponível":
                eq_fabricante = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg, "SystemManufacturer"))
            if eq_modelo == "Não disponível":
                eq_modelo = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg, "SystemProductName"))
            if eq_versao == "Não disponível":
                eq_versao = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg, "SystemVersion"))
            if eq_familia == "Não disponível":
                eq_familia = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg, "SystemFamily"))

        bateria_info = _read_battery_info(root_wmi_conn)

        # Classificação Notebook vs. Desktop vs. All-in-One vs. Servidor
        chassis_set = set(chassis_codes)
        if chassis_set & CHASSIS_NOTEBOOK_CODES:
            if 30 in chassis_set:
                eq_tipo = "Tablet / 2-em-1"
            elif 31 in chassis_set or 32 in chassis_set:
                eq_tipo = "Notebook Conversível"
            else:
                eq_tipo = "Notebook"
            e_notebook = True
        elif chassis_set & CHASSIS_AIO_CODES:
            eq_tipo = "All-in-One"
            e_notebook = False
        elif chassis_set & CHASSIS_SERVER_CODES:
            eq_tipo = "Servidor"
            e_notebook = False
        elif chassis_set & CHASSIS_DESKTOP_CODES:
            eq_tipo = "Desktop"
            e_notebook = False
        elif bateria_info.get("Presente"):
            eq_tipo = "Notebook"
            e_notebook = True
        else:
            eq_tipo = "Desktop"
            e_notebook = False

        # Monta nome comercial legível (ex.: Lenovo onde Version="IdeaPad 3" e Model="82MD")
        partes_nome: list[str] = []
        if eq_fabricante != "Não disponível":
            partes_nome.append(eq_fabricante)
        if eq_versao != "Não disponível" and eq_versao.lower() not in eq_modelo.lower() and len(eq_versao) >= 3:
            if eq_modelo != "Não disponível":
                partes_nome.append(f"{eq_versao} ({eq_modelo})")
            else:
                partes_nome.append(eq_versao)
        elif eq_modelo != "Não disponível":
            partes_nome.append(eq_modelo)
        nome_completo_eq = " ".join(partes_nome) if partes_nome else "Não identificado"

        versao_linha = eq_versao if eq_versao != "Não disponível" else eq_familia

        specs.equipamento = {
            "Tipo": eq_tipo,
            "É Notebook": e_notebook,
            "Fabricante": eq_fabricante,
            "Modelo": eq_modelo,
            "Versão / Linha": versao_linha,
            "Nome Completo": nome_completo_eq,
            "Número de Série (Service Tag)": eq_serial,
            "Usuário Atual": eq_usuario,
            "Domínio / Grupo": eq_dominio,
            "Bateria": bateria_info,
        }

        # --------------------------------------------------------------
        # 1. Processador (CPU) + Geração + Temperatura
        # --------------------------------------------------------------
        cpu_modelo = _clean_str(platform.processor(), "Não identificado")
        cpu_fabricante = "Não disponível"
        cpu_socket = "Não disponível"
        cpu_cache_l2 = "Não disponível"
        cpu_cache_l3 = "Não disponível"
        wmi_max_mhz = None
        wmi_cur_mhz = None
        wmi_cores = None
        wmi_threads = None

        if wmi_conn is not None:
            try:
                cpu_rows = wmi_conn.query(
                    "SELECT Name, Manufacturer, SocketDesignation, MaxClockSpeed, "
                    "CurrentClockSpeed, NumberOfCores, NumberOfLogicalProcessors, "
                    "L2CacheSize, L3CacheSize FROM Win32_Processor"
                )
                for cpu in cpu_rows:
                    cpu_modelo = _clean_str(getattr(cpu, "Name", None), cpu_modelo)
                    raw_mfg = _clean_str(getattr(cpu, "Manufacturer", None), "Não disponível")
                    cpu_fabricante = CPU_VENDOR_NAMES.get(raw_mfg, raw_mfg)
                    cpu_socket = _clean_str(getattr(cpu, "SocketDesignation", None), "Não disponível")
                    wmi_max_mhz = getattr(cpu, "MaxClockSpeed", None)
                    wmi_cur_mhz = getattr(cpu, "CurrentClockSpeed", None)
                    wmi_cores = getattr(cpu, "NumberOfCores", None)
                    wmi_threads = getattr(cpu, "NumberOfLogicalProcessors", None)
                    l2 = getattr(cpu, "L2CacheSize", None)
                    l3 = getattr(cpu, "L3CacheSize", None)
                    if l2 and int(l2) > 0:
                        cpu_cache_l2 = f"{int(l2) / 1024:.1f} MB" if int(l2) >= 1024 else f"{l2} KB"
                    if l3 and int(l3) > 0:
                        cpu_cache_l3 = f"{int(l3) / 1024:.1f} MB" if int(l3) >= 1024 else f"{l3} KB"
                    break
            except Exception:
                pass

        if platform.system() == "Windows" and HAS_WINREG:
            if wmi_conn is None or cpu_modelo in ("Não identificado", platform.processor()):
                reg_cpu = _read_reg_str(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                    "ProcessorNameString",
                )
                if reg_cpu:
                    cpu_modelo = reg_cpu
            if cpu_fabricante == "Não disponível":
                reg_vendor = _read_reg_str(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                    "VendorIdentifier",
                )
                if reg_vendor:
                    cpu_fabricante = CPU_VENDOR_NAMES.get(reg_vendor, reg_vendor)

        freq = None
        try:
            freq = psutil.cpu_freq()
        except Exception:
            freq = None

        freq_atual_mhz = freq.current if (freq and freq.current) else (float(wmi_cur_mhz) if wmi_cur_mhz else None)
        freq_max_mhz = freq.max if (freq and freq.max) else (float(wmi_max_mhz) if wmi_max_mhz else None)

        nucleos_fisicos = psutil.cpu_count(logical=False) or wmi_cores or "N/A"
        threads_logicos = psutil.cpu_count(logical=True) or wmi_threads or "N/A"

        try:
            cpu_uso = psutil.cpu_percent(interval=0.1)
        except Exception:
            cpu_uso = 0.0

        cpu_temp_str, cpu_temp_c = _read_cpu_temperature(root_wmi_conn)
        cpu_gen_info = identificar_geracao_cpu(cpu_modelo)

        specs.cpu = {
            "Modelo": cpu_modelo,
            "Geração": cpu_gen_info["geracao"],
            "Compatível Windows 11": cpu_gen_info["win11_compativel"],
            "Faixa Idade": cpu_gen_info["faixa_idade"],
            "Fabricante": cpu_fabricante,
            "Arquitetura": f"{platform.machine()} ({platform.architecture()[0]})",
            "Núcleos Físicos": str(nucleos_fisicos),
            "Threads (Lógicos)": str(threads_logicos),
            "Frequência Atual": f"{freq_atual_mhz:.0f} MHz ({freq_atual_mhz / 1000:.2f} GHz)" if freq_atual_mhz else "N/A",
            "Frequência Máxima": f"{freq_max_mhz:.0f} MHz ({freq_max_mhz / 1000:.2f} GHz)" if freq_max_mhz else "N/A",
            "Socket": cpu_socket,
            "Cache L2 / L3": f"{cpu_cache_l2} / {cpu_cache_l3}",
            "Temperatura": cpu_temp_str,
            "Temperatura C": cpu_temp_c,
            "Uso Atual": cpu_uso,
        }

        # --------------------------------------------------------------
        # 2. Placa-Mãe & BIOS
        # --------------------------------------------------------------
        mb_fabricante = "Não disponível"
        mb_modelo = "Não disponível"
        mb_serial = "Não disponível"
        mb_versao = "Não disponível"

        if wmi_conn is not None:
            try:
                for board in wmi_conn.query("SELECT Manufacturer, Product, SerialNumber, Version FROM Win32_BaseBoard"):
                    mb_fabricante = _clean_oem_field(getattr(board, "Manufacturer", None))
                    mb_modelo = _clean_oem_field(getattr(board, "Product", None))
                    mb_serial = _clean_oem_field(getattr(board, "SerialNumber", None))
                    mb_versao = _clean_oem_field(getattr(board, "Version", None))
                    break
            except Exception:
                pass

        if platform.system() == "Windows" and HAS_WINREG:
            bios_reg_path = r"HARDWARE\DESCRIPTION\System\BIOS"
            if mb_fabricante == "Não disponível":
                mb_fabricante = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg_path, "BaseBoardManufacturer"))
            if mb_modelo == "Não disponível":
                mb_modelo = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg_path, "BaseBoardProduct"))
            if mb_versao == "Não disponível":
                mb_versao = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg_path, "BaseBoardVersion"))
        elif platform.system() != "Windows":
            mb_modelo = "Disponível apenas no Windows (WMI)"

        specs.placa_mae = {
            "Fabricante": mb_fabricante,
            "Modelo": mb_modelo,
            "Versão": mb_versao,
            "Número de Série": mb_serial,
        }

        bios_fabricante = "Não disponível"
        bios_versao = "Não disponível"
        bios_data = "Não disponível"
        bios_serial = "Não disponível"

        if wmi_conn is not None:
            try:
                for bios in wmi_conn.query("SELECT Manufacturer, SMBIOSBIOSVersion, Version, ReleaseDate, SerialNumber FROM Win32_BIOS"):
                    bios_fabricante = _clean_oem_field(getattr(bios, "Manufacturer", None))
                    smbios_ver = _clean_str(getattr(bios, "SMBIOSBIOSVersion", None), "")
                    raw_ver = _clean_str(getattr(bios, "Version", None), "")
                    bios_versao = smbios_ver or raw_ver or "Não disponível"
                    bios_data = _format_wmi_date(getattr(bios, "ReleaseDate", None))
                    bios_serial = _clean_oem_field(getattr(bios, "SerialNumber", None))
                    break
            except Exception:
                pass

        if platform.system() == "Windows" and HAS_WINREG:
            bios_reg_path = r"HARDWARE\DESCRIPTION\System\BIOS"
            if bios_fabricante == "Não disponível":
                bios_fabricante = _clean_oem_field(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg_path, "BIOSVendor"))
            if bios_versao == "Não disponível":
                bios_versao = _clean_str(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg_path, "BIOSVersion"), bios_versao)
            if bios_data == "Não disponível":
                bios_data = _clean_str(_read_reg_str(winreg.HKEY_LOCAL_MACHINE, bios_reg_path, "BIOSReleaseDate"), bios_data)

        if specs.equipamento["Número de Série (Service Tag)"] == "Não disponível" and bios_serial != "Não disponível":
            specs.equipamento["Número de Série (Service Tag)"] = bios_serial

        specs.bios = {
            "Fabricante da BIOS": bios_fabricante,
            "Versão da BIOS": bios_versao,
            "Data de Lançamento": bios_data,
            "Série / SMBIOS": bios_serial,
        }

        # --------------------------------------------------------------
        # 3. Memória RAM + Perfil Completo (Slots, Canal, Formato, Clock)
        # --------------------------------------------------------------
        try:
            vm = psutil.virtual_memory()
            specs.ram = {
                "Total Instalado": _format_bytes_gb(vm.total),
                "Em Uso": f"{_format_bytes_gb(vm.used)} ({vm.percent:.1f}%)",
                "Disponível": _format_bytes_gb(vm.available),
                "Percentual": vm.percent,
                "Total Bytes": vm.total,
            }
        except Exception:
            specs.ram = {
                "Total Instalado": "N/A",
                "Em Uso": "N/A",
                "Disponível": "N/A",
                "Percentual": 0.0,
                "Total Bytes": 0,
            }

        slots_totais: int | None = None
        max_cap_gb: str = "Não informado pela BIOS"

        if wmi_conn is not None:
            try:
                total_slots_acc = 0
                max_kb_acc = 0
                for arr in wmi_conn.query("SELECT MemoryDevices, MaxCapacity, MaxCapacityEx FROM Win32_PhysicalMemoryArray"):
                    devs = getattr(arr, "MemoryDevices", None)
                    if devs and int(devs) > 0:
                        total_slots_acc += int(devs)
                    mc_ex = getattr(arr, "MaxCapacityEx", None)
                    mc = getattr(arr, "MaxCapacity", None)
                    if mc_ex and int(mc_ex) > 0:
                        max_kb_acc += int(mc_ex)
                    elif mc and int(mc) > 0:
                        max_kb_acc += int(mc)
                if total_slots_acc > 0:
                    slots_totais = total_slots_acc
                if max_kb_acc > 0:
                    gb_max = max_kb_acc / (1024 ** 2)
                    if 1 <= gb_max <= 4096:
                        max_cap_gb = f"{gb_max:.0f} GB"
            except Exception:
                pass

        modulos: list[dict[str, str]] = []
        cap_list_bytes: list[int] = []
        speeds_cur: list[int] = []
        speeds_nom: list[int] = []
        form_factors: set[str] = set()
        tipos_encontrados: set[str] = set()

        if wmi_conn is not None:
            try:
                for idx, mem in enumerate(wmi_conn.Win32_PhysicalMemory(), start=1):
                    cap_raw = getattr(mem, "Capacity", None)
                    cap_int = int(cap_raw) if cap_raw else 0
                    if cap_int > 0:
                        cap_list_bytes.append(cap_int)
                    cap_gb = _format_bytes_gb(cap_int, decimals=0) if cap_int else "N/A"

                    speed_cfg = getattr(mem, "ConfiguredClockSpeed", None)
                    speed_nom = getattr(mem, "Speed", None)
                    if speed_cfg and int(speed_cfg) > 0:
                        speeds_cur.append(int(speed_cfg))
                    if speed_nom and int(speed_nom) > 0:
                        speeds_nom.append(int(speed_nom))
                    speed_show = speed_cfg or speed_nom
                    vel_str = f"{speed_show} MHz" if speed_show else "N/A"

                    smbios_type = getattr(mem, "SMBIOSMemoryType", None)
                    legacy_type = getattr(mem, "MemoryType", None)
                    tipo_str = "Desconhecido"
                    if smbios_type is not None and int(smbios_type) in SMBIOS_MEMORY_TYPES and int(smbios_type) != 0:
                        tipo_str = SMBIOS_MEMORY_TYPES[int(smbios_type)]
                    elif legacy_type is not None and int(legacy_type) in LEGACY_MEMORY_TYPES:
                        tipo_str = LEGACY_MEMORY_TYPES[int(legacy_type)]
                    if tipo_str != "Desconhecido":
                        tipos_encontrados.add(tipo_str)

                    ff_code = getattr(mem, "FormFactor", None)
                    ff_str = MEMORY_FORM_FACTORS.get(int(ff_code), "Outro") if ff_code is not None else "Desconhecido"
                    if ff_str not in ("Desconhecido", "Outro"):
                        form_factors.add(ff_str)

                    slot = _clean_str(
                        getattr(mem, "DeviceLocator", None) or getattr(mem, "BankLabel", None),
                        f"Slot {idx}",
                    )
                    mfg = _clean_oem_field(getattr(mem, "Manufacturer", None))
                    part = _clean_oem_field(getattr(mem, "PartNumber", None))

                    modulos.append({
                        "Slot": slot,
                        "Capacidade": cap_gb,
                        "Tipo": tipo_str,
                        "Formato": ff_str,
                        "Velocidade": vel_str,
                        "Fabricante": mfg,
                        "Part Number": part,
                    })
            except Exception:
                pass
        specs.ram_modulos = modulos

        ocupados = len(modulos)
        if slots_totais is not None and slots_totais < ocupados:
            slots_totais = ocupados
        slots_livres_num = (slots_totais - ocupados) if slots_totais is not None else None

        if ocupados == 0:
            canal_str = "Não identificado (sem leitura WMI)"
        elif ocupados == 1:
            canal_str = "Single Channel (1 módulo)"
        elif ocupados == 2:
            if len(set(cap_list_bytes)) == 1:
                canal_str = "Dual Channel (2 módulos idênticos)"
            else:
                canal_str = "Dual / Flex Assimétrico (capacidades diferentes)"
        elif ocupados >= 4:
            canal_str = f"Dual / Quad Channel ({ocupados} módulos)"
        else:
            canal_str = f"Multi-Channel Assimétrico ({ocupados} módulos)"

        alerta_freq = ""
        if speeds_cur and speeds_nom:
            min_cur = min(speeds_cur)
            max_nom = max(speeds_nom)
            if max_nom - min_cur >= 200:
                alerta_freq = (
                    f"Os pentes suportam até {max_nom} MHz, mas estão rodando a {min_cur} MHz. "
                    "Verifique o perfil XMP / DOCP na BIOS."
                )

        tipo_principal = "/".join(sorted(tipos_encontrados)) if tipos_encontrados else "Desconhecido"
        formato_principal = "/".join(sorted(form_factors)) if form_factors else ("SODIMM (Notebook)" if e_notebook else "DIMM (Desktop)")
        vel_atual_str = f"{min(speeds_cur)} MHz" if speeds_cur else (f"{min(speeds_nom)} MHz" if speeds_nom else "N/A")
        vel_nom_str = f"{max(speeds_nom)} MHz" if speeds_nom else vel_atual_str

        specs.ram_perfil = {
            "Slots Totais": str(slots_totais) if slots_totais is not None else "N/A",
            "Slots Ocupados": str(ocupados) if ocupados > 0 else "N/A",
            "Slots Livres": str(slots_livres_num) if slots_livres_num is not None else "N/A",
            "Slots Livres Num": slots_livres_num,
            "Capacidade Máxima": max_cap_gb,
            "Tipo Principal": tipo_principal,
            "Formato": formato_principal,
            "Canal": canal_str,
            "Velocidade Atual": vel_atual_str,
            "Velocidade Nominal": vel_nom_str,
            "Alerta Frequência": alerta_freq,
            "Resumo Curto": (
                f"{ocupados}/{slots_totais} slots ({slots_livres_num} livre(s)) • {tipo_principal} • {vel_atual_str} • {canal_str.split(' (')[0]}"
                if slots_totais is not None and ocupados > 0
                else (f"{ocupados} módulo(s) • {tipo_principal} • {vel_atual_str}" if ocupados > 0 else "N/A")
            ),
        }

        # --------------------------------------------------------------
        # 4. Placa de Vídeo (GPU)
        # --------------------------------------------------------------
        gpus: list[dict[str, str]] = []
        reg_vram_map = _get_registry_gpu_vram()

        if wmi_conn is not None:
            try:
                for gpu in wmi_conn.Win32_VideoController():
                    nome = _clean_str(getattr(gpu, "Name", None), "GPU Desconhecida")
                    driver = _clean_str(getattr(gpu, "DriverVersion", None))
                    driver_date = _format_wmi_date(getattr(gpu, "DriverDate", None))

                    vram_bytes = reg_vram_map.get(nome.lower(), 0)
                    if not vram_bytes:
                        for reg_name, reg_bytes in reg_vram_map.items():
                            if reg_name in nome.lower() or nome.lower() in reg_name:
                                vram_bytes = reg_bytes
                                break
                    if not vram_bytes:
                        adapter_ram = getattr(gpu, "AdapterRAM", None)
                        if adapter_ram and int(adapter_ram) > 0:
                            vram_bytes = int(adapter_ram)

                    vram_str = _format_bytes_gb(vram_bytes) if vram_bytes > 0 else "Compartilhada / N/A"

                    h_res = getattr(gpu, "CurrentHorizontalResolution", None)
                    v_res = getattr(gpu, "CurrentVerticalResolution", None)
                    refresh = getattr(gpu, "CurrentRefreshRate", None)
                    if h_res and v_res:
                        res_str = f"{h_res} x {v_res}" + (f" @ {refresh} Hz" if refresh else "")
                    else:
                        res_str = "Não ativa / N/A"

                    gpus.append({
                        "Modelo": nome,
                        "VRAM Dedicada": vram_str,
                        "Versão do Driver": driver,
                        "Data do Driver": driver_date,
                        "Resolução Atual": res_str,
                    })
            except Exception:
                pass

        if not gpus:
            gpus.append({
                "Modelo": "Nenhuma GPU detectada via WMI",
                "VRAM Dedicada": "N/A",
                "Versão do Driver": "N/A",
                "Data do Driver": "N/A",
                "Resolução Atual": "N/A",
            })
        specs.gpus = gpus

        # --------------------------------------------------------------
        # 5. Armazenamento (Discos Físicos + NVMe/SSD/HDD + Saúde S.M.A.R.T. + Partições)
        # --------------------------------------------------------------
        discos_fisicos: list[dict[str, str]] = []
        smart_available, smart_entries = _read_smart_predict_status(root_wmi_conn)
        msft_disks = _read_msft_physical_disks(storage_wmi_conn)

        if wmi_conn is not None:
            try:
                for idx, disk in enumerate(wmi_conn.Win32_DiskDrive()):
                    modelo = _clean_str(getattr(disk, "Model", None), "Disco Desconhecido")
                    size_raw = getattr(disk, "Size", None)
                    tamanho = _format_disk_size(int(size_raw)) if size_raw else "N/A"
                    interface = _clean_str(getattr(disk, "InterfaceType", None), "N/A")
                    midia = _clean_str(getattr(disk, "MediaType", None), "N/A")
                    wmi_status = _clean_str(getattr(disk, "Status", None), "")
                    pnp_id = _clean_str(getattr(disk, "PNPDeviceID", None), "")

                    msft_match = msft_disks.get(modelo.lower())
                    if msft_match is None:
                        for k_name, m_val in msft_disks.items():
                            if k_name in modelo.lower() or modelo.lower() in k_name:
                                msft_match = m_val
                                break

                    tipo_disco = _infer_disk_type(modelo, interface, msft_match)
                    msft_health = msft_match.get("health", "") if msft_match else ""

                    saude_badge, saude_nivel, smart_detalhe = _evaluate_disk_health(
                        wmi_status=wmi_status,
                        pnp_device_id=pnp_id,
                        disk_index=idx,
                        smart_available=smart_available,
                        smart_entries=smart_entries,
                        msft_health=msft_health,
                    )

                    discos_fisicos.append({
                        "Modelo": modelo,
                        "Tipo Disco": tipo_disco,
                        "Tamanho": tamanho,
                        "Interface": interface,
                        "Tipo de Mídia": midia,
                        "Status WMI": wmi_status or "Não disponível",
                        "Saúde": saude_badge,
                        "Saúde Nível": saude_nivel,
                        "Detalhe S.M.A.R.T.": smart_detalhe,
                    })
            except Exception:
                pass
        specs.discos_fisicos = discos_fisicos

        particoes: list[dict[str, Any]] = []
        total_armazenamento_bytes = 0
        try:
            for part in psutil.disk_partitions(all=False):
                try:
                    uso = psutil.disk_usage(part.mountpoint)
                    total_armazenamento_bytes += uso.total
                    particoes.append({
                        "Dispositivo": part.device,
                        "Ponto de Montagem": part.mountpoint,
                        "Sistema de Arquivos": part.fstype or "N/A",
                        "Total": _format_disk_size(uso.total),
                        "Usado": _format_disk_size(uso.used),
                        "Livre": _format_disk_size(uso.free),
                        "Percentual": uso.percent,
                    })
                except (PermissionError, OSError):
                    continue
        except Exception:
            pass
        specs.particoes = particoes

        # --------------------------------------------------------------
        # 6. Sistema & Uptime & Avaliação de Reinicialização
        # --------------------------------------------------------------
        os_nome = f"{platform.system()} {platform.release()}"
        os_versao = platform.version()
        os_build = "N/A"
        os_arch = platform.machine()

        if wmi_conn is not None:
            try:
                for os_info in wmi_conn.query("SELECT Caption, Version, BuildNumber, OSArchitecture FROM Win32_OperatingSystem"):
                    os_nome = _clean_str(getattr(os_info, "Caption", None), os_nome)
                    os_versao = _clean_str(getattr(os_info, "Version", None), os_versao)
                    os_build = _clean_str(getattr(os_info, "BuildNumber", None), os_build)
                    os_arch = _clean_str(getattr(os_info, "OSArchitecture", None), os_arch)
                    break
            except Exception:
                pass

        try:
            boot_ts = psutil.boot_time()
            uptime_secs = max(0.0, time.time() - boot_ts)
            uptime_str = format_uptime(uptime_secs)
            boot_dt = datetime.fromtimestamp(boot_ts).strftime("%d/%m/%Y %H:%M:%S")
        except Exception:
            uptime_secs = 0.0
            uptime_str = "N/A"
            boot_dt = "N/A"

        specs.uptime_seconds = uptime_secs
        specs.reinicializacao = avaliar_reinicializacao(uptime_secs)
        specs.suporte_so = avaliar_suporte_so(
            os_nome=os_nome,
            os_versao=os_versao,
            os_build=os_build,
            win11_compativel=cpu_gen_info.get("win11_compativel", "Verificar"),
        )

        local_ip = _get_local_ip()
        specs.rede_interfaces = _get_network_interfaces()

        specs.sistema = {
            "Nome do Computador": specs.hostname,
            "Tipo de Equipamento": f"{eq_tipo} — {nome_completo_eq}",
            "Sistema Operacional": os_nome,
            "Versão / Build": f"{os_versao} (Build {os_build})" if os_build != "N/A" else os_versao,
            "Suporte / Segurança do SO": specs.suporte_so.get("badge", "Suporte ativo"),
            "Arquitetura do SO": os_arch,
            "Usuário Atual": eq_usuario,
            "Domínio / Grupo": eq_dominio,
            "Tempo Ligado (Uptime)": uptime_str,
            "Última Inicialização": boot_dt,
            "Endereço IP Local": local_ip,
        }

        # --------------------------------------------------------------
        # 7. Resumo (Visão Geral) + Sugestões de Upgrade
        # --------------------------------------------------------------
        gpu_resumo = " | ".join(g["Modelo"] for g in specs.gpus)
        mb_resumo = (
            f"{mb_fabricante} {mb_modelo}".strip()
            if mb_fabricante != "Não disponível" and mb_fabricante.lower() not in mb_modelo.lower()
            else mb_modelo
        )

        if discos_fisicos:
            arm_resumo = f"{len(discos_fisicos)} disco(s) — " + ", ".join(
                f"{d['Modelo']} [{d.get('Tipo Disco', 'Disco')}] ({d['Tamanho']})" for d in discos_fisicos[:2]
            )
            if len(discos_fisicos) > 2:
                arm_resumo += f" +{len(discos_fisicos) - 2}"
        elif particoes:
            arm_resumo = f"{len(particoes)} partição(ões) ({_format_disk_size(total_armazenamento_bytes)} total)"
        else:
            arm_resumo = "Não disponível"

        ram_resumo = specs.ram.get("Total Instalado", "N/A")
        if specs.ram_perfil.get("Resumo Curto") and specs.ram_perfil["Resumo Curto"] != "N/A":
            ram_resumo += f" ({specs.ram_perfil['Resumo Curto']})"

        specs.resumo = {
            "Equipamento": f"{eq_tipo} — {nome_completo_eq}",
            "Processador (CPU)": f"{cpu_modelo} ({nucleos_fisicos}N / {threads_logicos}T) — {cpu_gen_info['geracao']}",
            "Placa de Vídeo (GPU)": gpu_resumo,
            "Memória RAM": ram_resumo,
            "Placa-Mãe": mb_resumo,
            "Sistema Operacional": f"{os_nome} ({os_arch})",
            "Armazenamento": arm_resumo,
        }

        specs.sugestoes_upgrade = gerar_sugestoes_upgrade(specs)

    finally:
        if com_initialized and HAS_PYTHONCOM:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass

    return specs


def formatar_resumo_whatsapp(specs: HardwareSpecs) -> str:
    """Formata um resumo limpo das especificações com negrito do WhatsApp (*texto*)."""
    eq_tipo = specs.equipamento.get("Tipo", "Computador")
    eq_nome = specs.equipamento.get("Nome Completo", "")
    eq_linha = f"{eq_tipo} — {eq_nome}" if eq_nome and eq_nome != "Não identificado" else eq_tipo

    cpu_modelo = specs.cpu.get("Modelo", "Não identificado")
    cpu_gen = specs.cpu.get("Geração", "")
    nucleos = specs.cpu.get("Núcleos Físicos", "N/A")
    threads = specs.cpu.get("Threads (Lógicos)", "N/A")
    cpu_linha = f"{cpu_modelo} ({nucleos} núcleos / {threads} threads)"
    if cpu_gen and cpu_gen != "Não identificada":
        cpu_linha += f" — {cpu_gen}"

    mb_fab = specs.placa_mae.get("Fabricante", "Não disponível")
    mb_mod = specs.placa_mae.get("Modelo", "Não disponível")
    if mb_fab != "Não disponível" and mb_fab.lower() not in mb_mod.lower():
        placa_mae_linha = f"{mb_fab} {mb_mod}".strip()
    else:
        placa_mae_linha = mb_mod

    ram_total = specs.ram.get("Total Instalado", "N/A")
    perfil_curto = specs.ram_perfil.get("Resumo Curto", "")
    ram_linha = f"{ram_total} ({perfil_curto})" if perfil_curto and perfil_curto != "N/A" else ram_total

    gpu_partes: list[str] = []
    for gpu in specs.gpus:
        modelo = gpu.get("Modelo", "N/A")
        vram = gpu.get("VRAM Dedicada", "N/A")
        if vram not in ("N/A", "Compartilhada / N/A"):
            gpu_partes.append(f"{modelo} ({vram})")
        else:
            gpu_partes.append(modelo)
    gpu_linha = " | ".join(gpu_partes) if gpu_partes else "Não detectada"

    if specs.discos_fisicos:
        arm_linha = " | ".join(
            f"{d.get('Modelo', 'Disco')} [{d.get('Tipo Disco', 'Disco')}] ({d.get('Tamanho', 'N/A')})"
            for d in specs.discos_fisicos
        )
    elif specs.particoes:
        arm_linha = " | ".join(
            f"{p.get('Dispositivo', '')} {p.get('Total', 'N/A')} ({p.get('Livre', 'N/A')} livre)"
            for p in specs.particoes
        )
    else:
        arm_linha = "Não disponível"

    so_nome = specs.sistema.get("Sistema Operacional", "Windows")
    so_arch = specs.sistema.get("Arquitetura do SO", "")
    so_linha = f"{so_nome} ({so_arch})" if so_arch and so_arch not in so_nome else so_nome

    linhas = [
        "*RAMAJU SPEC - Resumo da Máquina*",
        "",
        f"*Equipamento:* {eq_linha}",
        f"*Processador:* {cpu_linha}",
        f"*Placa-Mãe:* {placa_mae_linha}",
        f"*Memória RAM:* {ram_linha}",
        f"*Placa de Vídeo (GPU):* {gpu_linha}",
        f"*Armazenamento:* {arm_linha}",
        f"*Sistema Operacional:* {so_linha}",
    ]

    sugestoes_reais = [s for s in specs.sugestoes_upgrade if s.get("prioridade") in ("ALTA", "MÉDIA")]
    if sugestoes_reais:
        linhas.append("")
        linhas.append("*Recomendações:*")
        for s in sugestoes_reais[:3]:
            linhas.append(f"• [{s['prioridade']}] {s['titulo']}")

    return "\n".join(linhas)


def gerar_payload_qrcode(specs: HardwareSpecs) -> str:
    """
    Gera o protocolo compacto oficial 'MS2:<base64_zlib_json>' para leitura por
    câmera no app Android (Moreira Spec Mobile), cabendo em 1 único QR Code.
    """
    if specs.discos_fisicos:
        discos_str = " | ".join(
            f"{d.get('Modelo', 'Disco')} [{d.get('Tipo Disco', '')}] ({d.get('Tamanho', '')}) [{d.get('Saúde', '')}]"
            for d in specs.discos_fisicos[:3]
        )
    elif specs.particoes:
        discos_str = " | ".join(
            f"{p.get('Dispositivo', '')} {p.get('Total', '')} ({p.get('Livre', '')} livre)"
            for p in specs.particoes[:3]
        )
    else:
        discos_str = "N/A"

    particoes_str = " | ".join(
        f"{p.get('Dispositivo', '')} {p.get('Total', '')} ({p.get('Livre', '')} livre, {p.get('Percentual', 0):.0f}%)"
        for p in specs.particoes[:3]
    ) or "N/A"

    gpu_str = " | ".join(
        f"{g.get('Modelo', 'N/A')} ({g.get('VRAM Dedicada', 'N/A')})"
        if g.get("VRAM Dedicada") not in (None, "", "N/A", "Compartilhada / N/A")
        else g.get("Modelo", "N/A")
        for g in specs.gpus[:2]
    )

    mb_fab = specs.placa_mae.get("Fabricante", "")
    mb_mod = specs.placa_mae.get("Modelo", "N/A")
    mb_str = f"{mb_fab} {mb_mod}".strip() if mb_fab and mb_fab != "Não disponível" and mb_fab.lower() not in mb_mod.lower() else mb_mod

    bios_str = " | ".join(
        x for x in (
            specs.bios.get("Fabricante da BIOS", ""),
            specs.bios.get("Versão da BIOS", ""),
            specs.bios.get("Data de Lançamento", ""),
        )
        if x and x != "Não disponível"
    ) or "N/A"

    cores_freq = (
        f"{specs.cpu.get('Núcleos Físicos', 'N/A')}N/{specs.cpu.get('Threads (Lógicos)', 'N/A')}T"
        f" @ {specs.cpu.get('Frequência Máxima', 'N/A')}"
    )

    modulos_str = " | ".join(
        f"{m.get('Capacidade', '')} {m.get('Tipo', '')} {m.get('Velocidade', '')} ({m.get('Slot', '')})"
        for m in specs.ram_modulos[:4]
    ) or "N/A"

    batt = specs.equipamento.get("Bateria") or {}
    if batt.get("Presente"):
        bat_str = f"{batt.get('Nível', 'N/A')} ({batt.get('Saúde Estimada', 'N/A')})"
    else:
        bat_str = "Sem bateria (Desktop)"

    sugs = [
        f"[{s.get('prioridade', '')}] {s.get('titulo', '')}"
        for s in specs.sugestoes_upgrade
        if s.get("prioridade") in ("ALTA", "MÉDIA")
    ][:4]

    payload_dict: dict[str, Any] = {
        "v": "2.1",
        "dt": specs.coletado_em,
        "pc": specs.hostname,
        "tp": specs.equipamento.get("Tipo", "PC"),
        "md": specs.equipamento.get("Nome Completo", "N/A"),
        "sn": specs.equipamento.get("Número de Série (Service Tag)", "N/A"),
        "us": specs.equipamento.get("Usuário Atual", "N/A"),
        "cpu": specs.cpu.get("Modelo", "N/A"),
        "gen": specs.cpu.get("Geração", "N/A"),
        "cf": cores_freq,
        "tmp": specs.cpu.get("Temperatura", "N/A"),
        "w11": specs.cpu.get("Compatível Windows 11", "N/A"),
        "mb": mb_str,
        "bio": bios_str,
        "ram": specs.ram.get("Total Instalado", "N/A"),
        "rp": specs.ram_perfil.get("Resumo Curto", "N/A"),
        "rm": modulos_str,
        "gpu": gpu_str,
        "dsk": discos_str,
        "prt": particoes_str,
        "so": specs.sistema.get("Sistema Operacional", "Windows"),
        "bld": specs.sistema.get("Versão / Build", "N/A"),
        "bat": bat_str,
        "w10": 1 if (specs.suporte_so or {}).get("eh_win10") else 0,
        "up": specs.sistema.get("Tempo Ligado (Uptime)", "N/A"),
        "re": 1 if (specs.reinicializacao or {}).get("recomendado") else 0,
        "sug": sugs,
    }

    raw_json = json.dumps(payload_dict, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(raw_json, level=9)
    encoded = base64.urlsafe_b64encode(compressed).decode("ascii")
    return f"MS2:{encoded}"


def decodificar_payload_qrcode(qr_text: str) -> dict[str, Any]:
    """Decodifica um QR Code no formato MS2:... de volta para dicionário."""
    text = (qr_text or "").strip()
    if not text.startswith("MS2:"):
        raise ValueError("Formato de QR Code inválido (esperado prefixo MS2:).")
    b64_part = text[4:]
    compressed = base64.urlsafe_b64decode(b64_part.encode("ascii"))
    raw_json = zlib.decompress(compressed).decode("utf-8")
    data = json.loads(raw_json)
    if not isinstance(data, dict):
        raise ValueError("Conteúdo do QR Code inválido.")
    return data


def collect_drivers_summary(limit: int = 120) -> list[dict[str, str]]:
    """Coleta drivers assinados do Windows via Win32_PnPSignedDriver."""
    drivers: list[dict[str, str]] = []
    if platform.system() != "Windows":
        return drivers
    try:
        import wmi  # type: ignore
    except Exception:
        return drivers
    coinit = False
    try:
        if HAS_PYTHONCOM:
            pythoncom.CoInitialize()
            coinit = True
        conn = wmi.WMI()
        for drv in conn.Win32_PnPSignedDriver():
            name = _clean_str(getattr(drv, "DeviceName", None), "")
            if not name:
                continue
            drivers.append({
                "Dispositivo": name,
                "Classe": _clean_str(getattr(drv, "DeviceClass", None), "Sistema"),
                "Fabricante": _clean_str(getattr(drv, "Manufacturer", None), "Não informado"),
                "Versão": _clean_str(getattr(drv, "DriverVersion", None), "N/D"),
                "Data": _format_wmi_date(getattr(drv, "DriverDate", None)),
            })
            if len(drivers) >= limit:
                break
    except Exception:
        pass
    finally:
        if coinit:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass
    return drivers


def collect_top_processes(limit: int = 25) -> list[dict[str, Any]]:
    """Coleta os principais processos em execução ordenados por uso de memória."""
    procs: list[dict[str, Any]] = []
    try:
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
            try:
                info = p.info
                mem_mb = (info["memory_info"].rss / (1024 * 1024)) if info.get("memory_info") else 0.0
                procs.append({
                    "pid": info.get("pid", 0),
                    "nome": info.get("name") or "Processo",
                    "cpu": round(float(info.get("cpu_percent") or 0.0), 1),
                    "ram_mb": round(mem_mb, 1),
                    "status": str(info.get("status") or "running"),
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        procs.sort(key=lambda x: (x["ram_mb"], x["cpu"]), reverse=True)
    except Exception:
        pass
    return procs[:limit]
