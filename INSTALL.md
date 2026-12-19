# Reproducción del sistema base

1. **Paquetes oficiales:** instalar la selección de `packages-official.txt` desde los repositorios de Arch:
   `grep -v '^[[:space:]]*#' packages-official.txt | xargs -r sudo pacman -S --needed`
2. **AUR, sin ayudantes:** para `mpvpaper`, usar la receta incluida (`cd aur/mpvpaper && makepkg -si`). Para `wlogout`, clonar `https://aur.archlinux.org/wlogout.git` y ejecutar `makepkg -si` en el directorio clonado. `packages-aur.txt` distingue ambos del Wofi propio.
3. **Copiar configuración:** desde la raíz del repo, revisar `./install.sh --dry-run` y luego ejecutar `./install.sh --apply`.
4. **Compilar paneles:** ejecutar `./install.sh --build`; compila los paneles desde las fuentes del repo en `home/.config/waybar/`.
5. **Instalar Wofi local:** `cd src/wofi-apps-fixed-header && makepkg -si`.
6. **Servicios de usuario:** ejecutar `systemctl --user daemon-reload`, luego `systemctl --user enable --now alsa-mic-restore.service alsa-mic-hotplug.service` y `systemctl --user enable polkit-gnome-agent.service` para la sesión gráfica.
7. **Pasos manuales:** guardar el estado del mezclador con `sudo alsactl store`; configurar de forma interactiva la contraseña solicitada al inicio de sesión (no guardarla en el repo); ejecutar `hyprpm update`.

**Fondos:** colocar imágenes y videos en `~/Imágenes/Wallpapers`. El rotador reconoce `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif` y `.mp4`; no copies fondos al repositorio.
