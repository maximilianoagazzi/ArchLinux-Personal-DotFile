#!/usr/bin/env python3
"""Canonical color tokens, registered legacy aliases, and dry-run derivations."""
from __future__ import annotations

import colorsys
import copy
import re

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
REFERENCE_ACCENT = "#b4befe"
REFERENCE_BASE = "#1e1e2e"
UI_SURFACE_DEFAULTS = {
    "reference_background": "#211e2a",
    "control_anchor": "#313244",
    "input_anchor": "#45475a",
    "hover_anchor": "#45475a",
    "pressed_anchor": "#585b70",
    "border_anchor": "#45475a",
    "qt_button_anchor": "#313244",
    "qt_light_anchor": "#45475a",
    "qt_midlight_anchor": "#313244",
    "qt_dark_anchor": "#11111b",
    "qt_mid_anchor": "#181825",
    "qt_shadow_anchor": "#11111b",
    "qt_alt_base_anchor": "#1e1e2e",
    "qt_svg_control_anchor": "#313244",
    "qt_svg_input_anchor": "#45475a",
    "qt_svg_hover_anchor": "#585b70",
    "qt_svg_mantle_anchor": "#181825",
    "qt_svg_crust_anchor": "#11111b",
    "qt_svg_border_anchor": "#9399b2",
    "kv_light_anchor": "#585b70",
    "kv_midlight_anchor": "#45475a",
    "kv_mid_anchor": "#313244",
    "qt_disabled_light_anchor": "#313244",
    "kv_button_anchor": "#45475a",
}
SHELL_SURFACE_DEFAULTS = {
    "reference_background": "#211e2e",
    "base_anchor": "#211e2e",
    "waybar_tooltip_anchor": "#1e1e2e",
    "waybar_focus_window_anchor": "#211e2e",
    "apps_tooltip_anchor": "#1e1e2e",
    "surface0_anchor": "#313244",
    "surface1_anchor": "#45475a",
    "surface2_anchor": "#585b70",
    "mantle_anchor": "#181825",
    "crust_anchor": "#11111b",
    "overlay0_anchor": "#6c7086",
    "overlay1_anchor": "#7f849c",
    "overlay2_anchor": "#9399b2",
}

