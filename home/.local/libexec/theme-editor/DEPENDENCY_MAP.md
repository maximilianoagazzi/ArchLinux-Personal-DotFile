# Mapa de dependencias del tema

Generado desde `~/.config/theme/theme.toml`, `generate.py`, las plantillas y diferencias de render en memoria. Solo lectura de la configuración activa; no escribe staging ni ejecuta `theme set/apply`.

Claves inspeccionadas: **325**. El detalle verificable por clave está en [`dependency-map.json`](dependency-map.json); generador en [`dependency_analyzer.py`](dependency_analyzer.py).

## Clave → componentes (grupos con destinos idénticos)

- **—:** `color.background_crust_anchor`, `color.background_dialog_anchor`, `color.background_dialog_surface_anchor`, `color.background_mantle_anchor`, `color.background_surface0_anchor`, `color.background_surface1_anchor`, `color.background_surface2_anchor`, `color.dialog_background`, `color.dialog_hover_anchor`, `color.dialog_surface`, `color.dialog_text`, `profile.name`, `shell.surfaces.overlay0_anchor`, `shell.surfaces.overlay1_anchor`, `terminal.palette`, `ui.alpha_tooltip`, `ui.border_width_wofi_px`, `ui.font_dunst_size_px`, `ui.font_wofi`, `ui.font_wofi_size_px`, `ui.palette`, `ui.radius_apps_input_px`, `ui.radius_apps_panel_px`, `ui.radius_control_px`, `ui.radius_dunst_px`, `ui.radius_panel_px`, `ui.radius_wofi_window_px`, `waybar.background`, `waybar.border`

- **btop:** `btop.background`, `btop.cpu_box`, `btop.mem_box`, `btop.net_box`, `btop.proc_box`, `btop.div_line`

- **btop, desktop-icons, dunst, foot, gtk, hyprland, power_panel, qt, system-dialogs, user-panel, waybar, wlogout, wofi-apps, wofi-context-menu, wofi-style:** `derived.tint_strength`

- **btop, foot:** `color.accent`, `terminal.ansi_bright0`, `terminal.ansi_bright1`, `terminal.ansi_bright2`, `terminal.ansi_bright3`, `terminal.ansi_bright4`, `terminal.ansi_bright5`, `terminal.ansi_bright6`, `terminal.ansi_bright7`, `terminal.ansi_regular1`, `terminal.ansi_regular2`, `terminal.ansi_regular3`, `terminal.ansi_regular4`, `terminal.ansi_regular5`, `terminal.ansi_regular6`, `terminal.ansi_regular7`, `terminal.foreground`

- **btop, foot, gtk, hyprland, power_panel, qt, system-dialogs, user-panel, waybar, wofi-apps, wofi-style:** `derived.tint_backgrounds`

- **btop, foot, qt:** `terminal.selection`, `terminal.selection_text`

- **btop, hyprland, qt, system-dialogs, user-panel, wofi-style:** `color.surface0`

- **desktop-icons:** `desktop_icons.hover_alpha`, `desktop_icons.label_large_px`, `desktop_icons.label_size_px`, `desktop_icons.label_small_px`, `desktop_icons.selected_border_alpha`, `shell.radius_wofi_window_px`

- **desktop-icons, dunst:** `shell.radius_dunst_px`

- **desktop-icons, dunst, gtk, hyprland, power_panel, user-panel, waybar, wofi-apps, wofi-context-menu, wofi-style:** `color.text`

- **desktop-icons, dunst, hyprland, power_panel, user-panel, waybar, wlogout, wofi-apps, wofi-context-menu, wofi-style:** `shell.accent`

- **desktop-icons, dunst, power_panel, user-panel, waybar, wlogout, wofi-apps, wofi-context-menu, wofi-style:** `shell.alpha_window`, `shell.background`, `shell.surfaces.reference_background`

- **desktop-icons, dunst, power_panel, waybar, wlogout, wofi-style:** `ui.alpha_border`

- **desktop-icons, dunst, power_panel, waybar, wofi-apps, wofi-context-menu, wofi-style:** `shell.font`

- **desktop-icons, gtk, qt:** `color.accent_selected_anchor`

- **desktop-icons, power_panel, waybar, wlogout, wofi-apps, wofi-style:** `shell.radius_control_px`

- **desktop-icons, power_panel, wofi-context-menu:** `shell.surfaces.base_anchor`

