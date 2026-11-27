# waybar-power-panel

Panel flotante vertical compacto para el botón de apagado de Waybar.

## Comportamiento

- Al pasar el cursor por el extremo derecho de la barra aparece el panel.
- Se mantiene abierto mientras el cursor esté sobre el botón o el panel.
- Los cuatro botones muestran sólo su ícono y conservan sus colores.
- Cada ícono tiene un tooltip en inglés: `Shut down`, `Restart`, `Sleep` y
  `Log out`.
- Se despliega de arriba hacia abajo con un `GtkRevealer` de 300 ms.
- Empieza a cerrarse 300 ms después de salir; el cierre animado dura 180 ms.
- Un clic fuera también cierra el panel con la animación breve y consume ese
  primer clic.
- Las cuatro acciones sólo se ejecutan con clic:
  - Shut down: `systemctl poweroff`
  - Restart: `systemctl reboot`
  - Sleep: `systemctl suspend`
  - Log out: `hyprctl dispatch 'hl.dsp.exit()'` (sintaxis Lua de Hyprland 0.56.2)
- Las acciones se ejecutan directamente, sin diálogo de confirmación.
- Un clic en el botón de apagado sigue abriendo `wlogout --protocol layer-shell`.
- Las acciones y el clic en el botón de apagado cierran el panel de inmediato
  para no cubrir `wlogout` ni demorar la acción.

Medidas actuales (ajuste sobre la versión chica de 20×56):

- Botón real de apagado en Waybar: **20×26 px** (incluye su relleno horizontal
  de 6 px), en `x=1248, y=5`. Su centro está en `x=1258`.
- Resultado actual: panel **34×99 px**, botón **34×24 px**, ícono **15 px**,
  separación entre botones **1 px** y borde del marco **0.84 px**. Los radios
  efectivos quedaron en **15 px** para el panel y **11 px** para los botones:
  cerca del 10 % menos que el redondeo visible anterior (17/12 px), sin tocar
  otras medidas. No hay margen interno adicional.
- El área de clic mide **34×24 px**, con 9.5 px horizontales y 4.5 px
  verticales alrededor del ícono de 15 px. El hueco visual entre glifos es
  **10 px**: 9 px que deja el botón escalado más 1 px de separación.
- El espaciado configurable se calculó como el 10 % del hueco base de 5 px
  (14 − 9): 0.5 px, redondeado a **1 px** porque la asignación de GTK es
  entera. Por eso el valor de `PANEL_ICON_SPACING` es 1.
- El panel va de `x=1241` a `x=1274` y de `y=32` a `y=130`; sigue centrado
  en `x=1258` y pegado a la cápsula de la barra (`y=32`). Su ancho es el
  **80.95 %** de los 42 px del paso 1: 33.6 px redondeados a 34 px.
- Referencia histórica: el paso 1 medía 42×117 px, con botones 40×28 px,
  ícono 18 px y separación 1 px; la versión chica medía 20×56 px.
- La animación (300 ms de apertura, 180 ms de cierre), los tooltips nativos,
  los colores, el hover y las acciones no cambiaron. La regla de layer de
  Hyprland sigue con `blur = false` y `no_anim = true`, por lo que no se
  modifican las animaciones de Wofi ni de otras capas.

### Variables de ajuste

Están al inicio de `power-panel.c`, en el bloque `Ajustes rápidos del panel`:

```c
#define PANEL_SCALE 1.68f
#define PANEL_ICON_SPACING 1
```

- `PANEL_SCALE`: escala general. `1.0` deja el ancho base de 20 px; `1.68`
  lleva el panel a 34 px y escala íconos, botones, borde, radios, ancho y
  alto en proporción.
- `PANEL_ICON_SPACING`: píxeles extra de separación vertical entre botones.
  `0` los deja pegados; `1` es el valor actual.

Los tamaños de botones, íconos, borde y radios se generan desde estas
variables en C y sobrescriben los valores base de `style.css`. Para afinar,
alcanza con cambiar el `#define` y recompilar/reiniciar el daemon; no hay que
editar tamaños en el CSS.

