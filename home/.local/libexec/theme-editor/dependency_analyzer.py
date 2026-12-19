#!/usr/bin/python3
"""Read-only dependency analysis for the active theme renderer.

This module only reads theme.toml, generate.py, its templates, and the schema.
Rendering probes call the renderer's in-memory functions; no staging or active
files are written.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
import sys
import tomllib
from pathlib import Path


HOME = Path.home()
THEME_DIR = HOME / ".config/theme"
CONFIG_PATH = THEME_DIR / "theme.toml"
GENERATOR_PATH = THEME_DIR / "generate.py"
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
HEX_ALPHA_RE = re.compile(r"^[0-9a-fA-F]{2}$")
PATH_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z_][A-Za-z0-9_-]*)+")
TOKEN_RE = re.compile(r"\{\{(.*?)\}\}")


def load_generator():
    """Load generator definitions/functions without invoking its CLI."""
    sys.path.insert(0, str(THEME_DIR))
    spec = importlib.util.spec_from_file_location(
        "theme_editor_readonly_generate", GENERATOR_PATH
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"no se pudo cargar {GENERATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def flatten(config, prefix=""):
    for key, value in config.items():
        dotted = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            yield from flatten(value, dotted)
        else:
            yield dotted, value


def at(config, dotted):
    value = config
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            raise KeyError(dotted)
        value = value[part]
    return value


def put(config, dotted, value):
    target = config
    parts = dotted.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value


def template_reference_paths(expression):
    """Find dotted references anywhere inside a token, fallback, or macro."""
    return PATH_RE.findall(expression)


def direct_template_references(config, generator):
    """Map literal template paths to components, expanding table references."""
    leaf_keys = [key for key, _ in flatten(config)]
    direct = {key: set() for key in leaf_keys}
    artifact_components = {}
    for component, outputs in generator.COMPONENT_SOURCES.items():
        for output in outputs:
            artifact_components.setdefault(output, set()).add(component)
    artifact_components.setdefault("hyprland-theme.lua", set()).add("hyprland")
    for output in generator.AUXILIARY_SOURCES:
        artifact_components.setdefault(output, set()).add("waybar")

    for output, components in artifact_components.items():
        if output == "hyprland-theme.lua":
            template_name = "hyprland-theme.lua"
        else:
            template_name = generator.TEMPLATE_ALIASES.get(output, output)
        template_path = generator.TEMPLATES / template_name
        if not template_path.is_file():
            continue
        source = template_path.read_text(encoding="utf-8", errors="replace")
        for expression in TOKEN_RE.findall(source):
            for reference in template_reference_paths(expression):
                if reference.startswith(("derived.", "compat.")):
                    continue
                for leaf in leaf_keys:
                    if leaf == reference or leaf.startswith(reference + "."):
                        direct[leaf].update(components)

    # These outputs are composed by Python rather than {{...}} template tokens.
    for key in (
        "waybar.position", "waybar.taskbar_style", "waybar.icon_mode",
        "waybar.icon_mono_color", "waybar.mono_values", "waybar.border_enabled",
        "waybar.border_alpha", "waybar.status_border_alpha",
        "waybar.popup_clearance_px", "power_panel.icon_mode",
        "power_panel.icon_mono_color",
    ):
        if key in direct:
            if key == "waybar.position":
                # The shared popup geometry is consumed by both GTK panels.
                direct[key].update({"waybar", "power_panel", "user-panel"})
            else:
                direct[key].add(
                    "power_panel" if key.startswith("power_panel.") else "waybar"
                )
    # Python-side renderer dependencies that are not represented by template
    # token paths. Some are conditional on the current profile.
    if "terminal.ansi_follow_accent" in direct:
        direct["terminal.ansi_follow_accent"].add("foot")
    if "derived.tint_strength" in direct:
        direct["derived.tint_strength"].update({
            "foot", "btop", "dunst", "wofi-style", "wofi-apps",
            "wofi-context-menu", "waybar", "power_panel", "user-panel",
            "desktop-icons", "wlogout", "system-dialogs", "hyprland",
        })

    # The qt:role macro is a special token, not a dotted TOML path.
    for key in ("qt.style", "qt.icon_theme", "qt.standard_dialogs", "qt.fixed_font"):
        if key in direct:
            direct[key].add("qt")
    return direct


def render_waybar_aux_in_memory(config, generator):
    """Mirror generate.py's auxiliary render branch without filesystem writes."""
    result = {
        "modules.json": generator.render_waybar_modules(config),
        "taskbar-style.conf": f"STYLE={config['waybar'].get('taskbar_style', 1)}\n",
    }
    position = config.get("waybar", {}).get("position", "top")
    popup_location = "top_left" if position == "top" else "bottom_left"
    position_values = {
        "{{WAYBAR_POSITION}}": position,
        "{{POPUP_LOCATION}}": popup_location,
    }
    waybar_config = (
        generator.TEMPLATES / "waybar-config.jsonc"
    ).read_text(encoding="utf-8")
    result["waybar-config.jsonc"] = waybar_config.replace(
        "{{WAYBAR_POSITION}}", position
    )

    popup_position = (
        generator.TEMPLATES / "popup-position.conf"
    ).read_text(encoding="utf-8")
    for token, value in position_values.items():
        popup_position = popup_position.replace(token, value)
    popup_values = {
        key: next(
            line.split("=", 1)[1]
            for line in popup_position.splitlines()
            if line.startswith(f"{key}=")
        )
        for key in ("POPUP_LEFT", "POPUP_YOFFSET", "WAYBAR_HEIGHT")
    }
    clearance = int(config.get("waybar", {}).get("popup_clearance_px", 4))
    if clearance < 0:
        raise ValueError("waybar.popup_clearance_px must ser no negativo")
    base_margin = clearance
    if position == "bottom":
        popup_position += f"POPUP_WOFI_BASE_MARGIN={base_margin}\n"

    uuctl_template = (
        generator.TEMPLATES / "uuctl-menu.conf"
    ).read_text(encoding="utf-8")
    chrome_match = re.search(
        r"^menu_chrome_height=(\d+)$", uuctl_template, re.M
    )
    if not chrome_match:
        raise ValueError("uuctl-menu.conf debe definir menu_chrome_height")
    bottom_extra = int(chrome_match.group(1))
    yoffset = (
        str(-(base_margin + bottom_extra))
        if position == "bottom"
        else popup_values["POPUP_YOFFSET"]
    )
    replacements = {
        **position_values,
        "{{POPUP_LEFT}}": popup_values["POPUP_LEFT"],
        "{{POPUP_YOFFSET}}": yoffset,
        "{{POPUP_WOFI_BASE_MARGIN}}": str(base_margin if position == "bottom" else 0),
    }
    result["popup-position.conf"] = popup_position
    if position == "bottom":
        uuctl_template = uuctl_template.replace(
            "# Wofi's exclusive-zone placement keeps yoffset=0 adjacent to the bar.",
            "# Negative yoffset adds a bottom margin above Waybar and its clearance.",
        )
    for token, value in replacements.items():
        uuctl_template = uuctl_template.replace(token, value)
    result["uuctl-menu.conf"] = uuctl_template
    return result