- **desktop-icons, qt, system-dialogs, user-panel, waybar, wofi-style:** `ui.colors.blue`

- **desktop-icons, system-dialogs, waybar, wlogout, wofi-apps:** `ui.border_width_px`

- **desktop-icons, user-panel, waybar, wlogout, wofi-apps, wofi-style:** `shell.surfaces.surface0_anchor`

- **desktop-icons, waybar, wofi-apps, wofi-context-menu, wofi-style:** `shell.font_size_apps_px`

- **dunst:** `semantic.critical_text`, `semantic.dunst_critical`, `shell.font_size_dunst_px`, `ui.alpha_border_strong`

- **dunst, gtk, hyprland, qt, system-dialogs, user-panel, waybar, wofi-style:** `semantic.danger`

- **dunst, gtk, qt, user-panel, waybar, wofi-apps, wofi-style:** `color.subtext`

- **dunst, power_panel, user-panel, waybar, wofi-apps, wofi-style:** `shell.surfaces.surface1_anchor`

- **dunst, waybar:** `shell.surfaces.mantle_anchor`

- **foot:** `terminal.ansi_follow_accent`, `terminal.ansi_regular0`, `terminal.blur`, `terminal.cursor`, `terminal.font`, `terminal.pad`

- **foot, hyprland:** `blur.blur_enabled`, `terminal.background`, `ui.alpha_terminal`

- **gtk:** `ui.font_size_apps_px`, `ui.gtk4_blur`, `ui.surfaces.border_anchor`, `ui.surfaces.control_anchor`, `ui.surfaces.hover_anchor`, `ui.surfaces.input_anchor`, `ui.surfaces.pressed_anchor`

- **gtk, hyprland, qt, system-dialogs:** `ui.alpha_window`, `ui.app_background`

- **gtk, qt:** `ui.font`, `ui.surfaces.reference_background`

- **gtk, qt, system-dialogs:** `ui.accent`, `ui.border`, `ui.control_bg`, `ui.hover`, `ui.muted_text`, `ui.selection`, `ui.selection_text`

- **gtk, qt, system-dialogs, user-panel, waybar, wofi-style:** `semantic.success`

- **gtk, qt, system-dialogs, waybar, wofi-context-menu, wofi-style:** `color.muted`

- **gtk, qt, system-dialogs, waybar, wofi-style:** `color.base`, `semantic.warning`

- **gtk, qt, system-dialogs, wlogout:** `ui.app_text`

- **gtk, waybar, wofi-context-menu:** `color.accent_hover_anchor`, `context_menu.hover_alpha`, `context_menu.radius_item_px`, `context_menu.radius_menu_px`

