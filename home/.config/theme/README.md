# Theme color schema (candidate)

## UI and Shell accents

- `ui.accent` controls GTK3/4, Qt/Kvantum, and system-dialog selection, focus,
  and accent styling. `shell.accent` controls Shell highlights, active states,
  and progress styling. Both default to `#b4befe`.
- Changing either accent does not recolor the other group. `ui.selection` and
  explicit `ui.colors.*` palette entries remain authoritative where used.
- Legacy `color.accent` remains for Foot/btop and as the fallback for older
  configurations; the legacy `theme accent` operation updates all three values.
- The renderer's default staging is byte-identical to the installed files, so
  introducing the separate controls does not change the default appearance.

## Derived accent border

The border derived from the accent is a **light pastel variant**, not the
accent's exact RGB value. The derivation keeps the selected accent's HSL hue,
but takes lightness `85.10%` and saturation `97.37%` from the reference accent
`#b4befe`; channels are rounded to the nearest RGB integer. This makes the
border visually lighter while retaining the accent hue. For achromatic accent
input, the border is neutral (zero saturation).

## Contrast policy

- Hover and selected colors are soft fills, so they are **not** assessed using
  a generic 3:1 UI-boundary threshold. Hover (including Wofi Apps hover) is LOW
  only below its own current/reference `#b4befe` hover baseline; selected is
  compared with its selected baseline. “Borde inactivo” is compared with its
  own current inactive-border baseline, not the hover baseline.
- Borders retain a 3:1 threshold; text retains 4.5:1.
- Dunst highlight `normal` keeps its actual configured role and is not relabeled
  or replaced by the `low` highlight value.
- The accent itself is separately checked against the selected base at 3:1.
  Below that, simulation prints its measured ratio and a nearby suggestion
  meeting 3:1. Nothing is changed or applied automatically.

The background simulation checks the configured accent against the proposed
base and uses the same warning. Neutral surfaces remain independent of accent.

## Editable locations and migration scope

- Shared palette values have one editable source in `[color]` (for example
  `color.base` and `color.dialog_background`); semantic alert roles live only
  in `[semantic]`.
- Hover, selected, and dialog border/hover roles are calculated by the renderer
  from their component accent (`ui.accent` or `shell.accent`) and canonical reference anchors
  (`color.accent_hover_anchor`, `color.accent_selected_anchor`, and the
  `color.dialog_*_anchor` tokens); do not create separate hand-edited copies.
- Background commands use the `color.background_*_anchor` calibration tokens
  and write their result to the ordinary `[color]` role (`base`, `mantle`,
  surfaces, and dialog background/surface). This makes repeated background
  changes deterministic rather than accumulating hue shifts.
- Existing names such as `ui.colors.*` and `system_dialog.*` remain accepted;
  explicit UI palette entries are preserved rather than rewritten as accents.
- `[compat.*]` tables are not independently editable. This candidate removes
  the duplicated adapter tables; retained legacy section values are the single
  source for their non-migrated settings. Direct `theme set compat.*` is
  rejected.
- Migrated components in this step: `wofi-context-menu` and `system-dialogs`.
  Accent/background real operations affect only these two. All other components
  remain unchanged and are listed in the CLI output.
- The existing CSS for these two components exposes hover/focus-border states;
  there is no selected-item state in either template today. The selected color
  derivation remains available for components with an actual selected state;
  this migration does not add selectors that would change current output.

## Etapa 7, paso 3: Wofi Apps y desktop-icons

- `desktop-icons` usa `color.*` y roles derivados de acento. Con el perfil
  actual hover sigue siendo `surface0`, selección `surface1` y el borde/tooltip
  conserva el tono de borde azul actual; alpha, radios, geometría y `DRAG_OPACITY`
  no cambian. La sombra negra del texto permanece fija por diseño.
- `wofi-apps.css` reemplaza lavender por `color.accent` y sapphire por su
  variante derivada. Sus estados hover/selected y el borde del tooltip usan
  roles canónicos/derivados, con valores y alphas actuales idénticos.
- `theme apply --only wofi-apps` escribe solamente `~/.config/wofi/apps.css`.
  En el paso 3 no se migra ni se modifica `wofi-style.css` (Utilities/uuctl);
  su coherencia con el acento queda para el paso 4.
- En el paso 3, accent/background reales alcanzan `wofi-context-menu`,
  `system-dialogs`, `desktop-icons` y `wofi-apps`. desktop-icons observa el CSS
  mediante `GFileMonitor`; apply/revert verifican que su PID no cambie si estaba
  activo.

## Etapa 7, paso 4: Dunst y Utilities/uuctl

- Dunst low/normal highlights son variantes de acento calibradas para reproducir
  `#7f7fff` y `#1745d1` en el acento de referencia. Critical usa los roles
  semánticos `[semantic].dunst_critical` (`#ff6666`) y `critical_text`.
  Background, foreground, frame, urgencias, pausas, timeouts y alphas conservan
  sus valores actuales. `theme apply --only dunst` solicita `dunstctl reload`;
  no mata ni reinicia procesos.
- `wofi-style.css` usa `color.crust` también para `crust-rgb`; selección/borde
  derivan de variantes calibradas de acento y los errores usan `semantic.danger`.
  No se agregan ni se quitan estados/selectores ni se cambia la estructura.
- `theme apply --only wofi-style` escribe exclusivamente
  `~/.config/wofi/style.css`; Wofi lo lee al próximo menú. Accent/background
  alcanzan los seis componentes migrados y `theme accent --revert` los restaura.
- Los mirrors `ui.colors.*` que siguen siendo fuente de componentes no
  migrados se conservan como adapters explícitamente exentos de conflictos.
  Se retiraron de `[system_dialog]` los duplicados de color que ya no consume la
  plantilla. Los conflictos reales se resumen en una línea; `--verbose` muestra
  el detalle.
