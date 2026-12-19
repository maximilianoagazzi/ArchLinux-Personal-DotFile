#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SOURCE="$ROOT/home"
VM_SOURCE="$ROOT/vm-workarounds"
SRC="$ROOT/src"

DEPLOY_MODE=dry-run
DEPLOY=1
EXPLICIT_DEPLOY=0
BUILD=0
BUILD_MODE=apply
WITH_VM=0
CC="${CC:-cc}"

usage() {
  cat <<EOF
Usage: $0 [--dry-run|--apply] [--build] [--with-vm-workarounds]

  (sin opciones)  Previsualiza el despliegue; no escribe nada.
  --dry-run       Igual que sin opciones; con --build previsualiza la compilación.
  --apply         Despliega home/ y crea los symlinks con confirmación.
  --build         Compila desktop-icons-instance, waybar-power-panel y waybar-user-panel
                  en ~/.local/bin. Sin --dry-run/--apply no despliega archivos.
  --with-vm-workarounds
                  Incluye vm-workarounds/ (parches de Steam y Spotify para la VM)
                  en el despliegue. Sin --apply solo previsualiza; con --apply pide
                  una confirmación explícita. No se instalan por defecto.
  -h, --help      Muestra esta ayuda.

Los conflictos de archivos y binarios se preguntan con default "no"; sin TTY no
se sobrescribe nada. Los reemplazos aceptados se guardan en
\$XDG_STATE_HOME/theme/backups/ArchLinux-Personal-DotFile-<timestamp>/.
EOF
}

while (($#)); do
  case "$1" in
    --dry-run)
      DEPLOY_MODE=dry-run
      BUILD_MODE=dry-run
      EXPLICIT_DEPLOY=1
      ;;
    --apply)
      DEPLOY_MODE=apply
      BUILD_MODE=apply
      EXPLICIT_DEPLOY=1
      ;;
    --build)
      BUILD=1
      ;;
    --with-vm-workarounds)
      WITH_VM=1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Unknown option: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

if ((BUILD)) && ((EXPLICIT_DEPLOY == 0)); then
  DEPLOY=0
fi

