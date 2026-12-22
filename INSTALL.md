# Reproducción del sistema base

1. **Paquetes oficiales:** instalar la selección de `packages-official.txt` desde los repositorios de Arch:
   `grep -v '^[[:space:]]*#' packages-official.txt | xargs -r sudo pacman -S --needed`
   `awww` también viene de los repositorios oficiales de Arch.
2. **AUR, sin ayudantes:** para `mpvpaper`, usar la receta incluida (`cd aur/mpvpaper && makepkg -si`). Para `wlogout`, clonar `https://aur.archlinux.org/wlogout.git` y ejecutar `makepkg -si` en el directorio clonado. `packages-aur.txt` distingue ambos del Wofi propio.
3. **Copiar configuración:** desde la raíz del repo, revisar `./install.sh --dry-run` y luego ejecutar `./install.sh --apply`.
4. **Compilar paneles:** ejecutar `./install.sh --build`; compila los paneles desde las fuentes del repo en `home/.config/waybar/`.
5. **Instalar Wofi local:** `cd src/wofi-apps-fixed-header && makepkg -si`.
6. **Servicios de usuario:** ejecutar `systemctl --user daemon-reload`, luego `systemctl --user enable --now alsa-mic-restore.service alsa-mic-hotplug.service` y `systemctl --user enable polkit-gnome-agent.service` para la sesión gráfica.
7. **Pasos manuales:** guardar el estado del mezclador con `sudo alsactl store`; configurar de forma interactiva la contraseña solicitada al inicio de sesión (no guardarla en el repo); ejecutar `hyprpm update`.

**Fondos:** colocar imágenes y videos en `~/Imágenes/Wallpapers`. El rotador reconoce `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif` y `.mp4`; no copies fondos al repositorio.

**Perfil del micrófono:** los valores objetivo están en `~/.config/alsa-mic/profile.conf` (también versionado en `home/.config/alsa-mic/profile.conf`), con `capture=53` y `boost=2`. Para ajustar manualmente, editá esos valores; `capture` admite 0–63 y `boost` 0–3. Para guardar los valores actuales del mezclador, ejecutá `~/.local/bin/restore-alsa-mic-controls --save-profile` y confirmá la escritura. El restore usa este perfil; solo recurre a `/var/lib/alsa/asound.state` si el archivo de perfil no existe.

## Adaptar a tu equipo

Estos valores reflejan el equipo para el que se preparó esta configuración. Antes de aplicarla en otro equipo, revisá y ajustá:

- **Rutas de usuario `/home/maxi`:** aparecen, entre otros lugares, en `home/.config/hypr/hyprland.lua` y en scripts/plantillas bajo `home/`. Cambialas por el home real; `install.sh` no reescribe rutas.
- **Monitores `HDMI-A-1` y `DP-2`:** están configurados en `home/.config/hypr/hyprland.lua`. Adaptá los nombres y modos a las salidas que informe Hyprland en tu equipo.
- **Tarjeta de audio `Generic_1`:** está fijada en `home/.local/bin/alsa-mic-hotplug` y `home/.local/bin/restore-alsa-mic-controls`. Sustituila por el identificador de tarjeta ALSA correspondiente si difiere.
- **Fondos:** el rotador busca archivos en `~/Imágenes/Wallpapers`; se configura en `home/.local/bin/wallpaper-rotate`. Creá esa carpeta y colocá allí los fondos compatibles.
