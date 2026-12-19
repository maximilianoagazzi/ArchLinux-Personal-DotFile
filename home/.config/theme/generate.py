#!/usr/bin/env python3
"""Renderiza plantillas únicamente en ~/.local/state/theme/ (nunca aplica)."""
from pathlib import Path
import argparse
import copy
import difflib
import json
import os
import re
import sys
import tomllib
sys.dont_write_bytecode = True
from theme_schema import (
    REFERENCE_ACCENT, active_bar_overrides, bar_override_button_colors,
    bar_override_values, resolve_bar_alpha,
    contrast_ratio, derive_accent_colors,
    derive_background_colors, derive_variant, legacy_projection,
    UI_SURFACE_DEFAULTS, SHELL_SURFACE_DEFAULTS,
    lookup as schema_lookup,
    normalize_color, resolve_bar_color, resolve_theme_color, schema_conflicts,
    suggest_contrasting_accent, validate_schema,
)

HOME = Path.home()
PROJECT = HOME / ".config/theme"
TEMPLATES = PROJECT / "templates"
STATE = HOME / ".local/state/theme"
DEFAULT_OUT = STATE / "staging"
SOURCES = {
    "foot.ini": HOME / ".config/foot/foot.ini",
    "foot-colors.ini": HOME / ".config/palette/foot-colors.ini",
    "btop.theme": HOME / ".config/btop/themes/mocha-purple.theme",
    "dunstrc": HOME / ".config/dunst/dunstrc",
    "wofi-style.css": HOME / ".config/wofi/style.css",
    "wofi-apps.css": HOME / ".config/wofi/apps.css",
    "style.css": HOME / ".config/waybar/style.css",
    "mocha.css": HOME / ".config/waybar/mocha.css",
    "capsule-active.svg": HOME / ".config/waybar/icons/capsule-active.svg",
    "capsule-hover.svg": HOME / ".config/waybar/icons/capsule-hover.svg",
    "power-panel-style.css": HOME / ".config/waybar/power-panel/style.css",
    "user-panel.css": HOME / ".config/waybar/user-panel/style.css",
    "desktop-icons.css": HOME / ".config/desktop-icons/style.css",
    "wofi-context-menu.css": HOME / ".config/wofi-apps/context-menu.css",
    "system-dialogs.css": HOME / ".config/palette/system-dialogs.css",
    "wlogout.css": HOME / ".config/wlogout/style.css",
    "polkit-qtquickcontrols.conf": HOME / ".config/polkit-agent-theme/qtquickcontrols2.conf",
    "polkit-kdeglobals.conf": HOME / ".config/polkit-agent-theme/kdeglobals",
    "polkit-kde-colors.conf": HOME / ".local/share/polkit-agent-theme/color-schemes/PolkitPurple.colors",
    "polkit-qt6ct.conf": HOME / ".config/polkit-agent-theme/qt6ct/qt6ct.conf",
    "polkit-qt6ct-colors.conf": HOME / ".config/polkit-agent-theme/qt6ct/colors/PolkitPurple.conf",
    "gtk-3.css": HOME / ".config/gtk-3.0/gtk.css",
    "gtk-4.css": HOME / ".config/gtk-4.0/gtk.css",
    "qt6ct.conf": HOME / ".config/qt6ct/qt6ct.conf",
    "qt6ct-colors.conf": HOME / ".config/qt6ct/colors/MochaPurple.conf",
    "qt6ct-app-text.qss": HOME / ".config/qt6ct/qss/mocha-app-text.qss",
    "kdeglobals": HOME / ".config/kdeglobals",
    "kde-colors.colors": HOME / ".local/share/color-schemes/MochaPurple.colors",
    "kvantum-selection.conf": HOME / ".config/Kvantum/kvantum.kvconfig",
    "kvantum-mocha.kvconfig": HOME / ".config/Kvantum/MochaPurple/MochaPurple.kvconfig",
    "kvantum-mocha.svg": HOME / ".config/Kvantum/MochaPurple/MochaPurple.svg",
}
COMPONENT_SOURCES = {
    "hyprland": (),
    "foot": ("foot.ini", "foot-colors.ini"),
    "btop": ("btop.theme",),
    "dunst": ("dunstrc",),
    "wofi-style": ("wofi-style.css",),
    "waybar": ("style.css", "mocha.css", "capsule-active.svg", "capsule-hover.svg"),
    "power_panel": ("power-panel-style.css",),
    "user-panel": ("user-panel.css",),
    "desktop-icons": ("desktop-icons.css",),
    "wofi-apps": ("wofi-apps.css",),
    "wofi-context-menu": ("wofi-context-menu.css",),
    "system-dialogs": (
        "system-dialogs.css", "polkit-qtquickcontrols.conf", "polkit-kdeglobals.conf",
        "polkit-kde-colors.conf", "polkit-qt6ct.conf", "polkit-qt6ct-colors.conf",
    ),
    "wlogout": ("wlogout.css",),
    "gtk": ("gtk-3.css", "gtk-4.css"),
    "qt": ("qt6ct.conf", "qt6ct-colors.conf", "qt6ct-app-text.qss", "kdeglobals", "kde-colors.colors", "kvantum-selection.conf", "kvantum-mocha.kvconfig", "kvantum-mocha.svg"),
}
TEMPLATE_ALIASES = {
    "kdeglobals": "kde-colors.ini", "kde-colors.colors": "kde-colors.ini",
    "kvantum-selection.conf": "kvantum-selection.conf",
    "kvantum-mocha.kvconfig": "kvantum-mocha.kvconfig",
    "kvantum-mocha.svg": "kvantum-mocha.svg",
}
QT_DEFAULTS = {
    "style": "kvantum",
    "icon_theme": "breeze",
    "standard_dialogs": "default",
    "fixed_font": "monospace",
}
TOKEN = re.compile(r"\{\{(.*?)\}\}")
CONDITIONAL = re.compile(
    r"\{\{#if-empty-omit:([^{}]+)\}\}(.*?)\{\{/if-empty-omit\}\}\n?", re.S
)
HYPRLAND_SOURCE = HOME / ".config/hypr/theme-generated.lua"
HYPRLAND_COLOR_TOKEN = re.compile(r"rgba\(([0-9a-fA-F]{8})\)|rgb\(([0-9a-fA-F]{6})\)")
AUXILIARY_SOURCES = {
    "modules.json": HOME / ".config/waybar/modules.json",
    "taskbar-style.conf": HOME / ".config/waybar/taskbar-style.conf",
    "waybar-config.jsonc": HOME / ".config/waybar/config",
    "popup-position.conf": HOME / ".config/waybar/popup-position.conf",
    "uuctl-menu.conf": HOME / ".config/wofi/uuctl-menu.conf",
}