El panel usa una surface transparente a pantalla completa para detectar clics
fuera del panel. Mientras el panel está abierto o terminando su animación de
cierre, el primer clic fuera se consume y no pasa a la ventana de abajo.

## Archivos

- `~/.config/waybar/power-panel/power-panel.c`: daemon en C.
- `~/.config/waybar/power-panel/style.css`: estilos del panel y tooltips.
- `~/.local/bin/waybar-power-panel`: binario compilado.
- `~/.config/hypr/hyprland.lua`: autostart y layer rule.

No se modificaron `~/.config/waybar/config`, `~/.config/waybar/modules.json`
ni `~/.config/waybar/style.css`. Tampoco se cambiaron la resolución ni la
escala.

## Dependencias

No se instalaron paquetes nuevos. Para compilar se usan `gcc`, `pkg-config`,
`gtk+-3.0` y `gtk-layer-shell-0`, que ya estaban instalados. Los íconos usan
la fuente Font Awesome 7 ya presente en el sistema.

## Compilar

```sh
cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-power-panel \
  ~/.config/waybar/power-panel/power-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)
chmod 755 ~/.local/bin/waybar-power-panel
```

Para iniciarlo manualmente:

```sh
~/.local/bin/waybar-power-panel
```

El autostart está en `hyprland.lua`, dentro del handler `hyprland.start`.

## Prueba sin ejecutar acciones

Compilar una copia de test y usar el log de acciones:

```sh
cc -O2 -Wall -Wextra -DPOWER_PANEL_TEST \
  -o /tmp/waybar-power-panel-test \
  ~/.config/waybar/power-panel/power-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)

WAYBAR_POWER_PANEL_TEST_LOG=/tmp/power-panel-actions.log \
  /tmp/waybar-power-panel-test --self-test
```

El self-test debe registrar los cinco comandos: poweroff, reboot, suspend,
logout y wlogout. No ejecuta las acciones reales.

Para diagnóstico opcional:

```sh
WAYBAR_POWER_PANEL_DEBUG=1 ~/.local/bin/waybar-power-panel
```

## Verificación realizada

- Geometría real de `#custom-power` medida con AT-SPI: 20×26 px, centro
  `x=1258`; la cápsula del grupo termina en `y=32`.
- Paso 1 histórico medido con AT-SPI: panel 42×117 px en `x=1237, y=32`;
  cuatro botones de 40×28 px, con 1 px de separación.
- Resultado actual medido con AT-SPI: panel 34×99 px en `x=1241, y=32`;
  cuatro botones de 34×24 px en `y=32, 57, 82 y 107`. El centro sigue en
  `x=1258` y el panel queda pegado en `y=32`; el ancho es 34/42 = 80.95 %
  del paso 1.
- El CSS escalado se cargó sin advertencias: ícono de 15 px, borde de
  0.84 px y radios de 15/11 px generados desde `PANEL_SCALE`.
- Hover verificado con captura: la fila apuntada mantiene el color `surface1`
  y las demás conservan `crust`; no cambiaron colores ni comportamiento.
- Tooltips nativos en inglés verificados sobre los cuatro botones:
  `Shut down`, `Restart`, `Sleep` y `Log out`. Conservan su tamaño de texto,
  no se recortan y no queda ningún texto de interfaz en español.
- La animación de 300/180 ms y el retardo de cierre de 300 ms siguen iguales.
- Self-test ejecutado sin acciones reales; registró los cinco comandos:
  `poweroff`, `reboot`, `suspend`, `logout` y `wlogout`.
- No se pudieron inyectar clics reales de mouse en la sesión; el self-test
  valida las acciones y la lógica de clics. La prueba final de clic y la
  sensación de la animación queda para uso normal.

## Capturas

- Paso 1 histórico, panel 42×117:
  `/tmp/opencode/power-panel-check/power-panel-step1-42x117.png`
- Versión chica anterior, panel 20×56:
  `/tmp/opencode/power-panel-check/power-panel-final-20x56-8x.png`
- Panel actual 34×99 con radios 15/11, recorte ajustado 1×:
  `/tmp/opencode/power-panel-check/power-panel-radius-34x99.png`