# Legacy names remain accepted by generate.py and `theme get/set`; this registry
# makes the canonical token (or explicitly retained adapter value) authoritative.
LEGACY_ALIASES = {
    **{f"ui.{name}": f"ui.{name}" for name in (
        "palette", "alpha_window", "alpha_terminal", "alpha_hover", "alpha_border",
        "gtk4_blur",
        "alpha_border_strong", "alpha_tooltip", "alpha_input", "radius_panel_px",
        "radius_dunst_px", "border_width_wofi_px", "radius_control_px",
        "radius_wofi_window_px", "radius_apps_panel_px", "radius_apps_input_px",
        "border_width_px", "font", "font_size_base_px", "font_size_apps_px",
        "font_wofi", "font_wofi_size_px", "font_dunst_size_px", "app_background",
        "control_bg", "muted_text", "selection", "selection_text", "hover", "border",
    )},
    "ui.colors.base": "color.base",
    "ui.colors.mantle": "color.mantle",
    "ui.colors.crust": "color.crust",
    "ui.colors.surface0": "color.surface0",
    "ui.colors.surface1": "color.surface1",
    "ui.colors.surface2": "color.surface2",
    "ui.colors.text": "color.text",
    "ui.colors.subtext0": "color.subtext",
    "ui.colors.subtext1": "color.subtext_strong",
    "ui.colors.overlay0": "color.overlay0",
    "ui.colors.overlay1": "color.muted",
    "ui.colors.overlay2": "color.overlay2",
    "ui.colors.red": "semantic.danger",
    "ui.colors.yellow": "semantic.warning",
    "ui.colors.green": "semantic.success",
    **{f"ui.colors.{name}": f"ui.colors.{name}" for name in (
        "rosewater", "flamingo", "pink", "mauve", "maroon", "peach",
        "teal", "sky", "sapphire", "blue",
    )},
    "terminal.magenta": "terminal.ansi_regular5",
    "terminal.bright_magenta": "terminal.ansi_bright5",
    **{f"terminal.{name}": f"terminal.{name}" for name in (
        "palette", "background", "foreground", "cursor", "selection", "selection_text",
        "ansi_follow_accent", "font", "pad", "blur", "ansi_regular0", "ansi_regular1",
        "ansi_regular2", "ansi_regular3", "ansi_regular4", "ansi_regular5",
        "ansi_regular6", "ansi_regular7", "ansi_bright0", "ansi_bright1",
        "ansi_bright2", "ansi_bright3", "ansi_bright4", "ansi_bright5",
        "ansi_bright6", "ansi_bright7",
    )},
    **{f"window_border.{name}": f"window_border.{name}" for name in (
        "active_start", "active_end", "inactive", "active_alpha", "inactive_alpha",
    )},
    **{f"hyprland.{name}": f"hyprland.{name}" for name in (
        "bar_background", "bar_alpha", "bar_alpha_source", "bar_blur", "window_opacity", "bar_overrides", "border_size", "border_angle", "rounding", "rounding_power", "bar_height",
        "bar_part_of_window", "bar_precedence_over_border", "bar_title_enabled",
        "bar_text_size", "bar_text_font", "bar_buttons_alignment", "bar_padding",
        "bar_button_padding", "button_size",
    )},
    "system_dialog.background": "system_dialog.background",
    "system_dialog.text": "system_dialog.text",
    "system_dialog.accent": "color.dialog_accent_anchor",
    "system_dialog.surface": "color.dialog_surface",
    "system_dialog.border": "color.dialog_border_anchor",
    "system_dialog.hover": "color.dialog_hover_anchor",
    **{f"system_dialog.{name}": f"system_dialog.{name}" for name in (
        "polkit_background", "alpha",
        "entry_alpha", "button_alpha", "radius_px", "control_radius_px", "font",
        "font_fallback", "font_size_px",
    )},
    **{f"waybar.{name}": f"waybar.{name}" for name in (
        "border_enabled", "background", "alpha", "status_alpha", "border",
        "border_alpha", "status_border_alpha", "radius_px", "font",
        "hover_alpha", "muted_alpha", "icon_mode", "icon_mono_color",
        "mono_values", "taskbar_style", "position",
    )},
    **{f"power_panel.{name}": f"power_panel.{name}" for name in (
        "background", "alpha", "border", "border_alpha", "radius_px",
        "tooltip_radius_px", "font", "hover", "hover_alpha", "active",
        "active_alpha", "text", "icon_poweroff", "icon_reboot",
        "icon_sleep", "icon_logout", "icon_mode", "icon_mono_color",
    )},
    **{f"desktop_icons.{name}": f"desktop_icons.{name}" for name in (
        "label_size_px", "label_small_px", "label_large_px", "hover_alpha",
        "selected_border_alpha",
    )},
    **{f"context_menu.{name}": f"context_menu.{name}" for name in (
        "hover_alpha", "radius_menu_px", "radius_item_px",
    )},
    **{f"user_panel.{name}": f"user_panel.{name}" for name in (
        "border_alpha", "hover_border_alpha", "active_alpha",
        "active_border_alpha", "separator_alpha", "disabled_alpha",
        "card_border_alpha", "scrollbar_alpha", "scrollbar_hover_alpha",
        "tooltip_border_alpha",
    )},
    **{f"blur.{name}": f"blur.{name}" for name in (
        "blur_enabled", "blur_size", "blur_passes",
    )},
    **{f"btop.{name}": f"btop.{name}" for name in (
        "background", "cpu_box", "mem_box", "net_box", "proc_box", "div_line",
    )},
}


def legacy_projection(config: dict) -> dict:
    """Mirror canonical edits into their old paths for a fair renderer audit."""
    projected = copy.deepcopy(config)
    for legacy, canonical in LEGACY_ALIASES.items():
        if canonical.startswith("compat."):
            continue
        try:
            value = _raw_lookup(config, canonical)
        except KeyError:
            continue
        target = projected
        parts = legacy.split(".")
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value
    return projected


def _raw_lookup(config: dict, dotted: str):
    value = config
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            raise KeyError(dotted)
        value = value[part]
    return value


def lookup(config: dict, dotted: str, canonical: bool = True):
    """Resolve new tokens and legacy aliases; fall back for old profiles."""
    if dotted.startswith("derived.ui_accent."):
        ui = config.get("ui", {})
        accent = ui.get("accent", config.get("color", {}).get("accent", REFERENCE_ACCENT))
        legacy_override = ui.get("colors", {}).get("lavender")
        if isinstance(legacy_override, str) and legacy_override.lower() != "global":
            accent = legacy_override
        values = derive_accent_colors(accent, config)
        role = dotted.removeprefix("derived.ui_accent.")
        if role not in values:
            raise KeyError(dotted)
        return values[role]
    if dotted.startswith("derived.shell_accent."):
        accent = config.get("shell", {}).get(
            "accent", config.get("color", {}).get("accent", REFERENCE_ACCENT)
        )
        values = derive_accent_colors(accent, config)
        role = dotted.removeprefix("derived.shell_accent.")
        if role not in values:
            raise KeyError(dotted)
        return values[role]
    if dotted.startswith("derived.accent."):
        role = dotted.removeprefix("derived.accent.")
        values = derive_accent_colors(config["color"]["accent"], config)
        if role not in values:
            raise KeyError(dotted)
        return values[role]
    if dotted.startswith("derived.background."):
        role = dotted.removeprefix("derived.background.")
        values = derive_background_colors(config["color"]["base"], config)
        if role not in values:
            raise KeyError(dotted)
        return values[role]
    if not canonical:
        return _raw_lookup(config, dotted)
    canonical_path = LEGACY_ALIASES.get(dotted, dotted)
    try:
        return _raw_lookup(config, canonical_path)
    except KeyError:
        if canonical_path != dotted:
            return _raw_lookup(config, dotted)
        # A canonical token can still be read from an un-migrated legacy profile.
        for legacy, target in LEGACY_ALIASES.items():
            if target == dotted:
                try:
                    return _raw_lookup(config, legacy)
                except KeyError:
                    continue
        raise