def lookup(config, dotted, canonical=True):
    if dotted.startswith("derived.shell_surfaces."):
        role = dotted.removeprefix("derived.shell_surfaces.")
        anchor_key = f"{role}_anchor"
        if anchor_key not in SHELL_SURFACE_DEFAULTS:
            raise KeyError(dotted)
        surfaces = config.get("shell", {}).get("surfaces", {})
        return derive_variant(
            config["shell"]["background"],
            surfaces.get("reference_background",
                         SHELL_SURFACE_DEFAULTS["reference_background"]),
            surfaces.get(anchor_key, SHELL_SURFACE_DEFAULTS[anchor_key]),
        )
    if dotted.startswith("derived.ui_surfaces."):
        role = dotted.removeprefix("derived.ui_surfaces.")
        if role.startswith(("qt_", "kv_")):
            anchor_key = f"{role.removesuffix('_anchor')}_anchor"
            # Qt/Kvantum retain their historical neutral ramp at the reference
            # background; rotate each separately named tone for other backgrounds.
            surfaces = config.get("ui", {}).get("surfaces", {})
            if anchor_key not in UI_SURFACE_DEFAULTS:
                raise KeyError(dotted)
            return derive_variant(
                config["ui"]["app_background"],
                surfaces.get("reference_background",
                             UI_SURFACE_DEFAULTS["reference_background"]),
                surfaces.get(anchor_key, UI_SURFACE_DEFAULTS[anchor_key]),
            )
        role_anchors = {
            "control": ("control_bg", "control_anchor"),
            "input": ("control_bg", "input_anchor"),
            "hover": ("hover", "hover_anchor"),
            "pressed": ("control_bg", "pressed_anchor"),
            "border": ("border", "border_anchor"),
            "unfocused_border": ("border", "control_anchor"),
        }
        if role not in role_anchors:
            raise KeyError(dotted)
        override_key, anchor_key = role_anchors[role]
        override = config.get("ui", {}).get(override_key, "global")
        if not (isinstance(override, str) and override.lower() == "global"):
            return override
        surfaces = config.get("ui", {}).get("surfaces", {})
        return derive_variant(
            config["ui"]["app_background"],
            surfaces.get("reference_background",
                         UI_SURFACE_DEFAULTS["reference_background"]),
            surfaces.get(anchor_key, UI_SURFACE_DEFAULTS[anchor_key]),
        )
    tint_meta = config.get("_render_accent_tint")
    if canonical and tint_meta and dotted in {
        "derived.background.dialog_border", "derived.background.dialog_hover",
    }:
        role = dotted.rsplit(".", 1)[1]
        value = derive_background_colors(tint_meta["source_base"], config)[role]
        if role == "dialog_hover":
            value = accent_mix(value, tint_meta["accent"], tint_meta["strength"])
        return value
    return schema_lookup(config, dotted, canonical=canonical)


def accent_mix(color, accent, strength):
    """Blend RGB channels toward accent without mutating the source profile."""
    source = tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))
    target = tuple(int(accent[index:index + 2], 16) for index in (1, 3, 5))
    mixed = tuple(round(a * (1.0 - strength) + b * strength)
                  for a, b in zip(source, target))
    return "#" + "".join(f"{channel:02x}" for channel in mixed)


def accent_tinted_render_config(config):
    """Return a render-only view; canonical TOML colors remain untouched."""
    derived = config.get("derived", {})
    if not derived.get("tint_backgrounds", False):
        return config
    strength = float(derived["tint_strength"])
    accent = config["color"]["accent"]
    render_config = copy.deepcopy(config)
    render_config["_render_accent_tint"] = {
        "source_base": config["color"]["base"],
        "source_surface0": config["color"]["surface0"],
        "accent": accent,
        "strength": strength,
    }
    for key in (
        "base", "mantle", "crust", "surface0", "surface1", "surface2",
        "dialog_background", "dialog_surface",
    ):
        render_config["color"][key] = accent_mix(
            config["color"][key], accent, strength
        )
    render_config["terminal"]["background"] = accent_mix(
        config["terminal"]["background"], accent, strength
    )
    return render_config


def lookup_fallback(config, primary, fallback, canonical=True):
    try:
        value = lookup(config, primary, canonical)
    except KeyError:
        return lookup(config, fallback, canonical)
    if isinstance(value, str) and value.lower() == "global":
        return lookup(config, fallback, canonical)
    return value


