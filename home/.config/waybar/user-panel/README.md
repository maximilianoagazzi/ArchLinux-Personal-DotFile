# Waybar user panel

Panel de usuario abierto desde el nuevo botón Arch de Waybar. Sustituye el
panel de energía como referencia visual, pero es un proceso de un solo uso: no
queda ningún demonio ni sondeo cuando está cerrado.

## Archivos

| Ruta | Estado | Función |
| --- | --- | --- |
| `~/.config/waybar/user-panel/user-panel.c` | nuevo | Implementación GTK3 del panel, avatar, calendario y notificaciones. |
| `~/.config/waybar/user-panel/style.css` | nuevo | Paleta, superficie, tarjetas, scrollbar y tooltips. |
| `~/.local/bin/waybar-user-panel` | nuevo | Binario instalado (compilado desde el `.c`). |
| `~/.local/bin/waybar-button-hit` | nuevo | Clasifica clics de Apps/Arch leyendo la geometría viva de Waybar por AT-SPI. |
| `~/.local/bin/wofi-dismiss-outside` | modificado | Cierra Wofi o cambia entre Apps y Arch sin coordenadas fijas. |
| `~/.local/bin/waybar-user-panel-revert` | nuevo | Rollback completo del panel original. |
| `~/.config/waybar/modules.json` | modificado | Módulo `image` con el logo Arch delante de Apps. |
| `~/.config/waybar/style.css` | modificado | Cápsula del botón Arch y hover. |
| `~/.config/dunst/dunstrc` | nuevo | Paleta Mocha, `history_length = 50`, popups bajo la barra. |
| `~/.config/hypr/hyprland.lua` | modificado | Regla de capa para desactivar blur y animación del compositor. |

Respaldo sellado previo a los cambios:

```text
~/.local/share/waybar-user-panel-backup-20261031-210440
```

## Comportamiento

- El botón usa `image` de Waybar con `/usr/share/pixmaps/archlinux-logo.svg`
  (18 px). No se agregó ninguna fuente Nerd Font.
- Un clic lanza `~/.local/bin/waybar-user-panel`.
- El panel se abre debajo del botón, en `x=8`, `y=36`, ancho 336 px.
- Fondo `rgba(30, 30, 46, 0.91)`, esquinas redondeadas y sin borde. Sin blur
  ni sombras.
- Animación de apertura `GtkRevealer` de 180 ms. Al cerrar, el proceso espera
  el cierre de 150 ms y termina; no queda proceso ni capa.
- Cierra con clic fuera o `Escape`; ese clic se consume.
- Una instancia por vez mediante `flock` en el runtime del usuario.

### Coordinación Apps / Arch y cierre por clic

`waybar-button-hit` obtiene `Apps`, `Arch` y el marco de Waybar desde el árbol
AT-SPI en cada clic; no usa posiciones enteras fijas ni el ancho histórico del
piloto Apps. `wofi-dismiss-outside` y el panel usan el mismo clasificador:

- con Wofi abierto, un clic en Apps lo cierra;
- un clic en Arch cierra Wofi y abre el panel después de 180 ms;
- un clic dentro de Wofi no lo cierra;
- un clic en otro módulo de Waybar o fuera de la barra cierra Wofi;
- con el panel abierto, Apps lo cierra y abre Wofi después de 220 ms;
- Arch y el exterior cierran el panel.

Ambos usan una gracia de 700 ms para que el mismo gesto que abrió un panel no
lo cierre. Solo hay un panel abierto a la vez.

### Transparencia medida

La superficie del panel usa `rgba(30, 30, 46, 0.91)`, exactamente igual que el
fondo de `apps.css`. Las tarjetas internas y los botones usan alfa 0.62 sobre
esa base (alfa efectiva 0.966), igual que las tarjetas de resultado de Wofi.

Medición sobre franjas verticales negras/blancas de 64 px, muestreando el mismo
píxel de interfaz en ambos fondos:

| Zona | Alfa efectiva |
| --- | --- |
| Base de Wofi | 0.9098 |
| Base del panel | 0.9098 |
| Tarjeta de notificación del panel | 0.9647 |
| Tarjeta de resultado de Wofi | 0.9658 |
| Página de calendario expandida | 0.9098 |

El borde del menú Wofi conserva su grosor de 1 px, pero es transparente para
mantener tamaño y posición del contenido. El panel no agrega ningún borde ni
overlay sobre la superficie.

Orden del contenido:

1. Avatar circular: `~/.face` si existe y es una imagen válida; si no, avatar
   genérico dibujado con Cairo.
2. Nombre de usuario.
3. Botones Settings, Task Manager y Calendar.
4. Notificaciones y calendario en una pila intercambiable.

