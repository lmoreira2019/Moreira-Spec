"""
licensing.py - Gestão de planos, Trial de 7 dias e validação de chaves Ramaju Spec.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config import TRIAL_DAYS
from settings import get_app_data_dir

# Chave secreta de assinatura offline (Ramaju Sistemas).
# Em produção comercial, recomenda-se assinar com Ed25519 (chave privada apenas no servidor da Ramaju).
_SIGNING_SECRET = b"RAMAJU-SISTEMAS-SPEC-2026-LICENSE-HMAC"

PLAN_FREE = "FREE"
PLAN_TRIAL = "TRIAL"
PLAN_PRO = "PRO"
PLAN_BUSINESS = "BUSINESS"

FEATURE_MATRIX: dict[str, set[str]] = {
    PLAN_FREE: {
        "overview",
        "hardware_pages",
        "os_page",
        "drivers_page",
        "processes_page",
        "basic_diagnostics",
        "whatsapp_summary",
    },
    PLAN_TRIAL: {
        "overview",
        "hardware_pages",
        "os_page",
        "drivers_page",
        "processes_page",
        "basic_diagnostics",
        "whatsapp_summary",
        "guided_diagnostics",
        "monitoring_history",
        "pdf_reports",
        "csv_excel_export",
        "inventory_multi_client",
        "diagnostic_history",
        "daily_schedule",
    },
    PLAN_PRO: {
        "overview",
        "hardware_pages",
        "os_page",
        "drivers_page",
        "processes_page",
        "basic_diagnostics",
        "whatsapp_summary",
        "guided_diagnostics",
        "monitoring_history",
        "pdf_reports",
        "csv_excel_export",
        "diagnostic_history",
    },
    PLAN_BUSINESS: {
        "overview",
        "hardware_pages",
        "os_page",
        "drivers_page",
        "processes_page",
        "basic_diagnostics",
        "whatsapp_summary",
        "guided_diagnostics",
        "monitoring_history",
        "pdf_reports",
        "csv_excel_export",
        "inventory_multi_client",
        "diagnostic_history",
        "daily_schedule",
    },
}

PLAN_LABELS = {
    PLAN_FREE: "Gratuito (Essencial)",
    PLAN_TRIAL: f"Avaliação Gratuita ({TRIAL_DAYS} dias)",
    PLAN_PRO: "Ramaju Spec Pro (Técnico)",
    PLAN_BUSINESS: "Ramaju Spec Business / MSP",
}


@dataclass
class LicenseStatus:
    plan: str
    plan_label: str
    is_active: bool
    is_trial: bool
    trial_days_left: int
    organization: str
    expires_at: str
    license_key_masked: str
    message: str


def _license_file() -> Path:
    return get_app_data_dir() / "license.json"


def _sign_payload(payload_b64: str) -> str:
    digest = hmac.new(_SIGNING_SECRET, payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return digest[:16].upper()


def generate_license_key(plan: str, organization: str, valid_days: int = 365) -> str:
    """Gera uma chave assinada offline para emissão pela Ramaju Sistemas."""
    plan_norm = plan.upper().strip()
    if plan_norm not in (PLAN_PRO, PLAN_BUSINESS):
        plan_norm = PLAN_PRO
    exp = (datetime.now(timezone.utc) + timedelta(days=max(1, valid_days))).strftime("%Y-%m-%d")
    payload = {
        "p": plan_norm,
        "o": organization.strip()[:48] or "Cliente Ramaju",
        "e": exp,
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign_payload(b64)
    prefix = "BIZ" if plan_norm == PLAN_BUSINESS else "PRO"
    return f"RMJ-{prefix}-{b64}.{sig}"


def parse_and_verify_key(key: str) -> tuple[bool, dict[str, Any], str]:
    clean = (key or "").strip()
    if not clean.startswith("RMJ-") or "." not in clean:
        return False, {}, "Formato de chave inválido. Esperado: RMJ-PRO-... ou RMJ-BIZ-..."
    try:
        body, sig = clean.rsplit(".", 1)
        parts = body.split("-", 2)
        if len(parts) != 3:
            return False, {}, "Chave malformada."
        b64 = parts[2]
        expected_sig = _sign_payload(b64)
        if not hmac.compare_digest(sig.upper(), expected_sig):
            return False, {}, "Assinatura da chave inválida."
        padded = b64 + "=" * ((4 - len(b64) % 4) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        exp_str = str(payload.get("e", ""))
        exp_dt = datetime.strptime(exp_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > exp_dt + timedelta(days=1):
            return False, payload, f"Licença expirada em {exp_str}."
        return True, payload, "Licença válida."
    except Exception:
        return False, {}, "Não foi possível validar a chave informada."


def _load_raw_state() -> dict[str, Any]:
    path = _license_file()
    if not path.is_file():
        now_iso = datetime.now(timezone.utc).isoformat()
        state = {
            "trial_started_at": now_iso,
            "trial_sig": _sign_payload(now_iso),
            "license_key": "",
        }
        _save_raw_state(state)
        return state
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        now_iso = datetime.now(timezone.utc).isoformat()
        return {"trial_started_at": now_iso, "trial_sig": _sign_payload(now_iso), "license_key": ""}


def _save_raw_state(state: dict[str, Any]) -> None:
    path = _license_file()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def activate_license_key(key: str) -> tuple[bool, str]:
    ok, payload, msg = parse_and_verify_key(key)
    if not ok:
        return False, msg
    state = _load_raw_state()
    state["license_key"] = key.strip()
    _save_raw_state(state)
    plan_name = PLAN_LABELS.get(payload.get("p", PLAN_PRO), "Pro")
    return True, f"Licença {plan_name} ativada para {payload.get('o', 'Cliente')} (válida até {payload.get('e', '-')})."


def deactivate_license_key() -> None:
    state = _load_raw_state()
    state["license_key"] = ""
    _save_raw_state(state)


def get_license_status() -> LicenseStatus:
    state = _load_raw_state()
    key = str(state.get("license_key") or "").strip()
    if key:
        ok, payload, msg = parse_and_verify_key(key)
        if ok:
            plan = str(payload.get("p", PLAN_PRO))
            masked = key[:12] + "..." + key[-6:] if len(key) > 20 else key
            return LicenseStatus(
                plan=plan,
                plan_label=PLAN_LABELS.get(plan, plan),
                is_active=True,
                is_trial=False,
                trial_days_left=0,
                organization=str(payload.get("o", "")),
                expires_at=str(payload.get("e", "")),
                license_key_masked=masked,
                message=msg,
            )

    # Verifica Trial de 7 dias
    trial_str = str(state.get("trial_started_at") or "")
    trial_sig = str(state.get("trial_sig") or "")
    if trial_str and hmac.compare_digest(trial_sig, _sign_payload(trial_str)):
        try:
            start_dt = datetime.fromisoformat(trial_str)
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            elapsed = datetime.now(timezone.utc) - start_dt
            days_left = max(0, TRIAL_DAYS - elapsed.days)
            if elapsed < timedelta(days=TRIAL_DAYS):
                exp_str = (start_dt + timedelta(days=TRIAL_DAYS)).strftime("%d/%m/%Y")
                return LicenseStatus(
                    plan=PLAN_TRIAL,
                    plan_label=PLAN_LABELS[PLAN_TRIAL],
                    is_active=True,
                    is_trial=True,
                    trial_days_left=max(1, days_left),
                    organization="Avaliação Local",
                    expires_at=exp_str,
                    license_key_masked="TRIAL-7-DIAS",
                    message=f"Avaliação gratuita ativa ({max(1, days_left)} dia(s) restante(s)).",
                )
        except Exception:
            pass

    return LicenseStatus(
        plan=PLAN_FREE,
        plan_label=PLAN_LABELS[PLAN_FREE],
        is_active=True,
        is_trial=False,
        trial_days_left=0,
        organization="Uso Gratuito",
        expires_at="-",
        license_key_masked="",
        message="Período de avaliação encerrado. Recursos essenciais liberados; ative uma chave Pro/Business para relatórios e inventário completo.",
    )


def has_feature(feature_key: str) -> bool:
    status = get_license_status()
    allowed = FEATURE_MATRIX.get(status.plan, FEATURE_MATRIX[PLAN_FREE])
    return feature_key in allowed
