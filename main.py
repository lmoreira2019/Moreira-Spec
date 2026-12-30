"""
main.py - Ponto de entrada e orquestrador da interface do Ramaju Spec.

Suporta dois modos de execução:
1. Modo Silencioso / CLI (--coleta-silenciosa): não carrega Tkinter/CustomTkinter/Pillow.
2. Modo Desktop (GUI CustomTkinter): Design System Dark Premium Ramaju Spec com 16 telas.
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
    APP_COMPANY,
    APP_NAME,
    APP_SUBTITLE,
    APP_VERSION,
    APP_WHATSAPP_URL,
    GITHUB_LATEST_RELEASE_API,
    GITHUB_REPO_URL,
)


def _run_silent_cli(argv: list[str]) -> int:
    """Executa coleta silenciosa sem carregar bibliotecas gráficas."""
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
        prog="RamajuSpec",
        description="Ramaju Spec - Coleta silenciosa de inventário de hardware.",
    )
    parser.add_argument("--coleta-silenciosa", action="store_true", help="Executa sem interface gráfica.")
    parser.add_argument("--pasta", default=cfg.get("pasta") or get_default_inventory_dir(), help="Pasta de destino.")
    parser.add_argument("--formato", default=default_formats, help="Formatos: json,csv,xlsx,txt,pdf.")
    parser.add_argument("--retencao", type=int, default=int(cfg.get("retencao_dias", 30)), help="Dias de retenção.")
    parser.add_argument("--cliente", default=cfg.get("cliente", ""), help="Nome do cliente/empresa.")
    parser.add_argument("--setor", default=cfg.get("setor", ""), help="Setor/localização.")
    parser.add_argument("--patrimonio", default=cfg.get("patrimonio", ""), help="Etiqueta de patrimônio.")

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
            f"[RamajuSpec v{APP_VERSION}] Coleta concluída ({resultado['hostname']}) em {resultado['pasta']} | "
            f"Arquivos: {len(resultado['arquivos'])} | Alertas: {len(resultado['alertas'])}"
        )
        return 0
    except Exception as exc:
        print(f"[RamajuSpec] Erro na coleta silenciosa: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__" and ("--coleta-silenciosa" in sys.argv or "-h" in sys.argv or "--help" in sys.argv):
    raise SystemExit(_run_silent_cli(sys.argv[1:]))


from tkinter import filedialog, messagebox  # noqa: E402
import customtkinter as ctk  # noqa: E402
from PIL import Image  # noqa: E402

from diagnostics import (  # noqa: E402
    DiagnosticFinding,
    DiagnosticHistoryStore,
    run_guided_diagnostics,
)
from hardware import (  # noqa: E402
    HardwareSpecs,
    collect_drivers_summary,
    collect_top_processes,
    coletar_especificacoes,
    formatar_resumo_whatsapp,
    get_live_metrics,
)
from inventory import (  # noqa: E402
    ativar_agendamento_diario,
    desativar_agendamento_diario,
    executar_coleta_inventario,
    load_schedule_config,
    save_schedule_config,
    validate_output_dir,
    validate_schedule_time,
)
from licensing import get_license_status, has_feature  # noqa: E402
from monitoring import SessionMonitorStore  # noqa: E402
from settings import UserPreferences, load_preferences, save_preferences  # noqa: E402
from theme import ThemePalette, get_palette, ui_font  # noqa: E402
from ui.components import show_upgrade_dialog  # noqa: E402
from ui.pages_hardware import (  # noqa: E402
    render_cpu_page,
    render_gpu_page,
    render_motherboard_page,
    render_ram_page,
    render_storage_page,
)
from ui.pages_management import (  # noqa: E402
    render_history_page,
    render_inventory_page,
    render_reports_page,
)
from ui.pages_primary import (  # noqa: E402
    render_diagnostics_page,
    render_monitoring_page,
    render_overview_page,
)
from ui.pages_settings import render_about_page, render_preferences_page  # noqa: E402
from ui.pages_system import (  # noqa: E402
    render_drivers_page,
    render_os_page,
    render_processes_page,
)


def resource_path(relative_path: str) -> str:
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, relative_path)


def _configure_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RamajuSistemas.RamajuSpec.3.0")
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
    req = urllib.request.Request(
        GITHUB_LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"RamajuSpec/{current_version}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return {"status": "offline"}
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        return {"status": "no_release" if exc.code == 404 else "offline"}
    except Exception:
        return {"status": "offline"}

    if not isinstance(payload, dict):
        return {"status": "offline"}
    tag = str(payload.get("tag_name") or "").strip()
    if not tag:
        return {"status": "no_release"}

    download_url = ""
    for asset in payload.get("assets") or []:
        if isinstance(asset, dict):
            name = str(asset.get("name") or "").lower()
            b_url = str(asset.get("browser_download_url") or "").strip()
            if name.endswith(".exe") and b_url.startswith(GITHUB_REPO_URL):
                download_url = b_url
                break

    if _is_newer_version(tag, current_version):
        return {"status": "update_available", "latest_version": tag.lstrip("vV"), "tag": tag, "download_url": download_url}
    return {"status": "up_to_date", "latest_version": tag.lstrip("vV"), "tag": tag, "download_url": download_url}


NAV_GROUPS: list[tuple[str, list[tuple[str, str, str]]]] = [
    ("PRINCIPAL", [
        ("overview", "◉", "Visão Geral"),
        ("diagnostics", "⚡", "Diagnóstico"),
        ("monitoring", "📈", "Monitoramento"),
    ]),
    ("HARDWARE", [
        ("cpu", "▣", "Processador (CPU)"),
        ("ram", "▤", "Memória RAM"),
        ("gpu", "◈", "Placa de Vídeo (GPU)"),
        ("motherboard", "◫", "Placa-mãe e BIOS"),
        ("storage", "⛁", "Armazenamento"),
    ]),
    ("SISTEMA", [
        ("os", "⊞", "Sistema Operacional"),
        ("drivers", "⚙", "Drivers e Dispositivos"),
        ("processes", "≣", "Processos e Desempenho"),
    ]),
    ("GESTÃO", [
        ("inventory", "◷", "Inventário"),
        ("history", "◪", "Histórico de Diagnósticos"),
        ("reports", "📄", "Relatórios"),
    ]),
    ("CONFIGURAÇÕES", [
        ("preferences", "☰", "Preferências"),
        ("about", "ⓘ", "Sobre o Ramaju Spec"),
    ]),
]


class RamajuSpecApp(ctk.CTk):
    """Aplicação desktop oficial Ramaju Spec."""

    def __init__(self) -> None:
        super().__init__()
        self.prefs: UserPreferences = load_preferences()
        self.pal: ThemePalette = get_palette(self.prefs.theme)
        ctk.set_appearance_mode(self.pal.ctk_mode)

        self.title(f"{APP_NAME} v{APP_VERSION} — {APP_SUBTITLE}")
        self.geometry("1220x780")
        self.minsize(1020, 660)
        self.configure(fg_color=self.pal.bg)
        self._apply_window_icon()

        self.specs: HardwareSpecs | None = None
        self.current_section: str = "overview"
        self.sidebar_collapsed: bool = self.prefs.sidebar_collapsed
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.live_widgets: dict[str, Any] = {}
        self.inv_vars: dict[str, ctk.StringVar] = {}

        self.monitor_store = SessionMonitorStore()
        self.history_store = DiagnosticHistoryStore()
        self.monitoring_enabled: bool = self.prefs.auto_start_monitoring
        self.monitor_window_sec: int = 300
        self.last_findings: list[DiagnosticFinding] | None = None
        self.drivers_cache: list[dict[str, str]] | None = None
        self.drivers_loading: bool = False
        self.processes_cache: list[dict[str, Any]] | None = None

        self._live_after_id: str | None = None
        self._live_busy: bool = False
        self._closing: bool = False
        self.logo_image = self._load_logo_image((34, 34))
        self.logo_large = self._load_logo_image((56, 56))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build_layout()
        self._render_loading_state()
        self._start_hardware_scan()
        self._schedule_live_update()

    def _load_logo_image(self, size: tuple[int, int]) -> ctk.CTkImage | None:
        for rel in ("assets/ramaju_emblem.png", "logo.png"):
            p = resource_path(rel)
            if os.path.isfile(p):
                try:
                    img = Image.open(p)
                    return ctk.CTkImage(light_image=img, dark_image=img, size=size)
                except Exception:
                    pass
        return None

    def _apply_window_icon(self) -> None:
        ico = resource_path("icon.ico")
        if os.path.isfile(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

    def _build_layout(self) -> None:
        for w in self.winfo_children():
            w.destroy()
        self.nav_buttons.clear()
        self.live_widgets.clear()

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sb_width = 68 if self.sidebar_collapsed else 248
        self.sidebar = ctk.CTkFrame(
            self,
            width=sb_width,
            corner_radius=0,
            fg_color=self.pal.sidebar,
            border_width=0,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        # Topo da sidebar (Logo + Botão Recolher)
        top_sb = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        top_sb.pack(fill="x", padx=10, pady=(14, 10))
        if self.logo_image is not None:
            ctk.CTkLabel(top_sb, image=self.logo_image, text="").pack(side="left", padx=(2, 6))
        if not self.sidebar_collapsed:
            brand_box = ctk.CTkFrame(top_sb, fg_color="transparent")
            brand_box.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                brand_box,
                text="RAMAJU SPEC",
                font=ui_font(15, "bold"),
                text_color=self.pal.text,
                anchor="w",
            ).pack(anchor="w")
            ctk.CTkLabel(
                brand_box,
                text=APP_COMPANY,
                font=ui_font(10),
                text_color=self.pal.primary,
                anchor="w",
            ).pack(anchor="w")

        ctk.CTkButton(
            top_sb,
            text="»" if self.sidebar_collapsed else "«",
            width=28,
            height=28,
            corner_radius=6,
            fg_color=self.pal.card_alt,
            hover_color=self.pal.nav_hover,
            text_color=self.pal.text_muted,
            command=self._toggle_sidebar,
        ).pack(side="right")

        # Menu rolável
        nav_scroll = ctk.CTkScrollableFrame(
            self.sidebar,
            fg_color="transparent",
            scrollbar_button_color=self.pal.border,
        )
        nav_scroll.pack(fill="both", expand=True, padx=6, pady=2)

        for group_title, items in NAV_GROUPS:
            if not self.sidebar_collapsed:
                ctk.CTkLabel(
                    nav_scroll,
                    text=group_title,
                    font=ui_font(10, "bold"),
                    text_color=self.pal.text_muted,
                    anchor="w",
                ).pack(fill="x", padx=10, pady=(10, 3))
            for key, icon_ch, label in items:
                text = icon_ch if self.sidebar_collapsed else f" {icon_ch}   {label}"
                btn = ctk.CTkButton(
                    nav_scroll,
                    text=text,
                    anchor="center" if self.sidebar_collapsed else "w",
                    height=34,
                    corner_radius=6,
                    font=ui_font(12, "bold" if key == self.current_section else "normal"),
                    fg_color="transparent",
                    hover_color=self.pal.nav_hover,
                    text_color=self.pal.text,
                    command=lambda k=key: self._select_section(k),
                )
                btn.pack(fill="x", pady=1, padx=2)
                self.nav_buttons[key] = btn

        # Rodapé da Sidebar (Licença / Trial)
        lic = get_license_status()
        lic_txt = (
            f"TRIAL {lic.trial_days_left}d" if lic.is_trial
            else ("PRO" if lic.plan == "PRO" else ("BIZ" if lic.plan == "BUSINESS" else "FREE"))
        )
        lic_color = self.pal.primary if lic.is_trial else (self.pal.success if lic.plan in ("PRO", "BUSINESS") else self.pal.warning)
        footer_btn = ctk.CTkButton(
            self.sidebar,
            text=lic_txt if self.sidebar_collapsed else f"{lic.plan_label}",
            height=30,
            corner_radius=6,
            font=ui_font(10, "bold"),
            fg_color=self.pal.card_alt,
            hover_color=self.pal.nav_hover,
            border_width=1,
            border_color=lic_color,
            text_color=lic_color,
            command=lambda: self._select_section("preferences"),
        )
        footer_btn.pack(fill="x", padx=10, pady=(6, 10))

        # Área principal de conteúdo
        self.content_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=self.pal.bg,
            corner_radius=0,
            scrollbar_button_color=self.pal.border,
        )
        self.content_scroll.grid(row=0, column=1, sticky="nsew")
        self.content_inner = ctk.CTkFrame(self.content_scroll, fg_color="transparent")
        self.content_inner.pack(fill="both", expand=True, padx=24, pady=20)
        self._update_nav_highlight()

    def _toggle_sidebar(self) -> None:
        self.sidebar_collapsed = not self.sidebar_collapsed
        self.prefs.sidebar_collapsed = self.sidebar_collapsed
        save_preferences(self.prefs)
        self._build_layout()
        if self.specs is not None:
            self._render_current_section()
        else:
            self._render_loading_state()

    def _apply_theme(self, theme_name: str) -> None:
        self.prefs.theme = theme_name
        save_preferences(self.prefs)
        self.pal = get_palette(theme_name)
        ctk.set_appearance_mode(self.pal.ctk_mode)
        self.configure(fg_color=self.pal.bg)
        self._build_layout()
        if self.specs is not None:
            self._render_current_section()

    def _update_refresh_interval(self, seconds: int) -> None:
        self.prefs.refresh_interval_sec = seconds
        save_preferences(self.prefs)

    def _select_section(self, section_key: str) -> None:
        self.current_section = section_key
        self._update_nav_highlight()
        self._render_current_section()

    def _update_nav_highlight(self) -> None:
        for key, btn in self.nav_buttons.items():
            if key == self.current_section:
                btn.configure(
                    fg_color=self.pal.nav_active,
                    text_color=self.pal.primary,
                    font=ui_font(12, "bold"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=self.pal.text,
                    font=ui_font(12),
                )

    def _render_loading_state(self) -> None:
        for w in self.content_inner.winfo_children():
            w.destroy()
        box = ctk.CTkFrame(
            self.content_inner,
            fg_color=self.pal.card,
            corner_radius=8,
            border_width=1,
            border_color=self.pal.border,
        )
        box.pack(fill="x", pady=40)
        ctk.CTkLabel(
            box,
            text="Analisando hardware e sistema Windows...",
            font=ui_font(16, "bold"),
            text_color=self.pal.primary,
        ).pack(pady=(24, 6))
        pb = ctk.CTkProgressBar(box, mode="indeterminate", width=360, progress_color=self.pal.primary)
        pb.pack(pady=(6, 24))
        pb.start()

    def _safe_after(self, fn: Any) -> None:
        if self._closing:
            return
        try:
            self.after(0, fn)
        except RuntimeError:
            pass

    def _start_hardware_scan(self) -> None:
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self) -> None:
        try:
            specs = coletar_especificacoes()
            self._safe_after(lambda: self._on_scan_complete(specs, None))
        except Exception as exc:
            self._safe_after(lambda: self._on_scan_complete(None, exc))

    def _on_scan_complete(self, specs: HardwareSpecs | None, error: Exception | None) -> None:
        if self._closing:
            return
        if error is not None or specs is None:
            messagebox.showerror("Erro de Coleta", f"Falha ao coletar dados do sistema:\n{error}", parent=self)
            return
        self.specs = specs
        self.last_findings = run_guided_diagnostics(specs)
        self._render_current_section()

    def _render_current_section(self) -> None:
        if self.specs is None:
            self._render_loading_state()
            return
        self.live_widgets.clear()
        for w in self.content_inner.winfo_children():
            w.destroy()

        render_map = {
            "overview": render_overview_page,
            "diagnostics": render_diagnostics_page,
            "monitoring": render_monitoring_page,
            "cpu": render_cpu_page,
            "ram": render_ram_page,
            "gpu": render_gpu_page,
            "motherboard": render_motherboard_page,
            "storage": render_storage_page,
            "os": render_os_page,
            "drivers": render_drivers_page,
            "processes": render_processes_page,
            "inventory": render_inventory_page,
            "history": render_history_page,
            "reports": render_reports_page,
            "preferences": render_preferences_page,
            "about": render_about_page,
        }
        fn = render_map.get(self.current_section, render_overview_page)
        fn(self, self.content_inner, self.specs)

    # --- Monitoramento em tempo real ---
    def _schedule_live_update(self) -> None:
        if self._closing:
            return
        ms = max(2000, self.prefs.refresh_interval_sec * 1000)
        self._live_after_id = self.after(ms, self._tick_live_metrics)

    def _tick_live_metrics(self) -> None:
        if self._closing:
            return
        if self.monitoring_enabled and not self._live_busy:
            self._live_busy = True
            threading.Thread(target=self._live_worker, daemon=True).start()
        self._schedule_live_update()

    def _live_worker(self) -> None:
        try:
            metrics = get_live_metrics(need_cpu=True, need_ram=True, need_uptime=True)
            if self.specs is not None:
                metrics["cpu_temp_c"] = self.specs.cpu.get("Temperatura C")
            self.monitor_store.record_from_metrics(metrics)
            self._safe_after(lambda: self._apply_live_widgets(metrics))
        finally:
            self._live_busy = False

    def _apply_live_widgets(self, metrics: dict[str, Any]) -> None:
        if self._closing:
            return
        cpu_pct = float(metrics.get("cpu_percent") or 0.0)
        ram_pct = float(metrics.get("ram_percent") or 0.0)

        try:
            if "ov_cpu_pb" in self.live_widgets and self.live_widgets["ov_cpu_pb"].winfo_exists():
                self.live_widgets["ov_cpu_pb"].set(max(0.0, min(1.0, cpu_pct / 100.0)))
            if "ov_ram_pb" in self.live_widgets and self.live_widgets["ov_ram_pb"].winfo_exists():
                self.live_widgets["ov_ram_pb"].set(max(0.0, min(1.0, ram_pct / 100.0)))
            if "ov_ram_lbl" in self.live_widgets and self.live_widgets["ov_ram_lbl"].winfo_exists() and self.specs:
                self.live_widgets["ov_ram_lbl"].configure(
                    text=f"Em uso: {metrics.get('ram_used_gb', 'N/A')} de {self.specs.ram.get('Total Instalado', 'N/A')}\nDisponível: {metrics.get('ram_avail_gb', 'N/A')}  |  {self.specs.ram_perfil.get('Resumo Curto', '')}"
                )
            if "ov_uptime" in self.live_widgets and self.live_widgets["ov_uptime"].winfo_exists():
                self.live_widgets["ov_uptime"].configure(text=str(metrics.get("uptime", "N/A")))
            if "cpu_pb" in self.live_widgets and self.live_widgets["cpu_pb"].winfo_exists():
                self.live_widgets["cpu_pb"].set(max(0.0, min(1.0, cpu_pct / 100.0)))
            if "cpu_freq" in self.live_widgets and self.live_widgets["cpu_freq"].winfo_exists():
                self.live_widgets["cpu_freq"].configure(text=str(metrics.get("cpu_freq_current", "N/A")))
            if "ram_pb" in self.live_widgets and self.live_widgets["ram_pb"].winfo_exists():
                self.live_widgets["ram_pb"].set(max(0.0, min(1.0, ram_pct / 100.0)))
            if "ram_used" in self.live_widgets and self.live_widgets["ram_used"].winfo_exists():
                self.live_widgets["ram_used"].configure(text=str(metrics.get("ram_used_gb", "N/A")))
            if "ram_avail" in self.live_widgets and self.live_widgets["ram_avail"].winfo_exists():
                self.live_widgets["ram_avail"].configure(text=str(metrics.get("ram_avail_gb", "N/A")))
            if "mon_charts" in self.live_widgets:
                self._refresh_monitor_charts()
        except Exception:
            pass

    def _refresh_monitor_charts(self) -> None:
        charts = self.live_widgets.get("mon_charts")
        if not isinstance(charts, dict):
            return
        samples = self.monitor_store.get_samples(self.monitor_window_sec)
        labels = [s.time_label for s in samples]
        charts["cpu"].update_series([s.cpu_percent for s in samples], labels)
        charts["ram"].update_series([s.ram_percent for s in samples], labels)

        temps = [s.cpu_temp_c for s in samples if s.cpu_temp_c is not None]
        if temps:
            charts["temp"].update_series([float(t) for t in temps], labels[-len(temps):])
        else:
            charts["temp"].update_series([], [], unavailable_text="Sensor térmico indisponível neste equipamento")

        disks = [s.disk_mb_s for s in samples if s.disk_mb_s is not None]
        if disks:
            charts["disk"].update_series([float(d) for d in disks], labels[-len(disks):])
        else:
            charts["disk"].update_series([], [], unavailable_text="Calculando taxa de E/S de disco...")

        gpus = [s.gpu_percent for s in samples if s.gpu_percent is not None]
        if gpus:
            charts["gpu"].update_series([float(g) for g in gpus], labels[-len(gpus):])
        else:
            charts["gpu"].update_series([], [], unavailable_text="Telemetria de uso/temperatura GPU não exposta via WMI padrão")

    def _on_monitor_window_change(self, label: str) -> None:
        mins = int(label.split()[0])
        self.monitor_window_sec = mins * 60
        self._refresh_monitor_charts()

    def _toggle_monitoring(self) -> None:
        self.monitoring_enabled = not self.monitoring_enabled
        self._render_current_section()

    # --- Diagnóstico guiado & Histórico ---
    def _run_guided_diagnostic_action(self) -> None:
        if self.specs is None:
            return
        self.last_findings = run_guided_diagnostics(self.specs)
        self._render_current_section()

    def _save_diagnostic_to_history(self, findings: list[DiagnosticFinding]) -> None:
        if not has_feature("diagnostic_history"):
            show_upgrade_dialog(self, "Histórico de Diagnósticos", lambda: self._select_section("preferences"))
            return
        if not self.prefs.privacy_store_local_history:
            messagebox.showinfo("Privacidade", "A gravação de histórico local está desativada nas Preferências.", parent=self)
            return
        if self.specs is None:
            return
        client = self.inv_vars.get("empresa").get() if "empresa" in self.inv_vars else ""
        obs = self.inv_vars.get("obs").get() if "obs" in self.inv_vars else ""
        entry = self.history_store.save_run(self.specs, findings, notes=obs, client_name=client)
        messagebox.showinfo("Diagnóstico Salvo", f"Registro salvo em {entry['timestamp']}.", parent=self)

    def _clear_diagnostic_history(self) -> None:
        if messagebox.askyesno("Confirmar", "Deseja limpar todo o histórico de diagnósticos?", parent=self):
            self.history_store.clear_all()
            self._render_current_section()

    # --- Drivers & Processos (carregamento assíncrono) ---
    def _load_drivers_async(self) -> None:
        if self.drivers_loading:
            return
        self.drivers_loading = True
        self._render_current_section()

        def worker() -> None:
            data = collect_drivers_summary()
            self.after(0, lambda: self._on_drivers_loaded(data))

        threading.Thread(target=worker, daemon=True).start()

    def _on_drivers_loaded(self, data: list[dict[str, str]]) -> None:
        self.drivers_loading = False
        self.drivers_cache = data
        if self.current_section == "drivers":
            self._render_current_section()

    def _load_processes_async(self) -> None:
        def worker() -> None:
            data = collect_top_processes()
            self.after(0, lambda: self._on_processes_loaded(data))

        threading.Thread(target=worker, daemon=True).start()

    def _on_processes_loaded(self, data: list[dict[str, Any]]) -> None:
        self.processes_cache = data
        if self.current_section == "processes":
            self._render_current_section()

    # --- Inventário ---
    def _collect_inventory_meta(self) -> tuple[str, str, int, dict[str, str]]:
        pasta = validate_output_dir(self.inv_vars["pasta"].get())
        hora = validate_schedule_time(self.inv_vars["hora"].get())
        ret_str = self.inv_vars["retencao"].get().strip()
        ret = int(ret_str) if ret_str.isdigit() else 30
        meta = {
            "cliente": self.inv_vars["empresa"].get().strip(),
            "setor": self.inv_vars["setor"].get().strip(),
            "responsavel": self.inv_vars["responsavel"].get().strip(),
            "observacoes": self.inv_vars["obs"].get().strip(),
        }
        cfg = load_schedule_config()
        cfg.update({"pasta": pasta, "hora": hora, "retencao_dias": ret, **meta})
        save_schedule_config(cfg)
        return pasta, hora, ret, meta

    def _choose_inventory_dir(self) -> None:
        d = filedialog.askdirectory(initialdir=self.inv_vars["pasta"].get(), title="Selecionar pasta de inventário")
        if d:
            self.inv_vars["pasta"].set(d)

    def _run_inventory_now(self) -> None:
        try:
            pasta, _hora, ret, meta = self._collect_inventory_meta()
        except Exception as exc:
            messagebox.showerror("Configuração Inválida", str(exc), parent=self)
            return

        def worker() -> None:
            try:
                res = executar_coleta_inventario(
                    pasta_destino=pasta,
                    formatos={"json", "csv", "xlsx"},
                    retencao_dias=ret,
                    inventario_meta=meta,
                    specs=self.specs,
                )
                self.after(0, lambda: messagebox.showinfo("Inventário Registrado", f"Coleta salva em:\n{res['pasta']}", parent=self))
            except Exception as err:
                self.after(0, lambda: messagebox.showerror("Erro no Inventário", str(err), parent=self))

        threading.Thread(target=worker, daemon=True).start()

    def _enable_daily_schedule(self) -> None:
        try:
            pasta, hora, ret, _meta = self._collect_inventory_meta()
            ok, msg = ativar_agendamento_diario(pasta, hora, {"json", "csv", "xlsx"}, ret)
            if ok:
                messagebox.showinfo("Agendamento Ativado", msg, parent=self)
            else:
                messagebox.showerror("Erro no Agendamento", msg, parent=self)
        except Exception as exc:
            messagebox.showerror("Erro", str(exc), parent=self)

    def _disable_daily_schedule(self) -> None:
        ok, msg = desativar_agendamento_diario()
        if ok:
            messagebox.showinfo("Agendamento Desativado", msg, parent=self)
        else:
            messagebox.showerror("Aviso", msg, parent=self)

    def _open_inventory_folder(self) -> None:
        pasta = self.inv_vars.get("pasta").get() if "pasta" in self.inv_vars else ""
        if pasta and os.path.isdir(pasta):
            os.startfile(pasta)
        else:
            messagebox.showinfo("Pasta", "Pasta de inventário ainda não criada.", parent=self)

    # --- Exportações & Relatórios ---
    def _ensure_reports_dir(self) -> str:
        os.makedirs(self.prefs.reports_dir, exist_ok=True)
        return self.prefs.reports_dir

    def _export_pdf(self) -> None:
        if self.specs is None:
            return
        if not has_feature("pdf_reports"):
            show_upgrade_dialog(self, "Relatório PDF Profissional", lambda: self._select_section("preferences"))
            return
        from pdf_exporter import default_pdf_filename, exportar_relatorio_pdf

        path = filedialog.asksaveasfilename(
            initialdir=self._ensure_reports_dir(),
            defaultextension=".pdf",
            initialfile=default_pdf_filename(self.specs.hostname),
            filetypes=[("Arquivo PDF", "*.pdf")],
            title="Salvar Relatório PDF — Ramaju Spec",
        )
        if not path:
            return
        try:
            exportar_relatorio_pdf(self.specs, path)
            messagebox.showinfo("PDF Gerado", f"Relatório salvo em:\n{path}", parent=self)
        except Exception as exc:
            messagebox.showerror("Erro ao gerar PDF", str(exc), parent=self)

    def _export_csv(self) -> None:
        if self.specs is None:
            return
        from exporters import default_csv_filename, exportar_csv_maquina

        path = filedialog.asksaveasfilename(
            initialdir=self._ensure_reports_dir(),
            defaultextension=".csv",
            initialfile=default_csv_filename(self.specs.hostname),
            filetypes=[("Planilha CSV", "*.csv")],
            title="Salvar CSV — Ramaju Spec",
        )
        if not path:
            return
        exportar_csv_maquina(self.specs, path)
        messagebox.showinfo("CSV Gerado", f"Arquivo salvo em:\n{path}", parent=self)

    def _export_excel(self) -> None:
        if self.specs is None:
            return
        from exporters import default_excel_filename, exportar_excel_maquina

        path = filedialog.asksaveasfilename(
            initialdir=self._ensure_reports_dir(),
            defaultextension=".xlsx",
            initialfile=default_excel_filename(self.specs.hostname),
            filetypes=[("Planilha Excel", "*.xlsx")],
            title="Salvar Excel — Ramaju Spec",
        )
        if not path:
            return
        exportar_excel_maquina(self.specs, path)
        messagebox.showinfo("Excel Gerado", f"Arquivo salvo em:\n{path}", parent=self)

    def _export_txt(self) -> None:
        if self.specs is None:
            return
        from exporters import default_txt_filename, exportar_txt_relatorio

        path = filedialog.asksaveasfilename(
            initialdir=self._ensure_reports_dir(),
            defaultextension=".txt",
            initialfile=default_txt_filename(self.specs.hostname),
            filetypes=[("Arquivo de Texto", "*.txt")],
            title="Salvar Relatório TXT — Ramaju Spec",
        )
        if not path:
            return
        exportar_txt_relatorio(self.specs, path)
        messagebox.showinfo("TXT Gerado", f"Arquivo salvo em:\n{path}", parent=self)

    def _consolidate_to_excel(self) -> None:
        if self.specs is None:
            return
        from exporters import consolidar_excel_inventario

        path = filedialog.asksaveasfilename(
            initialdir=self._ensure_reports_dir(),
            defaultextension=".xlsx",
            initialfile="RamajuSpec_Parque_Consolidado.xlsx",
            filetypes=[("Planilha Excel", "*.xlsx")],
            title="Consolidar no Excel do Parque",
        )
        if not path:
            return
        meta = {
            "cliente": self.inv_vars.get("empresa").get().strip() if "empresa" in self.inv_vars else "",
            "setor": self.inv_vars.get("setor").get().strip() if "setor" in self.inv_vars else "",
        }
        consolidar_excel_inventario(self.specs, path, meta)
        messagebox.showinfo("Consolidado", f"Máquina adicionada em:\n{path}", parent=self)

    def _copy_whatsapp(self) -> None:
        if self.specs is None:
            return
        txt = formatar_resumo_whatsapp(self.specs)
        self.clipboard_clear()
        self.clipboard_append(txt)
        self.update()
        btn = self.live_widgets.get("reports_wa_btn")
        if btn and btn.winfo_exists():
            btn.configure(text="Copiado!")
            self.after(2000, lambda: btn.winfo_exists() and btn.configure(text="Copiar p/ WhatsApp"))

    # --- Utilitários / Sobre ---
    def _open_whatsapp_contact(self) -> None:
        webbrowser.open(APP_WHATSAPP_URL)

    def _open_manual(self) -> None:
        manual = resource_path("docs/manual.html")
        if os.path.isfile(manual):
            webbrowser.open(f"file:///{manual.replace(os.sep, '/')}")
        else:
            messagebox.showinfo("Manual", "Manual local não encontrado.", parent=self)

    def _check_for_updates(self) -> None:
        def worker() -> None:
            res = verificar_atualizacao_github(APP_VERSION)
            self.after(0, lambda: self._on_update_checked(res))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_checked(self, res: dict[str, Any]) -> None:
        st = res.get("status")
        if st == "update_available":
            messagebox.showinfo(
                "Atualização Disponível",
                f"Nova versão v{res.get('latest_version')} disponível!\nVocê está usando v{APP_VERSION}.",
                parent=self,
            )
        elif st == "up_to_date":
            messagebox.showinfo("Atualizações", f"Você está usando a versão mais recente (v{APP_VERSION})!", parent=self)
        else:
            messagebox.showinfo("Atualizações", "Não foi possível verificar atualizações no momento.", parent=self)

    def _on_close(self) -> None:
        self._closing = True
        if self._live_after_id is not None:
            try:
                self.after_cancel(self._live_after_id)
            except Exception:
                pass
        self.destroy()


MoreiraSpecApp = RamajuSpecApp


if __name__ == "__main__":
    _configure_windows_app_id()
    app = RamajuSpecApp()
    app.mainloop()
