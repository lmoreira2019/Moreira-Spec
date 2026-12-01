"""
main.py - Ponto de entrada e interface gráfica principal do Moreira Spec V2.

Suporta dois modos de execução:
1. Modo Silencioso / CLI (--coleta-silenciosa): não carrega Tkinter/CustomTkinter/Pillow,
   consumindo o mínimo de CPU e RAM para coletas diárias agendadas em parques de máquinas.
2. Modo Desktop (GUI CustomTkinter): visual Dark Mode moderno, diagnóstico e sugestões de
   upgrade, perfil completo de memória, geração do processador, identificação Notebook/Desktop,
   alerta de reinicialização, exportação PDF / Excel (.xlsx) / TXT / WhatsApp e Inventário TI.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from typing import Any

from config import (
    APP_AUTHOR,
    APP_NAME,
    APP_VERSION,
    APP_WHATSAPP_URL,
    GITHUB_LATEST_RELEASE_API,
    GITHUB_RELEASES_URL,
    GITHUB_REPO_URL,
)


def _run_silent_cli(argv: list[str]) -> int:
    """
    Executa coleta silenciosa sem carregar bibliotecas gráficas (baixo uso de RAM/CPU).
    Exemplo:
      MoreiraSpec.exe --coleta-silenciosa --pasta "\\\\SERVIDOR\\Inventario" --formato json,csv,xlsx --retencao 30
    """
    from inventory import (
        executar_coleta_inventario,
        get_default_inventory_dir,
        load_schedule_config,
    )

    cfg = load_schedule_config()
    default_formats = ",".join(
        fmt for fmt, key in (
            ("json", "formato_json"),
            ("csv", "formato_csv"),
            ("xlsx", "formato_xlsx"),
            ("txt", "formato_txt"),
            ("pdf", "formato_pdf"),
        )
        if cfg.get(key)
    ) or "json,csv,xlsx"

    parser = argparse.ArgumentParser(
        prog="MoreiraSpec",
        description="Moreira Spec V2 - Coleta silenciosa de inventário de hardware.",
    )
    parser.add_argument("--coleta-silenciosa", action="store_true", help="Executa sem interface gráfica.")
    parser.add_argument("--pasta", default=cfg.get("pasta") or get_default_inventory_dir(), help="Pasta de destino (local ou UNC).")
    parser.add_argument("--formato", default=default_formats, help="Formatos: json,csv,xlsx,txt,pdf.")
    parser.add_argument("--retencao", type=int, default=int(cfg.get("retencao_dias", 30)), help="Dias para manter snapshots antigos.")
    parser.add_argument("--cliente", default=cfg.get("cliente", ""), help="Nome do cliente/empresa (opcional).")
    parser.add_argument("--setor", default=cfg.get("setor", ""), help="Setor/localização (opcional).")
    parser.add_argument("--patrimonio", default=cfg.get("patrimonio", ""), help="Etiqueta de patrimônio (opcional).")

    args = parser.parse_args(argv)
    formatos = {f.strip().lower() for f in args.formato.split(",") if f.strip()}
    meta = {
        "cliente": args.cliente,
        "setor": args.setor,
        "patrimonio": args.patrimonio,
        "responsavel": cfg.get("responsavel", ""),
    }
    try:
        resultado = executar_coleta_inventario(
            pasta_destino=args.pasta,
            formatos=formatos,
            retencao_dias=max(0, args.retencao),
            inventario_meta=meta,
        )
        print(
            f"[MoreiraSpec v{APP_VERSION}] Coleta concluída ({resultado['hostname']}) em {resultado['pasta']} | "
            f"Arquivos: {len(resultado['arquivos'])} | Alertas: {len(resultado['alertas'])}"
        )
        return 0
    except Exception as exc:
        print(f"[MoreiraSpec] Erro na coleta silenciosa: {exc}", file=sys.stderr)
        return 1


# Intercepta modo CLI silencioso ANTES de importar bibliotecas gráficas (CTk/Tk/PIL/FPDF/OpenPyXL)
if __name__ == "__main__" and ("--coleta-silenciosa" in sys.argv or "-h" in sys.argv or "--help" in sys.argv):
    raise SystemExit(_run_silent_cli(sys.argv[1:]))


from tkinter import filedialog, messagebox  # noqa: E402
import customtkinter as ctk  # noqa: E402
from PIL import Image  # noqa: E402

from hardware import (  # noqa: E402
    HardwareSpecs,
    avaliar_checklist_diagnostico,
    avaliar_reinicializacao,
    coletar_especificacoes,
    formatar_resumo_whatsapp,
    gerar_payload_qrcode,
    get_live_metrics,
)
from inventory import (  # noqa: E402
    TASK_NAME,
    ativar_agendamento_diario,
    consultar_agendamento_diario,
    desativar_agendamento_diario,
    detectar_alertas,
    executar_coleta_inventario,
    load_schedule_config,
    save_schedule_config,
    validate_output_dir,
    validate_schedule_time,
)


def resource_path(relative_path: str) -> str:
    """Resolve caminhos de recursos tanto em desenvolvimento quanto no .exe PyInstaller."""
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, relative_path)


def _configure_windows_app_id() -> None:
    """Define AppUserModelID no Windows para exibir o ícone personalizado na barra de tarefas."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MoreiraSpec.Hardware.2.0")
        except Exception:
            pass


def _parse_version_tuple(version_str: str) -> tuple[int, ...]:
    cleaned = (version_str or "").strip().lstrip("vV")
    nums = [int(part) for part in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def _is_newer_version(latest: str, current: str) -> bool:
    t_latest = list(_parse_version_tuple(latest))
    t_current = list(_parse_version_tuple(current))
    max_len = max(len(t_latest), len(t_current))
    t_latest.extend([0] * (max_len - len(t_latest)))
    t_current.extend([0] * (max_len - len(t_current)))
    return tuple(t_latest) > tuple(t_current)


def verificar_atualizacao_github(current_version: str = APP_VERSION, timeout: int = 6) -> dict[str, Any]:
    """
    Consulta silenciosamente a API de releases para checar novas versões
    e localizar o download direto do executável (sem expor GitHub ao usuário).
    """
    req = urllib.request.Request(
        GITHUB_LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"MoreiraSpec/{current_version}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return {"status": "offline"}
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"status": "no_release"}
        return {"status": "offline"}
    except Exception:
        return {"status": "offline"}

    if not isinstance(payload, dict):
        return {"status": "offline"}

    tag = str(payload.get("tag_name") or "").strip()
    if not tag:
        return {"status": "no_release"}

    download_url = ""
    for asset in payload.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        b_url = str(asset.get("browser_download_url") or "").strip()
        if name.endswith(".exe") and b_url.startswith(GITHUB_REPO_URL):
            download_url = b_url
            break

    if _is_newer_version(tag, current_version):
        return {
            "status": "update_available",
            "latest_version": tag.lstrip("vV"),
            "tag": tag,
            "download_url": download_url,
        }
    return {
        "status": "up_to_date",
        "latest_version": tag.lstrip("vV"),
        "tag": tag,
        "download_url": download_url,
    }


# Paletas de cores disponíveis
THEMES: dict[str, dict[str, str]] = {
    "Moreira Dark (Padrão)": {
        "mode": "dark",
        "bg": "#0F172A",
        "surface": "#1E293B",
        "surface_alt": "#162032",
        "border": "#334155",
        "primary": "#38BDF8",
        "primary_soft": "#0C4A6E",
        "action": "#8B5CF6",
        "action_hover": "#7C3AED",
        "text": "#F8FAFC",
        "text_muted": "#94A3B8",
        "text_subtle": "#64748B",
        "success": "#22C55E",
        "warning": "#F59E0B",
        "danger": "#EF4444",
        "nav_active": "#25344B",
        "nav_hover": "#283548",
    },
    "Emerald Night": {
        "mode": "dark",
        "bg": "#091311",
        "surface": "#122420",
        "surface_alt": "#0E1D1A",
        "border": "#1F3B34",
        "primary": "#34D399",
        "primary_soft": "#064E3B",
        "action": "#10B981",
        "action_hover": "#059669",
        "text": "#ECFDF5",
        "text_muted": "#9CA3AF",
        "text_subtle": "#6B7280",
        "success": "#34D399",
        "warning": "#FBBF24",
        "danger": "#F87171",
        "nav_active": "#1A352F",
        "nav_hover": "#172E29",
    },
    "Crimson Carbon": {
        "mode": "dark",
        "bg": "#130E14",
        "surface": "#211924",
        "surface_alt": "#1A131C",
        "border": "#38293D",
        "primary": "#FB7185",
        "primary_soft": "#4C0519",
        "action": "#E11D48",
        "action_hover": "#BE123C",
        "text": "#FFF1F2",
        "text_muted": "#B8A5BD",
        "text_subtle": "#7E6B85",
        "success": "#4ADE80",
        "warning": "#FBBF24",
        "danger": "#FB7185",
        "nav_active": "#322238",
        "nav_hover": "#2A1E2F",
    },
    "Arctic Light": {
        "mode": "light",
        "bg": "#F1F5F9",
        "surface": "#FFFFFF",
        "surface_alt": "#F8FAFC",
        "border": "#CBD5E1",
        "primary": "#0284C7",
        "primary_soft": "#E0F2FE",
        "action": "#7C3AED",
        "action_hover": "#6D28D9",
        "text": "#0F172A",
        "text_muted": "#475569",
        "text_subtle": "#64748B",
        "success": "#16A34A",
        "warning": "#D97706",
        "danger": "#DC2626",
        "nav_active": "#E0F2FE",
        "nav_hover": "#E2E8F0",
    },
}

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("resumo", "◈", "Resumo"),
    ("diagnostico", "★", "Diagnóstico & Upgrades"),
    ("cpu", "▣", "Processador (CPU)"),
    ("placa_mae", "▤", "Placa-Mãe & BIOS"),
    ("ram", "▥", "Memória RAM"),
    ("gpu", "◈", "Placa de Vídeo (GPU)"),
    ("armazenamento", "◫", "Armazenamento"),
    ("sistema", "◎", "Sistema"),
    ("inventario", "⏱", "Inventário & Coleta (TI)"),
]

SECTION_SUBTITLES: dict[str, str] = {
    "resumo": "Visão geral rápida do equipamento, notebook/desktop e principais componentes",
    "diagnostico": "Sugestões inteligentes de upgrade, saúde geral e aviso de reinicialização",
    "cpu": "Modelo, geração do processador, compatibilidade Windows 11, uso e temperatura",
    "placa_mae": "Identificação do equipamento, Service Tag, placa-mãe e BIOS",
    "ram": "Perfil completo de memória (slots livres, canal, DIMM/SODIMM) e pentes físicos",
    "gpu": "Adaptadores gráficos detectados, VRAM dedicada real e versão de drivers",
    "armazenamento": "Tipo de disco (NVMe/SSD/HDD), saúde S.M.A.R.T. e espaço por partição",
    "sistema": "Sistema operacional, usuário, versão/build e tempo de atividade",
    "inventario": "Levantamento de inventário (Excel/TXT/PDF/JSON) e coleta diária automática",
}

