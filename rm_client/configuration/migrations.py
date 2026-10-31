"""Pure compatibility transforms for historical profile identifiers.

Persisted names are wire identifiers. Translated display labels never enter
this module, and migrations never rewrite the file they were loaded from.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..wallpaper_profiles import DEFAULT_WALLPAPER_PROFILE, STARTUP_WALLPAPER_REVISION


MODE_ALIASES = {
    "Status Display": {
        "Auto": "LiquidAuto", "Rings": "LegacyOrbit", "Bars": "LegacyBars",
        "ReGlassAuto": "LiquidAuto", "ReGlassBars": "LiquidBars", "ReGlassCards": "LiquidCards",
    },
    "Glass Style": {"ReGlass": "LiquidGlass"},
    "ModuleList Surface": {"ReGlass": "LiquidGlass"},
    "ModuleList Style": {
        "PolarLegacy": "PolarTextList", "RainbowRight": "PolarRainbowRight",
        "DebugWhiteList": "JelloActiveMods",
    },
    "Render Backend": {"GPU Cached": "Unified GPU", "Direct GPU": "Unified GPU"},
}
MODULE_MODE_ALIASES = {
    ("ClickGui", "Mode"): {"VapeUnified": "PolarUnified", "VapeMulti": "PolarMulti"},
    ("AudioFeedback", "Sound Theme"): {"Vape": "Polar UI"},
    ("Armor3DESP", "Style"): {"PolarMechanicalWire": "JelloShadow"},
    ("TopMatchBar", "Match Scope"): {"RMUC Only": "All Match Modes"},
}


def migrated_mode_value(module_name: str, setting_name: str, value: str) -> str:
    aliases = MODULE_MODE_ALIASES.get((module_name, setting_name), MODE_ALIASES.get(setting_name, {}))
    return aliases.get(value, value)


def _settings(modules: dict[str, Any], name: str) -> dict[str, Any]:
    return modules.get(name, {}).get("settings", {})


def _migrate_startup_wallpaper(modules: dict[str, Any], data: dict[str, Any]) -> None:
    revision = data.get("startup_wallpaper_revision", 0)
    if type(revision) is int and revision >= STARTUP_WALLPAPER_REVISION:
        return
    settings = _settings(modules, "StartupVisual")
    profile = settings.get("Wallpaper Profile")
    # Revision 1's default was BlackHole. Its explicit video choices, imported
    # wallpapers and non-media backgrounds are still operator preferences.
    legacy_default = profile == "BlackHole" or (
        revision != 1 and profile in {"TexasMP4", "VendingMachine4K"})
    if not legacy_default:
        return
    if settings.get("Background Mode", "VideoParallax") not in {"ParticleGrid", "PkgScene"}:
        settings["Wallpaper Profile"] = DEFAULT_WALLPAPER_PROFILE


def _migrate_alliance(modules: dict[str, Any]) -> None:
    if "Side" in _settings(modules, "AllianceProfile"):
        return
    old_side = _settings(modules, "MatchMode").get("Alliance")
    if old_side in ("Red", "Blue"):
        profile = modules.setdefault("AllianceProfile", {})
        profile.setdefault("settings", {})["Side"] = old_side


def _migrate_elimination_fx(modules: dict[str, Any]) -> None:
    settings = _settings(modules, "EliminationFX")
    if "EliminationFX" not in modules or "settings" not in modules["EliminationFX"]:
        return
    if "Preset" not in settings and "Style" in settings:
        variant = str(settings.get("Variant", "Prime"))
        settings["Preset"] = {
            "Scrolling": "Default Scrolling", "Combo": "Combo", "Card": "Card",
            "CardBar": "Card", "Battlefield 1": "Battlefield 1", "Battlefield 5": "Battlefield 5",
            "Valorant": f"Valorant {variant if variant != 'Default' else 'Prime'}",
        }.get(str(settings["Style"]), "Default Scrolling")
    if "Sound Volume" not in settings and "Volume" in settings:
        settings["Sound Volume"] = settings["Volume"]
    anchor = settings.get("Anchor Policy")
    if anchor == "Safe Area":
        settings.update({"Anchor Policy": "Combat Focus", "X Offset": 0, "Y Offset": 0})
    elif anchor == "Original Position":
        settings["Anchor Policy"] = "Original Bottom"
    settings.setdefault("Responsive Scale", "Auto")


def migrated_modules(data: dict[str, Any]) -> dict[str, Any]:
    """Return detached module data after validated legacy-schema migrations."""
    modules = deepcopy(data.get("modules", {}))
    _migrate_startup_wallpaper(modules, data)
    _migrate_alliance(modules)
    _migrate_elimination_fx(modules)
    # Absence means a historical 2026 profile, never "whatever year is new".
    # A partial update to some other module must not reset a live 2027 season.
    if 'MatchMode' in modules:
        modules['MatchMode'].setdefault('settings',{}).setdefault('Season','2026')
    return modules