def render(text, config, canonical=True):
    def conditional(match):
        key = match.group(1)
        value = lookup(config, key, canonical)
        if key == "hyprland.bar_overrides":
            value = active_bar_overrides(config)
        return "" if not value else match.group(2)

    text = CONDITIONAL.sub(conditional, text)

    def replace(match):
        expr = match.group(1)
        if expr == "home":
            return str(HOME)
        if expr.startswith("qt:"):
            role = expr[3:]
            if role not in QT_DEFAULTS:
                raise ValueError(f"rol Qt desconocido: {role}")
            return str(config.get("qt", {}).get(role, QT_DEFAULTS[role]))
        if expr.startswith("shell-accent-or:"):
            role, fallback = expr[len("shell-accent-or:"):].split(",", 1)
            accent = config.get("shell", {}).get(
                "accent", config["color"]["accent"]
            )
            if accent.lower() == REFERENCE_ACCENT:
                return fallback
            return str(lookup(config, f"derived.shell_accent.{role}", canonical))
        if expr == "foot-blur":
            terminal_blur = lookup(config, "terminal.blur", canonical)
            global_blur = lookup(config, "blur.blur_enabled", canonical)
            if not isinstance(terminal_blur, bool):
                raise ValueError("terminal.blur debe ser true/false")
            if not isinstance(global_blur, bool):
                raise ValueError("blur.blur_enabled debe ser true/false")
            return "yes" if terminal_blur and global_blur else "no"
        if expr.startswith("lua-opacity-map:"):
            values = lookup(config, expr[16:], canonical)
            if not isinstance(values, dict):
                raise ValueError(f"{expr[16:]} debe ser una tabla")
            entries = []
            for name, alpha in values.items():
                if (not isinstance(name, str) or not name.strip()
                        or not isinstance(alpha, (int, float)) or isinstance(alpha, bool)
                        or not 0 <= alpha <= 1):
                    raise ValueError(f"{expr[16:]}: alpha inválido para {name!r}")
                entries.append(
                    f"        [{json.dumps(name)}] = "
                    f"{json.dumps(f'{float(alpha):.2f} override')}"
                )
            if not entries:
                return "{}"
            return "{\n" + ",\n".join(entries) + ",\n    }"
        if expr.startswith("lua-bar-overrides:"):
            overrides = lookup(config, expr[18:], canonical)
            if not isinstance(overrides, dict):
                raise ValueError(f"{expr[18:]} debe ser una tabla")
            entries = []
            for name, override in active_bar_overrides(config).items():
                values = bar_override_values(config, name, override)
                entries.append(
                    f'        {{ id = {json.dumps(name, ensure_ascii=False)}, '
                    f'class = {json.dumps(values["class"], ensure_ascii=False)}, '
                    f'color = {json.dumps(values["color"])} }},'
                )
            if not entries:
                return "{}"
            return "{\n" + "\n".join(entries) + "\n    }"
        if expr.startswith("bar-override-button:"):
            colors = bar_override_button_colors(config)
            role = expr.split(":", 1)[1]
            if role not in {"background", "foreground"}:
                raise ValueError(f"rol de botón desconocido: {role}")
            return f'rgb({colors[role].lstrip("#")})'
        if expr.startswith("lua:"):
            return json.dumps(lookup(config, expr[4:], canonical), ensure_ascii=False)
        if expr == "waybar-icon-mono-overrides":
            waybar = config.get("waybar", {})
            if (waybar.get("icon_mode", "multicolor") != "mono"
                    or not waybar.get("mono_values", True)):
                return ""
            color = waybar.get("icon_mono_color", "#ffffff")
            return f"#clock {{ color: {color}; }}"
        if expr.startswith("power-panel-icon:"):
            role = expr.split(":", 1)[1]
            power = config["power_panel"]
            if power.get("icon_mode", "multicolor") == "mono":
                return power.get("icon_mono_color", "#ffffff")
            if role not in {"icon_poweroff", "icon_reboot", "icon_sleep", "icon_logout"}:
                raise ValueError(f"rol de icono desconocido: {role}")
            return power[role]
        if expr.startswith("fallback:"):
            primary, fallback = expr[9:].split(",", 1)
            return str(lookup_fallback(config, primary, fallback, canonical))
        if expr.startswith("waybar-border-color:"):
            enabled_key, alpha_key, fallback_alpha = expr[20:].split(",", 2)
            enabled = lookup(config, enabled_key, canonical)
            if not isinstance(enabled, bool):
                raise ValueError(f"{enabled_key} debe ser true/false")
            if not enabled:
                return "transparent"
            alpha = lookup_fallback(config, alpha_key, fallback_alpha, canonical)
            return f"alpha(@surface1, {format(float(alpha), 'g')})"
        if expr.startswith("rgbfn:"):
            color = lookup(config, expr[6:], canonical).lstrip("#")
            return "rgb(" + ", ".join(str(int(color[i:i+2], 16)) for i in (0, 2, 4)) + ")"
        if expr.startswith("rgbn-fallback:"):
            primary, fallback = expr[14:].split(",", 1)
            color = lookup_fallback(config, primary, fallback, canonical).lstrip("#")
            return ",".join(str(int(color[i:i+2], 16)) for i in (0, 2, 4))
        if expr.startswith("rgbn:"):
            color = lookup(config, expr[5:], canonical).lstrip("#")
            return ",".join(str(int(color[i:i+2], 16)) for i in (0, 2, 4))
        if expr.startswith("rgb:"):
            color = lookup(config, expr[4:], canonical).lstrip("#")
            return ", ".join(str(int(color[i:i+2], 16)) for i in (0, 2, 4))
        if expr.startswith("ini:"):
            return lookup(config, expr[4:], canonical).lstrip("#")
        if expr.startswith("bar-color:"):
            return resolve_bar_color(
                config, lookup(config, expr[len("bar-color:"):], canonical)
            ).lstrip("#")
        if expr.startswith("ini-fallback:"):
            primary, fallback = expr[13:].split(",", 1)
            return lookup_fallback(config, primary, fallback, canonical).lstrip("#")
        if expr.startswith("rgba0:"):
            color_key, alpha_key = expr[6:].split(",", 1)
            color = lookup(config, color_key, canonical).lstrip("#")
            channels = ",".join(str(int(color[i:i+2], 16)) for i in (0, 2, 4))
            alpha = format(float(lookup(config, alpha_key)), "g")
            return f"rgba({channels},{alpha})"
        if expr.startswith("rgba0f:"):
            color_key, alpha_key, fallback_color, fallback_alpha = expr[7:].split(",", 3)
            color = lookup_fallback(config, color_key, fallback_color, canonical).lstrip("#")
            alpha = lookup_fallback(config, alpha_key, fallback_alpha, canonical)
            channels = ",".join(str(int(color[i:i+2], 16)) for i in (0, 2, 4))
            return f"rgba({', '.join(str(int(color[i:i+2], 16)) for i in (0, 2, 4))}, {float(alpha):.2f})"
        if expr.startswith("rgba-css:"):
            color_key, alpha_expr = expr[9:].split(",", 1)
            color = lookup(config, color_key, canonical).lstrip("#")
            try:
                alpha = lookup(config, alpha_expr, canonical)
            except KeyError:
                alpha = alpha_expr
            return f"rgba({int(color[0:2], 16)}, {int(color[2:4], 16)}, {int(color[4:6], 16)}, {float(alpha):.2f})"
        if expr.startswith("hexalpha:"):
            return f"{round(float(lookup(config, expr[9:], canonical)) * 255):02X}"
        if expr.startswith("bar-alpha:"):
            try:
                source = lookup(config, expr[len("bar-alpha:"):], canonical)
            except KeyError:
                source = "bar"
            return f"{round(resolve_bar_alpha(config, source) * 255):02X}"
        if expr == "bar-blur":
            try:
                value = lookup(config, "hyprland.bar_blur", canonical)
            except KeyError:
                value = False
            if not isinstance(value, bool):
                raise ValueError("hyprland.bar_blur debe ser true/false")
            return str(value).lower()
        if expr.startswith("hexalpha-fallback:"):
            alpha_key, fallback_key = expr[len("hexalpha-fallback:"):].split(",", 1)
            alpha = float(lookup_fallback(config, alpha_key, fallback_key, canonical))
            if not 0.0 <= alpha <= 1.0:
                raise ValueError(f"alpha fuera de rango: {alpha_key}")
            return f"{round(alpha * 255):02X}"
        if expr.startswith("kvantum-opacity:"):
            alpha = float(lookup(config, expr[16:], canonical))
            # Kvantum expects the percentage by which the window opacity is
            # reduced; it caps the effective reduction at 90.
            return str(max(0, min(90, round((1.0 - alpha) * 100))))
        value = lookup(config, expr, canonical)
        if isinstance(value, bool):
            return str(value).lower()
        return str(value)
    rendered = TOKEN.sub(replace, text)
    if "{{" in rendered or "}}" in rendered:
        raise ValueError("quedó un marcador sin resolver")
    return rendered