def validate_schema(config: dict) -> None:
    for section in ("ui", "shell"):
        accent = config.get(section, {}).get(
            "accent", config.get("color", {}).get("accent", REFERENCE_ACCENT)
        )
        if not isinstance(accent, str) or not HEX_COLOR.fullmatch(accent):
            raise ValueError(f"{section}.accent debe ser #RRGGBB")
    if not isinstance(config.get("ui", {}).get("gtk4_blur", True), bool):
        raise ValueError("ui.gtk4_blur debe ser true/false")
    surfaces = config.get("ui", {}).get("surfaces", {})
    if not isinstance(surfaces, dict):
        raise ValueError("ui.surfaces debe ser una tabla")
    for key, default in UI_SURFACE_DEFAULTS.items():
        value = surfaces.get(key, default)
        if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
            raise ValueError(f"ui.surfaces.{key} debe ser #RRGGBB")
    shell_surfaces = config.get("shell", {}).get("surfaces", {})
    if not isinstance(shell_surfaces, dict):
        raise ValueError("shell.surfaces debe ser una tabla")
    for key, default in SHELL_SURFACE_DEFAULTS.items():
        value = shell_surfaces.get(key, default)
        if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
            raise ValueError(f"shell.surfaces.{key} debe ser #RRGGBB")
    shell = config.get("shell", {})
    shell_background = shell.get("background", "#1e1e2e")
    if not isinstance(shell_background, str) or not HEX_COLOR.fullmatch(shell_background):
        raise ValueError("shell.background debe ser #RRGGBB")
    shell_alpha = shell.get("alpha_window", 0.90)
    if (not isinstance(shell_alpha, (int, float)) or isinstance(shell_alpha, bool)
            or not 0 <= shell_alpha <= 1):
        raise ValueError("shell.alpha_window debe estar entre 0 y 1")
    for key, default in (
        ("alpha_input", 0.80),
        ("alpha_hover", 0.80),
        ("alpha_tooltip", 0.98),
    ):
        value = shell.get(key, default)
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not 0 <= value <= 1):
            raise ValueError(f"shell.{key} debe estar entre 0 y 1")
    for key in (
        "radius_panel_px", "radius_control_px", "radius_dunst_px",
        "radius_wofi_window_px", "radius_apps_panel_px", "radius_apps_input_px",
        "font_size_apps_px", "font_size_dunst_px",
    ):
        value = shell.get(key)
        if value is not None and (
            not isinstance(value, (int, float)) or isinstance(value, bool)
            or not 0 <= value <= 128
        ):
            raise ValueError(f"shell.{key} debe estar entre 0 y 128")
    shell_font = shell.get("font")
    if shell_font is not None and (
        not isinstance(shell_font, str) or not shell_font.strip()
    ):
        raise ValueError("shell.font debe ser una cadena no vacía")
    app_background = config.get("ui", {}).get("app_background")
    if not isinstance(app_background, str) or not HEX_COLOR.fullmatch(app_background):
        raise ValueError("ui.app_background debe ser #RRGGBB")
    for key in ("control_bg", "muted_text", "selection", "selection_text", "hover", "border"):
        value = config.get("ui", {}).get(key, "global")
        if not (isinstance(value, str) and (
                value.lower() == "global" or HEX_COLOR.fullmatch(value))):
            raise ValueError(f"ui.{key}: use 'global' o un color #RRGGBB")
    waybar_position = config.get("waybar", {}).get("position", "top")
    if not isinstance(waybar_position, str) or waybar_position not in ("top", "bottom"):
        raise ValueError('waybar.position debe ser "top" o "bottom"')
    for section, keys in {
        "color": ("base", "mantle", "crust", "surface0", "surface1", "surface2",
                  "text", "subtext", "subtext_strong", "muted", "overlay0", "overlay2", "accent",
                  "accent_hover_anchor", "accent_selected_anchor",
                  "background_base_anchor", "background_mantle_anchor", "background_crust_anchor",
                  "background_surface0_anchor", "background_surface1_anchor", "background_surface2_anchor",
                  "background_dialog_anchor", "background_dialog_surface_anchor",
                  "dialog_background", "dialog_text", "dialog_surface", "dialog_accent_anchor",
                  "dialog_border_anchor", "dialog_hover_anchor"),
        "semantic": ("danger", "warning", "success", "dunst_critical", "critical_text"),
        "terminal": (
            "background", "foreground", "cursor", "selection", "selection_text",
            "ansi_regular0", "ansi_regular1", "ansi_regular2", "ansi_regular3",
            "ansi_regular4", "ansi_regular5", "ansi_regular6", "ansi_regular7",
            "ansi_bright0", "ansi_bright1", "ansi_bright2", "ansi_bright3",
            "ansi_bright4", "ansi_bright5", "ansi_bright6", "ansi_bright7",
        ),
    }.items():
        missing = [key for key in keys if key not in config.get(section, {})]
        if missing:
            raise ValueError(f"faltan tokens canónicos [{section}]: {', '.join(missing)}")
        for key in keys:
            value = config[section][key]
            if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
                raise ValueError(f"{section}.{key}: color inválido; se requiere #RRGGBB")
    for key in ("background", "text"):
        value = config.get("system_dialog", {}).get(key)
        if value is not None and value != "global" and (
                not isinstance(value, str) or not HEX_COLOR.fullmatch(value)):
            raise ValueError(f"system_dialog.{key}: use 'global' o un color #RRGGBB")
    polkit_background = config.get("system_dialog", {}).get("polkit_background")
    if polkit_background is not None and not (
            isinstance(polkit_background, str) and (
                polkit_background.lower() == "global"
                or HEX_COLOR.fullmatch(polkit_background))):
        raise ValueError("system_dialog.polkit_background: use 'global' o un color #RRGGBB")
    for key in ("border_size", "border_angle", "rounding", "rounding_power", "bar_height", "bar_text_size", "bar_padding", "bar_button_padding", "button_size"):
        value = config.get("hyprland", {}).get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 128:
            raise ValueError(f"hyprland.{key}: valor fuera del rango 0–128")
    for key in ("bar_blur", "bar_part_of_window", "bar_precedence_over_border", "bar_title_enabled"):
        if key in config.get("hyprland", {}) and not isinstance(config["hyprland"][key], bool):
            raise ValueError(f"hyprland.{key} debe ser true/false")
    for key in ("bar_text_font", "bar_buttons_alignment"):
        if not isinstance(config.get("hyprland", {}).get(key), str) or not config["hyprland"][key].strip():
            raise ValueError(f"hyprland.{key} debe ser una cadena no vacía")
    hyprland = config.get("hyprland", {})
    alpha = hyprland.get("bar_alpha")
    if not isinstance(alpha, (int, float)) or isinstance(alpha, bool) or not 0 <= alpha <= 1:
        raise ValueError("hyprland.bar_alpha debe estar entre 0 y 1")
    resolve_bar_alpha(config, hyprland.get("bar_alpha_source", "bar"))
    if not isinstance(hyprland.get("bar_background"), str):
        raise ValueError("hyprland.bar_background debe ser un color o rol de tema")
    resolve_bar_color(config, hyprland["bar_background"])
    rules = hyprland.get("window_opacity")
    if not isinstance(rules, dict):
        raise ValueError("hyprland.window_opacity debe ser una tabla")
    for name, rule_alpha in rules.items():
        if (not isinstance(name, str) or not name.strip()
                or not isinstance(rule_alpha, (int, float)) or isinstance(rule_alpha, bool)
                or not 0 <= rule_alpha <= 1):
            raise ValueError(f"hyprland.window_opacity.{name}: alpha debe estar entre 0 y 1")
    overrides = hyprland.get("bar_overrides")
    if not isinstance(overrides, dict):
        raise ValueError("hyprland.bar_overrides debe ser una tabla")
    enabled = overrides.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("hyprland.bar_overrides.enabled debe ser true/false")
    seen_classes = {}
    for name, override in overrides.items():
        if name == "enabled":
            continue
        values = bar_override_values(config, name, override)
        previous = seen_classes.get(values["class"])
        if previous is not None:
            raise ValueError(
                f"hyprland.bar_overrides.{name}.class duplica la clase de "
                f"hyprland.bar_overrides.{previous}: {values['class']!r}"
            )
        seen_classes[values["class"]] = name
    border = config.get("window_border", {})
    for key in ("active_start", "active_end", "inactive"):
        try:
            resolve_theme_color(config, border.get(key), f"window_border.{key}")
        except ValueError as error:
            raise ValueError(str(error)) from error
    for key in ("active_alpha", "inactive_alpha"):
        alpha = border.get(key)
        if not isinstance(alpha, str) or not re.fullmatch(r"[0-9a-fA-F]{2}", alpha):
            raise ValueError(f"window_border.{key} debe ser un alpha hexadecimal de dos dígitos")
    if not isinstance(config.get("terminal", {}).get("ansi_follow_accent"), bool):
        raise ValueError("terminal.ansi_follow_accent debe ser true/false")
    if not isinstance(config.get("terminal", {}).get("blur"), bool):
        raise ValueError("terminal.blur debe ser true/false")
    if not isinstance(config.get("terminal", {}).get("font"), str) or not config["terminal"]["font"].strip():
        raise ValueError("terminal.font debe ser una cadena no vacía")
    if not isinstance(config.get("terminal", {}).get("pad"), str) or not config["terminal"]["pad"].strip():
        raise ValueError("terminal.pad debe ser una cadena no vacía")
    btop = config.get("btop", {})
    btop_color_keys = ("cpu_box", "mem_box", "net_box", "proc_box", "div_line")
    btop_keys = ("background", *btop_color_keys)
    missing_btop = [key for key in ("background",) if key not in btop]
    if missing_btop:
        raise ValueError(f"faltan variables [btop]: {', '.join(missing_btop)}")
    unknown_btop = set(btop) - set(btop_keys)
    if unknown_btop:
        raise ValueError(f"variables desconocidas [btop]: {', '.join(sorted(unknown_btop))}")
    for key in btop_keys:
        value = btop.get(key, "global")
        if key == "background" and value == "":
            continue
        if key in btop_color_keys and isinstance(value, str) and value.lower() == "global":
            continue
        if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
            suffix = " o vacío" if key == "background" else " o 'global'" if key in btop_color_keys else ""
            raise ValueError(f"btop.{key}: se requiere #RRGGBB{suffix}")
    for key in ("icon_poweroff", "icon_reboot", "icon_sleep", "icon_logout"):
        value = config.get("power_panel", {}).get(key)
        if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
            raise ValueError(f"power_panel.{key}: se requiere un color #RRGGBB fijo")
    for section in ("waybar", "power_panel"):
        mode = config.get(section, {}).get("icon_mode", "multicolor")
        if not isinstance(mode, str) or mode not in ("multicolor", "mono"):
            raise ValueError(f"{section}.icon_mode debe ser 'multicolor' o 'mono'")
        color = config.get(section, {}).get("icon_mono_color", "#ffffff")
        if not isinstance(color, str) or not HEX_COLOR.fullmatch(color):
            raise ValueError(f"{section}.icon_mono_color debe ser un color #RRGGBB")
    taskbar_style = config.get("waybar", {}).get("taskbar_style", 1)
    if not isinstance(taskbar_style, int) or isinstance(taskbar_style, bool) or taskbar_style not in (1, 2):
        raise ValueError("waybar.taskbar_style debe ser el entero 1 (glifos) o 2 (iconos)")
    mono_values = config.get("waybar", {}).get("mono_values", True)
    if not isinstance(mono_values, bool):
        raise ValueError("waybar.mono_values debe ser true o false")
    if not isinstance(config.get("derived", {}).get("tint_backgrounds", False), bool):
        raise ValueError("derived.tint_backgrounds debe ser true/false")
    tint_strength = config.get("derived", {}).get("tint_strength", 0.08)
    if (not isinstance(tint_strength, (int, float)) or isinstance(tint_strength, bool)
            or not 0.0 <= tint_strength <= 1.0):
        raise ValueError("derived.tint_strength debe estar entre 0.0 y 1.0")
    for section, values in config.get("compat", {}).items():
        if not isinstance(values, dict):
            raise ValueError(f"compat.{section} debe ser una tabla")
        for key, value in values.items():
            if isinstance(value, str) and value.startswith("#") and not HEX_COLOR.fullmatch(value):
                raise ValueError(f"compat.{section}.{key}: color inválido {value!r}")
    for old, new in LEGACY_ALIASES.items():
        try:
            _raw_lookup(config, new)
        except KeyError:
            try:
                _raw_lookup(config, old)
            except KeyError as error:
                raise ValueError(f"alias legacy sin destino: {old} -> {new}") from error


