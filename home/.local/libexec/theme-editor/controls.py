"""Declarative controls for the theme editor's system-applications group."""

from dataclasses import dataclass
import re


COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class Control:
    id: str
    key: str
    section: str
    title: str
    description: str
    type: str
    validation: str
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    choices: tuple[str, ...] = ()
    choice_labels: tuple[str, ...] = ()
    allow_global: bool = False
    inherit_from: str | None = None
    advanced: bool = False

    def validate(self, value):
        if self.allow_global and isinstance(value, str) and value.lower() == "global":
            return True
        if self.type == "color":
            return isinstance(value, str) and bool(COLOR_PATTERN.fullmatch(value))
        if self.type == "optional_color":
            return value == "" or (
                isinstance(value, str) and bool(COLOR_PATTERN.fullmatch(value))
            )
        if self.type == "hex_alpha":
            return isinstance(value, str) and bool(
                re.fullmatch(r"[0-9a-fA-F]{2}", value)
            )
        if self.type == "alpha":
            return (
                isinstance(value, (int, float)) and not isinstance(value, bool)
                and self.minimum <= value <= self.maximum
            )
        if self.type == "integer":
            return (
                isinstance(value, int) and not isinstance(value, bool)
                and (self.minimum is None or value >= self.minimum)
                and (self.maximum is None or value <= self.maximum)
            )
        if self.type == "number":
            return (
                isinstance(value, (int, float)) and not isinstance(value, bool)
                and (self.minimum is None or self.minimum <= value)
                and (self.maximum is None or value <= self.maximum)
            )
        if self.type == "text":
            return isinstance(value, str) and bool(value.strip())
        if self.type == "boolean":
            return isinstance(value, bool)
        if self.type == "list":
            return str(value) in self.choices
        return False


def color(key, section, title, description, *, allow_global=False):
    inheritance = "color #RRGGBB o Heredar" if allow_global else "#RRGGBB"
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="color", validation=inheritance,
        allow_global=allow_global,
    )


def optional_color(key, section, title, description):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="optional_color",
        validation="#RRGGBB o vacío para heredar el fondo de la terminal",
    )


def alpha(key, section, title, description, *, allow_global=False,
          inherit_from=None):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description,
        type="alpha", validation="número entre 0 y 1",
        minimum=0.0, maximum=1.0, step=0.01,
        allow_global=allow_global, inherit_from=inherit_from,
    )


def integer(key, section, title, description, maximum=128):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="integer",
        validation=f"entero entre 0 y {maximum}",
        minimum=0, maximum=maximum, step=1,
    )


def number(key, section, title, description, maximum=128):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="number",
        validation=f"número entre 0 y {maximum}",
        minimum=0, maximum=maximum, step=0.5,
    )


def text(key, section, title, description):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="text",
        validation="texto no vacío",
    )


def hex_alpha(key, section, title, description):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="hex_alpha",
        validation="dos dígitos hexadecimales (00–FF)",
    )


def boolean(key, section, title, description, *, advanced=False):
    return Control(
        id=key, key=key, section=section, title=title,
        description=description, type="boolean", validation="true o false",
        advanced=advanced,
    )