COLOR_TOKEN = re.compile(
    r"(?P<hex>#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\b)"
    r"|(?P<function>rgba?\([^)]*\))"
    r"|(?P<alpha>alpha\([^)]*\))"
)
BTOP_THEME_TOKEN = re.compile(r'^theme\[([A-Za-z0-9_]+)\]="([^"]*)"$', re.M)


def btop_theme_signature(text):
    """Ordered btop key/value tokens, including the intentionally empty bg."""
    return BTOP_THEME_TOKEN.findall(text)


def color_alpha_signature(text):
    """Ordered normalized RGB+alpha signatures from emitted CSS/INI colors."""
    signature = []
    for match in COLOR_TOKEN.finditer(text):
        token = match.group(0)
        if match.group("hex"):
            raw = token[1:]
            rgb = tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))
            alpha = int(raw[6:8], 16) / 255 if len(raw) == 8 else 1.0
            signature.append(("rgba", *rgb, round(alpha, 8)))
        elif match.group("alpha"):
            inside = token[token.index("(") + 1:-1]
            color_ref, alpha = inside.rsplit(",", 1)
            signature.append(("alpha-ref", color_ref.strip(), round(float(alpha.strip()), 8)))
        else:
            inside = token[token.index("(") + 1:-1]
            parts = [part.strip() for part in inside.split(",")]
            channels = tuple(int(float(part)) for part in parts[:3])
            alpha = float(parts[3]) if len(parts) > 3 else 1.0
            signature.append(("rgba", *channels, round(alpha, 8)))
    return signature


def foot_color_alpha_signature(text):
    """Parse foot's bare six-digit INI colors and numeric alpha values."""
    signature = []
    section = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if section != "colors-dark" or "=" not in line or line.startswith("#"):
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if key == "alpha":
            signature.append(("alpha", round(float(value), 8)))
        elif (key in {"background", "foreground", "cursor", "selection-foreground", "selection-background"}
              or re.fullmatch(r"(?:regular|bright)\d", key)):
            for index, color in enumerate(value.split()):
                if not re.fullmatch(r"[0-9a-fA-F]{6}", color):
                    continue
                rgb = tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))
                role = f"{key}[{index}]" if key == "cursor" else key
                signature.append(("rgb", role, *rgb, 1.0))
    return signature


def render_all(config, canonical):
    output = {}
    for name in SOURCES:
        template = TEMPLATES / TEMPLATE_ALIASES.get(name, name)
        if not template.is_file():
            raise FileNotFoundError(f"falta plantilla: {template}")
        # Only migrated components opt into canonical lookup. All other existing
        # templates keep their raw legacy paths until their own migration step.
        migrated = name in {"foot.ini", "foot-colors.ini", "btop.theme", "dunstrc", "wofi-style.css", "wofi-context-menu.css", "system-dialogs.css", "wlogout.css", "desktop-icons.css", "wofi-apps.css", "style.css", "mocha.css", "capsule-active.svg", "capsule-hover.svg", "power-panel-style.css", "user-panel.css", "gtk-3.css", "gtk-4.css", "qt6ct.conf", "qt6ct-colors.conf", "qt6ct-app-text.qss", "kdeglobals", "kde-colors.colors"}
        render_config = config
        if name in {"foot.ini", "foot-colors.ini"}:
            render_config = copy.deepcopy(config)
            terminal = render_config["terminal"]
            accent = render_config["color"]["accent"]
            # Keep calibrated colors at the current lavender accent, but let
            # cursor/selection track accent changes. ANSI is opt-in separately.
            for key in ("cursor", "selection"):
                terminal[key] = derive_variant(accent, REFERENCE_ACCENT, terminal[key])
            if terminal.get("ansi_follow_accent", False):
                for key in ("ansi_regular4", "ansi_bright4", "ansi_regular5", "ansi_bright5"):
                    terminal[key] = derive_variant(accent, REFERENCE_ACCENT, terminal[key])
        output[name] = render(template.read_text(encoding="utf-8"), render_config, canonical and migrated)
    return output


def render_hyprland_theme(config):
    theme_config = copy.deepcopy(config)
    # The standard Hyprbars button surface follows accent hue while retaining
    # its current pastel-neutral calibration at the reference lavender.
    tint_meta = config.get("_render_accent_tint")
    source_surface0 = (tint_meta["source_surface0"] if tint_meta
                       else config["color"]["surface0"])
    shell_accent = config.get("shell", {}).get("accent", config["color"]["accent"])
    surface0 = derive_variant(shell_accent, REFERENCE_ACCENT, source_surface0)
    if tint_meta:
        surface0 = accent_mix(surface0, tint_meta["accent"], tint_meta["strength"])
    theme_config["color"]["surface0"] = surface0
    for key in ("active_start", "active_end", "inactive"):
        theme_config["window_border"][key] = resolve_theme_color(
            config, config["window_border"][key], f"window_border.{key}"
        )
    template = TEMPLATES / "hyprland-theme.lua"
    if not template.is_file():
        raise FileNotFoundError(f"falta plantilla: {template}")
    return render(template.read_text(encoding="utf-8"), theme_config, canonical=True)


def hyprland_color_alpha_signature(text):
    signature = []
    for match in HYPRLAND_COLOR_TOKEN.finditer(text):
        token = match.group(1) or match.group(2)
        rgb = tuple(int(token[index:index + 2], 16) for index in (0, 2, 4))
        alpha = int(token[6:8], 16) / 255 if match.group(1) else 1.0
        signature.append((*rgb, round(alpha, 8)))
    return signature