- Panel actual 34×99 con radios 15/11, ampliado 8×:
  `/tmp/opencode/power-panel-check/power-panel-radius-34x99-8x.png`
- Tooltip actual en inglés (`Shut down`):
  `/tmp/opencode/power-panel-check/radius-tooltip-shutdown.png`

## Backups y reversión

Backups creados antes de este ajuste:

```text
~/.config/waybar/power-panel/power-panel.c.bak.20261026-124709
~/.config/waybar/power-panel/style.css.bak.20261026-124709
~/.config/waybar/power-panel/README.md.bak.20261026-124709
~/.config/waybar/power-panel/power-panel.c.bak.20261026-123446
~/.config/waybar/power-panel/style.css.bak.20261026-123446
~/.config/waybar/power-panel/README.md.bak.20261026-123446
~/.config/waybar/power-panel/power-panel.c.bak.20261026-121824
~/.config/waybar/power-panel/style.css.bak.20261026-121824
~/.config/waybar/power-panel/README.md.bak.20261026-121824
~/.config/waybar/power-panel/power-panel.c.bak.20261026-122034
~/.config/waybar/power-panel/style.css.bak.20261026-122034
~/.config/waybar/power-panel/README.md.bak.20261026-122034
~/.config/waybar/power-panel/power-panel.c.bak.20261026-120108
~/.config/waybar/power-panel/style.css.bak.20261026-120108
~/.config/waybar/power-panel/README.md.bak.20261026-120108
~/.config/waybar/power-panel/power-panel.c.bak.20261026-113227
~/.config/waybar/power-panel/style.css.bak.20261026-113227
~/.config/waybar/power-panel/README.md.bak.20261026-113227
~/.config/hypr/hyprland.lua.bak.20261026-110732
```

- `20261026-124709`: estado anterior a este ajuste: panel 34×99 px, radios
  efectivos 17/12 px y tooltips `Apagar`, `Reiniciar`, `Sleep`, `Log out`.
- `20261026-123446`: estado chico anterior a la escala (panel 20×56 px).
- `20261026-121824`: estado previo al paso 1 (panel 42×216 px).
- `20261026-122034`: estado del paso 1 (panel 42×117 px), antes del paso 2.
- `20261026-120108`: panel 78×149 px, anterior a esta serie.
- `20261026-113227`: iteración anterior.

Los backups incluyen el C, el CSS y el README. El binario no se versiona; se
regenera con el comando de compilación.

### Volver al estado anterior a este ajuste

Restaura el C, el CSS y el README de `20261026-124709` (panel 34×99 con los
radios y tooltips anteriores), recompila y reinicia el daemon:

```sh
cd ~/.config/waybar/power-panel
cp power-panel.c.bak.20261026-124709 power-panel.c
cp style.css.bak.20261026-124709 style.css
cp README.md.bak.20261026-124709 README.md

cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-power-panel \
  power-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)
chmod 755 ~/.local/bin/waybar-power-panel

pkill -f '^/home/maxi/.local/bin/waybar-power-panel$' || true
setsid ~/.local/bin/waybar-power-panel \
  >/tmp/waybar-power-panel.log 2>&1 &
```

Para volver más atrás, usá el mismo procedimiento cambiando el sufijo:
`20261026-123446` restaura el panel chico 20×56, `20261026-121824` el panel
42×216 y `20261026-122034` el intermedio 42×117.

### Quitar el panel por completo

```sh
pkill -f '^/home/maxi/.local/bin/waybar-power-panel$' || true
rm -f ~/.local/bin/waybar-power-panel
rm -rf ~/.config/waybar/power-panel
cp ~/.config/hypr/hyprland.lua.bak.20261026-110732 \
   ~/.config/hypr/hyprland.lua
hyprctl reload
```

El último paso restaura también el autostart y la layer rule anteriores. Si
después del backup se hicieron otros cambios en `hyprland.lua`, conviene
quitar sólo el autostart y la regla del panel en lugar de reemplazar todo el
archivo. Después del próximo inicio de Hyprland el panel ya no se inicia.
