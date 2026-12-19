"""Generated component map consumed by the theme editor."""

import json
from pathlib import Path


_DATA_PATH = Path(__file__).with_name("dependency-map.json")
DEPENDENCY_DATA = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
DEPENDENCIES = {
    key: tuple(entry["components"])
    for key, entry in DEPENDENCY_DATA.items()
}
CONSOLE_COMPONENTS = frozenset({"foot", "btop"})
CONSOLE_EXTRA_KEYS = frozenset({"ui.alpha_terminal"})
COMPONENT_NOTICES = {
    "hyprland": "Ejecutar hyprctl reload y comprobar hyprctl configerrors.",
    "waybar": "Waybar recarga con SIGUSR2; comprobar que siga operativo.",
    "dunst": "Solicitar dunstctl reload; un fallo puede ser solo un aviso.",
    "power_panel": "El CLI reinicia el panel de energía.",
    "user-panel": "El CLI reinicia el panel de usuario.",
    "desktop-icons": "El CSS instalado se recoge mediante GFileMonitor.",
    "qt": "Las aplicaciones Qt abiertas pueden necesitar reapertura.",
    "system-dialogs": "El agente Polkit puede necesitar reiniciarse/releer su paleta.",
    "gtk": "Las aplicaciones GTK abiertas pueden necesitar reapertura.",
    "foot": "Solo bajo confirmación explícita; foot abierto conserva su configuración.",
    "btop": "Solo bajo confirmación explícita; tendrá efecto al próximo inicio.",
    "wofi-style": "Se recoge al abrir el próximo menú Wofi.",
    "wofi-apps": "Se recoge al abrir la próxima grilla de aplicaciones.",
    "wofi-context-menu": "Se recoge al abrir el próximo menú contextual.",
    "wlogout": "No hay recarga explícita documentada; cerrar/reabrir si está abierto.",
}


def components_for_key(key, confirm_console=False):
    """Return safe targets; foot/btop require a console-key confirmation."""
    if key not in DEPENDENCIES:
        raise KeyError(f"clave sin mapa de dependencias: {key}")
    components = set(DEPENDENCIES[key])
    console = components & CONSOLE_COMPONENTS
    is_console_key = (
        key.startswith(("terminal.", "btop."))
        or key in CONSOLE_EXTRA_KEYS
    )
    if console and is_console_key and not confirm_console:
        raise PermissionError(
            f"{key} requiere confirmación explícita antes de aplicar "
            f"{', '.join(sorted(console))}"
        )
    if not is_console_key:
        components.difference_update(CONSOLE_COMPONENTS)
    return tuple(sorted(components))