WINDOW_CONTROLS = (
    color("window_border.active_start", "Bordes", "Inicio del color activo",
          "Primer color del gradiente del borde de ventanas enfocadas."),
    color("window_border.active_end", "Bordes", "Fin del color activo",
          "Segundo color del gradiente del borde de ventanas enfocadas."),
    hex_alpha("window_border.active_alpha", "Bordes", "Opacidad del borde activo",
              "Alfa hexadecimal compartida por los dos colores del gradiente activo."),
    color("window_border.inactive", "Bordes", "Color inactivo",
          "Color del borde de ventanas que no tienen el foco."),
    hex_alpha("window_border.inactive_alpha", "Bordes", "Opacidad del borde inactivo",
              "Alfa hexadecimal del borde de ventanas sin foco."),
    integer("hyprland.border_size", "Bordes", "Grosor del borde",
            "Grosor global del borde de las ventanas Hyprland."),
    integer("hyprland.border_angle", "Bordes", "Ángulo del gradiente",
            "Ángulo del gradiente del borde activo."),
    integer("hyprland.rounding", "Bordes", "Radio de esquinas",
            "Radio global de las esquinas de las ventanas."),
    integer("hyprland.rounding_power", "Bordes", "Curva de esquinas",
            "Exponente que define la forma del redondeo de ventanas."),
    boolean("blur.blur_enabled", "Desenfoque", "Desenfoque activado",
            "Activa el blur global de Hyprland; también afecta el blur de terminales."),
    Control(
        id="blur.blur_size", key="blur.blur_size", section="Desenfoque",
        title="Tamaño del desenfoque",
        description="Radio/tamaño del blur de las decoraciones de ventanas.",
        type="integer", validation="entero entre 0 y 128",
        minimum=0, maximum=128, step=1, advanced=True,
    ),
    Control(
        id="blur.blur_passes", key="blur.blur_passes", section="Desenfoque",
        title="Pasadas del desenfoque",
        description="Cantidad de pasadas de blur; puede afectar el costo de renderizado.",
        type="integer", validation="entero entre 0 y 128",
        minimum=0, maximum=128, step=1, advanced=True,
    ),
    boolean("hyprland.bar_blur", "Desenfoque", "Desenfoque de barras",
            "Activa el blur detrás de las barras de título Hyprbars.",
            advanced=True),
    integer("hyprland.bar_height", "Barras de título", "Altura",
            "Altura de las barras de título Hyprbars; no cambia la barra del escritorio."),
    boolean("hyprland.bar_title_enabled", "Barras de título", "Mostrar título",
            "Muestra u oculta el texto del título de la ventana en Hyprbars."),
    integer("hyprland.bar_text_size", "Barras de título", "Tamaño del texto",
            "Tamaño del título de ventana dibujado por Hyprbars."),
    text("hyprland.bar_text_font", "Barras de título", "Fuente del texto",
         "Familia tipográfica del título de ventana de Hyprbars."),
    text("hyprland.bar_buttons_alignment", "Barras de título",
         "Alineación de botones",
         "Alineación de los botones de control dentro de Hyprbars."),
    integer("hyprland.bar_padding", "Barras de título", "Espaciado de la barra",
            "Padding general de los contenidos de Hyprbars."),
    integer("hyprland.bar_button_padding", "Barras de título",
            "Espaciado de botones", "Padding de los botones de Hyprbars."),
    integer("hyprland.button_size", "Barras de título", "Tamaño de botones",
            "Tamaño de los botones cerrar, maximizar y minimizar de Hyprbars."),
    boolean("hyprland.bar_part_of_window", "Barras de título",
            "Barra como parte de la ventana",
            "Indica si Hyprbars forma parte de la geometría de la ventana."),
    boolean("hyprland.bar_precedence_over_border", "Barras de título",
            "Prioridad sobre el borde",
            "Define si la barra Hyprbars prevalece sobre el borde de la ventana."),
)
WINDOW_CONTROL_KEYS = frozenset(control.key for control in WINDOW_CONTROLS)

