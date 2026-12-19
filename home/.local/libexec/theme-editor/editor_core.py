"""Transactional theme editor backend; all paths are rooted at an explicit HOME."""

from __future__ import annotations

import ast
import json
import os
import signal
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from dependency_map import CONSOLE_COMPONENTS, CONSOLE_EXTRA_KEYS, components_for_key


MARKERS = (".local/state/theme/pending-profile-backup", ".local/state/theme/last-apply")
BACKUP_PREFIX = "apply-"


class CommandTimeout(RuntimeError):
    """A command timed out; its side effects and rollback state are uncertain."""


def run_captured(command, *, cwd, timeout, runner):
    """Run without pipes so a persistent descendant cannot keep communicate() open."""
    with tempfile.TemporaryFile(mode="w+b") as output:
        if runner is subprocess.run:
            process = subprocess.Popen(
                command, cwd=cwd, stdin=subprocess.DEVNULL,
                stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
            )
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired as error:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if process.poll() is None:
                    process.wait()
                output.seek(0)
                captured = output.read().decode("utf-8", errors="replace").strip()
                label = " ".join(str(part) for part in command[:2])
                message = (
                    "La aplicación tardó demasiado; el resultado puede estar incompleto"
                    if len(command) > 1 and command[1] == "apply"
                    else f"El comando tardó demasiado; el resultado puede estar incompleto ({label})"
                )
                if captured:
                    message += f"\n{captured}"
                raise CommandTimeout(message) from error
            output.seek(0)
            captured = output.read().decode("utf-8", errors="replace")
            return subprocess.CompletedProcess(command, process.returncode, captured)
        try:
            result = runner(
                command,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            output.seek(0)
            captured = output.read().decode("utf-8", errors="replace").strip()
            label = " ".join(str(part) for part in command[:2])
            if len(command) > 1 and command[1] == "apply":
                message = (
                    "La aplicación tardó demasiado; el resultado puede estar incompleto"
                )
            else:
                message = (
                    "El comando tardó demasiado; el resultado puede estar incompleto "
                    f"({label})"
                )
            if captured:
                message += f"\n{captured}"
            raise CommandTimeout(message) from error

        output.flush()
        output.seek(0)
        captured = output.read().decode("utf-8", errors="replace")
        # Permit lightweight injected runners to return captured output directly.
        if not captured and isinstance(getattr(result, "stdout", None), str):
            captured = result.stdout
        return subprocess.CompletedProcess(
            command, result.returncode, stdout=captured
        )


def run_hyprland_reload(*, cwd, timeout, runner):
    """Reload Hyprland, ensuring a timed-out command group is terminated."""
    command = ["hyprctl", "reload"]
    if runner is not subprocess.run:
        return run_captured(command, cwd=cwd, timeout=timeout, runner=runner)

    with tempfile.TemporaryFile(mode="w+b") as output:
        process = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
        )
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if process.poll() is None:
                process.wait()
            output.seek(0)
            captured = output.read().decode("utf-8", errors="replace").strip()
            detail = "hyprctl reload excedió el timeout de 30 s"
            if captured:
                detail += f"\n{captured}"
            raise CommandTimeout(detail) from error
        output.seek(0)
        captured = output.read().decode("utf-8", errors="replace")
        return subprocess.CompletedProcess(command, process.returncode, captured)


def theme_targets(home):
    """Read TARGETS from theme CLI's AST without importing or executing the CLI."""
    home = Path(home)
    script = home / ".local/bin/theme"
    tree = ast.parse(script.read_text(encoding="utf-8"), filename=str(script))
    expression = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TARGETS"
            for target in node.targets
        ):
            expression = node.value
            break
    if expression is None:
        raise ValueError(f"no se encontró TARGETS en {script}")
    table = eval(compile(ast.Expression(expression), str(script), "eval"),
                 {"HOME": home, "Path": Path}, {})
    return {
        component: tuple(Path(target) for _name, target in entries)
        for component, entries in table.items()
    }


def destinations_for_components(home, components):
    targets = theme_targets(home)
    paths = []
    for component in sorted(set(components)):
        if component not in targets:
            raise ValueError(f"componente sin destinos en theme TARGETS: {component}")
        paths.extend(targets[component])
    paths.extend(Path(home) / marker for marker in MARKERS)
    paths.append(Path(home) / ".config/theme/theme.toml")
    return tuple(dict.fromkeys(paths))


