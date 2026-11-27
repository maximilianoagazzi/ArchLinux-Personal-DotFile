# ArchLinux-Personal-DotFile

*Todo esto fue creado por la IA*

Configuración personal de Arch Linux/Hyprland: scripts propios, fuentes del tema, plantillas, configuración de Hyprland/Waybar/Wofi y las fuentes de los helpers locales. El repositorio se organiza así:

```text
home/                 configuración que instala install.sh
system/sddm/          tema/config de SDDM para instalación manual; no se despliega
vm-workarounds/       parches opcionales para la VM (no se instalan por defecto)
src/                  fuentes y recetas de los helpers locales
generated-snapshot/   copias de referencia de salidas generadas; no se despliega
install.sh            instalador con dry-run por defecto
packages*.txt         listas de paquetes
```

## Instalación

Revisa primero la lista de archivos, los manifiestos de paquetes, las rutas absolutas y la política sobre archivos generados. `install.sh` funciona en dry-run por defecto y no escribe nada:

```sh
./install.sh
./install.sh --dry-run
./install.sh --apply
./install.sh --build
./install.sh --apply --build
./install.sh --with-vm-workarounds
./install.sh --apply --with-vm-workarounds
```

`--apply` despliega `home/`, omite archivos idénticos, pregunta antes de reemplazar conflictos y guarda cada reemplazo aprobado en `$XDG_STATE_HOME/theme/backups/` (o `~/.local/state/theme/backups/`). Además crea, **con confirmación**, los symlinks descritos abajo. No instala paquetes ni ejecuta `theme`.

`--build` compila `desktop-icons`, `waybar-power-panel` y `waybar-user-panel` desde las fuentes del repositorio hacia `~/.local/bin`. Sin `--apply`, no despliega archivos. Si el destino ya existe, compara el contenido; si difiere pregunta antes de reemplazarlo y guarda el anterior en el backup. Sin TTY no sobrescribe nada. `--dry-run --build` previsualiza el despliegue y la compilación sin escribir.

`--with-vm-workarounds` añade los dos parches de `vm-workarounds/` al despliegue. Sin `--apply` solo muestra qué instalaría; con `--apply` pide una confirmación explícita. Sin TTY omite ambos archivos. No se activan por defecto.

Orden recomendado:

1. Instala las dependencias de `packages.txt`.
2. Construye e instala el paquete local `wofi-apps-fixed-header` desde `src/wofi-apps-fixed-header/`.
3. Ejecuta `./install.sh --dry-run` y revisa la salida.
4. Ejecuta `./install.sh --apply --build`; agrega `--with-vm-workarounds` solo si estás en la VM.
5. Ejecuta `theme generate` y aplica lo aprobado **antes del primer arranque de Hyprland**.

Después de desplegar, `generated-snapshot/` conserva copias de referencia de las salidas actuales, pero está fuera de `home/` y `install.sh` no las despliega. Las salidas activas se generan desde `~/.config/theme` y se aplican con `theme` (ver más abajo).

`hyprland.lua` contiene rutas absolutas `/home/maxi/...`, y algunos scripts y plantillas también asumen `/home/maxi`. El home real debe ser `/home/maxi` para que funcionen sin cambios. Para otro usuario/ruta, localiza las apariciones con `grep -RIn '/home/maxi' home/`, revisa cada una y sustitúyela por la ruta real antes de aplicar; `install.sh` no reescribe rutas.

## Dependencias

- `packages.txt`: dependencias de runtime y compilación de los repos oficiales, inferidas de los comandos y bibliotecas que usan los scripts y la configuración.
- `packages-aur.txt`: no contiene paquetes AUR. El Wofi parcheado es un paquete local y su receta está en `src/wofi-apps-fixed-header/`.
- `packages-optional.txt`: aplicaciones de uso cotidiano para instalar manualmente; no son requisitos del tema.

Ninguna lista se instala automáticamente. `fastfetch` se usa desde el paquete oficial y no tiene wrapper local. `mpvpaper` está instalado en la máquina de origen, pero ningún script o configuración lo invoca; la rotación de wallpaper usa `awww`/`awww-daemon`.

