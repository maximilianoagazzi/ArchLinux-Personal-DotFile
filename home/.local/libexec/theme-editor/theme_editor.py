#!/usr/bin/python3
"""GTK3 data-driven theme editor."""

from __future__ import annotations

import re
import sys
import threading
import tomllib
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from controls import (
    CONSOLE_CONTROL_KEYS, CONSOLE_CONTROLS, CONTROLS, WINDOW_CONTROL_KEYS,
)
from dependency_map import COMPONENT_NOTICES, CONSOLE_COMPONENTS, DEPENDENCIES
from editor_core import contrast_ratio, update_theme

from gi.repository import Gdk, GLib, Gtk  # noqa: E402


HOME = Path.home()
CONFIG = HOME / ".config/theme/theme.toml"
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
WINDOW_SECTIONS = {"Bordes", "Desenfoque", "Barras de título"}
CONSOLE_SECTIONS = {
    "Colores de Foot", "Paleta de 16 colores", "Tipografía y espacio",
    "Desenfoque de Foot", "btop",
}
SECTION_DESCRIPTIONS = {
    "Bordes": "Bordes y esquinas globales de las ventanas administradas por Hyprland.",
    "Desenfoque": "Blur de decoración de ventanas; el interruptor global también afecta terminales.",
    "Barras de título": (
        "Barras de título de Hyprbars, no la barra del escritorio. "
        "El fondo y la transparencia siguen a ui.app_background y ui.alpha_window "
        "del grupo Aplicaciones de sistema."
    ),
    "Colores de Foot": (
        "Colores de Foot. Selección y texto seleccionado también sirven "
        "como fallback de selección Qt."
    ),
    "Paleta de 16 colores": (
        "Colores ANSI de referencia compartidos por Foot y btop; azul y "
        "magenta pueden derivarse del acento para Foot."
    ),
    "Tipografía y espacio": "Fuente y padding de Foot.",
    "Desenfoque de Foot": (
        "El blur de Foot solo se activa si terminal.blur y blur.blur_enabled "
        "están ambos activos."
    ),
    "btop": (
        "Fondo y colores de contorno/divisores propios de btop. Los cinco colores "
        "pueden heredar su valor de referencia; los gráficos y textos conservan "
        "sus claves independientes."
    ),
}


def read_values():
    config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    result = {}
    shell_legacy_defaults = {
        "shell.radius_panel_px": "ui.radius_panel_px",
        "shell.radius_dunst_px": "ui.radius_dunst_px",
        "shell.radius_control_px": "ui.radius_control_px",
        "shell.radius_wofi_window_px": "ui.radius_wofi_window_px",
        "shell.radius_apps_panel_px": "ui.radius_apps_panel_px",
        "shell.radius_apps_input_px": "ui.radius_apps_input_px",
        "shell.font": "ui.font",
        "shell.font_size_apps_px": "ui.font_size_apps_px",
        "shell.font_size_dunst_px": "ui.font_dunst_size_px",
    }
    for control in CONTROLS:
        if not DEPENDENCIES.get(control.key):
            continue
        if control.key in shell_legacy_defaults:
            section, key = control.key.split(".", 1)
            if key not in config.get(section, {}):
                legacy_section, legacy_key = shell_legacy_defaults[
                    control.key
                ].split(".", 1)
                value = config[legacy_section][legacy_key]
                result[control.key] = value
                continue
        if control.key in {"ui.accent", "shell.accent"}:
            value = config.get(control.key.split(".", 1)[0], {}).get(
                "accent", config.get("color", {}).get("accent", "#b4befe")
            )
            result[control.key] = value.lower()
            continue
        value = config
        for part in control.key.split("."):
            value = value[part]
        if (
            control.allow_global
            and isinstance(value, str)
            and value.lower() == "global"
        ):
            value = "global"
        elif control.type in {"color", "optional_color"} and isinstance(value, str):
            value = value.lower()
        elif control.type == "hex_alpha" and isinstance(value, str):
            value = value.lower()
        # Some profiles store this size as a decimal; the editor exposes it as
        # an integer and rounds only its displayed/current value.
        if (
            control.type == "integer"
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
        ):
            value = round(value)
        if not control.validate(value):
            raise ValueError(f"{control.key}: valor activo incompatible: {value!r}")
        result[control.key] = value
    return result