- **hyprland:** `blur.blur_passes`, `blur.blur_size`, `hyprland.bar_alpha`, `hyprland.bar_alpha_source`, `hyprland.bar_background`, `hyprland.bar_blur`, `hyprland.bar_button_padding`, `hyprland.bar_buttons_alignment`, `hyprland.bar_height`, `hyprland.bar_overrides.ark.alpha_source`, `hyprland.bar_overrides.ark.bar_background`, `hyprland.bar_overrides.ark.class`, `hyprland.bar_overrides.discord.bar_background`, `hyprland.bar_overrides.discord.class`, `hyprland.bar_overrides.dolphin.alpha_source`, `hyprland.bar_overrides.dolphin.bar_background`, `hyprland.bar_overrides.dolphin.class`, `hyprland.bar_overrides.enabled`, `hyprland.bar_overrides.firefox.bar_background`, `hyprland.bar_overrides.firefox.class`, `hyprland.bar_overrides.foot.alpha_source`, `hyprland.bar_overrides.foot.bar_background`, `hyprland.bar_overrides.foot.class`, `hyprland.bar_overrides.gwenview.alpha_source`, `hyprland.bar_overrides.gwenview.bar_background`, `hyprland.bar_overrides.gwenview.class`, `hyprland.bar_overrides.kate.alpha_source`, `hyprland.bar_overrides.kate.bar_background`, `hyprland.bar_overrides.kate.class`, `hyprland.bar_overrides.kcalc.alpha_source`, `hyprland.bar_overrides.kcalc.bar_background`, `hyprland.bar_overrides.kcalc.class`, `hyprland.bar_overrides.kclock.alpha_source`, `hyprland.bar_overrides.kclock.bar_background`, `hyprland.bar_overrides.kclock.class`, `hyprland.bar_overrides.kolourpaint.alpha_source`, `hyprland.bar_overrides.kolourpaint.bar_background`, `hyprland.bar_overrides.kolourpaint.class`, `hyprland.bar_overrides.kweather.alpha_source`, `hyprland.bar_overrides.kweather.bar_background`, `hyprland.bar_overrides.kweather.class`, `hyprland.bar_overrides.kwrite.alpha_source`, `hyprland.bar_overrides.kwrite.bar_background`, `hyprland.bar_overrides.kwrite.class`, `hyprland.bar_overrides.nm_connection_editor.alpha_source`, `hyprland.bar_overrides.nm_connection_editor.bar_background`, `hyprland.bar_overrides.nm_connection_editor.class`, `hyprland.bar_overrides.nwg_look.alpha_source`, `hyprland.bar_overrides.nwg_look.bar_background`, `hyprland.bar_overrides.nwg_look.class`, `hyprland.bar_overrides.okular.alpha_source`, `hyprland.bar_overrides.okular.bar_background`, `hyprland.bar_overrides.okular.class`, `hyprland.bar_overrides.polkit.alpha_source`, `hyprland.bar_overrides.polkit.bar_background`, `hyprland.bar_overrides.polkit.class`, `hyprland.bar_overrides.spectacle.alpha_source`, `hyprland.bar_overrides.spectacle.bar_background`, `hyprland.bar_overrides.spectacle.class`, `hyprland.bar_overrides.spotify.bar_background`, `hyprland.bar_overrides.spotify.class`, `hyprland.bar_overrides.steam.bar_background`, `hyprland.bar_overrides.steam.class`, `hyprland.bar_padding`, `hyprland.bar_part_of_window`, `hyprland.bar_precedence_over_border`, `hyprland.bar_text_font`, `hyprland.bar_text_size`, `hyprland.bar_title_enabled`, `hyprland.border_angle`, `hyprland.border_size`, `hyprland.button_size`, `hyprland.rounding`, `hyprland.rounding_power`, `hyprland.window_opacity.transparency-dolphin`, `hyprland.window_opacity.transparency-firefox`, `hyprland.window_opacity.transparency-kde-ark`, `hyprland.window_opacity.transparency-kde-gwenview`, `hyprland.window_opacity.transparency-kde-kate`, `hyprland.window_opacity.transparency-kde-kcalc`, `hyprland.window_opacity.transparency-kde-kclock`, `hyprland.window_opacity.transparency-kde-kolourpaint`, `hyprland.window_opacity.transparency-kde-kweather`, `hyprland.window_opacity.transparency-kde-okular`, `hyprland.window_opacity.transparency-kde-spectacle`, `hyprland.window_opacity.transparency-nm-connection-editor`, `hyprland.window_opacity.transparency-nwg-look`, `hyprland.window_opacity.transparency-polkit-agent`, `window_border.active_alpha`, `window_border.active_end`, `window_border.active_start`, `window_border.inactive`, `window_border.inactive_alpha`

- **hyprland, system-dialogs, user-panel, wofi-style:** `color.crust`

- **power_panel:** `power_panel.active`, `power_panel.active_alpha`, `power_panel.alpha`, `power_panel.background`, `power_panel.border`, `power_panel.border_alpha`, `power_panel.font`, `power_panel.hover`, `power_panel.hover_alpha`, `power_panel.icon_logout`, `power_panel.icon_mode`, `power_panel.icon_mono_color`, `power_panel.icon_poweroff`, `power_panel.icon_reboot`, `power_panel.icon_sleep`, `power_panel.radius_px`, `power_panel.text`, `power_panel.tooltip_radius_px`

- **power_panel, qt, wofi-style:** `color.surface2`

- **power_panel, user-panel, wlogout, wofi-apps, wofi-style:** `shell.alpha_hover`

- **power_panel, waybar, wlogout:** `shell.radius_panel_px`

- **qt:** `qt.fixed_font`, `qt.icon_theme`, `qt.standard_dialogs`, `qt.style`, `ui.font_size_base_px`, `ui.surfaces.kv_button_anchor`, `ui.surfaces.kv_light_anchor`, `ui.surfaces.kv_mid_anchor`, `ui.surfaces.kv_midlight_anchor`, `ui.surfaces.qt_alt_base_anchor`, `ui.surfaces.qt_button_anchor`, `ui.surfaces.qt_dark_anchor`, `ui.surfaces.qt_disabled_light_anchor`, `ui.surfaces.qt_light_anchor`, `ui.surfaces.qt_mid_anchor`, `ui.surfaces.qt_midlight_anchor`, `ui.surfaces.qt_shadow_anchor`, `ui.surfaces.qt_svg_border_anchor`, `ui.surfaces.qt_svg_control_anchor`, `ui.surfaces.qt_svg_crust_anchor`, `ui.surfaces.qt_svg_hover_anchor`, `ui.surfaces.qt_svg_input_anchor`, `ui.surfaces.qt_svg_mantle_anchor`