Acciones:

- **Settings**: `/home/maxi/.local/bin/theme-editor` (editor de temas; el panel se cierra tras lanzarlo).
- **Task Manager**: `foot -e btop`.
- **Calendar**: calendario mensual integrado, en inglés, con navegación de mes
  y día actual resaltado. El mismo botón vuelve a Notifications.
- **Cada notificación**: botón `×` -> `dunstctl history-rm ID`.
- **Clear all**: `dunstctl history-clear` y estado vacío inmediato.
- Sin historial muestra `No notifications`.

Al abrir, se ejecuta primero `dunstctl close-all` para que los popups visibles
pasen al historial, y luego se lee `dunstctl history` una sola vez. El panel no
consulta Dunst mientras permanece abierto.

## Dependencias

No se instaló ningún paquete. Se usan paquetes ya presentes:

- `waybar 0.15.0-3`
- `dunst 1.13.2-3` (historial y `dunstctl`)
- `libnotify 0.8.9-1`
- `json-glib 1.10.8-1`
- `gtk-layer-shell 0.10.1-1`
- `gtk3 1:3.24.52-2`
- `foot 1.28.0-2`, `btop 1.4.7-1`, `nwg-look 1.2.1-1`

`gsimplecal` no se instaló: la instalación automática requería contraseña de
`sudo` y el calendario integrado evita un paquete, una ventana extra y problemas
de foco. Si se instala manualmente, ocupa **23,97 KiB de descarga** y
**58,68 KiB instalado**. El panel no lo usa.

Si se agrega manualmente, se puede quitar con:

```bash
sudo pacman -Rns gsimplecal
```

## Compilación

```bash
cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-user-panel \
  ~/.config/waybar/user-panel/user-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0 json-glib-1.0)
```

Compilación de pruebas, sin ejecutar Settings/Task Manager:

```bash
cc -O2 -Wall -Wextra -DUSER_PANEL_TEST \
  -o /tmp/waybar-user-panel-test \
  ~/.config/waybar/user-panel/user-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0 json-glib-1.0)

WAYBAR_USER_PANEL_TEST_LOG=/tmp/user-panel-actions.log \
  /tmp/waybar-user-panel-test --self-test
```

El módulo `image` de Waybar 0.15 necesita `interval` explícito. Sin él, la barra
entra en un bucle de CPU y la superficie queda con `alpha: 0`. Producción usa
`interval: 86400`; no quitar esa clave.

## Medidas verificadas

Pantalla 1280x720, escala 1, barra de 36 px:

| Estado | Tamaño del panel |
| --- | --- |
| Vacío | 336 x 273 px |
| Una notificación corta | 336 x 314 px (varía con el texto) |
| Ocho notificaciones | 336 x 484 px (máximo) |
| Calendario | 336 x 425 px |

La lista de notificaciones tiene un máximo de 250 px de alto y scroll vertical.
Los popups de Dunst quedan en `x≈946`, `y=44`, ancho 320, borde lavanda de 1 px
y radio 12 px.

## Pruebas realizadas

- Compilación limpia con `-Wall -Wextra`, también con `-DUSER_PANEL_TEST`.
- Apertura directa desde la ruta instalada, vacía, con 1, 2 y 8 notificaciones.
- Altura máxima y recorte con scroll en el caso de 8 notificaciones.
- Calendario de octubre de 2026, día actual resaltado y cambio de mes.
- `Escape` cierra y el proceso/layer desaparecen; `hyprctl layers` queda sin
  `waybar-user-panel`.
- El clic fuera se probó llamando al mismo handler de la superficie en el
  binario de test; el proceso se cerró igual que con `Escape`.
- Log de acciones del binario de test: `settings`, `task-manager`,
  `dismiss-notification`, `clear-all`.
- Popup normal de Dunst con paleta, borde y posición final.
- Avatar temporal en `~/.face` recortado en círculo; la imagen temporal se
  eliminó y `~/.face` vuelve a no existir.
- Comparación `pacman -Qqe` antes/después: sin altas ni bajas de paquetes.
- Sin proceso `waybar-user-panel` cuando el panel está cerrado.
- AT-SPI devolvió Apps `[46,5,45,26]`, Arch `[10,5,36,26]` y Waybar
  `[0,0,1280,36]`; las pruebas de clasificación acertaron en las cuatro zonas.
- Wofi abierto: Apps lo cerró; Arch lo cerró y abrió exactamente un panel;
  un clic interior lo dejó abierto; otro módulo de Waybar y el exterior lo
  cerraron.
- El self-test emitió dos veces la señal `clicked` del botón Calendar:
  `notifications -> calendar -> notifications`, con `active=0/1/0`.
