"""
theme.py - Design system oficial do Ramaju Spec (Dark Premium e Tema Claro).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemePalette:
    name: str
    ctk_mode: str
    bg: str
    sidebar: str
    card: str
    card_alt: str
    border: str
    primary: str
    secondary: str
    success: str
    warning: str
    danger: str
    text: str
    text_muted: str
    nav_active: str
    nav_hover: str
    progress_track: str


DARK_PREMIUM = ThemePalette(
    name="dark",
    ctk_mode="dark",
    bg="#101827",
    sidebar="#172338",
    card="#1E293B",
    card_alt="#182235",
    border="#334155",
    primary="#38BDF8",
    secondary="#22D3EE",
    success="#22C55E",
    warning="#F59E0B",
    danger="#EF4444",
    text="#F1F5F9",
    text_muted="#94A3B8",
    nav_active="#1E3A5F",
    nav_hover="#1D2B44",
    progress_track="#0F172A",
)

LIGHT_CLEAN = ThemePalette(
    name="light",
    ctk_mode="light",
    bg="#F1F5F9",
    sidebar="#E2E8F0",
    card="#FFFFFF",
    card_alt="#F8FAFC",
    border="#CBD5E1",
    primary="#0284C7",
    secondary="#0891B2",
    success="#16A34A",
    warning="#D97706",
    danger="#DC2626",
    text="#0F172A",
    text_muted="#475569",
    nav_active="#DBEAFE",
    nav_hover="#E2E8F0",
    progress_track="#E2E8F0",
)

THEMES: dict[str, ThemePalette] = {
    "dark": DARK_PREMIUM,
    "light": LIGHT_CLEAN,
}


def get_palette(theme_name: str = "dark") -> ThemePalette:
    return THEMES.get((theme_name or "dark").lower(), DARK_PREMIUM)


FONT_FAMILY = "Inter"
FONT_FALLBACK = "Segoe UI"


def ui_font(size: int, weight: str = "normal") -> tuple[str, int, str] | tuple[str, int]:
    # Em Windows, Segoe UI é nativa e Inter é usada se instalada; Tk faz fallback automático se Inter não existir.
    family = "Segoe UI"
    if weight == "bold":
        return (family, size, "bold")
    return (family, size)