def parse_color(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
        raise ValueError(f"color inválido {value!r}; usá #RRGGBB")
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))


def normalize_color(value: str) -> str:
    return "#" + "".join(f"{channel:02x}" for channel in parse_color(value))


def bar_window_opacity(config: dict, name: str, override: dict) -> float:
    """Find the Hyprland window-opacity rule that also multiplies the bar.

    Hyprland applies a window's ``opacity`` rule to its decorations, including
    the hyprbars title bar. The generator therefore needs the rule's value to
    pre-divide the configured bar alpha.
    """
    rules = config.get("hyprland", {}).get("window_opacity", {})
    if not isinstance(rules, dict):
        return 1.0
    explicit = override.get("opacity_rule")
    if explicit is not None:
        if not isinstance(explicit, str) or explicit not in rules:
            raise ValueError(
                f"hyprland.bar_overrides.{name}.opacity_rule debe ser una clave "
                "de hyprland.window_opacity"
            )
        opacity = rules[explicit]
    else:
        normalized = name.replace("_", "-")
        matches = []
        for rule_name, rule_alpha in rules.items():
            remainder = rule_name.removeprefix("transparency-").removeprefix("kde-")
            if remainder == normalized or remainder.startswith(normalized + "-"):
                matches.append((rule_name, rule_alpha))
        if len(matches) > 1:
            raise ValueError(
                f"hyprland.bar_overrides.{name}: más de una regla de opacidad "
                f"coincide ({', '.join(rule for rule, _ in matches)}); "
                "definí opacity_rule explícitamente"
            )
        if not matches:
            return 1.0
        opacity = matches[0][1]
    if (not isinstance(opacity, (int, float)) or isinstance(opacity, bool)
            or not 0 <= opacity <= 1):
        raise ValueError(f"hyprland.window_opacity de {name}: alpha inválido")
    return float(opacity)


