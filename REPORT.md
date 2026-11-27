# Informe de preparación — `ArchLinux-Personal-DotFile`

Árbol preparado en `~/.local/state/theme/` bajo `ArchLinux-Personal-DotFile/`. El contenido de `home/` es el payload normal del instalador; `vm-workarounds/` mantiene separados los ajustes exclusivos de la máquina virtual. Los archivos originales fuera de este árbol no forman parte de esta preparación.

## Cambios incluidos

- Se añadió la fuente activa de `desktop-icons` en `src/desktop-icons/` y la opción `install.sh --build` para compilar los tres helpers C a `~/.local/bin`, sin artefactos de build en el repositorio.
- Se incorporó la receta local `wofi-apps-fixed-header` (`pkgrel=10`), su parche y helpers de desinstalación en `src/wofi-apps-fixed-header/`. No es un paquete AUR.
- `install.sh --apply` ofrece crear los symlinks de compatibilidad de `xwayland-satellite` y Wofi; no sobrescribe destinos existentes.
- Se retiró el wrapper local de `fastfetch`; el paquete oficial `fastfetch` permanece en `packages.txt`.
- `steam-xwayland` y `spotify-launcher` se movieron a `vm-workarounds/.local/bin/`, fuera del payload normal. `--with-vm-workarounds` los previsualiza en dry-run y, con `--apply`, pide confirmación explícita.
- La auditoría no encontró otros scripts del repositorio que invoquen esos dos wrappers por ruta. Se usan manualmente en el flujo de la VM.
- Se actualizaron `README.md`, este informe y `MANIFEST.sha256`.

## Inventario y despliegue

- `home/.local/bin/`: 31 archivos activos.
- `vm-workarounds/.local/bin/`: 2 wrappers opcionales de VM.
- Payload normal: 70 archivos; con `--with-vm-workarounds`: 72.
- `packages.txt`: 42 paquetes oficiales, incluido `fastfetch`; `packages-aur.txt` no contiene paquetes; `packages-optional.txt` contiene 10 aplicaciones de conveniencia.
- `generated-snapshot/` contiene copias de referencia y queda fuera del despliegue.

### Workarounds de VM

- `steam-xwayland` inicia Steam en un Xwayland privado y exporta `XWAYLAND_NO_GLAMOR=1`, `LIBGL_ALWAYS_SOFTWARE=1` y `GALLIUM_DRIVER=llvmpipe` (líneas 84-86). Requiere `xwayland-satellite`.
- `spotify-launcher` usa `GSK_RENDERER=cairo` (línea 5) para evitar el fallo de `zenity` bajo Wayland en la VM.
- La opción de instalación no está activa por defecto. En modo apply, sin TTY se omiten ambos wrappers; en modo interactivo se requiere confirmación.

### Ajustes identificados en `hyprland.lua`

El archivo no se modificó. El README documenta los ajustes y sus líneas: monitor/resolución (25-30), variables de cursor (64-66), prevención de saltos del puntero (149-151), animaciones descritas como ajustadas para VM (178-182), regla de arrastre XWayland (377-390) e integración del portapapeles VirtualBox (491). `hyprland.lua` no define `WLR_NO_HARDWARE_CURSORS` ni `LIBGL_ALWAYS_SOFTWARE`; las variables de render por software están en los wrappers opcionales. Sombras, blur y animaciones generales también se señalan como posibles ajustes de rendimiento con `llvmpipe`.

## Procedencia de `wofi-apps-fixed-header`

La consulta de paquetes instalada mostró versión `1.5.3-10`, `Unknown Packager` y URL upstream de Wofi. La consulta AUR devolvió `resultcount: 0`: es un paquete construido localmente. La receta incluida reproduce el paquete instalado:

- `PKGBUILD` con hashes `sha512sums` y `b2sums` verificados contra el parche.
- El parche aplica limpiamente sobre `wofi-v1.5.3` y los helpers coinciden con los archivos instalados.
- `makepkg --verifysource` y la construcción de prueba en `/tmp/opencode/wofi-pkg-check` terminaron correctamente.
- La copia canónica `~/.local/src/wofi-apps` continúa en `pkgrel=9`; sincronizarla con `src/wofi-apps-fixed-header/` sigue siendo una tarea aparte.

## Instalador

`install.sh` usa dry-run por defecto; `--apply` es explícito. Los archivos idénticos se omiten. Los conflictos se preguntan con respuesta predeterminada negativa y no se sobrescriben sin TTY; los reemplazos confirmados se respaldan en `$XDG_STATE_HOME/theme/backups/ArchLinux-Personal-DotFile-<timestamp>/`.