[[ -d "$SOURCE" ]] || { printf 'Missing payload directory: %s\n' "$SOURCE" >&2; exit 1; }
[[ -n "${HOME:-}" && "$HOME" == /* ]] || { printf 'HOME must be an absolute path\n' >&2; exit 1; }
if ((WITH_VM)) && ((DEPLOY)); then
  [[ -d "$VM_SOURCE" ]] || {
    printf 'Missing VM workarounds directory: %s\n' "$VM_SOURCE" >&2
    exit 1
  }
  [[ -n "$(find "$VM_SOURCE" -type f -print -quit)" ]] || {
    printf 'VM workarounds directory is empty: %s\n' "$VM_SOURCE" >&2
    exit 1
  }
fi

if ((BUILD)); then
  for required in \
    "$SRC/desktop-icons/desktop-icons.c" \
    "$SOURCE/.config/waybar/power-panel/power-panel.c" \
    "$SOURCE/.config/waybar/user-panel/user-panel.c"; do
    [[ -f "$required" ]] || { printf 'Missing build source: %s\n' "$required" >&2; exit 1; }
  done
fi

if ((BUILD)) && [[ "$BUILD_MODE" == apply ]]; then
  command -v "$CC" >/dev/null 2>&1 || {
    printf 'Missing compiler: %s (install base-devel)\n' "$CC" >&2
    exit 1
  }
  command -v pkg-config >/dev/null 2>&1 || {
    printf 'Missing pkg-config (install base-devel)\n' >&2
    exit 1
  }
  for pc in gtk+-3.0 gtk-layer-shell-0 json-glib-1.0; do
    pkg-config --exists "$pc" || {
      printf 'Missing pkg-config module: %s (install gtk3, gtk-layer-shell and json-glib)\n' "$pc" >&2
      exit 1
    }
  done
fi

STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_ROOT="$STATE_HOME/theme/backups/ArchLinux-Personal-DotFile-$STAMP"
CHANGES=0
VM_CHANGES=0
SKIPPED=0
LINKS=0
BUILDS=0

deploy_file() {
  local src="$1"
  local rel="$2"
  local kind="$3"
  local tag=""
  if [[ "$kind" == vm ]]; then
    tag=" VM"
  fi
  local dest="$HOME/$rel"

  if [[ -f "$dest" && ! -L "$dest" ]] && cmp -s -- "$src" "$dest"; then
    printf 'SAME%s   %s\n' "$tag" "$rel"
    ((SKIPPED+=1))
    return 0
  fi

  if [[ -e "$dest" || -L "$dest" ]]; then
    if [[ "$DEPLOY_MODE" == dry-run ]]; then
      printf 'CONFLICT%s (would ask; default no) %s\n' "$tag" "$rel"
      ((SKIPPED+=1))
      return 0
    fi
    if [[ ! -t 0 ]]; then
      printf 'SKIP%s   conflict (no TTY; not overwritten) %s\n' "$tag" "$rel"
      ((SKIPPED+=1))
      return 0
    fi
    local answer=
    read -r -p "Replace $dest after backing it up? [y/N] " answer || true
    case "$answer" in
      y|Y|yes|YES) ;;
      *) printf 'SKIP%s   conflict %s\n' "$tag" "$rel"; ((SKIPPED+=1)); return 0 ;;
    esac
  else
    if [[ "$DEPLOY_MODE" == dry-run ]]; then
      printf 'WOULD INSTALL%s %s\n' "$tag" "$rel"
      if [[ "$kind" == vm ]]; then ((VM_CHANGES+=1)); else ((CHANGES+=1)); fi
      return 0
    fi
  fi

  local dest_dir
  dest_dir="$(dirname -- "$dest")"
  mkdir -p -- "$dest_dir"
  if [[ -e "$dest" || -L "$dest" ]]; then
    local backup="$BACKUP_ROOT/$rel"
    mkdir -p -- "$(dirname -- "$backup")"
    cp -a -- "$dest" "$backup"
    printf 'BACKUP %s -> %s\n' "$dest" "$backup"
  fi
  local temp
  temp="$(mktemp "$dest_dir/.install-$(basename -- "$dest").XXXXXX")"
  cp -p -- "$src" "$temp"
  mv -fT -- "$temp" "$dest"
  printf 'INSTALL%s %s\n' "$tag" "$rel"
  if [[ "$kind" == vm ]]; then ((VM_CHANGES+=1)); else ((CHANGES+=1)); fi
}

deploy_vm_workarounds() {
  if [[ "$DEPLOY_MODE" == dry-run ]]; then
    while IFS= read -r -d '' src; do
      rel="${src#"$VM_SOURCE"/}"
      deploy_file "$src" "$rel" vm
    done < <(find "$VM_SOURCE" -type f -print0 | sort -z)
    return 0
  fi

  if [[ ! -t 0 ]]; then
    printf 'SKIP   VM workarounds (no TTY; not installed)\n'
    ((SKIPPED+=1))
    return 0
  fi

  local answer=
  read -r -p "Install VM workarounds (Steam/Spotify) into $HOME? [y/N] " answer || true
  case "$answer" in
    y|Y|yes|YES) ;;
    *) printf 'SKIP   VM workarounds\n'; ((SKIPPED+=1)); return 0 ;;
  esac

  while IFS= read -r -d '' src; do
    rel="${src#"$VM_SOURCE"/}"
    deploy_file "$src" "$rel" vm
  done < <(find "$VM_SOURCE" -type f -print0 | sort -z)
}

create_link() {
  local target="$1"
  local dest="$2"
  local label="$3"

  if [[ ! -x "$target" ]]; then
    printf 'SKIP   link %s (target missing or not executable: %s)\n' "$label" "$target"
    ((SKIPPED+=1))
    return 0
  fi

  if [[ -L "$dest" ]]; then
    local current
    current="$(readlink -- "$dest")"
    if [[ "$current" == "$target" ]]; then
      printf 'SAME   link %s -> %s\n' "$dest" "$target"
      ((SKIPPED+=1))
      return 0
    fi
    printf 'SKIP   link %s (exists -> %s)\n' "$dest" "$current"
    ((SKIPPED+=1))
    return 0
  fi

  if [[ -e "$dest" ]]; then
    printf 'SKIP   link %s (exists)\n' "$dest"
    ((SKIPPED+=1))
    return 0
  fi

  local dest_dir
  dest_dir="$(dirname -- "$dest")"
  if [[ -e "$dest_dir" && ! -d "$dest_dir" ]]; then
    printf 'SKIP   link %s (parent is not a directory: %s)\n' "$dest" "$dest_dir"
    ((SKIPPED+=1))
    return 0
  fi

  if [[ "$DEPLOY_MODE" == dry-run ]]; then
    printf 'WOULD LINK %s -> %s\n' "$dest" "$target"
    ((LINKS+=1))
    return 0
  fi

  if [[ ! -t 0 ]]; then
    printf 'SKIP   link %s (no TTY; not created)\n' "$dest"
    ((SKIPPED+=1))
    return 0
  fi

  local answer=
  read -r -p "Create symlink $dest -> $target? [y/N] " answer || true
  case "$answer" in
    y|Y|yes|YES) ;;
    *) printf 'SKIP   link %s\n' "$dest"; ((SKIPPED+=1)); return 0 ;;
  esac

  mkdir -p -- "$dest_dir"
  ln -sT -- "$target" "$dest"
  printf 'LINK   %s -> %s\n' "$dest" "$target"
  ((LINKS+=1))
}

compile_helper() {
  local name="$1"
  local source="$2"
  shift 2
  local dest="$HOME/.local/bin/$name"

  if [[ "$BUILD_MODE" == dry-run ]]; then
    if [[ -e "$dest" || -L "$dest" ]]; then
      printf 'WOULD BUILD %s -> %s (existing destination; would ask before replacing)\n' "$name" "$dest"
    else
      printf 'WOULD BUILD %s -> %s\n' "$name" "$dest"
    fi
    ((BUILDS+=1))
    return 0
  fi

  local bin_dir
  bin_dir="$(dirname -- "$dest")"
  mkdir -p -- "$bin_dir"
  local tmp
  tmp="$(mktemp "$bin_dir/.build-$name.XXXXXX")"
  if ! "$CC" -O2 -Wall -Wextra "$source" -o "$tmp" "$@"; then
    rm -f -- "$tmp"
    printf 'BUILD FAILED %s\n' "$name" >&2
    return 1
  fi
  chmod 0755 -- "$tmp"

  if [[ -d "$dest" && ! -L "$dest" ]]; then
    printf 'SKIP   binary %s (destination is a directory: %s)\n' "$name" "$dest"
    rm -f -- "$tmp"
    ((SKIPPED+=1))
    return 0
  fi

  if [[ -f "$dest" && ! -L "$dest" ]] && cmp -s -- "$tmp" "$dest"; then
    printf 'SAME   binary %s\n' "$name"
    rm -f -- "$tmp"
    ((SKIPPED+=1))
    return 0
  fi

  if [[ -e "$dest" || -L "$dest" ]]; then
    if [[ ! -t 0 ]]; then
      printf 'SKIP   binary conflict (no TTY; not overwritten) %s\n' "$name"
      rm -f -- "$tmp"
      ((SKIPPED+=1))
      return 0
    fi
    local answer=
    read -r -p "Replace $dest after backing it up? [y/N] " answer || true
    case "$answer" in
      y|Y|yes|YES) ;;
      *) printf 'SKIP   binary conflict %s\n' "$name"; rm -f -- "$tmp"; ((SKIPPED+=1)); return 0 ;;
    esac
    local backup="$BACKUP_ROOT/bin/$name"
    mkdir -p -- "$(dirname -- "$backup")"
    cp -a -- "$dest" "$backup"
    printf 'BACKUP %s -> %s\n' "$dest" "$backup"
  fi

  mv -fT -- "$tmp" "$dest"
  printf 'BUILD  %s -> %s\n' "$name" "$dest"
  ((BUILDS+=1))
}

build_helpers() {
  # pkg-config flags are space-separated; word splitting is intentional here.
  # shellcheck disable=SC2046
  compile_helper desktop-icons-instance "$SRC/desktop-icons/desktop-icons.c" \
    -std=c11 \
    $(pkg-config --cflags gtk+-3.0) \
    $(pkg-config --libs gtk+-3.0) \
    -I/usr/include/gtk-layer-shell -lgtk-layer-shell

  # shellcheck disable=SC2046
  compile_helper waybar-power-panel "$SOURCE/.config/waybar/power-panel/power-panel.c" \
    $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)

  # shellcheck disable=SC2046
  compile_helper waybar-user-panel "$SOURCE/.config/waybar/user-panel/user-panel.c" \
    $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0 json-glib-1.0)
}

if ((DEPLOY)); then
  while IFS= read -r -d '' src; do
    rel="${src#"$SOURCE"/}"
    deploy_file "$src" "$rel" normal
  done < <(find "$SOURCE" -type f -print0 | sort -z)

  deploy_file "$SRC/desktop-icons/desktop-icons-launcher" \
    ".local/bin/desktop-icons" normal

  if ((WITH_VM)); then
    deploy_vm_workarounds
  fi

  create_link \
    "${XWAYLAND_SATELLITE_TARGET:-/usr/bin/xwayland-satellite}" \
    "$HOME/.local/bin/xwayland-satellite" \
    xwayland-satellite
  create_link \
    "${WOFI_APPS_TARGET:-/usr/lib/wofi-apps/wofi}" \
    "$HOME/.local/bin/wofi-apps/wofi" \
    wofi-apps
fi

if ((BUILD)); then
  build_helpers
fi

deploy_label="$DEPLOY_MODE"
if ((DEPLOY == 0)); then
  deploy_label=skip
fi
build_label="$BUILD_MODE"
if ((BUILD == 0)); then
  build_label=skip
fi
vm_label=off
if ((WITH_VM)); then
  vm_label=on
fi

printf 'Finished deploy=%s build=%s vm=%s; changes=%d vm_changes=%d skipped=%d links=%d builds=%d\n' \
  "$deploy_label" "$build_label" "$vm_label" "$CHANGES" "$VM_CHANGES" "$SKIPPED" "$LINKS" "$BUILDS"