def bar_override_values(config: dict, name: str, override: dict) -> dict:
    """Resolve a per-app RGB bar color, compensating window opacity."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(f"hyprland.bar_overrides: nombre inválido {name!r}")
    if not isinstance(override, dict):
        raise ValueError(f"hyprland.bar_overrides.{name} debe ser una tabla")
    allowed = {"class", "bar_background", "alpha_source"}
    unknown = set(override) - allowed
    if unknown:
        raise ValueError(
            f"hyprland.bar_overrides.{name}: claves desconocidas: "
            f"{', '.join(sorted(unknown))}"
        )
    class_name = override.get("class")
    if not isinstance(class_name, str) or not class_name.strip():
        raise ValueError(f"hyprland.bar_overrides.{name}.class debe ser una clase no vacía")
    if "bar_background" not in override:
        raise ValueError(f"hyprland.bar_overrides.{name}.bar_background es obligatorio")
    background_value = override["bar_background"]
    background = resolve_bar_color(config, background_value)
    alpha_source = override.get("alpha_source", "bar")
    if alpha_source == "terminal" and name != "foot":
        raise ValueError(
            f"hyprland.bar_overrides.{name}.alpha_source='terminal' solo admite foot"
        )
    requested_alpha = resolve_bar_alpha(config, alpha_source)
    window_opacity = bar_window_opacity(config, name, override)
    # Hyprland multiplies this color's alpha by the window opacity, so divide it
    # out here. Without this, Polkit's 0.90 bar over a 0.90 window became 0.81.
    alpha = min(1.0, requested_alpha / window_opacity) if window_opacity > 0 else requested_alpha
    alpha_byte = round(alpha * 255)
    return {
        "class": class_name,
        "background": background,
        "color": f"rgba({background.lstrip('#')}{alpha_byte:02X})",
        "alpha_byte": alpha_byte,
        "alpha": alpha,
        "requested_alpha": requested_alpha,
        "window_opacity": window_opacity,
    }


def active_bar_overrides(config: dict) -> dict:
    """Return configured app colors only while the single enable switch is on."""
    overrides = config.get("hyprland", {}).get("bar_overrides", {})
    if not overrides.get("enabled", False):
        return {}
    return {name: value for name, value in overrides.items() if name != "enabled"}


def resolve_bar_alpha(config: dict, source: str) -> float:
    """Resolve a bar alpha from the configured bar, window, or terminal theme."""
    if source == "bar":
        value = config.get("hyprland", {}).get("bar_alpha")
        label = "hyprland.bar_alpha"
    elif source in {"window", "terminal"}:
        key = "alpha_window" if source == "window" else "alpha_terminal"
        value = config.get("ui", {}).get(key)
        label = f"ui.{key}"
    else:
        raise ValueError(
            f"alpha_source inválido {source!r}; use 'bar', 'window' o 'terminal'"
        )
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or not 0 <= value <= 1):
        raise ValueError(f"{label} debe ser un alpha entre 0 y 1")
    return float(value)


def resolve_bar_color(config: dict, value: str) -> str:
    """Resolve a fixed #RRGGBB or a named theme color reference."""
    if not isinstance(value, str):
        raise ValueError("bar_background debe ser #RRGGBB o una referencia @tema")
    if value.startswith("@"):
        roles = {
            "@app_background": ("ui", "app_background"),
            "@background": ("color", "base"),
            "@base": ("color", "base"),
            "@mantle": ("color", "mantle"),
            "@crust": ("color", "crust"),
            "@surface0": ("color", "surface0"),
            "@surface1": ("color", "surface1"),
            "@surface2": ("color", "surface2"),
            "@accent": ("color", "accent"),
            "@text": ("color", "text"),
            "@subtext": ("color", "subtext"),
            "@muted": ("color", "muted"),
            "@terminal_background": ("terminal", "background"),
            "@terminal_foreground": ("terminal", "foreground"),
            "@danger": ("semantic", "danger"),
            "@warning": ("semantic", "warning"),
            "@success": ("semantic", "success"),
        }
        path = roles.get(value.lower())
        if path is None:
            raise ValueError(
                f"referencia de color {value!r} desconocida; opciones: "
                "@app_background, @background, @mantle, @crust, @surface0, @surface1, "
                "@surface2, @accent, @text, @subtext, @muted, "
                "@terminal_background, @terminal_foreground, @danger, "
                "@warning, @success"
            )
        return normalize_color(config[path[0]][path[1]])
    return normalize_color(value)