- `--build`: compila `desktop-icons`, `waybar-power-panel` y `waybar-user-panel` desde sus fuentes a `~/.local/bin`.
- `--apply --build`: despliega, ofrece symlinks y compila en una pasada.
- `--with-vm-workarounds`: añade los dos wrappers opcionales; el dry-run los muestra como `WOULD INSTALL VM`. En apply, una confirmación única autoriza intentar instalarlos; los conflictos mantienen la confirmación habitual.
- En `--apply` sin TTY, se omiten los workarounds de VM y no se crean symlinks que requieran confirmación.

## Validaciones

Las comprobaciones finales registradas para este árbol son:

- `bash -n install.sh` y dry-run por defecto: **PASS**.
- Dry-run en HOME temporal: 70 archivos del payload normal; con `--with-vm-workarounds`, los mismos 70 más 2 líneas `WOULD INSTALL VM`: **PASS**.
- Apply en HOME temporal con confirmación afirmativa: 70 archivos normales y 2 workarounds instalados. Con respuesta negativa: se instalaron los 70 normales y ninguno de VM: **PASS**.
- El snapshot no se despliega; no hay binarios ELF ni archivos `.bak*` en el árbol.
- `MANIFEST.sha256`: todos los hashes verificados; incluye todos los archivos salvo el propio manifiesto.
- El archivo de backups histórico se conserva sin modificaciones: 219 entradas verificadas en el archivo `ArchLinux-Personal-DotFile-backups-20261127.tar.zst`.
- No se instaló el payload en el HOME real ni se escribieron archivos bajo `~/dotfiles`; tampoco se instalaron paquetes.

## Pendientes de preparación

1. Sincronizar la copia canónica `~/.local/src/wofi-apps` (`pkgrel=9`) con la receta `pkgrel=10` incluida aquí.
2. En el disco real, revisar las líneas VM documentadas en el README y adaptar las rutas absolutas `/home/maxi` si cambia el usuario.
3. Instalar `xwayland-satellite` si se quiere usar `steam-xwayland`; el symlink correspondiente solo se crea tras confirmación.
4. Validar visualmente el color de fondo de `workspace-window-selector-ui`.
5. Revisar el dry-run antes de aplicar el instalador y ejecutar `theme generate --check` tras preparar las fuentes del tema.

## Árbol del repositorio

La tabla incluye tamaños en bytes de todos los archivos. `generated-snapshot/` se conserva como referencia, pero no se despliega. El propio manifiesto aparece en la tabla, aunque se excluye de sus hashes.

