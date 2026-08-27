# Light/dark appearance toggle

Beads: `hsl-1iw`

## Scope

- Centralize surface, interaction, semantic-category, search, mark, selection,
  gutter, and pipetting-table colors in complete light and dark palettes.
- Expose a command-bar toggle and `Ctrl+Shift+T` shortcut without rebuilding or
  reparsing the active document.
- Persist the appearance choice as a per-user preference, independent of log
  sidecars.
- Keep native Windows titlebars, open dialogs, popovers, and tables consistent
  when the appearance changes.

## Acceptance evidence

- [x] Both palettes expose the same tokens and normal text colors meet a WCAG
  4.5:1 contrast threshold on their intended surfaces.
- [x] Search, current match, marks, selections, hover lines, semantic log text,
  pipetting details, legend swatches, and collapsed stripes have theme-specific
  colors.
- [x] Existing windows retheme in place; newly opened windows use the active
  palette.
- [x] The choice persists in the platform user configuration directory.
- [ ] Complete a manual Windows walkthrough at 100% and 150% display scale.
- [ ] Complete macOS and Linux desktop/Tk appearance checks before claiming
  release evidence for those platforms.