LIVE_NEEDS_BY_SECTION: dict[str, tuple[bool, bool, bool]] = {
    "resumo": (True, True, True),
    "cpu": (True, False, False),
    "ram": (False, True, False),
    "sistema": (False, False, True),
}


class MoreiraSpecApp(ctk.CTk):
    """Janela principal do Moreira Spec V2."""

    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION} — Diagnóstico & Inventário")
        self.geometry("1180x730")
        self.minsize(980, 640)

        self.theme_name = "Moreira Dark (Padrão)"
        self.theme = THEMES[self.theme_name]
        ctk.set_appearance_mode(self.theme["mode"])

        self.specs: HardwareSpecs | None = None
        self.current_section = "resumo"
        self.is_loading = False
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.live_widgets: dict[str, Any] = {}
        self._live_job_id: str | None = None
        self._whatsapp_reset_job_id: str | None = None
        self._sidebar_logo_img: ctk.CTkImage | None = self._load_cached_logo()
        self._schedule_cfg: dict[str, Any] = load_schedule_config()
        self._schedule_status: dict[str, Any] = {"ativo": False, "detalhe": "Verificando..."}
        self._inventory_busy = False
        self._checking_updates = False
        self._qr_pil_image: Image.Image | None = None
        self._qr_ctk_image: ctk.CTkImage | None = None
        self._qr_zoom_win: ctk.CTkToplevel | None = None

        self._apply_window_icon()
        self.after(250, self._apply_window_icon)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_layout()
        self._start_hardware_scan()
        self._refresh_schedule_status_async()
        self._schedule_live_update()

    def _load_cached_logo(self) -> ctk.CTkImage | None:
        logo_file = resource_path("logo.png")
        if not os.path.isfile(logo_file):
            return None
        try:
            with Image.open(logo_file) as img:
                loaded = img.copy()
            return ctk.CTkImage(light_image=loaded, dark_image=loaded, size=(42, 42))
        except Exception:
            return None

    def _apply_window_icon(self) -> None:
        icon_file = resource_path("icon.ico")
        if os.path.isfile(icon_file):
            try:
                self.iconbitmap(icon_file)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Construção do Layout Principal
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        t = self.theme
        self.configure(fg_color=t["bg"])

        for child in self.winfo_children():
            child.destroy()
        self.nav_buttons.clear()
        self.live_widgets.clear()

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---- SIDEBAR ----
        self.sidebar = ctk.CTkFrame(
            self,
            width=252,
            corner_radius=0,
            fg_color=t["surface"],
            border_width=0,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        ctk.CTkFrame(self.sidebar, width=1, fg_color=t["border"], corner_radius=0).pack(side="right", fill="y")

        sidebar_inner = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        sidebar_inner.pack(side="left", fill="both", expand=True)

        # Logo / Marca
        brand_frame = ctk.CTkFrame(sidebar_inner, fg_color="transparent")
        brand_frame.pack(fill="x", padx=14, pady=(12, 8))

        if self._sidebar_logo_img is not None:
            ctk.CTkLabel(brand_frame, text="", image=self._sidebar_logo_img).pack(side="left", padx=(0, 8))

        brand_text_box = ctk.CTkFrame(brand_frame, fg_color="transparent")
        brand_text_box.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            brand_text_box,
            text="MOREIRA SPEC",
            font=("Segoe UI", 17, "bold"),
            text_color=t["primary"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            brand_text_box,
            text="Diagnóstico & Inventário V2",
            font=("Segoe UI", 10),
            text_color=t["text_muted"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkFrame(sidebar_inner, height=1, fg_color=t["border"]).pack(fill="x", padx=14, pady=(0, 6))

        # Botões de navegação
        nav_container = ctk.CTkFrame(sidebar_inner, fg_color="transparent")
        nav_container.pack(fill="x", padx=10)

        for key, badge, label in NAV_ITEMS:
            btn = ctk.CTkButton(
                nav_container,
                text=f"  {badge}   {label}",
                anchor="w",
                height=28,
                corner_radius=8,
                font=("Segoe UI", 12, "bold"),
                fg_color="transparent",
                hover_color=t["nav_hover"],
                text_color=t["text_muted"],
                command=lambda k=key: self._select_section(k),
            )
            btn.pack(fill="x", pady=1)
            self.nav_buttons[key] = btn

        # Card do QR Code na barra lateral esquerda (para leitura via App Android)
        self.qr_card = ctk.CTkFrame(
            sidebar_inner,
            fg_color=t["surface_alt"],
            corner_radius=10,
            border_width=1,
            border_color=t["border"],
        )
        self.qr_card.pack(fill="x", padx=14, pady=(8, 4))

        ctk.CTkLabel(
            self.qr_card,
            text="QR Code Inventário (App)",
            font=("Segoe UI", 10, "bold"),
            text_color=t["primary"],
        ).pack(pady=(6, 4))

        self.qr_image_lbl = ctk.CTkLabel(
            self.qr_card,
            text="Gerando QR...",
            font=("Segoe UI", 10),
            text_color=t["text_muted"],
            width=112,
            height=112,
            cursor="hand2",
        )
        self.qr_image_lbl.pack(pady=(0, 2))
        self.qr_image_lbl.bind("<Button-1>", lambda _e: self._open_qr_zoom())

        self.btn_qr_zoom = ctk.CTkButton(
            self.qr_card,
            text="Ampliar QR Code",
            font=("Segoe UI", 10, "bold"),
            fg_color="transparent",
            hover_color=t["nav_hover"],
            text_color=t["text_muted"],
            height=22,
            corner_radius=6,
            command=self._open_qr_zoom,
        )
        self.btn_qr_zoom.pack(fill="x", padx=10, pady=(0, 6))

        # Rodapé da sidebar
        sidebar_footer = ctk.CTkFrame(sidebar_inner, fg_color="transparent")
        sidebar_footer.pack(side="bottom", fill="x", padx=14, pady=(6, 10))

        ctk.CTkFrame(sidebar_footer, height=1, fg_color=t["border"]).pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(
            sidebar_footer,
            text="TEMA DE COR",
            font=("Segoe UI", 9, "bold"),
            text_color=t["text_subtle"],
            anchor="w",
        ).pack(fill="x", pady=(0, 3))

        self.theme_menu = ctk.CTkOptionMenu(
            sidebar_footer,
            values=list(THEMES.keys()),
            command=self._on_theme_change,
            fg_color=t["surface_alt"],
            button_color=t["primary"],
            button_hover_color=t["action"],
            dropdown_fg_color=t["surface"],
            dropdown_hover_color=t["nav_hover"],
            text_color=t["text"],
            font=("Segoe UI", 11),
            corner_radius=8,
            height=28,
        )
        self.theme_menu.set(self.theme_name)
        self.theme_menu.pack(fill="x", pady=(0, 6))

        self.btn_manual = ctk.CTkButton(
            sidebar_footer,
            text="☰  Manual de Uso",
            font=("Segoe UI", 11, "bold"),
            fg_color=t["surface_alt"],
            hover_color=t["nav_hover"],
            border_width=1,
            border_color=t["border"],
            text_color=t["primary"],
            corner_radius=8,
            height=26,
            command=self._open_manual,
        )
        self.btn_manual.pack(fill="x", pady=(0, 4))

        self.btn_check_updates = ctk.CTkButton(
            sidebar_footer,
            text="↻  Verificar Atualizações",
            font=("Segoe UI", 11, "bold"),
            fg_color="transparent",
            hover_color=t["nav_hover"],
            border_width=1,
            border_color=t["border"],
            text_color=t["text_muted"],
            corner_radius=8,
            height=26,
            command=self._check_for_updates,
        )
        self.btn_check_updates.pack(fill="x", pady=(0, 4))

        self.btn_contact = ctk.CTkButton(
            sidebar_footer,
            text="💬  Contato / WhatsApp",
            font=("Segoe UI", 11, "bold"),
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#FFFFFF",
            corner_radius=8,
            height=26,
            command=self._open_whatsapp_contact,
        )
        self.btn_contact.pack(fill="x", pady=(0, 6))

        self.footer_info_lbl = ctk.CTkLabel(
            sidebar_footer,
            text=f"v{APP_VERSION}  •  Diagnóstico PC",
            font=("Segoe UI", 10, "bold"),
            text_color=t["text_muted"],
            anchor="w",
        )
        self.footer_info_lbl.pack(fill="x")

        ctk.CTkLabel(
            sidebar_footer,
            text=f"Criado por {APP_AUTHOR}",
            font=("Segoe UI", 10),
            text_color=t["text_subtle"],
            anchor="w",
        ).pack(fill="x")

        # ---- ÁREA PRINCIPAL (DIREITA) ----
        main_area = ctk.CTkFrame(self, fg_color=t["bg"], corner_radius=0)
        main_area.grid(row=0, column=1, sticky="nsew")
        main_area.grid_rowconfigure(0, weight=0)
        main_area.grid_rowconfigure(1, weight=1)
        main_area.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(
            main_area,
            fg_color=t["surface"],
            corner_radius=14,
            border_width=1,
            border_color=t["border"],
        )
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 10))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left", fill="y", padx=18, pady=12)

        self.section_title_lbl = ctk.CTkLabel(
            title_box,
            text="Resumo",
            font=("Segoe UI", 19, "bold"),
            text_color=t["text"],
            anchor="w",
        )
        self.section_title_lbl.pack(anchor="w")

        self.section_subtitle_lbl = ctk.CTkLabel(
            title_box,
            text=SECTION_SUBTITLES["resumo"],
            font=("Segoe UI", 11),
            text_color=t["text_muted"],
            anchor="w",
        )
        self.section_subtitle_lbl.pack(anchor="w", pady=(2, 0))

        actions_box = ctk.CTkFrame(header, fg_color="transparent")
        actions_box.pack(side="right", padx=16, pady=12)

        self.btn_refresh = ctk.CTkButton(
            actions_box,
            text="↻  Atualizar Dados",
            font=("Segoe UI", 12, "bold"),
            fg_color=t["surface_alt"],
            hover_color=t["nav_hover"],
            border_width=1,
            border_color=t["border"],
            text_color=t["text"],
            corner_radius=9,
            height=38,
            width=148,
            command=self._start_hardware_scan,
        )
        self.btn_refresh.pack(side="left", padx=(0, 8))

        self.btn_whatsapp = ctk.CTkButton(
            actions_box,
            text="Copiar WhatsApp",
            font=("Segoe UI", 12, "bold"),
            fg_color="#10B981",
            hover_color="#059669",
            text_color="#FFFFFF",
            corner_radius=9,
            height=38,
            width=148,
            command=self._copy_whatsapp,
        )
        self.btn_whatsapp.pack(side="left")

        self.content_scroll = ctk.CTkScrollableFrame(
            main_area,
            fg_color="transparent",
            scrollbar_button_color=t["border"],
            scrollbar_button_hover_color=t["primary"],
        )
        self.content_scroll.grid(row=1, column=0, sticky="nsew", padx=20, pady=(2, 16))

        self._update_nav_highlight()

    # ------------------------------------------------------------------
    # Tema & Navegação
    # ------------------------------------------------------------------
    def _set_export_buttons_state(self, state: str) -> None:
        try:
            self.btn_whatsapp.configure(state=state)
        except Exception:
            pass

    def _on_theme_change(self, selected_theme: str) -> None:
        if selected_theme == self.theme_name or selected_theme not in THEMES:
            return
        self.theme_name = selected_theme
        self.theme = THEMES[selected_theme]
        ctk.set_appearance_mode(self.theme["mode"])
        self._build_layout()
        if self.is_loading:
            self.btn_refresh.configure(state="disabled", text="Analisando...")
            self._set_export_buttons_state("disabled")
            self._render_loading_state()
        elif self.specs is not None:
            self._update_sidebar_qr(self.specs)
            self._render_current_section()

    def _select_section(self, section_key: str) -> None:
        self.current_section = section_key
        self._update_nav_highlight()
        if not self.is_loading and self.specs is not None:
            self._render_current_section()

    def _update_nav_highlight(self) -> None:
        t = self.theme
        label_map = {k: lbl for k, _, lbl in NAV_ITEMS}
        self.section_title_lbl.configure(text=label_map.get(self.current_section, "Resumo"))
        self.section_subtitle_lbl.configure(text=SECTION_SUBTITLES.get(self.current_section, ""))

        for key, btn in self.nav_buttons.items():
            if key == self.current_section:
                btn.configure(fg_color=t["nav_active"], text_color=t["primary"])
            else:
                btn.configure(fg_color="transparent", text_color=t["text_muted"])

    # ------------------------------------------------------------------
    # Coleta Assíncrona de Hardware
    # ------------------------------------------------------------------
    def _start_hardware_scan(self) -> None:
        if self.is_loading:
            return
        self.is_loading = True
        self.btn_refresh.configure(state="disabled", text="Analisando...")
        self._set_export_buttons_state("disabled")
        self._render_loading_state()
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self) -> None:
        try:
            specs = coletar_especificacoes()
            self.after(0, lambda: self._on_scan_complete(specs, None))
        except Exception as exc:
            self.after(0, lambda err=exc: self._on_scan_complete(None, err))

    def _on_scan_complete(self, specs: HardwareSpecs | None, error: Exception | None) -> None:
        self.is_loading = False
        self.btn_refresh.configure(state="normal", text="↻  Atualizar Dados")

        if error is not None or specs is None:
            self._set_export_buttons_state("disabled")
            self._clear_content()
            card = self._create_card("Erro ao coletar dados")
            ctk.CTkLabel(
                card,
                text=f"Não foi possível concluir a análise de hardware:\n{error}",
                font=("Segoe UI", 13),
                text_color=self.theme["danger"],
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=18, pady=(4, 16))
            return

        self.specs = specs
        self._set_export_buttons_state("normal")
        eq_tipo = specs.equipamento.get("Tipo", "PC")
        self.footer_info_lbl.configure(text=f"v{APP_VERSION}  •  {eq_tipo}: {specs.hostname}")
        self._update_sidebar_qr(specs)
        self._render_current_section()

    # ------------------------------------------------------------------
    # QR Code Inventário (Leitura por App Android)
    # ------------------------------------------------------------------
    def _update_sidebar_qr(self, specs: HardwareSpecs) -> None:
        try:
            import qrcode

            payload = gerar_payload_qrcode(specs)
            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=6,
                border=2,
            )
            qr.add_data(payload)
            qr.make(fit=True)
            pil_img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
            self._qr_pil_image = pil_img
            self._qr_ctk_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(112, 112))
            if hasattr(self, "qr_image_lbl") and self.qr_image_lbl.winfo_exists():
                self.qr_image_lbl.configure(text="", image=self._qr_ctk_image)
        except Exception:
            if hasattr(self, "qr_image_lbl") and self.qr_image_lbl.winfo_exists():
                self.qr_image_lbl.configure(text="QR indisponível", image=None)

    def _open_qr_zoom(self) -> None:
        if self.specs is None or self._qr_pil_image is None:
            return
        if self._qr_zoom_win is not None:
            try:
                if self._qr_zoom_win.winfo_exists():
                    self._qr_zoom_win.focus()
                    return
            except Exception:
                pass

        t = self.theme
        win = ctk.CTkToplevel(self)
        win.title(f"QR Code — {self.specs.hostname}")
        win.geometry("380x440")
        win.resizable(False, False)
        win.configure(fg_color=t["bg"])
        win.transient(self)
        self._qr_zoom_win = win

        ctk.CTkLabel(
            win,
            text=f"{self.specs.hostname} ({self.specs.equipamento.get('Tipo', 'PC')})",
            font=("Segoe UI", 16, "bold"),
            text_color=t["primary"],
        ).pack(pady=(18, 4))

        ctk.CTkLabel(
            win,
            text="Aponte a câmera do app no celular para capturar os dados",
            font=("Segoe UI", 11),
            text_color=t["text_muted"],
        ).pack(pady=(0, 12))

        large_img = ctk.CTkImage(light_image=self._qr_pil_image, dark_image=self._qr_pil_image, size=(290, 290))
        lbl = ctk.CTkLabel(win, text="", image=large_img)
        lbl._keep_img = large_img  # evita coleta pelo GC
        lbl.pack(pady=6)

        ctk.CTkButton(
            win,
            text="Fechar",
            font=("Segoe UI", 12, "bold"),
            fg_color=t["action"],
            hover_color=t["action_hover"],
            height=34,
            width=120,
            command=win.destroy,
        ).pack(pady=(14, 12))

    def _render_loading_state(self) -> None:
        t = self.theme
        self._clear_content()
        box = ctk.CTkFrame(
            self.content_scroll,
            fg_color=t["surface"],
            corner_radius=14,
            border_width=1,
            border_color=t["border"],
        )
        box.pack(fill="x", pady=60, padx=60)

        ctk.CTkLabel(
            box, text="Analisando hardware...", font=("Segoe UI", 18, "bold"), text_color=t["primary"]
        ).pack(pady=(32, 8))

        ctk.CTkLabel(
            box,
            text="Identificando tipo de equipamento, geração da CPU, perfil de memória, discos e diagnóstico.",
            font=("Segoe UI", 12),
            text_color=t["text_muted"],
            wraplength=480,
        ).pack(pady=(0, 20))

        bar = ctk.CTkProgressBar(
            box, mode="indeterminate", width=360, height=10, corner_radius=5,
            fg_color=t["border"], progress_color=t["primary"],
        )
        bar.pack(pady=(0, 34))
        bar.start()

    # ------------------------------------------------------------------
    # Atualização Inteligente em Tempo Real
    # ------------------------------------------------------------------
    def _schedule_live_update(self) -> None:
        if self._live_job_id is not None:
            try:
                self.after_cancel(self._live_job_id)
            except Exception:
                pass
        self._live_job_id = self.after(2000, self._tick_live_metrics)

    def _on_close(self) -> None:
        """Encerra timers e fecha a janela de forma limpa sem deixar processo preso."""
        self.destroy()

    def destroy(self) -> None:
        for job_attr in ("_live_job_id", "_whatsapp_reset_job_id"):
            job_id = getattr(self, job_attr, None)
            if job_id is not None:
                try:
                    self.after_cancel(job_id)
                except Exception:
                    pass
                setattr(self, job_attr, None)
        try:
            self.quit()
        except Exception:
            pass
        super().destroy()

    def _tick_live_metrics(self) -> None:
        try:
            is_minimized = self.state() == "iconic"
        except Exception:
            is_minimized = False

        needs = LIVE_NEEDS_BY_SECTION.get(self.current_section)
        if not is_minimized and not self.is_loading and self.specs is not None and needs is not None:
            need_cpu, need_ram, need_uptime = needs
            metrics = get_live_metrics(need_cpu=need_cpu, need_ram=need_ram, need_uptime=need_uptime)
            if need_cpu:
                self.specs.cpu["Uso Atual"] = metrics["cpu_percent"]
                if metrics["cpu_freq_current"] != "N/A":
                    self.specs.cpu["Frequência Atual"] = metrics["cpu_freq_current"]
            if need_ram:
                self.specs.ram["Percentual"] = metrics["ram_percent"]
                if metrics["ram_used_gb"] != "N/A":
                    self.specs.ram["Em Uso"] = f"{metrics['ram_used_gb']} ({metrics['ram_percent']:.1f}%)"
                    self.specs.ram["Disponível"] = metrics["ram_avail_gb"]
            if need_uptime and metrics.get("uptime", "N/A") != "N/A":
                self.specs.sistema["Tempo Ligado (Uptime)"] = metrics["uptime"]
                self.specs.uptime_seconds = float(metrics.get("uptime_seconds", self.specs.uptime_seconds))
                self.specs.reinicializacao = avaliar_reinicializacao(self.specs.uptime_seconds)

            self._apply_live_widgets(metrics)

        self._live_job_id = self.after(2000, self._tick_live_metrics)

    def _apply_live_widgets(self, metrics: dict[str, Any]) -> None:
        if "cpu_percent" in metrics:
            cpu_pct = metrics["cpu_percent"]
            self._safe_widget_update(
                "cpu_bar",
                lambda w: (w.set(max(0.0, min(1.0, cpu_pct / 100.0))), w.configure(progress_color=self._usage_color(cpu_pct))),
            )
            self._safe_widget_update("cpu_pct_lbl", lambda w: w.configure(text=f"{cpu_pct:.1f}%"))
            if metrics.get("cpu_freq_current", "N/A") != "N/A":
                self._safe_widget_update("cpu_freq_lbl", lambda w: w.configure(text=metrics["cpu_freq_current"]))

        if "ram_percent" in metrics:
            ram_pct = metrics["ram_percent"]
            self._safe_widget_update(
                "ram_bar",
                lambda w: (w.set(max(0.0, min(1.0, ram_pct / 100.0))), w.configure(progress_color=self._usage_color(ram_pct))),
            )
            self._safe_widget_update("ram_pct_lbl", lambda w: w.configure(text=f"{ram_pct:.1f}%"))
            if metrics.get("ram_used_gb", "N/A") != "N/A":
                self._safe_widget_update("ram_used_lbl", lambda w: w.configure(text=f"{metrics['ram_used_gb']} ({ram_pct:.1f}%)"))
                self._safe_widget_update("ram_avail_lbl", lambda w: w.configure(text=metrics["ram_avail_gb"]))

        if metrics.get("uptime", "N/A") != "N/A":
            self._safe_widget_update("uptime_lbl", lambda w: w.configure(text=metrics["uptime"]))

    def _safe_widget_update(self, key: str, updater: Any) -> None:
        widget = self.live_widgets.get(key)
        if widget is not None:
            try:
                if widget.winfo_exists():
                    updater(widget)
            except Exception:
                pass

    def _usage_color(self, percent: float) -> str:
        t = self.theme
        if percent >= 85:
            return t["danger"]
        if percent >= 65:
            return t["warning"]
        return t["primary"]

    # ------------------------------------------------------------------
    # Componentes Visuais Reutilizáveis
    # ------------------------------------------------------------------
    def _clear_content(self) -> None:
        self.live_widgets.clear()
        for widget in self.content_scroll.winfo_children():
            widget.destroy()

    def _create_card(self, title: str, badge_text: str | None = None) -> ctk.CTkFrame:
        t = self.theme
        card = ctk.CTkFrame(
            self.content_scroll,
            fg_color=t["surface"],
            corner_radius=12,
            border_width=1,
            border_color=t["border"],
        )
        card.pack(fill="x", pady=(0, 12))

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 8))

        ctk.CTkLabel(
            top, text=title, font=("Segoe UI", 15, "bold"), text_color=t["primary"], anchor="w"
        ).pack(side="left")

        if badge_text:
            ctk.CTkLabel(
                top,
                text=f"  {badge_text}  ",
                font=("Segoe UI", 11, "bold"),
                text_color=t["primary"],
                fg_color=t["primary_soft"],
                corner_radius=6,
                height=24,
            ).pack(side="right")

        ctk.CTkFrame(card, height=1, fg_color=t["border"]).pack(fill="x", padx=18, pady=(0, 8))
        return card

    def _add_kv_row(
        self,
        parent: ctk.CTkFrame,
        label: str,
        value: str,
        live_key: str | None = None,
    ) -> ctk.CTkLabel:
        t = self.theme
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=4)

        ctk.CTkLabel(
            row, text=f"{label}:", font=("Segoe UI", 12, "bold"),
            text_color=t["text_muted"], width=195, anchor="w",
        ).pack(side="left")

        val_lbl = ctk.CTkLabel(
            row, text=str(value), font=("Segoe UI", 12),
            text_color=t["text"], anchor="w", justify="left", wraplength=540,
        )
        val_lbl.pack(side="left", fill="x", expand=True)

        if live_key:
            self.live_widgets[live_key] = val_lbl
        return val_lbl

    def _add_card_bottom_spacer(self, card: ctk.CTkFrame) -> None:
        ctk.CTkFrame(card, height=10, fg_color="transparent").pack()

    def _add_progress_block(
        self,
        parent: ctk.CTkFrame,
        label: str,
        percent: float,
        bar_key: str | None = None,
        pct_key: str | None = None,
        detail_text: str | None = None,
    ) -> None:
        t = self.theme
        wrap = ctk.CTkFrame(parent, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=t["border"])
        wrap.pack(fill="x", padx=18, pady=(6, 10))

        header = ctk.CTkFrame(wrap, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(10, 6))

        ctk.CTkLabel(header, text=label, font=("Segoe UI", 12, "bold"), text_color=t["text"]).pack(side="left")

        pct_lbl = ctk.CTkLabel(header, text=f"{percent:.1f}%", font=("Segoe UI", 13, "bold"), text_color=t["primary"])
        pct_lbl.pack(side="right")

        bar = ctk.CTkProgressBar(
            wrap, height=12, corner_radius=6, fg_color=t["border"], progress_color=self._usage_color(percent),
        )
        bar.set(max(0.0, min(1.0, percent / 100.0)))
        bar.pack(fill="x", padx=14, pady=(0, 8 if detail_text else 12))

        if detail_text:
            ctk.CTkLabel(wrap, text=detail_text, font=("Segoe UI", 11), text_color=t["text_muted"], anchor="w").pack(
                fill="x", padx=14, pady=(0, 10)
            )

        if bar_key:
            self.live_widgets[bar_key] = bar
        if pct_key:
            self.live_widgets[pct_key] = pct_lbl

    # ------------------------------------------------------------------
    # Renderização das Seções
    # ------------------------------------------------------------------
    def _render_current_section(self) -> None:
        if self.specs is None:
            return
        self._clear_content()

        renderers = {
            "resumo": self._render_resumo,
            "diagnostico": self._render_diagnostico,
            "cpu": self._render_cpu,
            "placa_mae": self._render_placa_mae,
            "ram": self._render_ram,
            "gpu": self._render_gpu,
            "armazenamento": self._render_armazenamento,
            "sistema": self._render_sistema,
            "inventario": self._render_inventario,
        }
        render_fn = renderers.get(self.current_section, self._render_resumo)
        render_fn(self.specs)

    def _render_resumo(self, specs: HardwareSpecs) -> None:
        t = self.theme

        # Banner de Alerta de Segurança: Windows 10 Fim de Suporte
        sup_so = specs.suporte_so or {}
        if sup_so.get("eh_win10"):
            is_crit_so = sup_so.get("nivel") == "critico"
            so_border = t["danger"] if is_crit_so else t["warning"]
            so_banner = ctk.CTkFrame(
                self.content_scroll,
                fg_color=t["surface"],
                corner_radius=12,
                border_width=2,
                border_color=so_border,
            )
            so_banner.pack(fill="x", pady=(0, 12))
            ctk.CTkLabel(
                so_banner,
                text=f"⚠  ALERTA DE SEGURANÇA: {sup_so.get('badge', 'Windows 10 sem suporte')}",
                font=("Segoe UI", 13, "bold"),
                text_color=so_border,
                anchor="w",
            ).pack(fill="x", padx=16, pady=(10, 2))
            ctk.CTkLabel(
                so_banner,
                text=sup_so.get("mensagem", ""),
                font=("Segoe UI", 11),
                text_color=t["text_muted"],
                anchor="w",
                justify="left",
                wraplength=760,
            ).pack(fill="x", padx=16, pady=(0, 10))

        # Banner de alerta para reiniciar se a máquina estiver ligada há >= 3 dias
        reinit = specs.reinicializacao or {}
        if reinit.get("recomendado"):
            is_crit = reinit.get("nivel") == "critico"
            banner_border = t["danger"] if is_crit else t["warning"]
            banner = ctk.CTkFrame(
                self.content_scroll,
                fg_color=t["surface"],
                corner_radius=12,
                border_width=2,
                border_color=banner_border,
            )
            banner.pack(fill="x", pady=(0, 12))
            ctk.CTkLabel(
                banner,
                text=f"⚠  {reinit.get('badge', 'Recomendado Reiniciar')}",
                font=("Segoe UI", 13, "bold"),
                text_color=banner_border,
                anchor="w",
            ).pack(fill="x", padx=16, pady=(10, 2))
            ctk.CTkLabel(
                banner,
                text=reinit.get("mensagem", ""),
                font=("Segoe UI", 11),
                text_color=t["text_muted"],
                anchor="w",
                justify="left",
                wraplength=760,
            ).pack(fill="x", padx=16, pady=(0, 10))

        # Métricas ao vivo (CPU + RAM)
        metrics_row = ctk.CTkFrame(self.content_scroll, fg_color="transparent")
        metrics_row.pack(fill="x", pady=(0, 12))
        metrics_row.grid_columnconfigure(0, weight=1)
        metrics_row.grid_columnconfigure(1, weight=1)

        cpu_mini = ctk.CTkFrame(
            metrics_row, fg_color=t["surface"], corner_radius=12, border_width=1, border_color=t["border"]
        )
        cpu_mini.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._add_progress_block(
            cpu_mini,
            "Uso da CPU em Tempo Real",
            float(specs.cpu.get("Uso Atual", 0.0)),
            bar_key="cpu_bar",
            pct_key="cpu_pct_lbl",
            detail_text=f"{specs.cpu.get('Geração', '')}  •  {specs.cpu.get('Núcleos Físicos', 'N/A')}N / {specs.cpu.get('Threads (Lógicos)', 'N/A')}T",
        )

        ram_mini = ctk.CTkFrame(
            metrics_row, fg_color=t["surface"], corner_radius=12, border_width=1, border_color=t["border"]
        )
        ram_mini.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._add_progress_block(
            ram_mini,
            "Uso de Memória RAM",
            float(specs.ram.get("Percentual", 0.0)),
            bar_key="ram_bar",
            pct_key="ram_pct_lbl",
            detail_text=f"Total: {specs.ram.get('Total Instalado', 'N/A')}  •  Slots livres: {specs.ram_perfil.get('Slots Livres', 'N/A')}",
        )

        eq_badge = f"{specs.equipamento.get('Tipo', 'PC')}  •  {specs.hostname}"
        card = self._create_card("Principais Componentes", badge_text=eq_badge)
        for chave, valor in specs.resumo.items():
            self._add_kv_row(card, chave, valor)
        if specs.equipamento.get("Número de Série (Service Tag)") != "Não disponível":
            self._add_kv_row(card, "Service Tag / Série", str(specs.equipamento["Número de Série (Service Tag)"]))
        batt = specs.equipamento.get("Bateria") or {}
        if batt.get("Presente"):
            self._add_kv_row(card, "Bateria", f"{batt.get('Nível', 'N/A')} — {batt.get('Status', '')} | Saúde: {batt.get('Saúde Estimada', 'N/A')}")
        self._add_card_bottom_spacer(card)

        status_card = self._create_card("Status Rápido & Recomendações")
        self._add_kv_row(status_card, "Tempo Ligado (Uptime)", specs.sistema.get("Tempo Ligado (Uptime)", "N/A"), live_key="uptime_lbl")
        self._add_kv_row(status_card, "Status Reinicialização", str(reinit.get("badge", "OK")))
        qtd_upg = sum(1 for s in specs.sugestoes_upgrade if s.get("prioridade") in ("ALTA", "MÉDIA"))
        self._add_kv_row(
            status_card,
            "Sugestões de Upgrade",
            f"{qtd_upg} recomendação(ões) prioritária(s) — clique em 'Diagnóstico & Upgrades'" if qtd_upg else "Equipamento equilibrado (nenhum upgrade urgente)",
        )
        self._add_kv_row(status_card, "Coletado em", specs.coletado_em)
        self._add_card_bottom_spacer(status_card)

    def _render_diagnostico(self, specs: HardwareSpecs) -> None:
        t = self.theme

        # Card 0a: Checklist Técnico de Avaliação (sempre mostra todos os 5 pilares analisados)
        checklist = avaliar_checklist_diagnostico(specs)
        card_chk = self._create_card("Checklist Técnico da Máquina", badge_text="5 pilares avaliados")
        for item in checklist:
            st = item["status"]
            if st == "CRÍTICO":
                st_bg, st_fg = t["danger"], "#FFFFFF"
            elif st == "ATENÇÃO":
                st_bg, st_fg = t["warning"], "#0F172A"
            else:
                st_bg, st_fg = "#10B981", "#FFFFFF"

            row = ctk.CTkFrame(
                card_chk, fg_color=t["surface_alt"], corner_radius=8, border_width=1, border_color=t["border"]
            )
            row.pack(fill="x", padx=18, pady=4)

            ctk.CTkLabel(
                row, text=f"  {st}  ", font=("Segoe UI", 10, "bold"),
                text_color=st_fg, fg_color=st_bg, corner_radius=6, height=22, width=76,
            ).pack(side="left", padx=(12, 12), pady=8)

            ctk.CTkLabel(
                row, text=f"{item['pilar']}:", font=("Segoe UI", 12, "bold"),
                text_color=t["text"], width=175, anchor="w",
            ).pack(side="left")

            ctk.CTkLabel(
                row, text=item["resumo"], font=("Segoe UI", 12),
                text_color=t["text_muted"], anchor="w",
            ).pack(side="left", fill="x", expand=True, padx=(4, 12))
        self._add_card_bottom_spacer(card_chk)

        # Card 0: Segurança do Sistema Operacional (Alerta Windows 10 Fim de Suporte)
        sup_so = specs.suporte_so or {}
        if sup_so.get("eh_win10"):
            so_color = t["danger"] if sup_so.get("nivel") == "critico" else t["warning"]
            card_so = self._create_card("Segurança do Sistema Operacional", badge_text="FIM DE SUPORTE")
            box_so = ctk.CTkFrame(card_so, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=so_color)
            box_so.pack(fill="x", padx=18, pady=(4, 14))
            ctk.CTkLabel(
                box_so,
                text=f"⚠  {sup_so.get('badge', '')}",
                font=("Segoe UI", 12, "bold"),
                text_color=so_color,
                anchor="w",
            ).pack(fill="x", padx=14, pady=(10, 4))
            ctk.CTkLabel(
                box_so,
                text=sup_so.get("mensagem", ""),
                font=("Segoe UI", 12),
                text_color=t["text"],
                anchor="w",
                justify="left",
                wraplength=750,
            ).pack(fill="x", padx=14, pady=(0, 10))

        # Card 1: Avaliador de Reinicialização (Uptime)
        reinit = specs.reinicializacao or {}
        nivel = reinit.get("nivel", "ok")
        badge_r = reinit.get("badge", "OK")
        r_color = t["danger"] if nivel == "critico" else (t["warning"] if nivel == "atencao" else t["success"])

        card_reinit = self._create_card("Saúde de Reinicialização (Uptime)", badge_text=badge_r)
        box_r = ctk.CTkFrame(card_reinit, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=r_color)
        box_r.pack(fill="x", padx=18, pady=(4, 14))
        ctk.CTkLabel(
            box_r,
            text=f"Tempo ligado atual: {specs.sistema.get('Tempo Ligado (Uptime)', 'N/A')}  |  Último boot: {specs.sistema.get('Última Inicialização', 'N/A')}",
            font=("Segoe UI", 12, "bold"),
            text_color=r_color,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 4))
        ctk.CTkLabel(
            box_r,
            text=reinit.get("mensagem", ""),
            font=("Segoe UI", 12),
            text_color=t["text"],
            anchor="w",
            justify="left",
            wraplength=750,
        ).pack(fill="x", padx=14, pady=(0, 10))

        # Card 2: Sugestões Inteligentes de Upgrade
        card_upg = self._create_card(
            "Sugestões Inteligentes de Upgrade & Manutenção",
            badge_text=f"{len(specs.sugestoes_upgrade)} item(ns)",
        )
        for sug in specs.sugestoes_upgrade:
            prio = sug.get("prioridade", "INFO")
            if prio == "ALTA":
                p_bg, p_fg = t["danger"], "#FFFFFF"
            elif prio == "MÉDIA":
                p_bg, p_fg = t["warning"], "#0F172A"
            elif prio == "BAIXA":
                p_bg, p_fg = t["primary"], "#0F172A"
            else:
                p_bg, p_fg = "#10B981", "#FFFFFF"

            box = ctk.CTkFrame(
                card_upg, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=t["border"]
            )
            box.pack(fill="x", padx=18, pady=6)

            top = ctk.CTkFrame(box, fg_color="transparent")
            top.pack(fill="x", padx=14, pady=(10, 4))

            ctk.CTkLabel(
                top,
                text=f"  {prio}  ",
                font=("Segoe UI", 10, "bold"),
                text_color=p_fg,
                fg_color=p_bg,
                corner_radius=6,
                height=22,
            ).pack(side="left", padx=(0, 10))

            ctk.CTkLabel(
                top,
                text=f"[{sug.get('categoria', 'Geral')}]  {sug.get('titulo', '')}",
                font=("Segoe UI", 13, "bold"),
                text_color=t["text"],
                anchor="w",
            ).pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                box,
                text=sug.get("detalhe", ""),
                font=("Segoe UI", 12),
                text_color=t["text_muted"],
                anchor="w",
                justify="left",
                wraplength=750,
            ).pack(fill="x", padx=14, pady=(0, 10))

        self._add_card_bottom_spacer(card_upg)

        # Card 3: Bateria (somente se for Notebook)
        batt = specs.equipamento.get("Bateria") or {}
        if batt.get("Presente"):
            card_batt = self._create_card("Saúde da Bateria (Notebook)", badge_text=batt.get("Nível", "N/A"))
            self._add_kv_row(card_batt, "Nível de Carga", str(batt.get("Nível", "N/A")))
            self._add_kv_row(card_batt, "Status de Energia", str(batt.get("Status", "N/A")))
            self._add_kv_row(card_batt, "Saúde Estimada", str(batt.get("Saúde Estimada", "N/A")))
            self._add_card_bottom_spacer(card_batt)

    def _render_cpu(self, specs: HardwareSpecs) -> None:
        t = self.theme
        cpu = specs.cpu
        card_uso = self._create_card("Carga, Geração e Temperatura", badge_text=cpu.get("Geração", ""))
        self._add_progress_block(
            card_uso,
            "Utilização do Processador",
            float(cpu.get("Uso Atual", 0.0)),
            bar_key="cpu_bar",
            pct_key="cpu_pct_lbl",
            detail_text=cpu.get("Modelo", "Não identificado"),
        )

        temp_str = str(cpu.get("Temperatura", "Indisponível (requer Admin/sensor compatível)"))
        temp_c = cpu.get("Temperatura C")
        if isinstance(temp_c, (int, float)):
            if temp_c >= 82.0:
                temp_fg, temp_bg = "#FFFFFF", t["danger"]
            elif temp_c >= 65.0:
                temp_fg, temp_bg = "#0F172A", t["warning"]
            else:
                temp_fg, temp_bg = "#FFFFFF", "#10B981"
        else:
            temp_fg, temp_bg = t["text_muted"], t["border"]

        temp_box = ctk.CTkFrame(card_uso, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=t["border"])
        temp_box.pack(fill="x", padx=18, pady=(0, 8))

        ctk.CTkLabel(
            temp_box, text="Temperatura da CPU (ACPI / WMI)", font=("Segoe UI", 12, "bold"), text_color=t["text"]
        ).pack(side="left", padx=14, pady=10)

        ctk.CTkLabel(
            temp_box, text=f"  {temp_str}  ", font=("Segoe UI", 11, "bold"),
            text_color=temp_fg, fg_color=temp_bg, corner_radius=6, height=24,
        ).pack(side="right", padx=14, pady=8)

        self._add_card_bottom_spacer(card_uso)

        card_det = self._create_card("Especificações do Processador")
        for key in (
            "Modelo",
            "Geração",
            "Compatível Windows 11",
            "Fabricante",
            "Arquitetura",
            "Núcleos Físicos",
            "Threads (Lógicos)",
            "Frequência Atual",
            "Frequência Máxima",
            "Socket",
            "Cache L2 / L3",
            "Temperatura",
        ):
            live_k = "cpu_freq_lbl" if key == "Frequência Atual" else None
            self._add_kv_row(card_det, key, str(cpu.get(key, "N/A")), live_key=live_k)
        self._add_card_bottom_spacer(card_det)

    def _render_placa_mae(self, specs: HardwareSpecs) -> None:
        eq = specs.equipamento
        eq_card = self._create_card("Identificação do Equipamento", badge_text=eq.get("Tipo", "Computador"))
        for k in ("Tipo", "Fabricante", "Modelo", "Versão / Linha", "Nome Completo", "Número de Série (Service Tag)"):
            self._add_kv_row(eq_card, k, str(eq.get(k, "N/A")))
        self._add_card_bottom_spacer(eq_card)

        mb_card = self._create_card("Placa-Mãe (BaseBoard)")
        for chave, valor in specs.placa_mae.items():
            self._add_kv_row(mb_card, chave, valor)
        self._add_card_bottom_spacer(mb_card)

        bios_card = self._create_card("BIOS / UEFI")
        for chave, valor in specs.bios.items():
            self._add_kv_row(bios_card, chave, valor)
        self._add_card_bottom_spacer(bios_card)

    def _render_ram(self, specs: HardwareSpecs) -> None:
        t = self.theme
        ram = specs.ram
        perfil = specs.ram_perfil

        card_geral = self._create_card(
            "Perfil de Memória RAM",
            badge_text=f"Slots Livres: {perfil.get('Slots Livres', 'N/A')}",
        )
        self._add_progress_block(
            card_geral,
            "Consumo Atual de Memória",
            float(ram.get("Percentual", 0.0)),
            bar_key="ram_bar",
            pct_key="ram_pct_lbl",
        )
        self._add_kv_row(card_geral, "Total Instalado", str(ram.get("Total Instalado", "N/A")))
        self._add_kv_row(card_geral, "Em Uso", str(ram.get("Em Uso", "N/A")), live_key="ram_used_lbl")
        self._add_kv_row(card_geral, "Disponível", str(ram.get("Disponível", "N/A")), live_key="ram_avail_lbl")
        self._add_kv_row(
            card_geral,
            "Slots (Total / Ocup. / Livres)",
            f"{perfil.get('Slots Totais', 'N/A')}  /  {perfil.get('Slots Ocupados', 'N/A')}  /  {perfil.get('Slots Livres', 'N/A')}",
        )
        self._add_kv_row(card_geral, "Capacidade Máxima", str(perfil.get("Capacidade Máxima", "N/A")))
        self._add_kv_row(card_geral, "Tipo e Formato", f"{perfil.get('Tipo Principal', 'N/A')}  —  {perfil.get('Formato', 'N/A')}")
        self._add_kv_row(card_geral, "Configuração de Canal", str(perfil.get("Canal", "N/A")))
        self._add_kv_row(
            card_geral,
            "Velocidade Atual / Nominal",
            f"{perfil.get('Velocidade Atual', 'N/A')}  (Nominal: {perfil.get('Velocidade Nominal', 'N/A')})",
        )
        if perfil.get("Alerta Frequência"):
            ctk.CTkLabel(
                card_geral,
                text=f"⚠  {perfil['Alerta Frequência']}",
                font=("Segoe UI", 11, "bold"),
                text_color=t["warning"],
                anchor="w",
                wraplength=740,
            ).pack(fill="x", padx=18, pady=(6, 4))
        self._add_card_bottom_spacer(card_geral)

        card_slots = self._create_card("Pentes Físicos Instalados (Win32_PhysicalMemory)")
        if not specs.ram_modulos:
            ctk.CTkLabel(
                card_slots,
                text="Nenhum módulo físico retornado via WMI (pode exigir permissões ou rodar no Windows).",
                font=("Segoe UI", 12),
                text_color=t["text_muted"],
                anchor="w",
            ).pack(fill="x", padx=18, pady=(4, 16))
        else:
            for idx, mod in enumerate(specs.ram_modulos, start=1):
                mod_box = ctk.CTkFrame(
                    card_slots, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=t["border"]
                )
                mod_box.pack(fill="x", padx=18, pady=6)

                header = ctk.CTkFrame(mod_box, fg_color="transparent")
                header.pack(fill="x", padx=14, pady=(10, 4))

                ctk.CTkLabel(
                    header, text=f"Módulo #{idx}  —  {mod['Slot']}", font=("Segoe UI", 13, "bold"), text_color=t["primary"]
                ).pack(side="left")

                ctk.CTkLabel(
                    header,
                    text=f"{mod['Capacidade']}  •  {mod['Tipo']}  •  {mod.get('Formato', '')}  •  {mod['Velocidade']}",
                    font=("Segoe UI", 12, "bold"),
                    text_color=t["text"],
                ).pack(side="right")

                ctk.CTkLabel(
                    mod_box,
                    text=f"Fabricante: {mod['Fabricante']}    |    Part Number: {mod['Part Number']}",
                    font=("Segoe UI", 11),
                    text_color=t["text_muted"],
                    anchor="w",
                ).pack(fill="x", padx=14, pady=(0, 10))
            self._add_card_bottom_spacer(card_slots)

    def _render_gpu(self, specs: HardwareSpecs) -> None:
        for idx, gpu in enumerate(specs.gpus, start=1):
            card = self._create_card(f"Placa de Vídeo #{idx}", badge_text=gpu.get("VRAM Dedicada", "N/A"))
            for chave, valor in gpu.items():
                self._add_kv_row(card, chave, valor)
            self._add_card_bottom_spacer(card)

    def _render_armazenamento(self, specs: HardwareSpecs) -> None:
        t = self.theme
        card_disks = self._create_card("Discos Físicos & Saúde", badge_text=f"{len(specs.discos_fisicos)} unidade(s)")
        if not specs.discos_fisicos:
            ctk.CTkLabel(
                card_disks, text="Nenhum disco físico listado via WMI.", font=("Segoe UI", 12),
                text_color=t["text_muted"], anchor="w",
            ).pack(fill="x", padx=18, pady=(4, 16))
        else:
            for idx, disk in enumerate(specs.discos_fisicos, start=1):
                box = ctk.CTkFrame(
                    card_disks, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=t["border"]
                )
                box.pack(fill="x", padx=18, pady=6)

                top = ctk.CTkFrame(box, fg_color="transparent")
                top.pack(fill="x", padx=14, pady=(10, 4))

                ctk.CTkLabel(
                    top, text=f"Disco #{idx} — {disk['Modelo']}", font=("Segoe UI", 13, "bold"), text_color=t["text"]
                ).pack(side="left")

                ctk.CTkLabel(
                    top, text=disk["Tamanho"], font=("Segoe UI", 12, "bold"), text_color=t["primary"]
                ).pack(side="right")

                saude_txt = disk.get("Saúde", "Execute como Admin para S.M.A.R.T.")
                saude_nivel = disk.get("Saúde Nível", "unknown")
                smart_det = disk.get("Detalhe S.M.A.R.T.", "")
                tipo_disco = disk.get("Tipo Disco", "Não identificado")

                if saude_nivel == "ok":
                    badge_bg, badge_fg = "#10B981", "#FFFFFF"
                elif saude_nivel == "warn":
                    badge_bg, badge_fg = "#F59E0B", "#0F172A"
                else:
                    badge_bg, badge_fg = "#475569", "#F8FAFC"

                health_row = ctk.CTkFrame(box, fg_color="transparent")
                health_row.pack(fill="x", padx=14, pady=(2, 6))

                # Badge tipo de disco (NVMe / SSD / HDD)
                is_hdd = "HDD" in tipo_disco.upper()
                type_bg = "#F59E0B" if is_hdd else t["primary_soft"]
                type_fg = "#0F172A" if is_hdd else t["primary"]
                ctk.CTkLabel(
                    health_row, text=f"  {tipo_disco}  ", font=("Segoe UI", 10, "bold"),
                    text_color=type_fg, fg_color=type_bg, corner_radius=6, height=22,
                ).pack(side="left", padx=(0, 8))

                ctk.CTkLabel(
                    health_row, text=f"  {saude_txt}  ", font=("Segoe UI", 11, "bold"),
                    text_color=badge_fg, fg_color=badge_bg, corner_radius=6, height=22,
                ).pack(side="left")

                if smart_det and smart_det != saude_txt:
                    is_admin_hint = "Admin" in smart_det
                    sub_bg = "#475569" if is_admin_hint else t["primary_soft"]
                    sub_fg = "#F8FAFC" if is_admin_hint else t["primary"]
                    ctk.CTkLabel(
                        health_row, text=f"  {smart_det}  ", font=("Segoe UI", 10, "bold"),
                        text_color=sub_fg, fg_color=sub_bg, corner_radius=6, height=22,
                    ).pack(side="left", padx=(8, 0))

                ctk.CTkLabel(
                    box,
                    text=f"Interface: {disk['Interface']}    |    Tipo de Mídia: {disk['Tipo de Mídia']}",
                    font=("Segoe UI", 11),
                    text_color=t["text_muted"],
                    anchor="w",
                ).pack(fill="x", padx=14, pady=(0, 10))
            self._add_card_bottom_spacer(card_disks)

        card_parts = self._create_card("Partições e Espaço em Disco", badge_text=f"{len(specs.particoes)} partição(ões)")
        if not specs.particoes:
            ctk.CTkLabel(
                card_parts, text="Nenhuma partição acessível encontrada.", font=("Segoe UI", 12),
                text_color=t["text_muted"], anchor="w",
            ).pack(fill="x", padx=18, pady=(4, 16))
        else:
            for part in specs.particoes:
                pct = float(part.get("Percentual", 0.0))
                titulo = f"Unidade {part['Dispositivo']}  ({part['Sistema de Arquivos']})"
                detalhes = f"Total: {part['Total']}   •   Usado: {part['Usado']}   •   Livre: {part['Livre']}"
                self._add_progress_block(card_parts, titulo, pct, detail_text=detalhes)
            self._add_card_bottom_spacer(card_parts)

    def _render_sistema(self, specs: HardwareSpecs) -> None:
        card_sys = self._create_card("Sistema Operacional & Máquina", badge_text=specs.hostname)
        for chave, valor in specs.sistema.items():
            if chave == "Endereço IP Local":
                continue
            live_k = "uptime_lbl" if chave == "Tempo Ligado (Uptime)" else None
            self._add_kv_row(card_sys, chave, valor, live_key=live_k)
        self._add_kv_row(card_sys, "Status Reinicialização", str(specs.reinicializacao.get("badge", "OK")))
        self._add_card_bottom_spacer(card_sys)

    # ------------------------------------------------------------------
    # Seção: Inventário & Coleta Diária (TI)
    # ------------------------------------------------------------------
    def _refresh_schedule_status_async(self) -> None:
        def _worker() -> None:
            status = consultar_agendamento_diario()
            self.after(0, lambda: self._on_schedule_status_loaded(status))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_schedule_status_loaded(self, status: dict[str, Any]) -> None:
        self._schedule_status = status
        if self.current_section == "inventario" and not self.is_loading and self.specs is not None:
            self._render_current_section()

    def _get_current_inventory_meta(self) -> dict[str, str]:
        """Obtém etiquetas de inventário (Cliente/Setor/Patrimônio/Responsável) atuais."""
        cfg = self._schedule_cfg
        meta = {
            "cliente": str(cfg.get("cliente", "")),
            "setor": str(cfg.get("setor", "")),
            "patrimonio": str(cfg.get("patrimonio", "")),
            "responsavel": str(cfg.get("responsavel", "")),
        }
        for field_key, attr_name in (
            ("cliente", "meta_cliente_entry"),
            ("setor", "meta_setor_entry"),
            ("patrimonio", "meta_patrimonio_entry"),
            ("responsavel", "meta_resp_entry"),
        ):
            widget = getattr(self, attr_name, None)
            if widget is not None:
                try:
                    if widget.winfo_exists():
                        meta[field_key] = widget.get().strip()
                except Exception:
                    pass
        return meta

    def _render_inventario(self, specs: HardwareSpecs) -> None:
        t = self.theme
        cfg = self._schedule_cfg
        ativo = bool(self._schedule_status.get("ativo"))

        # 1. Card de Etiquetas de Levantamento de Inventário + Exportação Rápida
        meta_card = self._create_card("Levantamento de Inventário (Opcional para Excel / TXT / Consolidação)")
        grid_f = ctk.CTkFrame(meta_card, fg_color="transparent")
        grid_f.pack(fill="x", padx=18, pady=(2, 10))
        grid_f.grid_columnconfigure(0, weight=1)
        grid_f.grid_columnconfigure(1, weight=1)

        def _labeled_entry(parent: ctk.CTkFrame, r: int, c: int, lbl: str, val: str, placeholder: str) -> ctk.CTkEntry:
            cell = ctk.CTkFrame(parent, fg_color="transparent")
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 10) if c == 0 else (10, 0), pady=4)
            ctk.CTkLabel(cell, text=lbl, font=("Segoe UI", 11, "bold"), text_color=t["text_muted"], anchor="w").pack(fill="x")
            ent = ctk.CTkEntry(
                cell, fg_color=t["surface_alt"], border_color=t["border"],
                text_color=t["text"], font=("Segoe UI", 12), height=32, placeholder_text=placeholder,
            )
            if val:
                ent.insert(0, val)
            ent.pack(fill="x", pady=(2, 0))
            return ent

        self.meta_cliente_entry = _labeled_entry(grid_f, 0, 0, "Cliente / Empresa", str(cfg.get("cliente", "")), "Ex.: Empresa ABC ou Matriz")
        self.meta_setor_entry = _labeled_entry(grid_f, 0, 1, "Setor / Localização", str(cfg.get("setor", "")), "Ex.: Financeiro / Recepção")
        self.meta_patrimonio_entry = _labeled_entry(grid_f, 1, 0, "Patrimônio / Etiqueta", str(cfg.get("patrimonio", "")), "Ex.: PAT-00142 ou LOC-09")
        self.meta_resp_entry = _labeled_entry(grid_f, 1, 1, "Responsável / Observação", str(cfg.get("responsavel", "")), "Ex.: Maria Silva / Locação")

        quick_row = ctk.CTkFrame(meta_card, fg_color="transparent")
        quick_row.pack(fill="x", padx=18, pady=(4, 14))

        ctk.CTkButton(
            quick_row,
            text="＋ Adicionar ao Excel Consolidado (.xlsx)",
            font=("Segoe UI", 12, "bold"),
            fg_color="#0284C7",
            hover_color="#0369A1",
            text_color="#FFFFFF",
            height=36,
            command=self._consolidate_to_excel,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            quick_row,
            text="Salvar Excel Individual (.xlsx)",
            font=("Segoe UI", 12, "bold"),
            fg_color=t["surface_alt"],
            hover_color=t["nav_hover"],
            border_width=1,
            border_color=t["border"],
            text_color=t["text"],
            height=36,
            command=self._export_excel,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            quick_row,
            text="Salvar TXT (.txt)",
            font=("Segoe UI", 12, "bold"),
            fg_color=t["surface_alt"],
            hover_color=t["nav_hover"],
            border_width=1,
            border_color=t["border"],
            text_color=t["primary"],
            height=36,
            command=self._export_txt,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            quick_row,
            text="⬇ Salvar PDF (.pdf)",
            font=("Segoe UI", 12, "bold"),
            fg_color=t["action"],
            hover_color=t["action_hover"],
            text_color="#FFFFFF",
            height=36,
            command=self._export_pdf,
        ).pack(side="left")

        # 2. Card de Coleta Diária Automática
        sched_card = self._create_card(
            "Coleta Diária Automática (Agendador do Windows)",
            badge_text="ATIVO" if ativo else "INATIVO",
        )

        status_row = ctk.CTkFrame(sched_card, fg_color=t["surface_alt"], corner_radius=10, border_width=1, border_color=t["border"])
        status_row.pack(fill="x", padx=18, pady=(4, 10))
        st_color = "#10B981" if ativo else "#64748B"
        ctk.CTkLabel(
            status_row,
            text=f"●  Tarefa '{TASK_NAME}': {self._schedule_status.get('detalhe', '')}",
            font=("Segoe UI", 12, "bold"),
            text_color=st_color,
            anchor="w",
        ).pack(side="left", padx=14, pady=9)

        ctk.CTkLabel(
            sched_card,
            text="Pasta de Destino (aceita pasta local, pendrive, OneDrive ou rede \\\\SERVIDOR\\Inventario):",
            font=("Segoe UI", 12, "bold"),
            text_color=t["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(2, 4))

        dir_row = ctk.CTkFrame(sched_card, fg_color="transparent")
        dir_row.pack(fill="x", padx=18, pady=(0, 10))

        self.inv_dir_entry = ctk.CTkEntry(
            dir_row, fg_color=t["surface_alt"], border_color=t["border"],
            text_color=t["text"], font=("Segoe UI", 12), height=34,
        )
        self.inv_dir_entry.insert(0, str(cfg.get("pasta", "")))
        self.inv_dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            dir_row, text="Escolher Pasta", font=("Segoe UI", 12, "bold"),
            fg_color=t["surface_alt"], hover_color=t["nav_hover"], border_width=1, border_color=t["border"],
            text_color=t["text"], height=34, width=120, command=self._choose_inventory_dir,
        ).pack(side="left")

        opts_row = ctk.CTkFrame(sched_card, fg_color="transparent")
        opts_row.pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(opts_row, text="Horário diário (HH:MM):", font=("Segoe UI", 12, "bold"), text_color=t["text_muted"]).pack(side="left", padx=(0, 8))
        self.inv_time_entry = ctk.CTkEntry(
            opts_row, width=80, height=32, fg_color=t["surface_alt"], border_color=t["border"], text_color=t["text"], font=("Segoe UI", 12)
        )
        self.inv_time_entry.insert(0, str(cfg.get("horario", "09:00")))
        self.inv_time_entry.pack(side="left", padx=(0, 20))

        ctk.CTkLabel(opts_row, text="Manter histórico (dias):", font=("Segoe UI", 12, "bold"), text_color=t["text_muted"]).pack(side="left", padx=(0, 8))
        self.inv_retention_entry = ctk.CTkEntry(
            opts_row, width=68, height=32, fg_color=t["surface_alt"], border_color=t["border"], text_color=t["text"], font=("Segoe UI", 12)
        )
        self.inv_retention_entry.insert(0, str(cfg.get("retencao_dias", 30)))
        self.inv_retention_entry.pack(side="left")

        fmt_row = ctk.CTkFrame(sched_card, fg_color="transparent")
        fmt_row.pack(fill="x", padx=18, pady=(2, 12))

        self.inv_var_json = ctk.BooleanVar(value=bool(cfg.get("formato_json", True)))
        self.inv_var_csv = ctk.BooleanVar(value=bool(cfg.get("formato_csv", True)))
        self.inv_var_xlsx = ctk.BooleanVar(value=bool(cfg.get("formato_xlsx", True)))
        self.inv_var_txt = ctk.BooleanVar(value=bool(cfg.get("formato_txt", False)))
        self.inv_var_pdf = ctk.BooleanVar(value=bool(cfg.get("formato_pdf", False)))

        for txt_cb, var_cb in (
            ("JSON (v2)", self.inv_var_json),
            ("CSV", self.inv_var_csv),
            ("Excel (.xlsx)", self.inv_var_xlsx),
            ("TXT", self.inv_var_txt),
            ("PDF", self.inv_var_pdf),
        ):
            ctk.CTkCheckBox(
                fmt_row, text=txt_cb, variable=var_cb, font=("Segoe UI", 12),
                text_color=t["text"], fg_color=t["primary"], border_color=t["border"],
            ).pack(side="left", padx=(0, 14))

        btn_row = ctk.CTkFrame(sched_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(0, 14))

        self.btn_run_inv_now = ctk.CTkButton(
            btn_row, text="▶ Executar Coleta Agora", font=("Segoe UI", 12, "bold"),
            fg_color="#10B981", hover_color="#059669", text_color="#FFFFFF", height=36,
            command=self._run_inventory_now,
        )
        self.btn_run_inv_now.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row, text="Ativar Coleta Diária", font=("Segoe UI", 12, "bold"),
            fg_color=t["action"], hover_color=t["action_hover"], text_color="#FFFFFF", height=36,
            command=self._enable_daily_schedule,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row, text="Desativar", font=("Segoe UI", 12, "bold"),
            fg_color=t["surface_alt"], hover_color=t["nav_hover"], border_width=1, border_color=t["border"],
            text_color=t["text"], height=36, width=96, command=self._disable_daily_schedule,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row, text="Abrir Pasta", font=("Segoe UI", 12, "bold"),
            fg_color=t["surface_alt"], hover_color=t["nav_hover"], border_width=1, border_color=t["border"],
            text_color=t["primary"], height=36, width=102, command=self._open_inventory_folder,
        ).pack(side="right")

        # 3. Card CLI implantação em massa
        cli_card = self._create_card("Implantação em Massa (Modo Silencioso sem Interface)")
        cmd_box = ctk.CTkEntry(
            cli_card, fg_color=t["surface_alt"], border_color=t["border"],
            text_color=t["primary"], font=("Consolas", 11), height=34,
        )
        cmd_box.insert(
            0,
            'MoreiraSpec.exe --coleta-silenciosa --pasta "\\\\SERVIDOR\\InventarioTI" --formato json,xlsx,csv --retencao 30',
        )
        cmd_box.configure(state="readonly")
        cmd_box.pack(fill="x", padx=18, pady=(2, 14))

    def _collect_inventory_form(self) -> tuple[str, str, set[str], int, dict[str, str]]:
        pasta = validate_output_dir(self.inv_dir_entry.get())
        horario = validate_schedule_time(self.inv_time_entry.get())
        try:
            retencao = int(self.inv_retention_entry.get().strip())
            if retencao < 0 or retencao > 3650:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Retenção deve ser um número inteiro entre 0 e 3650 dias.") from exc

        formatos: set[str] = set()
        if self.inv_var_json.get():
            formatos.add("json")
        if self.inv_var_csv.get():
            formatos.add("csv")
        if self.inv_var_xlsx.get():
            formatos.add("xlsx")
        if self.inv_var_txt.get():
            formatos.add("txt")
        if self.inv_var_pdf.get():
            formatos.add("pdf")
        if not formatos:
            raise ValueError("Selecione pelo menos um formato de saída.")

        meta = self._get_current_inventory_meta()
        self._schedule_cfg = {
            "pasta": pasta,
            "horario": horario,
            "formato_json": "json" in formatos,
            "formato_csv": "csv" in formatos,
            "formato_xlsx": "xlsx" in formatos,
            "formato_txt": "txt" in formatos,
            "formato_pdf": "pdf" in formatos,
            "retencao_dias": retencao,
            **meta,
        }
        save_schedule_config(self._schedule_cfg)
        return pasta, horario, formatos, retencao, meta

    def _choose_inventory_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Selecione a Pasta de Inventário")
        if chosen:
            self.inv_dir_entry.delete(0, "end")
            self.inv_dir_entry.insert(0, os.path.normpath(chosen))

    def _run_inventory_now(self) -> None:
        if self._inventory_busy:
            return
        try:
            pasta, _, formatos, retencao, meta = self._collect_inventory_form()
        except ValueError as exc:
            messagebox.showwarning("Configuração Inválida", str(exc))
            return

        self._inventory_busy = True
        self.btn_run_inv_now.configure(state="disabled", text="Coletando...")

        def _worker() -> None:
            try:
                res = executar_coleta_inventario(
                    pasta_destino=pasta,
                    specs=self.specs,
                    formatos=formatos,
                    retencao_dias=retencao,
                    inventario_meta=meta,
                )
                self.after(0, lambda: self._on_inventory_now_done(res, None))
            except Exception as exc:
                self.after(0, lambda err=exc: self._on_inventory_now_done(None, err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_inventory_now_done(self, res: dict[str, Any] | None, err: Exception | None) -> None:
        self._inventory_busy = False
        try:
            if self.btn_run_inv_now.winfo_exists():
                self.btn_run_inv_now.configure(state="normal", text="▶ Executar Coleta Agora")
        except Exception:
            pass

        if err is not None or res is None:
            messagebox.showerror("Erro na Coleta", f"Não foi possível salvar o inventário:\n{err}")
            return

        alertas_txt = (
            "\n\nAlertas detectados:\n- " + "\n- ".join(res["alertas"])
            if res["alertas"]
            else "\n\nNenhum alerta crítico detectado."
        )
        messagebox.showinfo(
            "Inventário Salvo",
            f"Coleta gravada com sucesso em:\n{res['pasta']}\n"
            f"Arquivos gerados: {len(res['arquivos'])}{alertas_txt}",
        )

    def _enable_daily_schedule(self) -> None:
        try:
            pasta, horario, formatos, retencao, _ = self._collect_inventory_form()
        except ValueError as exc:
            messagebox.showwarning("Configuração Inválida", str(exc))
            return

        ok, msg = ativar_agendamento_diario(pasta, horario, formatos, retencao)
        self._refresh_schedule_status_async()
        if ok:
            messagebox.showinfo("Agendamento Ativado", msg)
        else:
            messagebox.showerror("Erro no Agendamento", msg)

    def _disable_daily_schedule(self) -> None:
        ok, msg = desativar_agendamento_diario()
        self._refresh_schedule_status_async()
        if ok:
            messagebox.showinfo("Agendamento Removido", msg)
        else:
            messagebox.showwarning("Aviso", msg)

    def _open_inventory_folder(self) -> None:
        try:
            pasta = validate_output_dir(self.inv_dir_entry.get())
            os.makedirs(pasta, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(pasta)
        except Exception as exc:
            messagebox.showerror("Erro ao Abrir Pasta", f"Não foi possível abrir a pasta:\n{exc}")

    # ------------------------------------------------------------------
    # Manual Local & Verificação Silenciosa de Atualizações
    # ------------------------------------------------------------------
    def _open_whatsapp_contact(self) -> None:
        try:
            webbrowser.open(APP_WHATSAPP_URL)
        except Exception:
            messagebox.showinfo(
                "Contato do Desenvolvedor",
                "Desenvolvedor e Proprietário: Lucas Ramos Moreira\n"
                "WhatsApp: (31) 99496-1568",
            )

    def _open_manual(self) -> None:
        manual_file = resource_path(os.path.join("docs", "manual.html"))
        if os.path.isfile(manual_file):
            try:
                webbrowser.open(f"file:///{manual_file.replace(os.sep, '/')}")
                return
            except Exception:
                pass
        messagebox.showinfo(
            "Manual de Uso",
            "O arquivo de documentação local (docs/manual.html) não foi encontrado.",
        )

    def _check_for_updates(self) -> None:
        if self._checking_updates:
            return
        self._checking_updates = True
        try:
            if self.btn_check_updates.winfo_exists():
                self.btn_check_updates.configure(state="disabled", text="Verificando...")
        except Exception:
            pass

        def _worker() -> None:
            result = verificar_atualizacao_github(APP_VERSION)
            self.after(0, lambda: self._on_update_check_done(result))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_update_check_done(self, result: dict[str, Any]) -> None:
        self._checking_updates = False
        try:
            if self.btn_check_updates.winfo_exists():
                self.btn_check_updates.configure(state="normal", text="↻  Verificar Atualizações")
        except Exception:
            pass

        status = result.get("status")
        if status == "update_available":
            latest = result.get("latest_version", "")
            download_url = result.get("download_url", "")
            if not download_url:
                messagebox.showinfo(
                    "Atualização Disponível",
                    f"A versão v{latest} do {APP_NAME} já está disponível!\n"
                    f"Em breve o instalador direto estará disponível para download.",
                )
                return

            baixar = messagebox.askyesno(
                "Atualização Disponível",
                f"Uma nova versão do {APP_NAME} está disponível!\n\n"
                f"Versão instalada: v{APP_VERSION}\n"
                f"Nova versão: v{latest}\n\n"
                f"Deseja baixar o novo executável diretamente agora?",
            )
            if baixar:
                dest_path = filedialog.asksaveasfilename(
                    defaultextension=".exe",
                    initialfile=f"MoreiraSpec_v{latest}.exe",
                    filetypes=[("Executável Windows", "*.exe")],
                    title="Salvar Nova Versão do Moreira Spec",
                )
                if dest_path:
                    self._download_update_async(download_url, dest_path, latest)
        elif status in ("up_to_date", "no_release"):
            messagebox.showinfo("Atualizações", f"Você está usando a versão mais recente! (v{APP_VERSION})")
        else:
            messagebox.showinfo(
                "Verificar Atualizações",
                "Não foi possível consultar atualizações no momento.\n"
                "Verifique sua conexão com a internet ou tente novamente mais tarde.",
            )

    def _download_update_async(self, url: str, dest_path: str, version_str: str) -> None:
        try:
            if self.btn_check_updates.winfo_exists():
                self.btn_check_updates.configure(state="disabled", text="Baixando...")
        except Exception:
            pass

        def _worker() -> None:
            import tempfile
            tmp_path = ""
            try:
                req = urllib.request.Request(url, headers={"User-Agent": f"MoreiraSpec/{APP_VERSION}"})
                parent = os.path.dirname(os.path.abspath(dest_path)) or "."
                os.makedirs(parent, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(prefix=".ms_upd_", suffix=".exe", dir=parent)
                os.close(fd)
                with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                os.replace(tmp_path, dest_path)
                self.after(0, lambda: self._on_download_update_done(dest_path, version_str, None))
            except Exception as exc:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                self.after(0, lambda err=exc: self._on_download_update_done(dest_path, version_str, err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_download_update_done(self, dest_path: str, version_str: str, err: Exception | None) -> None:
        try:
            if self.btn_check_updates.winfo_exists():
                self.btn_check_updates.configure(state="normal", text="↻  Verificar Atualizações")
        except Exception:
            pass

        if err is not None:
            messagebox.showerror("Erro no Download", f"Não foi possível baixar a atualização:\n{err}")
            return
        messagebox.showinfo(
            "Atualização Baixada",
            f"Moreira Spec v{version_str} baixado com sucesso em:\n{dest_path}",
        )

    # ------------------------------------------------------------------
    # Exportações (WhatsApp, Excel .xlsx, Consolidado .xlsx, TXT, PDF)
    # ------------------------------------------------------------------
    def _copy_whatsapp(self) -> None:
        if self.specs is None:
            messagebox.showwarning("Aguarde", "Os dados de hardware ainda estão sendo carregados.")
            return

        resumo_texto = formatar_resumo_whatsapp(self.specs)
        try:
            self.clipboard_clear()
            self.clipboard_append(resumo_texto)
            self.update()
        except Exception as exc:
            messagebox.showerror("Erro ao Copiar", f"Não foi possível copiar para a área de transferência:\n{exc}")
            return

        if self._whatsapp_reset_job_id is not None:
            try:
                self.after_cancel(self._whatsapp_reset_job_id)
            except Exception:
                pass

        self.btn_whatsapp.configure(text="✓ Copiado!")
        self._whatsapp_reset_job_id = self.after(2000, self._reset_whatsapp_button)

    def _reset_whatsapp_button(self) -> None:
        self._whatsapp_reset_job_id = None
        try:
            if self.btn_whatsapp.winfo_exists():
                self.btn_whatsapp.configure(text="Copiar WhatsApp")
        except Exception:
            pass

    def _export_excel(self) -> None:
        if self.specs is None:
            messagebox.showwarning("Aguarde", "Os dados de hardware ainda estão sendo carregados.")
            return

        from exporters import default_excel_filename, exportar_excel_maquina

        caminho = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=default_excel_filename(self.specs.hostname),
            filetypes=[("Planilha Excel", "*.xlsx")],
            title="Salvar Relatório Excel — Moreira Spec",
        )
        if not caminho:
            return
        try:
            exportar_excel_maquina(self.specs, caminho, self._get_current_inventory_meta())
            messagebox.showinfo("Excel Exportado", f"Planilha Excel salva com sucesso em:\n{caminho}")
        except Exception as exc:
            messagebox.showerror("Erro ao Exportar Excel", f"Não foi possível gerar o arquivo Excel:\n{exc}")

    def _consolidate_to_excel(self) -> None:
        if self.specs is None:
            messagebox.showwarning("Aguarde", "Os dados de hardware ainda estão sendo carregados.")
            return

        from exporters import consolidar_excel_inventario

        caminho = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile="Inventario_MoreiraSpec.xlsx",
            filetypes=[("Planilha Excel Consolidada", "*.xlsx")],
            title="Escolher ou Criar Planilha de Inventário Consolidado",
        )
        if not caminho:
            return
        try:
            _, total = consolidar_excel_inventario(self.specs, caminho, self._get_current_inventory_meta())
            messagebox.showinfo(
                "Inventário Atualizado",
                f"Máquina '{self.specs.hostname}' adicionada/atualizada com sucesso!\n\n"
                f"Planilha: {caminho}\nTotal de máquinas no inventário: {total}",
            )
        except Exception as exc:
            messagebox.showerror("Erro ao Consolidar Excel", f"Não foi possível atualizar a planilha:\n{exc}")

    def _export_txt(self) -> None:
        if self.specs is None:
            messagebox.showwarning("Aguarde", "Os dados de hardware ainda estão sendo carregados.")
            return

        from exporters import default_txt_filename, exportar_txt_relatorio

        caminho = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=default_txt_filename(self.specs.hostname),
            filetypes=[("Arquivo de Texto", "*.txt")],
            title="Salvar Relatório TXT — Moreira Spec",
        )
        if not caminho:
            return
        try:
            exportar_txt_relatorio(self.specs, caminho, self._get_current_inventory_meta())
            messagebox.showinfo("TXT Exportado", f"Relatório em texto salvo com sucesso em:\n{caminho}")
        except Exception as exc:
            messagebox.showerror("Erro ao Exportar TXT", f"Não foi possível gerar o arquivo TXT:\n{exc}")

    def _export_pdf(self) -> None:
        if self.specs is None:
            messagebox.showwarning("Aguarde", "Os dados de hardware ainda estão sendo carregados.")
            return

        from pdf_exporter import default_pdf_filename, exportar_relatorio_pdf

        caminho = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialfile=default_pdf_filename(self.specs.hostname),
            filetypes=[("Arquivo PDF", "*.pdf")],
            title="Salvar Relatório Moreira Spec",
        )
        if not caminho:
            return
        try:
            exportar_relatorio_pdf(self.specs, caminho)
            messagebox.showinfo("Relatório Exportado", f"Relatório PDF salvo com sucesso em:\n{caminho}")
        except Exception as exc:
            messagebox.showerror("Erro ao Exportar PDF", f"Não foi possível gerar o relatório PDF:\n{exc}")


if __name__ == "__main__":
    _configure_windows_app_id()
    app = MoreiraSpecApp()
    app.mainloop()