<!-- TREE:BEGIN -->
| Ruta relativa | Bytes |
|---|---:|
| `.gitignore` | 802 |
| `MANIFEST.sha256` | 10427 |
| `README.md` | 13141 |
| `REPORT.md` | 11623 |
| `generated-snapshot/home/.config/btop/themes/mocha-purple.theme` | 1345 |
| `generated-snapshot/home/.config/desktop-icons/style.css` | 1864 |
| `generated-snapshot/home/.config/dunst/dunstrc` | 2079 |
| `generated-snapshot/home/.config/foot/foot.ini` | 303 |
| `generated-snapshot/home/.config/hypr/theme-generated.lua` | 3334 |
| `generated-snapshot/home/.config/palette/foot-colors.ini` | 534 |
| `generated-snapshot/home/.config/palette/system-dialogs.css` | 986 |
| `generated-snapshot/home/.config/waybar/mocha.css` | 867 |
| `generated-snapshot/home/.config/waybar/power-panel/style.css` | 1879 |
| `generated-snapshot/home/.config/waybar/style.css` | 10776 |
| `generated-snapshot/home/.config/waybar/user-panel/style.css` | 5808 |
| `generated-snapshot/home/.config/wofi-apps/context-menu.css` | 785 |
| `generated-snapshot/home/.config/wofi/apps.css` | 4372 |
| `generated-snapshot/home/.config/wofi/style.css` | 4363 |
| `home/.config/hypr/app-modes.lua` | 3941 |
| `home/.config/hypr/hyprland.lua` | 23643 |
| `home/.config/hypr/hyprpaper.conf` | 137 |
| `home/.config/palette/palette.conf` | 2943 |
| `home/.config/theme/README.md` | 5499 |
| `home/.config/theme/generate.py` | 41843 |
| `home/.config/theme/profiles/phase9d-app-bars.toml` | 395 |
| `home/.config/theme/profiles/user/mocha-purple.toml` | 8388 |
| `home/.config/theme/profiles/waybar-dark-original.toml` | 2256 |
| `home/.config/theme/templates/btop.theme` | 2000 |
| `home/.config/theme/templates/desktop-icons.css` | 2441 |
| `home/.config/theme/templates/dunstrc` | 2536 |
| `home/.config/theme/templates/foot-colors.ini` | 1035 |
| `home/.config/theme/templates/foot.ini` | 306 |
| `home/.config/theme/templates/hyprland-theme.lua` | 1871 |
| `home/.config/theme/templates/mocha.css` | 1268 |
| `home/.config/theme/templates/modules.json` | 9096 |
| `home/.config/theme/templates/popup-position.conf` | 220 |
| `home/.config/theme/templates/power-panel-style.css` | 2543 |
| `home/.config/theme/templates/style.css` | 12816 |
| `home/.config/theme/templates/system-dialogs.css` | 1506 |
| `home/.config/theme/templates/user-panel.css` | 6495 |
| `home/.config/theme/templates/uuctl-menu.conf` | 484 |
| `home/.config/theme/templates/waybar-config.jsonc` | 414 |
| `home/.config/theme/templates/wofi-apps.css` | 4851 |
| `home/.config/theme/templates/wofi-context-menu.css` | 940 |
| `home/.config/theme/templates/wofi-style.css` | 5131 |
| `home/.config/theme/theme.toml` | 8388 |
| `home/.config/theme/theme_schema.py` | 28931 |
| `home/.config/waybar/icons/capsule-active.svg` | 167 |
| `home/.config/waybar/icons/capsule-hover.svg` | 167 |
| `home/.config/waybar/icons/search.png` | 2589 |
| `home/.config/waybar/power-panel/README.md` | 10704 |
| `home/.config/waybar/power-panel/power-panel.c` | 29615 |
| `home/.config/waybar/user-panel/README.md` | 11861 |
| `home/.config/waybar/user-panel/user-panel.c` | 60519 |
| `home/.config/wofi-apps/protected-packages.txt` | 524 |
| `home/.config/wofi/apps.conf` | 310 |
| `home/.config/wofi/config` | 183 |
| `home/.local/bin/capture-hypr-visual-artifact` | 872 |
| `home/.local/bin/dolphin-mocha` | 281 |
| `home/.local/bin/hyprbars-window-control` | 750 |
| `home/.local/bin/kde-screenshot` | 388 |
| `home/.local/bin/nm-connection-editor-mocha` | 145 |
| `home/.local/bin/nwg-look-mocha` | 148 |
| `home/.local/bin/polkit-agent-themed` | 604 |
| `home/.local/bin/theme` | 54532 |
| `home/.local/bin/theme-waybar-position` | 393 |
| `home/.local/bin/uuctl-wofi` | 746 |
| `home/.local/bin/uuctl-wofi-menu` | 5669 |
| `home/.local/bin/wallpaper-rotate` | 6007 |
| `home/.local/bin/waybar-button-hit` | 10936 |
| `home/.local/bin/waybar-spotify` | 2219 |
| `home/.local/bin/waybar-spotify-marquee` | 16568 |
| `home/.local/bin/waybar-taskbar-prepare` | 315 |
| `home/.local/bin/waybar-taskbar-style` | 812 |
| `home/.local/bin/waybar-user-panel-revert` | 5280 |
| `home/.local/bin/waybar-window-slot` | 777 |
| `home/.local/bin/waybar-window-toggle` | 57165 |
| `home/.local/bin/waybar-workspaces` | 3349 |
| `home/.local/bin/window-mode-memory` | 35296 |
| `home/.local/bin/wofi` | 354 |
| `home/.local/bin/wofi-apps-menu` | 30361 |
| `home/.local/bin/wofi-apps-toggle` | 999 |
| `home/.local/bin/wofi-dismiss-outside` | 6225 |
| `home/.local/bin/wofi-locked` | 577 |
| `home/.local/bin/wofi-open` | 2333 |
| `home/.local/bin/workspace-window-selector` | 18020 |
| `home/.local/bin/workspace-window-selector-ui` | 28661 |
| `home/.local/bin/workspace-window-selector.css` | 246 |
| `install.sh` | 10601 |
| `packages-aur.txt` | 216 |
| `packages-optional.txt` | 75 |
| `packages.txt` | 511 |
| `src/desktop-icons/build.sh` | 442 |
| `src/desktop-icons/desktop-icons.c` | 77517 |
| `src/wofi-apps-fixed-header/PKGBUILD` | 1842 |
| `src/wofi-apps-fixed-header/uninstall/protected-packages.txt` | 524 |
| `src/wofi-apps-fixed-header/uninstall/wofi-apps-uninstall-root` | 2920 |
| `src/wofi-apps-fixed-header/wofi-apps-context-menu.patch` | 72663 |
| `vm-workarounds/.local/bin/spotify-launcher` | 252 |
| `vm-workarounds/.local/bin/steam-xwayland` | 2364 |
<!-- TREE:END -->