def render_waybar_modules(config):
    """Render icon/value Pango colors without changing multicolor defaults."""
    template = TEMPLATES / "modules.json"
    modules = json.loads(template.read_text(encoding="utf-8"))
    waybar = config.get("waybar", {})
    mode = waybar.get("icon_mode", "multicolor")
    mono = waybar.get("icon_mono_color", "#ffffff")
    mono_values = waybar.get("mono_values", True)

    def icon_color(multicolor):
        return mono if mode == "mono" else multicolor

    def value_color(multicolor):
        return mono if mode == "mono" and mono_values else multicolor

    def span(foreground, text):
        return f'<span foreground="{foreground}">{text}</span>'

    modules["cpu"]["format"] = (
        span(icon_color("#a6e3a1"), "⚙") + ' ' + span(value_color("#a6e3a1"), "{usage}%")
    )
    modules["memory"]["format"] = (
        span(icon_color("#cba6f7"), "▤") + ' ' + span(value_color("#cba6f7"), "{}%")
    )
    modules["pulseaudio"]["format"] = (
        span(icon_color("#f9e2af"), "{icon}") + ' ' + span(value_color("#f9e2af"), "{volume}%")
    )
    muted_format = modules["pulseaudio"]["format-muted"]
    muted_icon, separator, muted_value = muted_format.partition(" ")
    modules["pulseaudio"]["format-muted"] = span(icon_color("#f9e2af"), muted_icon)
    if separator:
        modules["pulseaudio"]["format-muted"] += (
            separator + span(value_color("#f9e2af"), muted_value)
        )
    for key in ("format-wifi", "format-ethernet", "format-linked"):
        modules["network"][key] = span(icon_color("#89b4fa"), modules["network"][key])
    for key in ("format-disconnected", "format-disabled"):
        # Keep lost/disabled connectivity red in mono as the safer status cue.
        modules["network"][key] = span("#f38ba8", modules["network"][key])
    language = modules["hyprland/language"]["format"]
    _, description = language.split(" ", 1)
    modules["hyprland/language"]["format"] = (
        span(icon_color("#94e2d5"), "⌨") + ' ' + span(value_color("#94e2d5"), description)
    )
    modules["custom/power"]["format"] = span(icon_color("#fab387"), "⏻")
    return json.dumps(modules, ensure_ascii=False, indent=2) + "\n"


def write_staging_file(out, name, contents):
    destination = out / name
    temporary = destination.with_name(destination.name + f".tmp-{os.getpid()}")
    temporary.write_text(contents, encoding="utf-8")
    os.replace(temporary, destination)


def audit_compatibility(legacy, canonical):
    failed = False
    for name in SOURCES:
        if name == "btop.theme":
            before = btop_theme_signature(legacy[name])
            after = btop_theme_signature(canonical[name])
        elif name in {"foot.ini", "foot-colors.ini"}:
            before = foot_color_alpha_signature(legacy[name])
            after = foot_color_alpha_signature(canonical[name])
        else:
            before = color_alpha_signature(legacy[name])
            after = color_alpha_signature(canonical[name])
        if before != after:
            failed = True
            description = "variables btop cambiaron" if name == "btop.theme" else "RGB/alpha cambió"
            print(f"AUDIT DIFFERENCE {name}: {description}")
            for index, (old, new) in enumerate(zip(before, after)):
                if old != new:
                    print(f"  token[{index}]: {old} -> {new}")
            if len(before) != len(after):
                print(f"  cantidad de tokens: {len(before)} -> {len(after)}")
        elif legacy[name] != canonical[name]:
            failed = True
            print(f"AUDIT DIFFERENCE {name}: bytes distintos aunque RGB/alpha coincide")
            sys.stdout.writelines(difflib.unified_diff(
                legacy[name].splitlines(keepends=True), canonical[name].splitlines(keepends=True),
                fromfile=f"legacy/{name}", tofile=f"canonical/{name}"))
        else:
            if name == "btop.theme":
                print(f"AUDIT OK {name}: {len(before)} tokens theme[key]/valor idénticos")
            else:
                print(f"AUDIT OK {name}: {len(before)} tokens RGB/alpha idénticos")
    return not failed


def print_accent_derivation(accent, config):
    accent = normalize_color(accent)
    values = derive_accent_colors(accent, config)
    tint_state = (f"tinte de superficies activo al {config['derived'].get('tint_strength', 0.08):.2f}"
                  if config["derived"].get("tint_backgrounds", False)
                  else "superficies sin tinte")
    print(f"Simulación accent={accent}; {tint_state}")
    rows = (
        ("Hover", "hover"), ("Seleccionado", "selected"), ("Borde/acento", "border"),
        ("Dunst highlight low", "dunst_low"),
        ("Dunst highlight normal", "dunst_normal"), ("Dunst critical (semántico fijo)", "dunst_critical"),
        ("Wofi border", "wofi_border"), ("Wofi selected text", "wofi_selected_text"),
        ("Wofi Apps hover", "apps_hover"), ("User panel active", "user_panel_active"),
        ("User panel success (fijo)", "user_panel_success"),
        ("User panel warning", "user_panel_warning"),
    )
    reference = derive_accent_colors("#b4befe", config)
    print(f"{'rol':36} {'color':10} {'contraste/base':>14} estado")
    base = values["base"]
    for label, key in rows:
        color = values[key]
        ratio = contrast_ratio(color, base)
        if key in {"hover", "apps_hover", "selected"}:
            baseline_key = "hover" if key in {"hover", "apps_hover"} else key
            baseline = contrast_ratio(reference[baseline_key], base)
            warning = "LOW" if ratio < baseline else "ok"
        elif key in {"dunst_low", "dunst_normal"}:
            baseline = contrast_ratio(reference[key], base)
            warning = "LOW" if ratio < baseline else "ok"
        else:
            threshold = 4.5 if key == "text" else 3.0
            warning = "LOW" if ratio < threshold else "ok"
        print(f"{label:36} {color:10} {ratio:>13.2f}:1 {warning}")
    for label, key in (
        ("Power off icon (fijo)", "icon_poweroff"),
        ("Power reboot icon (fijo)", "icon_reboot"),
        ("Power sleep icon (fijo)", "icon_sleep"),
        ("Power logout icon (fijo)", "icon_logout"),
    ):
        color = config["power_panel"][key]
        ratio = contrast_ratio(color, base)
        print(f"{label:36} {color:10} {ratio:>13.2f}:1 ok")
    for label, key in (
        ("Waybar peach (fijo)", "peach"),
        ("Waybar blue (fijo)", "blue"),
        ("Waybar mauve (fijo)", "mauve"),
        ("Waybar teal (fijo)", "teal"),
    ):
        color = config["ui"]["colors"][key]
        ratio = contrast_ratio(color, base)
        print(f"{label:36} {color:10} {ratio:>13.2f}:1 ok")
    text_ratio = contrast_ratio(values["text"], base)
    print(f"Texto sobre base: {values['text']} / {text_ratio:.2f}:1 "
          f"{'LOW' if text_ratio < 4.5 else 'ok'}")
    print(f"Criterio LOW relativo al baseline #b4befe: hover y Wofi Apps hover "
          f"{contrast_ratio(reference['hover'], base):.2f}:1; selección "
          f"{contrast_ratio(reference['selected'], base):.2f}:1; borde inactivo "
          f"{contrast_ratio(reference['inactive_border'], base):.2f}:1; "
          f"Dunst highlight low {contrast_ratio(reference['dunst_low'], base):.2f}:1; "
          f"Dunst highlight normal {contrast_ratio(reference['dunst_normal'], base):.2f}:1.")
    print_accent_warning(accent, base)