## Temas GTK, fuentes, iconos y cursor

`home/.local/share/themes/MochaPurple/` y `MochaNeutral/` contienen los resultados GTK (cada uno con `index.theme` y `gtk-3.0/gtk.css`), y `home/.config/gtk-3.0/settings.ini` / `gtk-4.0/settings.ini` conservan los ajustes actuales. `install.sh` ya recorre recursivamente todo `home/`; por tanto, estos cuatro archivos de tema y los dos `settings.ini` se despliegan con el mismo dry-run, backup y confirmación de conflictos que el resto del payload.

`home/.config/theme/generate.py` **no genera los temas GTK**: sus salidas incluyen los CSS de Waybar/Wofi y otros componentes, pero no `MochaPurple` ni `MochaNeutral`. Por eso se versionan aquí los resultados GTK completos, no una plantilla de generación inexistente. Se excluyeron los archivos `.bak*` que estaban junto a los temas.

La auditoría de fuentes y apariencia encontró:

| Uso/configuración | Resolución comprobada | Paquete Arch |
| --- | --- | --- |
| `Adwaita Sans` en `theme.toml`, GTK y el QML de SDDM | `fc-list` → `/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf`; `pacman -Qo` → `adwaita-fonts` | `adwaita-fonts` |
| `Noto Sans` como fallback en CSS de Waybar/Wofi/diálogos | No está en `fc-list`; `fc-match` cae actualmente en `FreeSans` | `noto-fonts` |
| `FreeSans` / `FreeMono` como fallback y para `monospace` | `fc-match monospace` → `/usr/share/fonts/gnu-free/FreeMono.otf`; `pacman -Qo` → `gnu-free-fonts` | `gnu-free-fonts` |
| `Font Awesome 7 Free Solid/Brands` en CSS de Waybar y paneles | `fc-list` → `/usr/share/fonts/OTF/`; `pacman -Qo` → `otf-font-awesome` | `otf-font-awesome` (ya estaba listado) |
| `CaskaydiaCove Nerd Font` declarado en `theme.toml` | No está en `fc-list`; `fc-match` cae actualmente en `FreeSans`. El campo no es consumido por `generate.py` hoy | `ttf-cascadia-code-nerd` |
| Cursor `Adwaita` (`XCURSOR_THEME`, tamaño 15 en `hyprland.lua`) | `pacman -Qo /usr/share/icons/Adwaita/cursors/left_ptr` → `adwaita-cursors` | `adwaita-cursors` |
| Iconos `Adwaita` de los settings GTK y `dunstrc` | `pacman -Qo /usr/share/icons/Adwaita/index.theme` → `adwaita-icon-theme` | `adwaita-icon-theme` |
| Tema GTK `Adwaita` de los settings actuales | Implementación GTK instalada (`gtk3` / `gtk4`); los ajustes piden `Adwaita`, no los temas Mocha | `gtk3`, `gtk4` |

Los `index.theme` de Mocha también declaran iconos y cursor `Adwaita`. Los settings GTK copiados actualmente eligen `gtk-theme-name=Adwaita`, iconos/cursor `Adwaita`, fuente `Adwaita Sans 11` y tamaño de cursor 13; Hyprland exporta tamaño 15. Para activar uno de los estilos locales, selecciona `MochaPurple` o `MochaNeutral` desde tu herramienta GTK o cambia `gtk-theme-name` en ambos settings. Los archivos locales no pertenecen a un paquete según `pacman -Qo`; se proporcionan dentro de `home/`.

## Tema SDDM (instalación manual)

`system/sddm/` conserva una copia de `/etc/sddm.conf.d/10-mocha-neutral.conf` y las fuentes runtime del tema en `system/sddm/themes/mocha-neutral-login/` (QML, componentes, SVG, metadata y licencia; no incluye capturas, fuentes TTF sin uso ni salidas de build). El tema no se instala con `install.sh`, porque requiere privilegios y afecta al login del sistema.