CONSOLE_CONTROLS = (
    color(
        "terminal.background", "Colores de Foot", "Fondo",
        "Fondo de Foot y de su barra de título Hyprbars; cambiarlo puede requerir recargar Hyprland.",
    ),
    color(
        "terminal.foreground", "Colores de Foot", "Texto",
        "Color principal del texto de Foot; también alimenta el texto principal de btop.",
    ),
    color(
        "terminal.cursor", "Colores de Foot", "Cursor",
        "Color del cursor en Foot.",
    ),
    color(
        "terminal.selection", "Colores de Foot", "Fondo de selección",
        "Selección de Foot y btop; también es fallback del color de selección Qt.",
    ),
    color(
        "terminal.selection_text", "Colores de Foot", "Texto seleccionado",
        "Texto seleccionado en Foot y btop; también es fallback del texto seleccionado Qt.",
    ),
    alpha(
        "ui.alpha_terminal", "Colores de Foot", "Transparencia de Foot",
        "Alfa del fondo de Foot; también fija la transparencia de la barra de título Hyprbars de Foot y puede requerir recargar Hyprland.",
    ),
    *(
        color(
            f"terminal.ansi_regular{index}", "Paleta de 16 colores",
            f"Color normal {index}",
            f"Color ANSI normal {index} de Foot"
            + (" y btop." if index else "."),
        )
        for index in range(8)
    ),
    *(
        color(
            f"terminal.ansi_bright{index}", "Paleta de 16 colores",
            f"Color brillante {index}",
            f"Color ANSI brillante {index} de Foot y btop.",
        )
        for index in range(8)
    ),
    boolean(
        "terminal.ansi_follow_accent", "Paleta de 16 colores",
        "Derivar azul y magenta del acento",
        "Hace que los colores ANSI azul y magenta (normal y brillante) de Foot sigan el acento del tema.",
    ),
    text(
        "terminal.font", "Tipografía y espacio", "Fuente de Foot",
        "Fuente y tamaño tipográfico de Foot, según la sintaxis de font de Foot.",
    ),
    text(
        "terminal.pad", "Tipografía y espacio", "Espaciado de Foot",
        "Padding y comportamiento de centrado de Foot.",
    ),
    boolean(
        "terminal.blur", "Desenfoque de Foot", "Desenfoque de Foot",
        "Foot solo tiene blur si blur.blur_enabled también está activo.",
    ),
    optional_color(
        "btop.background", "btop", "Fondo propio",
        "Color de fondo de btop; vacío hereda el fondo de la terminal.",
    ),
    color(
        "btop.cpu_box", "btop", "Recuadro de CPU",
        "Color del contorno del recuadro de CPU en btop; no cambia los colores de sus gráficas.",
        allow_global=True,
    ),
    color(
        "btop.mem_box", "btop", "Recuadro de memoria",
        "Color del contorno del recuadro de memoria en btop; no cambia el relleno de las gráficas.",
        allow_global=True,
    ),
    color(
        "btop.net_box", "btop", "Recuadro de red",
        "Color del contorno del recuadro de red en btop; no cambia los colores de tráfico.",
        allow_global=True,
    ),
    color(
        "btop.proc_box", "btop", "Recuadro de procesos",
        "Color del contorno del recuadro de procesos en btop; no cambia el texto apagado de los procesos.",
        allow_global=True,
    ),
    color(
        "btop.div_line", "btop", "Línea divisoria",
        "Color de las líneas divisorias entre paneles de btop.",
        allow_global=True,
    ),
)
CONSOLE_CONTROL_KEYS = frozenset(control.key for control in CONSOLE_CONTROLS)


SHELL_CONTROLS = (
    color(
        "shell.accent", "Colores", "Acento de Shell",
        "Resaltados, selecciones, foco, botones destacados y barras de progreso "
        "de Waybar, Wofi, paneles y demás componentes Shell. No afecta GTK/Qt.",
    ),
    color(
        "shell.background", "Colores", "Fondo principal",
        "Fondo de Waybar, Wofi, paneles, wlogout, notificaciones Dunst e "
        "iconos del escritorio. No afecta apps GTK/Qt ni Foot.",
    ),
    number(
        "shell.radius_panel_px", "Aspecto", "Radio de panel",
        "Waybar, Power Panel y wlogout cuando no tienen un radio propio.",
    ),
    number(
        "shell.radius_dunst_px", "Aspecto", "Radio de notificaciones",
        "Dunst y menús/tooltips de desktop-icons.",
    ),
    number(
        "shell.radius_control_px", "Aspecto", "Radio de controles",
        "Tooltips de Waybar, controles Wofi, Power Panel, wlogout y celdas "
        "de desktop-icons.",
    ),
    number(
        "shell.radius_wofi_window_px", "Aspecto", "Radio de menú de escritorio",
        "Radio de los menús contextuales de desktop-icons.",
    ),
    number(
        "shell.radius_apps_panel_px", "Aspecto", "Radio de panel Wofi Apps",
        "Radio de las ventanas de Wofi Apps y Wofi Style.",
    ),
    number(
        "shell.radius_apps_input_px", "Aspecto", "Radio de búsqueda Wofi",
        "Radio del campo de búsqueda de Wofi Apps y Wofi Style.",
    ),
    text(
        "shell.font", "Tipografía", "Fuente de Shell",
        "Waybar, Wofi, Power Panel, Dunst y desktop-icons; cada componente "
        "con una fuente explícita conserva esa fuente.",
    ),
    number(
        "shell.font_size_apps_px", "Tipografía", "Tamaño de fuente de Shell",
        "Tamaño usado por Wofi, menús de desktop-icons y los selectores "
        "Waybar que hoy tienen tamaño configurable.",
    ),
    number(
        "shell.font_size_dunst_px", "Tipografía", "Tamaño de fuente de Dunst",
        "Tamaño de fuente de las notificaciones Dunst.",
    ),
    alpha(
        "shell.alpha_window", "Transparencias", "Opacidad de ventanas",
        "Transparencia de las superficies principales de Waybar, Wofi, paneles, "
        "wlogout, Dunst y escritorio.",
    ),
    alpha(
        "shell.alpha_input", "Transparencias", "Opacidad de búsqueda",
        "Fondo del campo de búsqueda de Wofi Apps; el campo de Wofi clásico "
        "conserva su valor fijo.",
    ),
    alpha(
        "shell.alpha_hover", "Transparencias", "Opacidad al resaltar",
        "Resaltados de Power Panel, User Panel, wlogout y Wofi.",
    ),
    alpha(
        "shell.alpha_tooltip", "Transparencias", "Opacidad de tooltips",
        "Tooltips de Waybar, User Panel y Wofi Apps.",
    ),
    Control(
        id="waybar.position", key="waybar.position", section="Waybar",
        title="Posición",
        description=(
            "Ubica Waybar arriba o abajo. También recoloca los menús emergentes "
            "Wofi y al reiniciarse, los paneles de energía y usuario; no cambia "
            "Dunst, desktop-icons ni reglas de Hyprland. Vista previa: ↑ / ↓."
        ),
        type="list", validation="top o bottom",
        choices=("top", "bottom"),
        choice_labels=("Arriba", "Abajo"),
    ),
    Control(
        id="waybar.taskbar_style", key="waybar.taskbar_style",
        section="Waybar", title="Estilo de iconos de ventana",
        description=(
            "Cambia solo los seis selectores de ventanas de Waybar: modo 1 "
            "muestra glifos; modo 2, iconos de aplicaciones. "
            "Vista previa:  → icono de aplicación."
        ),
        type="list", validation="modo 1 o modo 2",
        choices=("1", "2"),
        choice_labels=("Modo 1", "Modo 2"),
    ),
)