def rgba_from_hex(value):
    rgba = Gdk.RGBA()
    rgba.parse(value)
    return rgba


class ThemeEditor(Gtk.Window):
    def __init__(self):
        super().__init__(title="Apariencia")
        self.set_border_width(20)
        self.set_resizable(False)
        self.set_default_size(680, 760)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.exit_status = 0
        self.connect("delete-event", self.on_cancel)
        self.connect("destroy", self.on_destroy)
        self.busy = False
        theme_config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        self.shell_foreground = theme_config.get("color", {}).get(
            "text", "#cdd6f4"
        )
        self.initial = read_values()
        self.current = dict(self.initial)
        self.controls = tuple(
            control for control in CONTROLS if DEPENDENCIES.get(control.key)
        )
        self.rows = {}
        self.syncing = set()

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.add(outer)
        heading = Gtk.Label()
        heading.set_markup("<big><b>Apariencia</b></big>")
        heading.set_xalign(0)
        outer.pack_start(heading, False, False, 0)

        navigation = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12
        )
        navigation.set_vexpand(True)
        outer.pack_start(navigation, True, True, 0)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        sidebar = Gtk.StackSidebar()
        sidebar.set_stack(self.stack)
        sidebar.set_size_request(180, -1)
        navigation.pack_start(sidebar, False, False, 0)
        navigation.pack_start(self.stack, True, True, 0)

        app_controls = tuple(
            control for control in self.controls
            if not control.key.startswith(("shell.", "waybar."))
            and control.section not in WINDOW_SECTIONS | CONSOLE_SECTIONS
        )
        shell_controls = tuple(
            control for control in self.controls
            if control.key.startswith(("shell.", "waybar."))
        )
        window_controls = tuple(
            control for control in self.controls
            if control.section in WINDOW_SECTIONS
        )
        console_controls = tuple(
            control for control in self.controls
            if control.section in CONSOLE_SECTIONS
        )
        self.stack.add_titled(
            self.build_controls_page(app_controls),
            "system-applications", "Aplicaciones de sistema",
        )
        self.stack.add_titled(
            self.build_controls_page(shell_controls), "shell", "Shell",
        )
        self.stack.add_titled(
            self.build_controls_page(window_controls), "ventanas", "Ventanas",
        )
        self.stack.add_titled(
            self.build_controls_page(console_controls), "consola", "Consola",
        )

        self.contrast_notice = Gtk.Label()
        self.contrast_notice.set_xalign(0)
        self.contrast_notice.set_line_wrap(True)
        self.contrast_notice.set_max_width_chars(76)

        self.result_bar = Gtk.InfoBar()
        self.result_bar.set_message_type(Gtk.MessageType.INFO)
        result_content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=3
        )
        self.status = Gtk.Label(
            label="Los cambios quedan pendientes hasta Aplicar."
        )
        self.status.set_xalign(0)
        self.status.set_line_wrap(True)
        self.status.set_max_width_chars(76)
        self.status.set_lines(4)
        result_content.pack_start(self.status, True, True, 0)
        result_content.pack_start(self.contrast_notice, False, False, 0)
        self.result_bar.get_content_area().pack_start(result_content, True, True, 0)
        outer.pack_start(self.result_bar, False, False, 0)

        self.details = Gtk.Expander(label="Ver detalles")
        self.details_scroll = Gtk.ScrolledWindow()
        self.details_scroll.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        self.details_scroll.set_min_content_height(80)
        self.details_scroll.set_max_content_height(180)
        self.details_scroll.set_propagate_natural_height(False)
        self.details_text = Gtk.TextView()
        self.details_text.set_editable(False)
        self.details_text.set_cursor_visible(True)
        self.details_text.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.details_buffer = self.details_text.get_buffer()
        self.details_scroll.add(self.details_text)
        self.details.add(self.details_scroll)
        self.details.set_visible(False)
        self.details.set_no_show_all(True)
        outer.pack_start(self.details, False, False, 0)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buttons.set_halign(Gtk.Align.END)
        outer.pack_start(buttons, False, False, 0)
        self.restore_button = Gtk.Button(label="Restaurar valor inicial")
        self.restore_button.connect("clicked", self.on_restore_initial)
        buttons.pack_start(self.restore_button, False, False, 0)
        cancel = Gtk.Button(label="Cancelar")
        cancel.connect("clicked", self.on_cancel)
        buttons.pack_start(cancel, False, False, 0)
        self.apply_button = Gtk.Button(label="Aplicar")
        self.apply_button.connect("clicked", self.on_apply, False)
        buttons.pack_start(self.apply_button, False, False, 0)
        self.save_button = Gtk.Button(label="Guardar y cerrar")
        self.save_button.get_style_context().add_class("suggested-action")
        self.save_button.connect("clicked", self.on_apply, True)
        buttons.pack_start(self.save_button, False, False, 0)
        self.refresh_state()

    def build_controls_page(self, controls):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=14
        )
        scroll.add(container)
        by_section = {}
        for control in controls:
            by_section.setdefault(control.section, []).append(control)
        for section_name, section_controls in by_section.items():
            frame = Gtk.Frame(label=section_name)
            frame.set_shadow_type(Gtk.ShadowType.NONE)
            section_content = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, spacing=11
            )
            section_content.set_margin_top(8)
            section_content.set_margin_bottom(8)
            section_content.set_margin_start(12)
            section_content.set_margin_end(12)
            frame.add(section_content)
            container.pack_start(frame, False, False, 0)
            section_description = SECTION_DESCRIPTIONS.get(section_name)
            if section_description:
                section_label = Gtk.Label(label=section_description)
                section_label.set_xalign(0)
                section_label.set_line_wrap(True)
                section_label.set_max_width_chars(68)
                section_label.get_style_context().add_class("dim-label")
                section_content.pack_start(
                    section_label, False, False, 0
                )
            for control in section_controls:
                self.build_control(section_content, control)
        return scroll

    def build_control(self, parent, control):
        block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        parent.pack_start(block, False, False, 0)
        title = Gtk.Label()
        title_text = control.title
        if control.advanced:
            title_text += " · Avanzado"
        title.set_markup(f"<b>{GLib.markup_escape_text(title_text)}</b>")
        title.set_xalign(0)
        block.pack_start(title, False, False, 0)
        technical_key = Gtk.Label(label=control.key)
        technical_key.set_xalign(0)
        technical_key.get_style_context().add_class("dim-label")
        technical_key.set_tooltip_text("Clave técnica en theme.toml")
        block.pack_start(technical_key, False, False, 0)
        description = Gtk.Label(label=control.description)
        description.set_xalign(0)
        description.set_line_wrap(True)
        description.set_max_width_chars(68)
        block.pack_start(description, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        block.pack_start(row, False, False, 0)
        value = self.current[control.key]
        inherited = (
            control.allow_global
            and isinstance(value, str)
            and value.lower() == "global"
        )
        record = {
            "control": control, "row": row, "inherit": None,
            "technical_key": technical_key,
        }
        if control.type in {"color", "optional_color"}:
            color_value = (
                "#ffffff" if inherited else
                value or self.current.get("terminal.background", "#ffffff")
            )
            color_button = Gtk.ColorButton.new_with_rgba(rgba_from_hex(color_value))
            color_button.set_title("Elegir color")
            color_button.connect("color-set", self.on_color_chosen, control.key)
            row.pack_start(color_button, False, False, 0)
            entry = Gtk.Entry()
            entry.set_width_chars(10)
            entry.set_max_length(7)
            entry.set_placeholder_text("#RRGGBB")
            entry.set_text(
                "" if control.type == "optional_color" and not value
                else color_value
            )
            entry.connect("changed", self.on_color_entry, control.key)
            row.pack_start(entry, False, False, 0)
            record.update(color_button=color_button, entry=entry)
        elif control.type == "alpha":
            scale = Gtk.Scale.new_with_range(
                Gtk.Orientation.HORIZONTAL,
                control.minimum,
                control.maximum,
                control.step,
            )
            scale.set_digits(2)
            scale.set_draw_value(True)
            scale_value = value
            if inherited:
                scale_value = self.current.get(
                    control.inherit_from, control.minimum
                )
            scale.set_value(float(scale_value))
            scale.set_hexpand(True)
            scale.connect("value-changed", self.on_alpha_changed, control.key)
            row.pack_start(scale, True, True, 0)
            record["scale"] = scale
        elif control.type in {"integer", "number"}:
            spin = Gtk.SpinButton.new_with_range(
                control.minimum,
                control.maximum,
                control.step,
            )
            spin.set_digits(0 if control.type == "integer" else 1)
            spin.set_value(value)
            spin.connect("value-changed", self.on_generic_changed, control.key)
            row.pack_start(spin, False, False, 0)
            record["spin"] = spin
        elif control.type in {"text", "hex_alpha"}:
            entry = Gtk.Entry()
            entry.set_width_chars(20)
            if control.type == "hex_alpha":
                entry.set_width_chars(6)
                entry.set_max_length(2)
            entry.set_text(value)
            entry.connect("changed", self.on_generic_changed, control.key)
            row.pack_start(entry, False, False, 0)
            record["entry"] = entry
        elif control.type == "boolean":
            toggle = Gtk.Switch()
            toggle.set_active(value)
            toggle.connect("notify::active", self.on_generic_changed, control.key)
            row.pack_start(toggle, False, False, 0)
            record["toggle"] = toggle
        elif control.type == "list":
            combo = Gtk.ComboBoxText()
            labels = control.choice_labels or tuple(
                str(option) for option in control.choices
            )
            for label in labels:
                combo.append_text(label)
            combo.set_active(next(
                index for index, option in enumerate(control.choices)
                if str(option) == str(value)
            ))
            combo.connect("changed", self.on_generic_changed, control.key)
            row.pack_start(combo, False, False, 0)
            record["combo"] = combo

        if control.allow_global:
            inherit = Gtk.CheckButton(label="Heredar")
            inherit.set_active(inherited)
            inherit.connect("toggled", self.on_inherit, control.key)
            row.pack_start(inherit, False, False, 0)
            record["inherit"] = inherit
            self.set_control_editable(record, not inherited)

        state = Gtk.Label()
        state.set_xalign(0)
        row.pack_start(state, True, True, 4)
        record["state"] = state
        self.rows[control.key] = record

    def on_color_chosen(self, button, key):
        rgba = button.get_rgba()
        text = "#{:02x}{:02x}{:02x}".format(
            round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255)
        )
        record = self.rows[key]
        self.syncing.add(key)
        record["entry"].set_text(text)
        self.syncing.discard(key)
        self.refresh_state()

    def on_color_entry(self, entry, key):
        if key in self.syncing:
            return
        text = entry.get_text().strip()
        if HEX_COLOR.fullmatch(text):
            self.syncing.add(key)
            self.rows[key]["color_button"].set_rgba(rgba_from_hex(text))
            self.syncing.discard(key)
        self.refresh_state()

    def on_inherit(self, button, key):
        inherited = button.get_active()
        record = self.rows[key]
        self.set_control_editable(record, not inherited)
        self.refresh_state()

    @staticmethod
    def set_control_editable(record, editable):
        for name in ("entry", "color_button", "scale", "spin", "combo"):
            widget = record.get(name)
            if widget is not None:
                widget.set_sensitive(editable)

    def on_alpha_changed(self, scale, _key):
        self.refresh_state()

    def on_generic_changed(self, widget, *_args):
        self.refresh_state()

    def draft_value(self, key):
        record = self.rows[key]
        control = record["control"]
        if record["inherit"] and record["inherit"].get_active():
            return "global"
        if control.type in {"color", "optional_color"}:
            return record["entry"].get_text().strip().lower()
        if control.type == "hex_alpha":
            return record["entry"].get_text().strip().lower()
        if control.type == "alpha":
            return round(record["scale"].get_value(), 2)
        if control.type == "integer":
            return record["spin"].get_value_as_int()
        if control.type == "number":
            return round(record["spin"].get_value(), 2)
        if control.type == "text":
            return record["entry"].get_text().strip()
        if control.type == "boolean":
            return record["toggle"].get_active()
        if control.type == "list":
            index = record["combo"].get_active()
            value = control.choices[index]
            return int(value) if isinstance(self.current[key], int) else value
        raise ValueError(f"tipo no manejado: {control.type}")

    def draft_values(self):
        return {key: self.draft_value(key) for key in self.rows}

    def changed_values(self):
        result = {}
        for key, value in self.draft_values().items():
            control = self.rows[key]["control"]
            if not control.validate(value):
                raise ValueError(f"{key}: {control.validation}")
            if value != self.current[key]:
                result[key] = value
        return result

    def refresh_state(self):
        changed = False
        valid = True
        for key, record in self.rows.items():
            value = self.draft_value(key)
            control = record["control"]
            is_valid = control.validate(value)
            changed_key = is_valid and value != self.current[key]
            changed = changed or changed_key
            valid = valid and is_valid
            record["state"].set_text("Pendiente" if changed_key else "")
            if control.type in {"color", "optional_color"}:
                record["entry"].get_style_context().remove_class("error")
                if not is_valid:
                    record["entry"].get_style_context().add_class("error")
            elif control.type == "hex_alpha":
                record["entry"].get_style_context().remove_class("error")
                if not is_valid:
                    record["entry"].get_style_context().add_class("error")

        self.contrast_notice.set_text("\n".join(self.contrast_warnings()))
        self.apply_button.set_sensitive(not self.busy and changed and valid)
        self.save_button.set_sensitive(not self.busy and changed and valid)
        self.restore_button.set_sensitive(
            not self.busy and any(self.current[k] != self.initial[k] for k in self.rows)
        )

    def contrast_warnings(self):
        warnings = []
        checks = (
            ("ui.app_background", "ui.app_text", "Fondo de aplicaciones"),
            ("shell.background", None, "Fondo Shell"),
        )
        for background_key, foreground_key, label in checks:
            if background_key not in self.rows:
                continue
            background = self.draft_value(background_key)
            foreground = (
                self.draft_value(foreground_key)
                if foreground_key else self.shell_foreground
            )
            if HEX_COLOR.fullmatch(background) and HEX_COLOR.fullmatch(foreground):
                ratio = contrast_ratio(background, foreground)
                if ratio < 4.5:
                    warnings.append(
                        f"{label}: contraste bajo ({ratio:.2f}:1; recomendado ≥ 4,5:1)."
                    )
        border_checks = (
            ("window_border.active_start", "ui.app_background", "Borde activo (inicio)"),
            ("window_border.active_end", "ui.app_background", "Borde activo (fin)"),
            ("window_border.inactive", "ui.app_background", "Borde inactivo"),
        )
        for color_key, background_key, label in border_checks:
            if color_key not in self.rows or background_key not in self.rows:
                continue
            color_value = self.draft_value(color_key)
            background = self.draft_value(background_key)
            if HEX_COLOR.fullmatch(color_value) and HEX_COLOR.fullmatch(background):
                ratio = contrast_ratio(color_value, background)
                if ratio < 3.0:
                    warnings.append(
                        f"{label}: contraste bajo ({ratio:.2f}:1; recomendado ≥ 3:1)."
                    )
        accent_checks = (
            ("ui.accent", "ui.app_background", "Acento de aplicaciones"),
            ("shell.accent", "shell.background", "Acento de Shell"),
        )
        for accent_key, background_key, label in accent_checks:
            if accent_key not in self.rows or background_key not in self.rows:
                continue
            accent = self.draft_value(accent_key)
            background = self.draft_value(background_key)
            if HEX_COLOR.fullmatch(accent) and HEX_COLOR.fullmatch(background):
                ratio = contrast_ratio(accent, background)
                if ratio < 3.0:
                    warnings.append(
                        f"{label}: contraste bajo ({ratio:.2f}:1; recomendado ≥ 3:1)."
                    )
        console_pairs = (
            ("terminal.background", "terminal.foreground", "Fondo de Foot", 4.5),
            ("terminal.selection", "terminal.selection_text", "Selección de Foot", 4.5),
            ("terminal.cursor", "terminal.background", "Cursor de Foot", 3.0),
        )
        for background_key, foreground_key, label, minimum in console_pairs:
            if background_key not in self.rows or foreground_key not in self.rows:
                continue
            background = self.draft_value(background_key)
            foreground = self.draft_value(foreground_key)
            if HEX_COLOR.fullmatch(background) and HEX_COLOR.fullmatch(foreground):
                ratio = contrast_ratio(background, foreground)
                if ratio < minimum:
                    warnings.append(
                        f"{label}: contraste bajo ({ratio:.2f}:1; recomendado ≥ {minimum:g}:1)."
                    )
        if "btop.background" in self.rows and "terminal.foreground" in self.rows:
            background = self.draft_value("btop.background") or self.draft_value(
                "terminal.background"
            )
            foreground = self.draft_value("terminal.foreground")
            if HEX_COLOR.fullmatch(background) and HEX_COLOR.fullmatch(foreground):
                ratio = contrast_ratio(background, foreground)
                if ratio < 4.5:
                    warnings.append(
                        f"Fondo de btop: contraste bajo ({ratio:.2f}:1; recomendado ≥ 4,5:1)."
                    )
        return warnings

    def show_error(self, title, detail):
        self.show_result(
            f"{title}: {self.one_line(detail)}.",
            detail,
            error=True,
        )

    @staticmethod
    def one_line(text, limit=105):
        line = " ".join(str(text).splitlines()[0].split()) if str(text) else ""
        if len(line) > limit:
            return line[: limit - 1].rstrip() + "…"
        return line

    def show_result(self, summary, detail, error=False):
        self.status.set_text(summary)
        self.status.get_style_context().remove_class("error")
        self.result_bar.set_message_type(
            Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO
        )
        if error:
            self.status.get_style_context().add_class("error")
        self.details_buffer.set_text(detail or "")
        self.details.set_expanded(False)
        self.details.set_visible(bool(detail))

    @staticmethod
    def short_notices(components, changed):
        notices = []
        if changed and set(changed) <= CONSOLE_CONTROL_KEYS:
            notices.extend((
                "Foot recoge los cambios al abrir terminales nuevas.",
                "btop recoge los cambios al reiniciarlo.",
            ))
            if "qt" in components:
                notices.append(
                    "Las apps Qt abiertas pueden necesitar reabrirse para recoger el fallback de selección."
                )
            if set(changed) & {"terminal.background", "ui.alpha_terminal"}:
                notices.append(
                    "terminal.background/ui.alpha_terminal requieren hyprctl reload (timeout: 30 s)."
                )
            return notices
        font_or_size_changed = any(
            key in {
                "ui.font", "ui.font_size_base_px", "ui.font_size_apps_px",
                "system_dialog.font", "system_dialog.font_fallback",
                "system_dialog.font_size_px",
            }
            for key in changed
        )
        shell_font_changed = any(
            key in {
                "shell.font", "shell.font_size_apps_px",
                "shell.font_size_dunst_px",
            }
            for key in changed
        )
        if font_or_size_changed:
            notices.append(
                "Las apps GTK/Qt abiertas pueden necesitar reabrirse por la fuente o el tamaño."
            )
        if shell_font_changed:
            notices.append(
                "Los componentes Shell recogen la fuente al recargarse o reabrirse."
            )
        elif "qt" in components:
            notices.append("Las apps Qt abiertas se actualizan al reabrirlas.")
            if "gtk" in components:
                notices.append("Las apps GTK abiertas se actualizan al reabrirlas.")
        elif "gtk" in components:
            notices.append("Las apps GTK abiertas se actualizan al reabrirlas.")
        if "system-dialogs" in components:
            notices.append("El cuadro de contraseña puede requerir reinicio.")
        if "hyprland" in components:
            notices.append(
                "Las ventanas ya abiertas pueden necesitar cerrarse y abrirse "
                "para ver el cambio."
            )
        return notices

    @staticmethod
    def command_details(changed, components):
        commands = [
            "theme set " + key + " " + str(value)
            for key, value in changed.items()
        ]
        commands.append(
            "theme apply --only " + ",".join(components) + " --accept-diff"
        )
        if "hyprland" in components:
            commands.append("hyprctl reload (timeout: 30 s)")
        return "\n".join(f"  {command}" for command in commands)

    def show_console_confirmation(self, components, changed):
        console = set(components) & CONSOLE_COMPONENTS
        if not console:
            return True
        allowed_keys = set(changed) <= CONSOLE_CONTROL_KEYS
        if not allowed_keys:
            return False
        changed_keys = ", ".join(sorted(changed))
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE, text="Confirmar cambios de consola",
        )
        dialog.format_secondary_text(
            "Se aplicará el aspecto de referencia de Foot/btop. "
            "Cambios: " + changed_keys + ". Destinos: "
            + ", ".join(sorted(components))
            + ". Foot cambia solo en terminales nuevas; btop al reiniciarlo. "
            "No se combinará con otros grupos ni con --all."
            + (
                " terminal.background o ui.alpha_terminal también requieren "
                "hyprctl reload (timeout 30 s)."
                if set(changed) & {"terminal.background", "ui.alpha_terminal"}
                else ""
            )
        )
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Aplicar consola", Gtk.ResponseType.ACCEPT)
        answer = dialog.run()
        dialog.destroy()
        return answer == Gtk.ResponseType.ACCEPT

    def on_apply(self, _button, close_when_done):
        if self.busy:
            return
        try:
            changed = self.changed_values()
            if not changed:
                if close_when_done:
                    self.close_editor(0)
                return
            console_only = bool(set(changed) & CONSOLE_CONTROL_KEYS)
            if console_only and not set(changed) <= CONSOLE_CONTROL_KEYS:
                self.show_error(
                    "Consola se aplica por separado",
                    "Hay cambios pendientes de otros grupos. Aplicá primero "
                    "Consola sola; los demás borradores se conservan.",
                )
                return
            windows_only = set(changed) <= WINDOW_CONTROL_KEYS
            components = {"hyprland"} if windows_only else set()
            if not windows_only:
                for key in changed:
                    components.update(DEPENDENCIES[key])
                if not self.show_console_confirmation(components, changed):
                    return
            confirm_console = bool(components & CONSOLE_COMPONENTS)
            if confirm_console:
                from dependency_map import components_for_key
                components = set()
                for key in changed:
                    components.update(
                        components_for_key(key, confirm_console=True)
                    )
        except Exception as error:
            self.show_error("No se puede aplicar", str(error))
            if close_when_done:
                print(self.status.get_text(), file=sys.stderr)
                self.close_editor(1)
            return
        self.start_apply(
            changed, close_when_done, confirm_console,
            components_override=(
                tuple(sorted(components)) if console_only
                else ("hyprland",) if windows_only else None
            ),
        )

    def on_restore_initial(self, _button):
        if self.busy:
            return
        for key, value in self.initial.items():
            self.set_draft_value(key, value)
        self.refresh_state()

    def set_draft_value(self, key, value):
        record = self.rows[key]
        control = record["control"]
        if control.type in {"color", "optional_color"}:
            inherited = value == "global"
            if record["inherit"]:
                record["inherit"].set_active(inherited)
            display = (
                "#ffffff" if inherited else
                value or self.current.get("terminal.background", "#ffffff")
            )
            self.syncing.add(key)
            record["entry"].set_text(
                "" if control.type == "optional_color" and not value else display
            )
            record["color_button"].set_rgba(rgba_from_hex(display))
            self.syncing.discard(key)
        elif control.type == "alpha":
            inherited = (
                control.allow_global
                and isinstance(value, str)
                and value.lower() == "global"
            )
            if record["inherit"]:
                record["inherit"].set_active(inherited)
            effective = (
                self.current.get(control.inherit_from, control.minimum)
                if inherited else value
            )
            record["scale"].set_value(float(effective))
            record["scale"].set_sensitive(not inherited)
        elif control.type in {"integer", "number"}:
            record["spin"].set_value(value)
        elif control.type == "text":
            record["entry"].set_text(value)
        elif control.type == "hex_alpha":
            record["entry"].set_text(value)
        elif control.type == "boolean":
            record["toggle"].set_active(value)

    def start_apply(
        self, changed, close_when_done, confirm_console,
        components_override=None,
    ):
        self.busy = True
        self.set_sensitive(False)
        self.status.set_text("Aplicando tema… espera a que termine.")
        threading.Thread(
            target=self.apply_in_background,
            args=(
                changed, close_when_done, confirm_console, components_override,
            ),
            daemon=True,
        ).start()

    def apply_in_background(
        self, changed, close_when_done, confirm_console, components_override=None,
    ):
        try:
            backup, components, output = update_theme(
                changed, confirm_console=confirm_console,
                components_override=components_override,
            )
            if set(changed) <= CONSOLE_CONTROL_KEYS:
                all_notices = self.short_notices(components, changed)
            else:
                all_notices = [
                    COMPONENT_NOTICES[item] for item in components
                    if item in COMPONENT_NOTICES
                ]
            if all_notices:
                output += "\n\nAvisos:\n" + "\n".join(
                    f"• {notice}" for notice in all_notices
                )
        except Exception as error:
            GLib.idle_add(
                self.finish_apply, changed, close_when_done, None, None, False, str(error)
            )
            return
        GLib.idle_add(
            self.finish_apply, changed, close_when_done, backup, components, True, output
        )

    def finish_apply(self, changed, close_when_done, backup, components, success, detail):
        self.busy = False
        self.set_sensitive(True)
        if not success:
            error = self.one_line(detail)
            if "resultado puede estar incompleto" in detail.lower():
                full_detail = (
                    "Resultado incierto; no se asumió aplicación ni rollback.\n"
                    f"{detail}"
                )
                self.show_result(error, full_detail, error=True)
                self.refresh_state()
                if close_when_done:
                    print(error, file=sys.stderr)
                    self.close_editor(1)
                return GLib.SOURCE_REMOVE
            summary = f"Error: {error}. Se restauró la configuración."
            component_set = set()
            for key in changed:
                component_set.update(DEPENDENCIES.get(key, ()))
            commands = self.command_details(changed, sorted(component_set))
            full_detail = (
                "Resultado: error; se restauró el snapshot.\n"
                f"Claves: {', '.join(changed)}\n"
                f"Componentes previstos: {', '.join(sorted(component_set))}\n"
                f"Comandos previstos:\n{commands}\n\n"
                f"Salida/error completo:\n{detail}"
            )
            self.show_result(summary, full_detail, error=True)
            self.refresh_state()
            if close_when_done:
                print(summary, file=sys.stderr)
                self.close_editor(1)
            return GLib.SOURCE_REMOVE
        for key, value in changed.items():
            self.current[key] = value
        notices = self.short_notices(components, changed)
        reload_warning = (
            "AVISO: theme apply terminó, pero hyprctl reload no se confirmó."
            in detail
        )
        if reload_warning:
            notices = [
                notice for notice in notices
                if not notice.startswith("Hyprland se recargó")
            ]
        low_contrast = bool(self.contrast_warnings())
        summary_lines = [
            f"Aplicado: {len(changed)} claves · {len(components)} componentes."
        ]
        if set(changed) <= CONSOLE_CONTROL_KEYS:
            summary_lines.extend(notices)
        else:
            summary_lines.extend(notices[:2 if low_contrast else 3])
        if reload_warning:
            summary_lines.append(
                "Aviso: falló la recarga de Hyprland; los archivos aplicados "
                "se conservaron sin rollback."
            )
            summary_lines.append(
                "La barra de título de Foot puede requerir una recarga manual."
            )
        full_detail = (
            f"Backup: {backup}\n"
            f"Claves cambiadas: {', '.join(changed)}\n"
            f"Componentes: {', '.join(components)}\n"
            f"Comandos ejecutados:\n"
            f"{self.command_details(changed, components)}\n\n"
            f"Salida completa de theme apply y recargas:\n{detail}"
        )
        self.show_result("\n".join(summary_lines), full_detail)
        self.refresh_state()
        if close_when_done:
            self.close_editor(0)
        return GLib.SOURCE_REMOVE

    def close_editor(self, exit_status=0):
        self.exit_status = exit_status
        self.destroy()

    def on_destroy(self, *_args):
        Gtk.main_quit()

    def on_cancel(self, *_args):
        if self.busy:
            return True
        self.close_editor(0)
        return True


def main():
    try:
        window = ThemeEditor()
    except Exception as error:
        dialog = Gtk.MessageDialog(
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE,
            text="No se pudo abrir el editor",
        )
        dialog.format_secondary_text(str(error))
        dialog.run()
        dialog.destroy()
        return 1
    window.show_all()
    Gtk.main()
    return window.exit_status


if __name__ == "__main__":
    raise SystemExit(main())