def resolve_theme_color(config: dict, value: str, variable: str) -> str:
    """Resolve a border color using the same literal/reference syntax as bars."""
    try:
        return resolve_bar_color(config, value)
    except ValueError as error:
        raise ValueError(f"{variable}: {error}") from error


def bar_override_button_colors(config: dict) -> dict:
    """Choose one global normal-button surface with best worst-case contrast.

    hyprbars 1.0 exposes per-window bar/title colors, but button colors are
    fixed by add_button(). Optimize the shared normal-button fill against all
    configured app bars plus the global bar; choose black/white glyphs for it.
    """
    hyprland = config["hyprland"]
    bars = [resolve_bar_color(config, hyprland["bar_background"])]
    for name, override in active_bar_overrides(config).items():
        bars.append(bar_override_values(config, name, override)["background"])
    best = None
    for channel in range(256):
        candidate = f"#{channel:02x}{channel:02x}{channel:02x}"
        score = min(contrast_ratio(candidate, bar) for bar in bars)
        # On ties, prefer the fill nearest the configured neutral surface.
        distance = sum((a-b)**2 for a, b in zip(
            parse_color(candidate), parse_color(config["color"]["surface0"])))
        value = (score, -distance, candidate)
        if best is None or value > best:
            best = value
    background = best[2]
    white, black = "#ffffff", "#000000"
    foreground = white if contrast_ratio(background, white) >= contrast_ratio(background, black) else black
    return {
        "background": background,
        "foreground": foreground,
        "worst_bar_contrast": best[0],
        "icon_contrast": contrast_ratio(background, foreground),
    }