- El mismo self-test hizo un clic sintético en Apps y registró
  `apps-after-panel`, la ruta que cierra el panel y lanza Wofi.
- La superficie y la página de calendario dieron alfa efectiva 0.9098; las
  tarjetas 0.9647. El borde degradado de 1 px quedó visible sobre la superficie.

- Se probaron clics de puntero reales mediante un dispositivo uinput temporal:
  Settings y Task Manager ejecutaron sus comandos; Calendar abrió y cerró la
  página integrada; un clic interior no cerró el panel; el exterior y Escape
  sí lo cerraron; Arch abrió y cerró el panel.
- Se eliminaron los marcos visibles. Wofi sigue midiendo exactamente
  `372x342`; el panel mantiene `336x273` vacío y `336x425` con el calendario.
- Se enviaron tres avisos Dunst (corto, largo y `CRITICAL`): se verificaron los
  tres popups en la esquina superior derecha y los tres IDs `16`, `17` y `18`
  en el historial. El usuario confirmó que también aparecieron en el panel.

### Registro de corrección 2026-10-31

El manejador global no cerraba el panel: cuando Wofi no estaba ejecutándose,
terminaba sin actuar. El borde del panel era un `GtkDrawingArea` de tamaño
completo agregado por encima del contenido, que interceptaba los clics de los
botones. Además, las coordenadas de `button-release-event` propagadas desde un
botón eran relativas al hijo, por lo que Calendar se interpretaba como clic
exterior. Se quitó el overlay y ahora la detección de interior usa el widget
real del evento, con coordenadas como respaldo para eventos sintéticos.

Los archivos editados tienen copias laterales con sufijo
`.bak.no-border-20261031-221500`. Para revertir solo esta tarea:

```bash
stamp=no-border-20261031-221500
cp -p ~/.config/wofi/apps.css.bak.$stamp ~/.config/wofi/apps.css
cp -p ~/.config/waybar/user-panel/style.css.bak.$stamp \
      ~/.config/waybar/user-panel/style.css
cp -p ~/.config/waybar/user-panel/user-panel.c.bak.$stamp \
      ~/.config/waybar/user-panel/user-panel.c
cp -p ~/.config/waybar/user-panel/README.md.bak.$stamp \
      ~/.config/waybar/user-panel/README.md
cp -p ~/.local/bin/waybar-user-panel.bak.$stamp \
      ~/.local/bin/waybar-user-panel
```

## Rollback

```bash
~/.local/bin/waybar-user-panel-revert
```

El script:

1. guarda el estado nuevo en `~/.local/share/waybar-user-panel-revert-FECHA`
2. restaura `config`, `modules.json`, `style.css` y `hyprland.lua`
3. elimina el binario, `user-panel/` y el `dunstrc` nuevo
4. recarga Hyprland, reinicia Dunst si está activo y reinicia Waybar

También acepta `--dry-run`.

Las correcciones posteriores del 2026-10-31 tienen copias laterales con sufijo
`.bak.20261031-214014`:

- `~/.config/waybar/user-panel/user-panel.c.bak.20261031-214014`
- `~/.config/waybar/user-panel/style.css.bak.20261031-214014`
- `~/.config/waybar/user-panel/README.md.bak.20261031-214014`
- `~/.local/bin/wofi-dismiss-outside.bak.20261031-214014`
- `~/.local/bin/waybar-user-panel.bak.20261031-214014`

`waybar-button-hit` no existía antes. Si se quiere revertir solo el enrutado
dinámico, restaurar el handler desde su copia y quitar el helper:

```bash
cp -p ~/.local/bin/wofi-dismiss-outside.bak.20261031-214014 \
      ~/.local/bin/wofi-dismiss-outside
rm -f ~/.local/bin/waybar-button-hit
```

Rollback manual equivalente:

```bash
backup="$HOME/.local/share/waybar-user-panel-backup-20261031-210440"
rm -f "$HOME/.local/bin/waybar-user-panel"
rm -rf "$HOME/.config/waybar/user-panel"
rm -f "$HOME/.config/dunst/dunstrc"
cp -p "$backup/config/waybar/config" "$HOME/.config/waybar/config"
cp -p "$backup/config/waybar/modules.json" "$HOME/.config/waybar/modules.json"
cp -p "$backup/config/waybar/style.css" "$HOME/.config/waybar/style.css"
cp -p "$backup/config/hypr/hyprland.lua" "$HOME/.config/hypr/hyprland.lua"
hyprctl reload
systemctl --user restart dunst.service
pkill -x waybar; setsid -f waybar >/dev/null 2>&1
```

El backup también contiene el `dunstrc` original del sistema como referencia.