La configuración de esta máquina selecciona `mocha-neutral-login` con `ThemeDir=/usr/local/share/sddm/themes`; se comprobó que está instalado en `/usr/local/share/sddm/themes/mocha-neutral-login` (no en `/usr/share/sddm/themes`). Para instalarlo manualmente desde la raíz del repositorio, revisa/respalda primero los destinos existentes y ejecuta:

```sh
sudo install -d -m 0755 /usr/local/share/sddm/themes/mocha-neutral-login
sudo cp -a system/sddm/themes/mocha-neutral-login/. /usr/local/share/sddm/themes/mocha-neutral-login/
sudo install -D -m 0644 system/sddm/10-mocha-neutral.conf /etc/sddm.conf.d/10-mocha-neutral.conf
sudo systemctl enable sddm.service
```

Hay que habilitar `sddm.service` para que SDDM sea el display manager al iniciar. El paquete `sddm` depende de `qt6-base` y `qt6-declarative`; el tema usa `QtQuick`/`SddmComponents` y SVG, por lo que se incluyen `qt6-declarative` y `qt6-svg`. `SddmComponents` lo provee `sddm`; no hay import de `Qt5Compat`/`QtGraphicalEffects`, así que `qt6-5compat` no es requisito directo del tema. El QML usa `Adwaita Sans`; se omitió el TTF Open Sans que venía en la carpeta de trabajo porque no lo referencia el QML.

## Paquete local `wofi-apps-fixed-header`

No es un paquete AUR. `pacman -Qi wofi-apps-fixed-header` muestra `Encargado: Unknown Packager`, URL upstream de Wofi y una fecha de build local; la consulta al AUR devuelve `resultcount: 0`. La receta incluida reproduce el paquete instalado `1.5.3-10`:

```sh
cd src/wofi-apps-fixed-header
makepkg -si
```

`makepkg -si` requiere `base-devel` y descarga/verifica `wofi-v1.5.3.tar.gz`; `-s` instala los `makedepends` que falten (`meson`, `gtk3`, `gtk-layer-shell`, `json-glib`, etc.). El paquete instala:

```text
/usr/lib/wofi-apps/wofi
/usr/lib/wofi-apps/wofi-apps-context-menu
/usr/lib/wofi-apps/wofi-apps-uninstall-root
/usr/share/wofi-apps/protected-packages.txt
```

No reemplaza `/usr/bin/wofi` del paquete oficial; el wrapper `~/.local/bin/wofi` prefiere el binario parcheado de `/usr/lib/wofi-apps/wofi` y usa `/usr/bin/wofi` como fallback.

Rutas Wofi comprobadas en los scripts:

- `~/.local/bin/wofi`: usa `/usr/lib/wofi-apps/wofi`; si no existe, ejecuta `/usr/bin/wofi`.
- `wofi-locked`, `uuctl-wofi-menu` y `workspace-window-selector`: usan `/usr/bin/wofi` (el selector prueba `wofi` en `PATH` y cae a `/usr/bin/wofi`).
- `wofi-apps-menu`: usa `/usr/lib/wofi-apps/wofi-apps-uninstall-root`.
- Ningún script activo usa `~/.local/bin/wofi-apps/wofi`. `install.sh --apply` crea ese symlink de compatibilidad hacia `/usr/lib/wofi-apps/wofi` si el paquete está instalado.

## Workarounds de VM (opcionales)

Los parches que solo necesita la máquina virtual están fuera de `home/` y no se despliegan con la instalación normal:

```text
vm-workarounds/.local/bin/steam-xwayland
vm-workarounds/.local/bin/spotify-launcher
```

- `steam-xwayland` lanza Steam en un Xwayland privado sobre `:4` mediante `xwayland-satellite` y fuerza render por software: `XWAYLAND_NO_GLAMOR=1`, `LIBGL_ALWAYS_SOFTWARE=1` y `GALLIUM_DRIVER=llvmpipe` (líneas 84-86 del wrapper). Requiere el paquete `xwayland-satellite` y el symlink `~/.local/bin/xwayland-satellite -> /usr/bin/xwayland-satellite` que ofrece `install.sh --apply`.
- `spotify-launcher` exporta `GSK_RENDERER=cairo` (línea 5) porque el renderizador GL de GTK4 rompe `zenity` bajo Wayland en esta VM.