def _rgb_to_hls(value: str):
    return colorsys.rgb_to_hls(*(channel / 255 for channel in parse_color(value)))


def _hls_to_hex(hue: float, lightness: float, saturation: float) -> str:
    rgb = colorsys.hls_to_rgb(hue % 1.0, max(0, min(1, lightness)), max(0, min(1, saturation)))
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in rgb)


def derive_variant(new_anchor: str, reference_anchor: str, reference_role: str) -> str:
    """Retint only hue; role saturation/lightness preserve calibrated defaults."""
    new_h, _, new_s = _rgb_to_hls(new_anchor)
    ref_h, _, _ = _rgb_to_hls(reference_anchor)
    role_h, role_l, role_s = _rgb_to_hls(reference_role)
    if new_s < 0.025:
        role_s = 0.0
    return _hls_to_hex(new_h + role_h - ref_h, role_l, role_s)


def derive_accent_colors(accent: str, config: dict) -> dict[str, str]:
    accent = normalize_color(accent)
    semantic = config["semantic"]
    # Derived roles are calibrated against the stable original accent, not the
    # mutable profile value (which changes during `theme accent`).
    reference = REFERENCE_ACCENT
    base = config["color"]["base"]
    roles = {
        "hover": config["color"]["accent_hover_anchor"],
        "selected": config["color"]["accent_selected_anchor"],
        "border": reference,
        "dunst_low": "#7f7fff",
        "dunst_normal": "#1745d1",
        "wofi_border": reference,
        "wofi_selected_text": "#cba6f7",
        "apps_hover": config["color"]["surface1"],
        "user_panel_active": reference,
        "dialog_accent": config["color"]["dialog_accent_anchor"],
        "dialog_border": config["color"]["dialog_border_anchor"],
        "dialog_hover": config["color"]["dialog_hover_anchor"],
        "desktop_icon_border": config["ui"]["colors"]["blue"],
        "apps_sapphire": config["ui"]["colors"]["sapphire"],
        "progress": config["ui"]["colors"]["blue"],
        "power_panel_active": config["color"]["surface2"],
        "apps_tooltip_border": REFERENCE_ACCENT,
        "user_panel_warning": config["ui"]["colors"]["peach"],
        # Keep the exact default text RGB while rotating its hue with the accent.
        "workspace_inactive": config["color"]["text"],
        "taskbar_inactive": config["color"]["text"],
    }
    derived = {
        name: derive_variant(accent, REFERENCE_ACCENT, value)
        for name, value in roles.items()
    }
    derived["accent"] = accent
    derived["critical_danger"] = semantic["danger"]
    derived["dunst_critical"] = semantic["dunst_critical"]
    derived["user_panel_success"] = semantic["success"]
    derived["text"] = config["color"]["text"]
    derived["base"] = base
    return derived


