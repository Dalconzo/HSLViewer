# UI Modernization (Theme-aware, VSCode-like)

## Goals
- Cohesive light and dark themes across titlebar, menus, scrollbars, panels,
  toggles, and semantic log text.
- Minimal, modern visuals: flat surfaces, soft corners, subtle separators, consistent spacing.
- Fast first paint; responsive interactions on large logs.
- Clean component structure to avoid regressions as features evolve.

## Design System
- Typography: UI = Segoe UI (10–11pt), Content = Consolas/JetBrains Mono.
- Color tokens (centralized): bg, surface, surface_alt, border, border_soft, fg, muted, accent, danger, focus, selection, hoverline, scrollbar_trough, scrollbar_thumb.
- Interaction: uniform hover/active states; visible keyboard focus; larger tap targets; subtle transitions only.

## Appearance Coverage
- Titlebar/Window (Windows): apply DWM immersive dark (DWMWA_USE_IMMERSIVE_DARK_MODE) via ctypes; consider custom titlebar if native dark is inconsistent.
- Menu Bar: prefer custom CommandBar (ttk Menubutton + popovers) for full dark control; document limitations if native menus remain.
- Scrollbars: ttk scrollbars styled for bg/trough/thumb across normal/hover/active.
- Controls: use ttk variants for Checkbutton/Radiobutton/Combobox only (no
  `tk.*`); ensure selected/active states remain consistent and accessible in
  both appearances.

## UI Components
- Menubar → CommandBar: dark, flat, keyboard‑friendly.
- Panels: Find / Go To / Jump via ttk; consistent padding; dark forms; status text.
- Legend: compact cards with color swatch and actions; unified hover/active.
- Gutter: crisp +/- glyphs, larger hit zones; collapsed stripes only (no count badges).
- Jump Palette: two‑column feel with category and summary/trace; clean trace text (no framing chars).

## Notes
- Keep UI changes modular (helpers in theme/ui submodules); keep the main app lean.
- Avoid blocking the Tk mainloop; prefer after() scheduling for chunked work.
- Guard Windows‑only APIs with platform checks.