Ningún otro script del repositorio invoca estos wrappers por ruta; se usan manualmente o desde el flujo de la VM. Sin `--with-vm-workarounds`, `steam` y `spotify-launcher` se ejecutan desde los paquetes oficiales de `packages.txt`. El wrapper local de `fastfetch` se retiró: se usa `/usr/bin/fastfetch` del paquete.

## Ajustes de la VM a revisar en el disco real

`hyprland.lua` no se modifica en este repositorio. Estas líneas son las que conviene revisar al pasar la configuración de la VM a un equipo real:

| Líneas | Ajuste actual | Qué revisar |
| --- | --- | --- |
| 25-30 | `hl.monitor({ output = "", mode = "1280x720@60", position = "auto", scale = 1 })` | Sustituir la resolución de la VM por la del monitor real y ajustar `scale` si corresponde. `output = ""` aplica a todas las salidas. |
| 64-66 | `XCURSOR_SIZE=15`, `XCURSOR_THEME=Adwaita`, `HYPRCURSOR_SIZE=15` | Tamaño y tema del cursor. Confirmar que el cursor se vea bien en el equipo real. |
| 149-151 | `cursor.no_warps = true` | Evita saltos del puntero al cambiar de foco; es un ajuste útil en VM, revisar si se mantiene en hardware real. |
| 178-182 | Animación de espacios `slidefade 15%`, comentada como “sized for the VM” | En hardware real se puede subir la duración o cambiar el estilo; el comentario confirma que se ajustó para la VM. |
| 377-390 | Regla `fix-xwayland-drags` para ventanas XWayland flotantes | Es un workaround de arrastre; conservarlo solo si el comportamiento de XWayland lo necesita. |
| 491 | `VBoxClient --clipboard --session-type wayland` | Integración del portapapeles de VirtualBox. En el disco real, quitar o desactivar esta línea si no existe VirtualBox. |

Notas de render por software:

- `hyprland.lua` **no** define `WLR_NO_HARDWARE_CURSORS` ni `LIBGL_ALWAYS_SOFTWARE`; las variables de render por software están en `vm-workarounds/.local/bin/steam-xwayland` (líneas 84-86). `spotify-launcher` usa `GSK_RENDERER=cairo` (línea 5).
- Si el cursor por hardware falla en la VM, se puede evaluar `WLR_NO_HARDWARE_CURSORS=1`, pero no está activado en este archivo.
- Las sombras (líneas 130-135), el blur (137-142) y las animaciones (145-183) son ajustes generales, no exclusivos de la VM. Con `llvmpipe` conviene revisarlos si la sesión se siente lenta.

## Regeneración con `theme`

`theme` genera y aplica el tema desde `~/.config/theme/theme.toml` y sus plantillas. Requiere que `~/.local/bin` esté en `PATH` y que el paquete de tema esté desplegado; no se ejecuta como root.

```sh
theme generate                 # genera las salidas en el área de estado de theme
theme generate --check         # compara las salidas generadas con los archivos activos
theme generate --only hyprland # limita la generación a un componente
theme apply --only hyprland,waybar,wofi,dunst,foot --accept-diff
theme profile apply --accept-diff
```

`theme generate` no sobrescribe por sí solo los archivos activos: deja las salidas generadas en `~/.local/state/theme/` (por defecto en `staging`). `theme generate --check` informa diferencias byte por byte. Para aplicar cambios aprobados, usá `theme apply --only ... --accept-diff` o, para el perfil completo, `theme profile apply --accept-diff`. `theme accent` y `theme background` cambian solo los componentes migrados; sus ayudas están disponibles con `theme --help`.

Flujo recomendado después de editar `theme.toml` o una plantilla:

1. `theme generate`
2. `theme generate --check`
3. Revisar el diff y aplicar con `theme apply --only ... --accept-diff` o `theme profile apply --accept-diff`.

Los reemplazos de `theme` se respaldan en `~/.local/state/theme/backups/`.