CONTROLS = (
    color(
        "ui.accent", "Colores", "Acento de aplicaciones",
        "Selección, foco y enlaces de GTK3/4, Qt/Kvantum y diálogos. "
        "No afecta componentes Shell ni Foot/btop.",
    ),
    color(
        "ui.app_background", "Colores", "Fondo de aplicaciones",
        "Fondo de GTK3/4, Qt y diálogos del sistema; también se usa en las "
        "barras de título de Hyprland. No afecta Waybar, Wofi ni los paneles.",
    ),
    color(
        "ui.app_text", "Colores", "Texto de aplicaciones",
        "Texto principal de GTK3/4, Qt, diálogos del sistema y wlogout.",
    ),
    color(
        "ui.control_bg", "Colores", "Fondo de controles",
        "Fondo de entradas y botones en GTK3/4, Qt y diálogos del sistema.",
        allow_global=True,
    ),
    color(
        "ui.muted_text", "Colores", "Texto secundario",
        "Texto secundario en GTK3/4, Qt y diálogos del sistema.",
        allow_global=True,
    ),
    color(
        "ui.selection", "Colores", "Fondo de selección",
        "Selecciones en GTK3/4, Qt y diálogos del sistema.",
        allow_global=True,
    ),
    color(
        "ui.selection_text", "Colores", "Texto seleccionado",
        "Texto seleccionado en GTK3/4, Qt y diálogos del sistema.",
        allow_global=True,
    ),
    color(
        "ui.hover", "Colores", "Fondo al pasar el puntero",
        "Resaltado al pasar el puntero en GTK3/4, Qt y diálogos del sistema.",
        allow_global=True,
    ),
    color(
        "ui.border", "Colores", "Bordes",
        "Bordes de controles en GTK3/4, Qt y diálogos del sistema.",
        allow_global=True,
    ),
    alpha(
        "ui.alpha_window", "Transparencias", "Opacidad de ventanas",
        "Fondos GTK3/4, Qt y diálogos; también barras de título de Hyprland. "
        "No afecta Waybar, Wofi ni los paneles.",
    ),
    alpha(
        "ui.alpha_input", "Transparencias", "Opacidad de entradas",
        "Campos de entrada de diálogos del sistema.",
    ),
    alpha(
        "ui.alpha_hover", "Transparencias", "Opacidad de resaltado",
        "Botones de diálogos del sistema.",
    ),
    text(
        "ui.font", "Aspecto", "Fuente de aplicaciones",
        "Fuente configurada para GTK3 y Qt/KDE. No controla la tipografía Shell.",
    ),
    integer(
        "ui.font_size_base_px", "Aspecto", "Tamaño base de fuente",
        "Tamaño base en píxeles para aplicaciones Qt.",
    ),
    integer(
        "ui.font_size_apps_px", "Aspecto", "Tamaño de fuente de aplicaciones",
        "Tamaño de fuente GTK3; Qt/KDE usa ui.font_size_base_px. No afecta Shell.",
    ),
    Control(
        id="qt.style", key="qt.style", section="Aspecto",
        title="Estilo de widgets Qt",
        description="Estilo visual de los widgets Qt.",
        type="list", validation="kvantum, kvantum-dark o Fusion",
        choices=("kvantum", "kvantum-dark", "Fusion"),
    ),
    text(
        "qt.icon_theme", "Aspecto", "Tema de iconos Qt",
        "Nombre del tema de iconos que usarán las aplicaciones Qt.",
    ),
    color(
        "system_dialog.background", "Diálogos y contraseña",
        "Fondo de diálogos", "Fondo de los diálogos del sistema.",
        allow_global=True,
    ),
    color(
        "system_dialog.polkit_background", "Diálogos y contraseña",
        "Fondo del cuadro de contraseña",
        "Fondo específico del agente de autenticación Polkit.",
        allow_global=True,
    ),
    color(
        "system_dialog.text", "Diálogos y contraseña",
        "Texto de diálogos", "Color de texto en los diálogos del sistema.",
        allow_global=True,
    ),
    alpha(
        "system_dialog.alpha", "Diálogos y contraseña",
        "Opacidad del fondo", "Opacidad del fondo de los diálogos.",
        allow_global=True, inherit_from="ui.alpha_window",
    ),
    alpha(
        "system_dialog.entry_alpha", "Diálogos y contraseña",
        "Opacidad de entradas", "Opacidad de los campos de entrada.",
        allow_global=True, inherit_from="ui.alpha_input",
    ),
    alpha(
        "system_dialog.button_alpha", "Diálogos y contraseña",
        "Opacidad de botones",
        "Opacidad de los botones. Bajarla en el cuadro de contraseña puede "
        "afectar la legibilidad.",
        allow_global=True, inherit_from="ui.alpha_hover",
    ),
    integer(
        "system_dialog.radius_px", "Diálogos y contraseña",
        "Radio del diálogo", "Redondeo de las esquinas del diálogo.",
    ),
    integer(
        "system_dialog.control_radius_px", "Diálogos y contraseña",
        "Radio de controles", "Redondeo de botones y entradas del diálogo.",
    ),
    Control(
        id="system_dialog.font_size_px", key="system_dialog.font_size_px",
        section="Diálogos y contraseña", title="Tamaño de fuente",
        description="Tamaño de fuente en píxeles para los diálogos.",
        type="number", validation="número entre 0 y 128",
        minimum=0.0, maximum=128.0, step=0.1,
    ),
    text(
        "system_dialog.font", "Diálogos y contraseña",
        "Fuente principal", "Fuente principal de los diálogos.",
    ),
    text(
        "system_dialog.font_fallback", "Diálogos y contraseña",
        "Fuente alternativa", "Fuente de respaldo si falta un carácter.",
    ),
)

CONTROLS = CONTROLS + SHELL_CONTROLS + WINDOW_CONTROLS + CONSOLE_CONTROLS

CONTROL_BY_KEY = {control.key: control for control in CONTROLS}


def validate_control_table():
    supported = {
        "color", "optional_color", "hex_alpha", "alpha", "integer", "number",
        "text", "boolean", "list",
    }
    keys = set()
    for control in CONTROLS:
        if control.type not in supported:
            raise ValueError(f"tipo de control no soportado: {control.type}")
        if control.key != control.id or control.key in keys:
            raise ValueError(f"id/key duplicado o inconsistente: {control.key}")
        keys.add(control.key)
        if control.allow_global and not control.validation:
            raise ValueError(f"{control.key}: falta validación para Heredar")
        if control.type == "alpha" and (
            control.minimum != 0.0 or control.maximum != 1.0
        ):
            raise ValueError(f"{control.key}: alpha debe cubrir 0..1")
        if control.type in {"integer", "number"} and (
            control.minimum is None or control.maximum is None
        ):
            raise ValueError(f"{control.key}: rango numérico incompleto")
    return True


validate_control_table()