- **qt, system-dialogs, user-panel, wofi-apps, wofi-style:** `color.surface1`

- **qt, system-dialogs, waybar, wofi-style:** `ui.colors.mauve`

- **qt, system-dialogs, wofi-style:** `color.mantle`

- **qt, waybar, wofi-style:** `color.overlay0`, `color.subtext_strong`, `ui.colors.sky`

- **system-dialogs:** `color.background_base_anchor`, `color.dialog_accent_anchor`, `color.dialog_border_anchor`, `system_dialog.alpha`, `system_dialog.background`, `system_dialog.button_alpha`, `system_dialog.control_radius_px`, `system_dialog.entry_alpha`, `system_dialog.font`, `system_dialog.font_fallback`, `system_dialog.font_size_px`, `system_dialog.polkit_background`, `system_dialog.radius_px`, `system_dialog.text`, `ui.alpha_hover`, `ui.alpha_input`

- **user-panel:** `shell.surfaces.crust_anchor`, `shell.surfaces.overlay2_anchor`, `user_panel.active_alpha`, `user_panel.active_border_alpha`, `user_panel.border_alpha`, `user_panel.card_border_alpha`, `user_panel.disabled_alpha`, `user_panel.hover_border_alpha`, `user_panel.scrollbar_alpha`, `user_panel.scrollbar_hover_alpha`, `user_panel.separator_alpha`, `user_panel.tooltip_border_alpha`

- **user-panel, waybar, wofi-apps:** `shell.alpha_tooltip`

- **user-panel, waybar, wofi-apps, wofi-style:** `ui.colors.sapphire`

- **user-panel, waybar, wofi-style:** `ui.colors.peach`

- **power_panel, user-panel, waybar:** `waybar.position`

- **waybar:** `shell.surfaces.surface2_anchor`, `shell.surfaces.waybar_focus_window_anchor`, `shell.surfaces.waybar_tooltip_anchor`, `waybar.alpha`, `waybar.border_alpha`, `waybar.border_enabled`, `waybar.font`, `waybar.hover_alpha`, `waybar.icon_mode`, `waybar.icon_mono_color`, `waybar.mono_values`, `waybar.muted_alpha`, `waybar.popup_clearance_px`, `waybar.radius_px`, `waybar.status_alpha`, `waybar.status_border_alpha`, `waybar.taskbar_style`

- **waybar, wofi-style:** `color.overlay2`, `ui.colors.flamingo`, `ui.colors.maroon`, `ui.colors.pink`, `ui.colors.rosewater`, `ui.colors.teal`

- **wofi-apps:** `shell.alpha_input`, `shell.surfaces.apps_tooltip_anchor`

- **wofi-apps, wofi-style:** `shell.radius_apps_input_px`, `shell.radius_apps_panel_px`

## Casos de verificación por cambio de render en memoria