## Binarios y helpers compilados

El repositorio **no incluye binarios ELF**. Los ejecutables se compilan desde las fuentes incluidas o se instalan desde paquetes:

- `xwayland-satellite`: instala el paquete oficial `xwayland-satellite`. `steam-xwayland` busca `~/.local/bin/xwayland-satellite`; `install.sh --apply` ofrece crear el symlink a `/usr/bin/xwayland-satellite`. Si el destino ya existe, no lo pisa.
- `wofi-apps/wofi`: se instala con el paquete local descrito arriba. `install.sh --apply` ofrece crear `~/.local/bin/wofi-apps/wofi -> /usr/lib/wofi-apps/wofi`, sin sobrescribir archivos existentes.
- `desktop-icons`: su fuente activa está en `src/desktop-icons/desktop-icons.c`; `src/desktop-icons/build.sh` se conserva como receta de referencia. `./install.sh --build` compila desde `src/` directamente a `~/.local/bin/desktop-icons`, sin crear artefactos dentro del repositorio.
- `waybar-power-panel` y `waybar-user-panel`: se compilan desde `home/.config/waybar/power-panel/power-panel.c` y `home/.config/waybar/user-panel/user-panel.c` con `./install.sh --build`.

Dependencias de compilación de los tres helpers: `base-devel` (`cc`, `pkg-config`), `gtk3`, `gtk-layer-shell` y, para `waybar-user-panel`, `json-glib`. Dependencias de ejecución: `gtk3`, `gtk-layer-shell` y las bibliotecas que arrastran (`glibc`, `glib2`, `cairo`, `gdk-pixbuf2`, `pango`, `wayland`); `waybar-user-panel` usa además `json-glib`. El paquete Wofi tiene como runtime `glibc`, `cairo`, `gdk-pixbuf2`, `glib2`, `gtk3`, `gtk-layer-shell`, `json-glib`, `pango` y `wayland`.

Comandos equivalentes si se compila a mano (el instalador ya los ejecuta):

```sh
mkdir -p ~/.local/bin
cc -O2 -Wall -Wextra -o ~/.local/bin/desktop-icons \
  src/desktop-icons/desktop-icons.c \
  -std=c11 $(pkg-config --cflags gtk+-3.0) \
  $(pkg-config --libs gtk+-3.0) \
  -I/usr/include/gtk-layer-shell -lgtk-layer-shell

cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-power-panel \
  ~/.config/waybar/power-panel/power-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)

cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-user-panel \
  ~/.config/waybar/user-panel/user-panel.c \
  $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0 json-glib-1.0)
```

`theme` y la configuración de Hyprland esperan estos ejecutables en `~/.local/bin`. Si no se instalan/compilan, los componentes correspondientes no se lanzarán.

## Symlinks de `install.sh`

En `--apply`, después de desplegar el payload, el instalador intenta crear:

```text
~/.local/bin/xwayland-satellite -> /usr/bin/xwayland-satellite
~/.local/bin/wofi-apps/wofi     -> /usr/lib/wofi-apps/wofi
```

En cada caso: si el target no existe o no es ejecutable, omite el enlace; si el destino ya existe (archivo, directorio o symlink), **no lo sobrescribe**; si ya apunta al target correcto, lo reporta como `SAME`; si no existe, pregunta `[y/N]` y solo crea el enlace con confirmación. Sin TTY no crea nada. Los targets se pueden sustituir con `XWAYLAND_SATELLITE_TARGET` y `WOFI_APPS_TARGET` para pruebas. El symlink de `xwayland-satellite` también es necesario si se instala el workaround `steam-xwayland`.

## Manifiesto

`MANIFEST.sha256` contiene el SHA-256 de todos los archivos del repositorio excepto el propio manifiesto. Desde la raíz del repositorio se verifica con:

```sh
sha256sum -c MANIFEST.sha256
```

Regenera el manifiesto si editas archivos. No se deben incluir secretos, estado runtime ni archivos `.bak*`. `generated-snapshot/` es una copia histórica explícita; no es fuente ni se despliega.