def snapshot_files(paths, backup_dir, home):
    home = Path(home)
    backup_dir.mkdir(parents=True, exist_ok=False)
    manifest = []
    for path in paths:
        path = Path(path)
        exists = path.is_file()
        entry = {"path": str(path), "exists": exists}
        if exists:
            try:
                relative = path.relative_to(home)
            except ValueError:
                relative = Path("external") / path.name
            backup = backup_dir / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
            entry["backup"] = str(backup)
        manifest.append(entry)
    (backup_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def restore_snapshot(entries):
    errors = []
    for entry in reversed(entries):
        path = Path(entry["path"])
        try:
            if not entry["exists"]:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_name(path.name + ".theme-editor-rollback")
                shutil.copy2(entry["backup"], temporary)
                temporary.replace(path)
        except OSError as error:
            errors.append(f"{path}: {error}")
    return errors


def prune_backups(root, keep=10):
    root = Path(root)
    backups = sorted(
        (item for item in root.glob(f"{BACKUP_PREFIX}*") if item.is_dir()),
        key=lambda item: item.name,
        reverse=True,
    )
    for old in backups[keep:]:
        shutil.rmtree(old)


def serialized_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return format(value, ".12g")
    return str(value)


def update_theme(values, *, home=None, runner=subprocess.run,
                 confirm_console=False, stamp=None, components_override=None):
    """Set all draft keys, apply their union exactly once, and rollback on errors."""
    home = Path(home or Path.home())
    theme = home / ".local/bin/theme"
    config = home / ".config/theme/theme.toml"
    backup_root = home / "src/theme-editor/backups"
    changed = dict(values)
    if not changed:
        raise ValueError("no hay cambios para aplicar")

    components = set()
    for key in changed:
        components.update(components_for_key(key, confirm_console=confirm_console))
    console = components & CONSOLE_COMPONENTS
    if console and not confirm_console:
        raise PermissionError("foot/btop requieren confirmación explícita")
    console_keys = all(
        key.startswith(("terminal.", "btop.")) or key in CONSOLE_EXTRA_KEYS
        for key in changed
    )
    if console and not console_keys:
        raise PermissionError(
            "Foot/btop se aplican por separado; solo se admiten claves de Consola"
        )
    if components_override is not None:
        requested = set(components_override)
        if requested == {"hyprland"} and "hyprland" in components:
            components = requested
        elif (
            requested
            and requested <= {"foot", "btop", "hyprland", "qt"}
            and requested == components
            and requested & CONSOLE_COMPONENTS
            and console_keys
            and confirm_console
        ):
            components = requested
        else:
            raise ValueError(
                "el alcance explícito solo admite Hyprland o los destinos de Consola"
            )
    components = tuple(sorted(components))

    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = backup_root / f"{BACKUP_PREFIX}{stamp}"
    paths = destinations_for_components(home, components)
    entries = snapshot_files(paths, backup_dir, home)
    try:
        prune_backups(backup_root)
        output = []
        for key, value in changed.items():
            result = run_captured(
                [str(theme), "set", key, serialized_value(value)],
                cwd=str(home), timeout=30, runner=runner,
            )
            if result.stdout:
                output.append(result.stdout.strip())
            if result.returncode:
                raise RuntimeError(result.stdout.strip() or f"falló theme set {key}")

        result = run_captured(
            [str(theme), "apply", "--only", ",".join(components), "--accept-diff"],
            cwd=str(home), timeout=30 if components == ("hyprland",) else 120,
            runner=runner,
        )
        if result.stdout:
            output.append(result.stdout.strip())
        if result.returncode:
            raise RuntimeError(result.stdout.strip() or "falló theme apply")

        if "hyprland" in components and components_override is not None:
            try:
                result = run_hyprland_reload(
                    cwd=str(home), timeout=30, runner=runner,
                )
                if result.stdout:
                    output.append(result.stdout.strip())
                if result.returncode:
                    raise RuntimeError(
                        result.stdout.strip() or "hyprctl reload falló"
                    )
            except Exception as error:
                output.append(
                    "AVISO: theme apply terminó, pero hyprctl reload no se "
                    "confirmó. No se hizo rollback automático; las ventanas "
                    "abiertas pueden requerir cerrarse y abrirse.\n"
                    f"Detalle de recarga: {error}"
                )
        elif "hyprland" in components:
            for command in (["hyprctl", "reload"], ["hyprctl", "configerrors"]):
                result = run_captured(
                    command, cwd=str(home), timeout=30, runner=runner,
                )
                if result.stdout:
                    output.append(result.stdout.strip())
                if result.returncode:
                    raise RuntimeError(
                        result.stdout.strip() or f"falló {' '.join(command)}"
                    )
                if command[-1] == "configerrors":
                    text = (result.stdout or "").strip().lower()
                    if text and text not in {
                        "[]", "no errors", "no config errors", "no config errors found"
                    } and not (
                        text.startswith("config errors:") and text.endswith("[]")
                    ):
                        raise RuntimeError(
                            "hyprctl configerrors encontró errores:\n"
                            + result.stdout.strip()
                        )
        return backup_dir, components, "\n".join(output)
    except CommandTimeout as error:
        raise RuntimeError(
            f"{error}\nRespaldo conservado en: {backup_dir}\n"
            "No se intentó rollback porque el resultado es incierto."
        ) from error
    except Exception as error:
        rollback_errors = restore_snapshot(entries)
        detail = f"{error}\n\nEstado restaurado desde:\n{backup_dir}"
        if rollback_errors:
            detail += "\n\nErrores durante rollback:\n" + "\n".join(rollback_errors)
        raise RuntimeError(detail) from error


def relative_luminance(hex_color):
    rgb = [int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in rgb
    ]
    return sum(weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear))


def contrast_ratio(first, second):
    light, dark = sorted(
        (relative_luminance(first), relative_luminance(second)), reverse=True
    )
    return (light + 0.05) / (dark + 0.05)