| Clave | Componentes predichos | Resultado |
|---|---|---|
| `ui.app_background` | gtk, hyprland, qt, system-dialogs | `render_changed_components`: gtk, hyprland, qt, system-dialogs |
| `ui.surfaces.reference_background` | gtk | `render_changed_components`: gtk |
| `ui.surfaces.control_anchor` | gtk | `render_changed_components`: gtk |
| `ui.surfaces.input_anchor` | gtk | `render_changed_components`: gtk |
| `ui.surfaces.hover_anchor` | gtk | `render_changed_components`: gtk |
| `ui.surfaces.pressed_anchor` | gtk | `render_changed_components`: gtk |
| `ui.surfaces.border_anchor` | gtk | `render_changed_components`: gtk |
| `ui.alpha_window` | gtk, hyprland, qt, system-dialogs | `render_changed_components`: gtk, hyprland, qt, system-dialogs |
| `shell.background` | desktop-icons, dunst, power_panel, user-panel, waybar, wlogout, wofi-apps, wofi-context-menu, wofi-style | `render_changed_components`: mismos componentes |
| `shell.alpha_window` | desktop-icons, dunst, power_panel, user-panel, waybar, wlogout, wofi-apps, wofi-context-menu, wofi-style | `render_changed_components`: mismos componentes |
| `shell.alpha_input` | wofi-apps | `render_changed_components`: wofi-apps |
| `shell.alpha_hover` | power_panel, user-panel, wlogout, wofi-apps, wofi-style | `render_changed_components`: mismos componentes |
| `shell.alpha_tooltip` | user-panel, waybar, wofi-apps | `render_changed_components`: mismos componentes |
| `shell.radius_panel_px` | power_panel, waybar, wlogout | `render_changed_components`: mismos componentes |
| `shell.radius_control_px` | desktop-icons, power_panel, waybar, wlogout, wofi-apps, wofi-style | `render_changed_components`: mismos componentes |
| `shell.radius_apps_panel_px` | wofi-apps, wofi-style | `render_changed_components`: mismos componentes |
| `shell.font` | desktop-icons, dunst, power_panel, waybar, wofi-apps, wofi-context-menu, wofi-style | `render_changed_components`: mismos componentes |
| `shell.font_size_apps_px` | desktop-icons, waybar, wofi-apps, wofi-context-menu, wofi-style | `render_changed_components`: mismos componentes |
| `ui.font` | gtk, qt | `render_changed_components`: gtk, qt |
| `ui.font_size_apps_px` | gtk | `render_changed_components`: gtk |
| `ui.alpha_input` | system-dialogs | `render_changed_components`: system-dialogs |
| `ui.alpha_hover` | system-dialogs | `render_changed_components`: system-dialogs |
| `ui.alpha_tooltip` | — | sin consumidor shell; reservado para GTK/Qt/diálogos |
| `waybar.position` | power_panel, user-panel, waybar | `render_changed_components`: waybar; reiniciar paneles que estén activos |
| `terminal.background` | foot, hyprland | `render_changed_components`: foot, hyprland |

El analizador cambia una copia del TOML y compara únicamente salidas en memoria. La salida de render no se instala ni escribe. Las claves `shell.*`, `waybar.position` y campos con ramas condicionales también contrastan referencias de plantilla y generadores Python; el JSON distingue `components`, `direct_components`, `conditional_components` y `render_changed_components`. `waybar.position` incluye ambos paneles porque leen la geometría emergente compartida generada para Waybar.

## Claves sin consumidor derivable en el perfil actual

Se clasificaron como solo validadas/no consumidas; quedan fuera de la aplicación automática hasta confirmar un consumidor.
- `profile.name`
- `color.background_mantle_anchor`
- `color.background_crust_anchor`
- `color.background_surface0_anchor`
- `color.background_surface1_anchor`
- `color.background_surface2_anchor`
- `color.background_dialog_anchor`
- `color.background_dialog_surface_anchor`
- `color.dialog_background`
- `color.dialog_text`
- `color.dialog_surface`
- `color.dialog_hover_anchor`
- `shell.surfaces.overlay0_anchor`
- `shell.surfaces.overlay1_anchor`
- `ui.palette`
- `ui.alpha_tooltip`
- `ui.radius_panel_px`
- `ui.radius_dunst_px`
- `ui.border_width_wofi_px`
- `ui.radius_control_px`
- `ui.radius_wofi_window_px`
- `ui.radius_apps_panel_px`
- `ui.radius_apps_input_px`
- `ui.font_wofi`
- `ui.font_wofi_size_px`
- `ui.font_dunst_size_px`
- `terminal.palette`
- `waybar.background`
- `waybar.border`

## Recarga y avisos manuales

Mapa separado en `dependency_map.py` (`COMPONENT_NOTICES`): Hyprland requiere `hyprctl reload` y comprobación de errores; Waybar usa `SIGUSR2`; Dunst, `dunstctl reload`; los paneles se reinician; GTK/Qt abiertas y agente Polkit pueden necesitar reapertura/relectura.

**Protección de consola:** `components_for_key()` nunca permite aplicar `foot`/`btop` implícitamente. Solo claves `terminal.*`/`btop.*` pueden incluir esos destinos, y requieren `confirm_console=True`.

## Alcance del editor

«Aplicaciones de sistema» edita claves `ui.*` consumidas por GTK/Qt/diálogos. El grupo Shell tiene radios y tipografía propios; ambos grupos toman sus destinos de `dependency_map.py`.