def print_accent_warning(accent, base):
    ratio = contrast_ratio(accent, base)
    if ratio >= 3.0:
        return
    suggestion = suggest_contrasting_accent(accent, base)
    if suggestion:
        color, suggested_ratio = suggestion
        print(f"AVISO DE CONTRASTE: acento {accent} contra base {base} = {ratio:.2f}:1 "
              f"(< 3:1). Sugerencia cercana: {color} ({suggested_ratio:.2f}:1); "
              "no se aplicó.")
    else:
        print(f"AVISO DE CONTRASTE: acento {accent} contra base {base} = {ratio:.2f}:1 "
              "(< 3:1); no se aplicó.")


def print_background_derivation(background, config):
    background = normalize_color(background)
    values = derive_background_colors(background, config)
    print(f"Simulación background={background}; derivación por matiz, sin mezclar con accent")
    for role in ("base", "mantle", "crust", "surface0", "surface1", "surface2"):
        print(f"{role:10} {values[role]}")
    for label, key in (
        ("Power off icon (fijo)", "icon_poweroff"),
        ("Power reboot icon (fijo)", "icon_reboot"),
        ("Power sleep icon (fijo)", "icon_sleep"),
        ("Power logout icon (fijo)", "icon_logout"),
    ):
        print(f"{label:36} {config['power_panel'][key]}")
    print_accent_warning(config["color"]["accent"], values["base"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="compara staging con las fuentes activas")
    ap.add_argument("--only", choices=sorted(COMPONENT_SOURCES), help="genera/compara solo el componente indicado")
    ap.add_argument("--config", type=Path, default=PROJECT / "theme.toml", help="TOML de perfil para pruebas")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT, help="salida; debe estar dentro de ~/.local/state/theme/")
    ap.add_argument("--verbose", action="store_true", help="muestra detalles de conflictos legacy/canónicos")
    ap.add_argument("--quiet-conflicts", action="store_true", help=argparse.SUPPRESS)
    simulation = ap.add_mutually_exclusive_group()
    simulation.add_argument("--derive-accent", metavar="#RRGGBB", help="imprime la paleta de acento derivada; solo lectura")
    simulation.add_argument("--derive-background", metavar="#RRGGBB", help="imprime superficies derivadas; solo lectura")
    args = ap.parse_args()
    out = args.output.expanduser().resolve()
    if out != STATE.resolve() and STATE.resolve() not in out.parents:
        ap.error(f"salida fuera del área permitida: {out}")
    with args.config.expanduser().open("rb") as f:
        cfg = tomllib.load(f)
    # Older profiles omit this opt-out; blur is enabled unless explicitly false.
    cfg.setdefault("ui", {}).setdefault("gtk4_blur", True)
    legacy_accent = cfg.get("color", {}).get("accent", REFERENCE_ACCENT)
    cfg["ui"].setdefault("accent", legacy_accent)
    surfaces = cfg.setdefault("ui", {}).setdefault("surfaces", {})
    for key, default in UI_SURFACE_DEFAULTS.items():
        surfaces.setdefault(key, default)
    # Shell-specific window surface defaults preserve the historical color.base
    # (#1e1e2e) and ui.alpha_window (0.90) appearance for older profiles.
    cfg.setdefault("shell", {}).setdefault("background", "#1e1e2e")
    cfg["shell"].setdefault("accent", legacy_accent)
    cfg.setdefault("shell", {}).setdefault("alpha_window", 0.90)
    cfg["shell"].setdefault("alpha_input", 0.80)
    cfg["shell"].setdefault("alpha_hover", 0.80)
    cfg["shell"].setdefault("alpha_tooltip", 0.98)
    # Legacy profiles shared these UI values with Shell. Materialize equivalent
    # Shell controls with their current effective values as defaults.
    for key in (
        "radius_panel_px", "radius_dunst_px", "radius_control_px",
        "radius_wofi_window_px", "radius_apps_panel_px", "radius_apps_input_px",
    ):
        cfg["shell"].setdefault(key, cfg["ui"][key])
    cfg["shell"].setdefault("font", cfg["ui"]["font"])
    cfg["shell"].setdefault("font_size_apps_px", cfg["ui"]["font_size_apps_px"])
    cfg["shell"].setdefault(
        "font_size_dunst_px", cfg["ui"]["font_dunst_size_px"]
    )
    shell_surfaces = cfg["shell"].setdefault("surfaces", {})
    for key, default in SHELL_SURFACE_DEFAULTS.items():
        shell_surfaces.setdefault(key, default)
    try:
        validate_schema(cfg)
    except ValueError as error:
        ap.error(str(error))
    conflicts = schema_conflicts(cfg)
    if conflicts and not args.quiet_conflicts:
        print(f"AVISO: {len(conflicts)} conflicto(s) legacy/canónico; prevalecen tokens canónicos. Use --verbose para detalles.", file=sys.stderr)
        if args.verbose:
            for legacy, canonical, old_value, canonical_value in conflicts:
                print(f"  {legacy}={old_value!r} -> {canonical}={canonical_value!r}", file=sys.stderr)
    for section, keys in {
        "ui": ("colors", "alpha_window", "alpha_hover", "alpha_border", "alpha_terminal", "alpha_tooltip", "app_background", "radius_panel_px", "radius_control_px", "border_width_px", "font", "font_size_base_px"),
        "terminal": ("palette", "background", "foreground", "cursor", "selection", "selection_text", "ansi_follow_accent", "font", "pad", "blur", "ansi_regular0", "ansi_regular1", "ansi_regular2", "ansi_regular3", "ansi_regular4", "ansi_regular5", "ansi_regular6", "ansi_regular7", "ansi_bright0", "ansi_bright1", "ansi_bright2", "ansi_bright3", "ansi_bright4", "ansi_bright5", "ansi_bright6", "ansi_bright7"),
        "btop": ("background", "cpu_box", "mem_box", "net_box", "proc_box", "div_line"),
        "blur": ("blur_enabled", "blur_size", "blur_passes"),
        "hyprland": ("bar_background", "bar_alpha", "window_opacity", "bar_overrides", "border_size", "border_angle", "rounding", "rounding_power", "bar_height", "bar_part_of_window", "bar_precedence_over_border", "bar_title_enabled", "bar_text_size", "bar_text_font", "bar_buttons_alignment", "bar_padding", "bar_button_padding", "button_size"),
        "system_dialog": ("background", "text", "alpha", "entry_alpha", "button_alpha", "radius_px", "control_radius_px", "font", "font_fallback", "font_size_px"),
    }.items():
        missing = [key for key in keys if key not in cfg.get(section, {})]
        if missing:
            ap.error(f"faltan claves [{section}]: {', '.join(missing)}")
    for section, allowed in {
        "hyprland": ("bar_background", "bar_alpha", "bar_alpha_source", "bar_blur", "window_opacity", "bar_overrides", "border_size", "border_angle", "rounding", "rounding_power", "bar_height", "bar_part_of_window", "bar_precedence_over_border", "bar_title_enabled", "bar_text_size", "bar_text_font", "bar_buttons_alignment", "bar_padding", "bar_button_padding", "button_size"),
        "qt": ("style", "icon_theme", "standard_dialogs", "fixed_font"),
        "terminal": ("palette", "background", "foreground", "cursor", "selection", "selection_text", "ansi_follow_accent", "font", "pad", "blur", "ansi_regular0", "ansi_regular1", "ansi_regular2", "ansi_regular3", "ansi_regular4", "ansi_regular5", "ansi_regular6", "ansi_regular7", "ansi_bright0", "ansi_bright1", "ansi_bright2", "ansi_bright3", "ansi_bright4", "ansi_bright5", "ansi_bright6", "ansi_bright7"),
        "btop": ("background", "cpu_box", "mem_box", "net_box", "proc_box", "div_line"),
        "waybar": ("background", "alpha", "border", "border_alpha", "radius_px", "capsule_alpha", "capsule_border_alpha", "capsule_radius_px", "status_alpha", "status_border_alpha", "status_radius_px", "font", "border_enabled", "hover_alpha", "muted_alpha", "icon_mode", "icon_mono_color", "mono_values", "taskbar_style", "position", "popup_clearance_px"),
        "power_panel": ("background", "alpha", "border", "border_alpha", "radius_px", "tooltip_radius_px", "font", "hover", "hover_alpha", "active", "active_alpha", "text", "icon_poweroff", "icon_reboot", "icon_sleep", "icon_logout", "icon_mode", "icon_mono_color"),
        "user_panel": ("border_alpha", "hover_border_alpha", "active_alpha", "active_border_alpha", "separator_alpha", "disabled_alpha", "card_border_alpha", "scrollbar_alpha", "scrollbar_hover_alpha", "tooltip_border_alpha"),
        "desktop_icons": ("label_size_px", "label_small_px", "label_large_px", "hover_alpha", "selected_border_alpha"),
        "context_menu": ("hover_alpha", "radius_menu_px", "radius_item_px"),
    }.items():
        unknown = set(cfg.get(section, {})) - set(allowed)
        if unknown:
            ap.error(f"claves desconocidas [{section}]: {', '.join(sorted(unknown))}")
    qt_config = cfg.get("qt", {})
    for key, default in QT_DEFAULTS.items():
        value = qt_config.get(key, default)
        if not isinstance(value, str) or not value.strip():
            ap.error(f"qt.{key} debe ser una cadena no vacía")
    if qt_config.get("style", QT_DEFAULTS["style"]) not in {"kvantum", "kvantum-dark", "Fusion"}:
        ap.error("qt.style debe ser kvantum, kvantum-dark o Fusion")
    if not isinstance(cfg.get("waybar", {}).get("border_enabled"), bool):
        ap.error("[waybar] border_enabled debe ser true/false")
    if cfg["waybar"].get("icon_mode") not in ("multicolor", "mono"):
        ap.error("waybar.icon_mode debe ser 'multicolor' o 'mono'")
    if not isinstance(cfg["waybar"].get("mono_values", True), bool):
        ap.error("waybar.mono_values debe ser true o false")
    if cfg["power_panel"].get("icon_mode") not in ("multicolor", "mono"):
        ap.error("power_panel.icon_mode debe ser 'multicolor' o 'mono'")
    if not isinstance(cfg["waybar"].get("taskbar_style"), int) or isinstance(cfg["waybar"].get("taskbar_style"), bool) or cfg["waybar"]["taskbar_style"] not in (1, 2):
        ap.error("waybar.taskbar_style debe ser 1 (glifos) o 2 (iconos)")
    for section in ("waybar", "user_panel"):
        for key, value in cfg.get(section, {}).items():
            if key.endswith("alpha") and value != "global":
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
                    ap.error(f"{section}.{key} debe ser un alpha entre 0 y 1")
    for key in ("hover_alpha", "selected_border_alpha"):
        value = cfg.get("desktop_icons", {}).get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
            ap.error(f"desktop_icons.{key} debe ser un alpha entre 0 y 1")
    for key in ("label_size_px", "label_small_px", "label_large_px"):
        value = cfg.get("desktop_icons", {}).get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 128:
            ap.error(f"desktop_icons.{key} debe estar entre 0 y 128")
    cm = cfg.get("context_menu", {})
    if not isinstance(cm.get("hover_alpha"), (int, float)) or isinstance(cm.get("hover_alpha"), bool) or not 0 <= cm["hover_alpha"] <= 1:
        ap.error("context_menu.hover_alpha debe ser un alpha entre 0 y 1")
    for key in ("radius_menu_px", "radius_item_px"):
        value = cm.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 128:
            ap.error(f"context_menu.{key} debe estar entre 0 y 128")
    try:
        # Project canonical values onto legacy paths for the raw-template
        # baseline; this keeps compatibility auditing independent of mirrors
        # persisted in theme.toml.
        legacy_outputs = render_all(legacy_projection(cfg), canonical=False)
        canonical_baseline = render_all(cfg, canonical=True)
    except (KeyError, ValueError, OSError) as error:
        ap.error(f"no se pudo renderizar para la auditoría: {error}")
    if not audit_compatibility(legacy_outputs, canonical_baseline):
        print("FALLO: equivalencia RGB/alpha legacy/canónica; no se escribió staging.", file=sys.stderr)
        return 1
    render_config = accent_tinted_render_config(cfg)
    if render_config is cfg:
        canonical_outputs = canonical_baseline
    else:
        try:
            canonical_outputs = render_all(render_config, canonical=True)
        except (KeyError, ValueError, OSError) as error:
            ap.error(f"no se pudo renderizar con tinte: {error}")
    try:
        hyprland_output = render_hyprland_theme(render_config)
    except (KeyError, ValueError, OSError) as error:
        ap.error(f"no se pudo renderizar Hyprland: {error}")
    hyprland_signature = hyprland_color_alpha_signature(hyprland_output)
    override_count = len(active_bar_overrides(cfg))
    expected_hyprland_tokens = 8 + override_count + (2 if override_count else 0)
    if len(hyprland_signature) != expected_hyprland_tokens:
        ap.error(
            "la plantilla Hyprland debe renderizar "
            f"{expected_hyprland_tokens} tokens RGB/alpha "
            f"(8 base + overrides y colores de botones), se encontraron "
            f"{len(hyprland_signature)}"
        )
    if args.derive_accent:
        try:
            print_accent_derivation(args.derive_accent, cfg)
        except ValueError as error:
            ap.error(str(error))
        return 0
    if args.derive_background:
        try:
            print_background_derivation(args.derive_background, cfg)
        except ValueError as error:
            ap.error(str(error))
        return 0
    selected = set(COMPONENT_SOURCES[args.only]) if args.only else set(SOURCES)
    hyprland_selected = args.only in (None, "hyprland")
    auxiliary_selected = set(AUXILIARY_SOURCES) if args.only in (None, "waybar") else set()
    auxiliary_results = {}
    if auxiliary_selected:
        auxiliary_results["modules.json"] = render_waybar_modules(cfg)
        auxiliary_results["taskbar-style.conf"] = f"STYLE={cfg['waybar'].get('taskbar_style', 1)}\n"
        position = cfg.get("waybar", {}).get("position", "top")
        popup_location = "top_left" if position == "top" else "bottom_left"
        position_values = {
            "{{WAYBAR_POSITION}}": position,
            "{{POPUP_LOCATION}}": popup_location,
        }
        auxiliary_results["waybar-config.jsonc"] = (TEMPLATES / "waybar-config.jsonc").read_text(encoding="utf-8").replace("{{WAYBAR_POSITION}}", position)
        popup_position = (TEMPLATES / "popup-position.conf").read_text(encoding="utf-8")
        for token, value in position_values.items():
            popup_position = popup_position.replace(token, value)
        popup_values = {
            key: next(line.split("=", 1)[1] for line in popup_position.splitlines()
                      if line.startswith(f"{key}="))
            for key in ("POPUP_LEFT", "POPUP_YOFFSET", "WAYBAR_HEIGHT")
        }
        # Wofi's bottom anchor already resolves against the work area left by
        # Waybar. Do not add WAYBAR_HEIGHT again: only the shared visual
        # clearance belongs in the Wofi yoffset. Keep top output byte-identical.
        clearance = int(cfg.get("waybar", {}).get("popup_clearance_px", 4))
        if clearance < 0:
            raise ValueError("waybar.popup_clearance_px must be non-negative")
        base_margin = clearance
        if position == "bottom":
            popup_position += f"POPUP_WOFI_BASE_MARGIN={base_margin}\n"
        uuctl_template = (TEMPLATES / "uuctl-menu.conf").read_text(encoding="utf-8")
        chrome_match = re.search(r"^menu_chrome_height=(\d+)$", uuctl_template, re.M)
        if not chrome_match:
            raise ValueError("uuctl-menu.conf must define menu_chrome_height")
        uuctl_bottom_extra = int(chrome_match.group(1))
        uuctl_yoffset = (
            str(-(base_margin + uuctl_bottom_extra))
            if position == "bottom" else popup_values["POPUP_YOFFSET"]
        )
        shared_values = {
            **position_values,
            "{{POPUP_LEFT}}": popup_values["POPUP_LEFT"],
            "{{POPUP_YOFFSET}}": uuctl_yoffset,
            "{{POPUP_WOFI_BASE_MARGIN}}": str(base_margin if position == "bottom" else 0),
        }
        auxiliary_results["popup-position.conf"] = popup_position
        rendered = uuctl_template
        if position == "bottom":
            rendered = rendered.replace(
                "# Wofi's exclusive-zone placement keeps yoffset=0 adjacent to the bar.",
                "# Negative yoffset adds a bottom margin above Waybar and its clearance.",
            )
        for token, value in shared_values.items():
            rendered = rendered.replace(token, value)
        auxiliary_results["uuctl-menu.conf"] = rendered
    out.mkdir(parents=True, exist_ok=True)
    results = canonical_outputs
    for name in SOURCES:
        if name not in selected:
            continue
        write_staging_file(out, name, results[name])
    for name, contents in auxiliary_results.items():
        write_staging_file(out, name, contents)
    if hyprland_selected:
        write_staging_file(out, "hyprland-theme.lua", hyprland_output)
    if not args.check:
        print(f"Generado perfil {cfg['profile']['name']} exclusivamente en {out}")
        return 0
    failed = False
    if hyprland_selected:
        tokens = ", ".join(
            f"#{r:02x}{g:02x}{b:02x}/{alpha:.6f}"
            for r, g, b, alpha in hyprland_signature
        )
        print(f"AUDIT OK hyprland-theme.lua: {len(hyprland_signature)} tokens RGB/alpha ({tokens})")
    for name, source in SOURCES.items():
        if name not in selected:
            continue
        generated = results[name]
        if not source.is_file():
            failed = True
            print(f"DIFERENTE (falta destino): {name}")
            continue
        actual = source.read_text(encoding="utf-8")
        if generated == actual:
            if name == "btop.theme":
                print(f"IGUAL: {name} ({len(btop_theme_signature(generated))} tokens por rol)")
            else:
                print(f"IGUAL: {name}")
        else:
            failed = True
            print(f"DIFERENTE: {name}")
            if name == "btop.theme":
                actual_tokens = dict(btop_theme_signature(actual))
                generated_tokens = dict(btop_theme_signature(generated))
                for key in dict.fromkeys((*actual_tokens, *generated_tokens)):
                    old, new = actual_tokens.get(key, "<faltante>"), generated_tokens.get(key, "<faltante>")
                    if old != new:
                        print(f"  theme[{key}]: {old!r} -> {new!r}")
            sys.stdout.writelines(difflib.unified_diff(
                actual.splitlines(keepends=True), generated.splitlines(keepends=True),
                fromfile=str(source), tofile=str(out / name)))
    for name, source in AUXILIARY_SOURCES.items():
        if name not in auxiliary_selected:
            continue
        generated = auxiliary_results[name]
        if not source.is_file():
            failed = True
            print(f"AUX DIFERENTE (falta destino): {name}")
            continue
        actual = source.read_text(encoding="utf-8")
        if generated == actual:
            print(f"AUX IGUAL: {name}")
        else:
            failed = True
            print(f"AUX DIFERENTE: {name}")
            sys.stdout.writelines(difflib.unified_diff(
                actual.splitlines(keepends=True), generated.splitlines(keepends=True),
                fromfile=str(source), tofile=str(out / name)))
    if hyprland_selected:
        if HYPRLAND_SOURCE.is_file() and hyprland_output == HYPRLAND_SOURCE.read_text(encoding="utf-8"):
            print("HYPRLAND IGUAL: theme-generated.lua")
        else:
            failed = True
            print("HYPRLAND DIFERENTE: theme-generated.lua (archivo nuevo o cambio pendiente)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