def derive_background_colors(background: str, config: dict) -> dict[str, str]:
    background = normalize_color(background)
    ref_h, _, ref_s = _rgb_to_hls(config["color"]["background_base_anchor"])
    new_h, _, new_s = _rgb_to_hls(background)
    targets = {
        "mantle": config["color"]["background_mantle_anchor"],
        "crust": config["color"]["background_crust_anchor"],
        "surface0": config["color"]["background_surface0_anchor"],
        "surface1": config["color"]["background_surface1_anchor"],
        "surface2": config["color"]["background_surface2_anchor"],
        "dialog_background": config["color"]["background_dialog_anchor"],
        "dialog_surface": config["color"]["background_dialog_surface_anchor"],
        "dialog_border": config["color"]["dialog_border_anchor"],
        "dialog_hover": config["color"]["dialog_hover_anchor"],
    }
    neutral_input = new_s < 0.025
    result = {"base": background}
    for role, target in targets.items():
        role_h, role_l, role_s = _rgb_to_hls(target)
        saturation = 0.0 if neutral_input else role_s
        result[role] = _hls_to_hex(new_h + role_h - ref_h, role_l, saturation)
    return result


def relative_luminance(color: str) -> float:
    channels = [channel / 255 for channel in parse_color(color)]
    linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
              for channel in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: str, second: str) -> float:
    light, dark = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def suggest_contrasting_accent(accent: str, base: str) -> tuple[str, float] | None:
    """Return the closest endpoint-directed adjustment meeting 3:1.

    Search the two straight RGB paths from the requested accent to black/white;
    binary-search each path's first passing point, then choose the smaller RGB
    change. The suggestion is informational and is never applied.
    """
    accent = normalize_color(accent)
    base = normalize_color(base)
    current_ratio = contrast_ratio(accent, base)
    if current_ratio >= 3.0:
        return None
    source = parse_color(accent)
    choices = []
    for endpoint in ((0, 0, 0), (255, 255, 255)):
        lo, hi = 0.0, 1.0
        for _ in range(32):
            mid = (lo + hi) / 2
            candidate = "#" + "".join(
                f"{round(a + (b - a) * mid):02x}" for a, b in zip(source, endpoint)
            )
            if contrast_ratio(candidate, base) >= 3.0:
                hi = mid
            else:
                lo = mid
        candidate = "#" + "".join(
            f"{round(a + (b - a) * hi):02x}" for a, b in zip(source, endpoint)
        )
        distance = sum((a - b) ** 2 for a, b in zip(source, parse_color(candidate)))
        choices.append((distance, candidate, contrast_ratio(candidate, base)))
    _, color, ratio = min(choices)
    return color, ratio


def schema_conflicts(config: dict) -> list[tuple[str, str, object, object]]:
    """Report stale legacy mirrors where a canonical color is authoritative."""
    # Kept as adapters for templates/components not migrated in this step.
    exempt_legacy = {f"ui.colors.{name}" for name in (
        "base", "mantle", "crust", "surface0", "surface1", "surface2",
        "text", "subtext0", "subtext1", "overlay0", "overlay1", "overlay2",
        "lavender", "red", "yellow", "green", "rosewater", "flamingo",
        "pink", "mauve", "maroon", "peach", "teal", "sky", "sapphire", "blue",
    )}
    result = []
    for legacy, canonical in LEGACY_ALIASES.items():
        if legacy in exempt_legacy:
            continue
        if not canonical.startswith(("color.", "semantic.")):
            continue
        try:
            old_value = _raw_lookup(config, legacy)
            canonical_value = _raw_lookup(config, canonical)
        except KeyError:
            continue
        if old_value != canonical_value:
            result.append((legacy, canonical, old_value, canonical_value))
    return result