def render_components(config, generator):
    """Return component outputs as strings; never call write_staging_file."""
    render_config = generator.accent_tinted_render_config(config)
    source_outputs = generator.render_all(render_config, canonical=True)
    components = {}
    for component, names in generator.COMPONENT_SOURCES.items():
        outputs = {name: source_outputs[name] for name in names}
        if component == "hyprland":
            outputs["hyprland-theme.lua"] = generator.render_hyprland_theme(
                render_config
            )
        if component == "waybar":
            outputs.update(render_waybar_aux_in_memory(config, generator))
        components[component] = outputs
    return components


def perturb_value(key, value):
    """Choose a small alternate value so the renderer can be compared in memory."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        candidate = 0.37
        return candidate if value != candidate else 0.63
    if not isinstance(value, str):
        raise TypeError(f"no hay perturbación de prueba para {key}: {value!r}")
    if COLOR_RE.fullmatch(value):
        return "#010203" if value.lower() != "#010203" else "#030201"
    if HEX_ALPHA_RE.fullmatch(value):
        return "dd" if value.lower() != "dd" else "cc"
    if value == "global":
        if key.endswith("alpha"):
            return 0.37
        if key.endswith("radius_px"):
            return 7
        return "#010203"
    if key == "waybar.position":
        return "bottom" if value == "top" else "top"
    if key.endswith("bar_background") and value.startswith("@"):
        return "@base" if value.lower() != "@base" else "@surface0"
    if key.endswith("alpha_source"):
        return "bar" if value != "bar" else "window"
    if key.endswith(".class"):
        return value + "x"
    if key.endswith("icon_mode"):
        return "mono" if value != "mono" else "multicolor"
    if key == "qt.style":
        return "Fusion" if value != "Fusion" else "kvantum"
    if key == "waybar.taskbar_style":
        return 2 if value != 2 else 1
    if key == "waybar.position":
        return "bottom" if value == "top" else "top"
    if value.startswith("@"):
        return "@base" if value.lower() != "@base" else "#010203"
    return value + "-probe"


def conditional_probe(key, config):
    """Return renderer context for dependencies gated by another setting."""
    candidate = copy.deepcopy(config)
    if key == "derived.tint_strength":
        candidate["derived"]["tint_backgrounds"] = True
    elif key == "terminal.ansi_follow_accent":
        candidate["color"]["accent"] = "#7654dc"
    elif key == "waybar.popup_clearance_px":
        candidate["waybar"]["position"] = "bottom"
    elif key in {"waybar.icon_mono_color", "waybar.mono_values"}:
        candidate["waybar"]["icon_mode"] = "mono"
    elif key in {"waybar.border_alpha", "waybar.status_border_alpha"}:
        candidate["waybar"]["border_enabled"] = True
    elif key == "power_panel.icon_mono_color":
        candidate["power_panel"]["icon_mode"] = "mono"
    elif key == "hyprland.bar_overrides.polkit.alpha_source":
        candidate["hyprland"]["bar_alpha"] = 0.5
    else:
        return None
    return candidate


def analyze(config_path=CONFIG_PATH):
    """Build direct/derived/inert map and verify it by in-memory render diffs."""
    config_path = Path(config_path)
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    generator = load_generator()
    direct = direct_template_references(config, generator)
    before = render_components(config, generator)
    details = {}

    for key, value in flatten(config):
        changed_config = copy.deepcopy(config)
        try:
            put(changed_config, key, perturb_value(key, value))
            after = render_components(changed_config, generator)
            changed_components = {
                component
                for component in before
                if before[component] != after[component]
            }
            conditional_components = set()
            context = conditional_probe(key, config)
            if context is not None:
                conditional_before = render_components(context, generator)
                conditional_after_config = copy.deepcopy(context)
                put(
                    conditional_after_config,
                    key,
                    perturb_value(key, at(context, key)),
                )
                conditional_after = render_components(
                    conditional_after_config, generator
                )
                conditional_components = {
                    component
                    for component in conditional_before
                    if conditional_before[component] != conditional_after[component]
                }
            render_components_changed = sorted(changed_components)
            # Keep conditional Python renderer inputs in the dependency map
            # even when this particular profile currently masks their effect.
            predicted = set(direct[key]) | changed_components | conditional_components
            if conditional_components and not changed_components:
                kind = "derivada/condicional"
            elif direct[key] and changed_components:
                kind = "directa"
            elif changed_components:
                kind = "derivada/especial"
            elif direct[key]:
                kind = "referenciada; sin diferencia observable"
            else:
                kind = "solo validada/no consumida en el perfil actual"
            details[key] = {
                "type": type(value).__name__,
                "value": value,
                "kind": kind,
                "direct_components": sorted(direct[key]),
                "render_changed_components": render_components_changed,
                "conditional_components": sorted(conditional_components),
                "components": sorted(predicted),
            }
        except Exception as error:
            details[key] = {
                "type": type(value).__name__,
                "value": value,
                "kind": "no verificada: perturbación/render falló",
                "direct_components": sorted(direct[key]),
                "render_changed_components": [],
                "conditional_components": [],
                "components": sorted(direct[key]),
                "probe_error": str(error),
            }

    return details


def verify_samples(details, config_path=CONFIG_PATH):
    expected = {
        "ui.app_background": ["gtk", "hyprland", "qt", "system-dialogs"],
        "ui.alpha_window": ["gtk", "hyprland", "qt", "system-dialogs"],
        "ui.surfaces.reference_background": ["gtk", "qt"],
        "ui.surfaces.control_anchor": ["gtk"],
        "ui.surfaces.input_anchor": ["gtk"],
        "ui.surfaces.hover_anchor": ["gtk"],
        "ui.surfaces.pressed_anchor": ["gtk"],
        "ui.surfaces.border_anchor": ["gtk"],
        "shell.background": [
            "desktop-icons", "dunst", "power_panel", "user-panel",
            "waybar", "wlogout", "wofi-apps", "wofi-context-menu", "wofi-style",
        ],
        "shell.alpha_window": [
            "desktop-icons", "dunst", "power_panel", "user-panel",
            "waybar", "wlogout", "wofi-apps", "wofi-context-menu", "wofi-style",
        ],
        "shell.alpha_input": ["wofi-apps"],
        "shell.alpha_hover": [
            "power_panel", "user-panel", "wlogout", "wofi-apps", "wofi-style",
        ],
        "shell.alpha_tooltip": ["user-panel", "waybar", "wofi-apps"],
        "ui.alpha_input": ["system-dialogs"],
        "ui.alpha_hover": ["system-dialogs"],
        "ui.alpha_tooltip": [],
        "waybar.position": ["power_panel", "user-panel", "waybar"],
        "terminal.background": ["foot", "hyprland"],
    }
    results = {}
    errors = []
    for key, wanted in expected.items():
        actual = details.get(key, {}).get("components", [])
        results[key] = {"expected": wanted, "actual": actual, "pass": actual == wanted}
        if actual != wanted:
            errors.append(f"{key}: esperado {wanted}, obtenido {actual}")
    return results, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=CONFIG_PATH,
        help="TOML de entrada para análisis; solo se lee",
    )
    parser.add_argument("--json", action="store_true", help="imprime el mapa completo en JSON")
    parser.add_argument("--verify", action="store_true", help="verifica los cuatro casos requeridos")
    args = parser.parse_args()
    details = analyze(args.config)
    if args.json:
        print(json.dumps(details, ensure_ascii=False, indent=2, default=str))
        return 0
    probes, failures = verify_samples(details, args.config)
    for key, result in probes.items():
        print(
            f"{key}: {'OK' if result['pass'] else 'FALLO'} — "
            f"{', '.join(result['actual']) or '(sin consumidores)'}"
        )
    counts = {}
    for entry in details.values():
        counts[entry["kind"]] = counts.get(entry["kind"], 0) + 1
    print(f"Claves analizadas: {len(details)}")
    print("Clasificación: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    if failures:
        print("Desajustes:\n" + "\n".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
