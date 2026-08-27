from __future__ import annotations

import tkinter as tk
from tkinter import ttk

class CommandBar(ttk.Frame):
    """Theme-aware toolbar with core actions and appearance toggles.

    Keeps native menubar in place for now; this provides quick access and a
    visual anchor while migrating toward a full custom CommandBar.
    """

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master)
        self.app = app
        self.configure(style="TFrame")
        palette = app.palette

        root = tk.Frame(self, bg=palette["panel"], highlightthickness=0, bd=0)
        root.pack(fill="x")

        # Left-side actions
        left = tk.Frame(root, bg=palette["panel"])
        left.pack(side="left", padx=6, pady=4)
        self._btn(left, "Open", app._open_file_dialog)
        self._btn(left, "Reload", app._reload_file)
        self._sep(root)
        self._btn(left, "Find", app._open_search)
        self._btn(left, "Go To", app._open_goto)
        self._btn(left, "Jump", app._open_jump_palette)

        # Right-side toggles
        right = tk.Frame(root, bg=palette["panel"]) ; right.pack(side="right", padx=6, pady=4)
        # Checkbutton vars reflecting app state
        self._var_compact = tk.BooleanVar(value=getattr(app, "compact_lines", False))
        self._var_hover = tk.BooleanVar(value=getattr(app, "hover_enabled", True))
        self._var_summ = tk.BooleanVar(value=getattr(app, "colorize_summaries", True))
        self._var_stripes = tk.BooleanVar(value=getattr(app, "show_collapsed_stripes", True))
        self._var_light = tk.BooleanVar(value=getattr(app, "theme_name", "dark") == "light")
        toggles = (
            ("Compact", self._var_compact, app._toggle_compact),
            ("Hover", self._var_hover, app._toggle_hover_highlight),
            ("Summaries", self._var_summ, app._toggle_color_summaries),
            ("Stripes", self._var_stripes, app._toggle_collapsed_stripes),
            ("Light", self._var_light, app._toggle_theme),
        )
        for label, variable, command in toggles:
            ttk.Checkbutton(
                right,
                text=label,
                style="CommandBar.TCheckbutton",
                variable=variable,
                command=command,
            ).pack(side="left", padx=4)
        self._more_btn = ttk.Button(right, text="More...", command=self._show_more, style="CommandBar.TButton")
        self._more_btn.pack(side="left", padx=4)

        # Bottom border line for subtle separation
        tk.Frame(self, height=1, bg=palette["border"]).pack(fill="x", side="bottom")

    def _btn(self, parent: tk.Misc, label: str, cmd) -> None:
        b = ttk.Button(parent, text=label, command=cmd, style="CommandBar.TButton")
        b.pack(side="left", padx=4)

    def _sep(self, parent: tk.Misc) -> None:
        tk.Frame(parent, width=1, height=20, bg=self.app.palette["border"]).pack(side="left", padx=6, pady=2)

    def sync_from_app(self) -> None:
        """Refresh toggle variables after per-file preferences are loaded."""

        self._var_compact.set(bool(self.app.compact_lines))
        self._var_hover.set(bool(self.app.hover_enabled))
        self._var_summ.set(bool(self.app.colorize_summaries))
        self._var_stripes.set(bool(self.app.show_collapsed_stripes))
        self._var_light.set(self.app.theme_name == "light")

    # ----- Popover -----
    def _show_more(self) -> None:
        # Destroy any existing popover
        try:
            if getattr(self, "_popover", None):
                self._popover.destroy()
        except tk.TclError:
            pass
        more_btn = getattr(self, "_more_btn", None)
        palette = self.app.palette
        top = tk.Toplevel(self)
        self._popover = top
        top.overrideredirect(True)
        top.configure(bg=palette["border"])  # border edge
        inner = tk.Frame(top, bg=palette["panel"]) ; inner.pack(padx=1, pady=1)
        def add_item(text, cmd):
            ttk.Button(inner, text=text, style="Popover.TButton", command=lambda: (top.destroy(), cmd())).pack(fill="x", padx=6, pady=2)
        def add_toggle(text, var_get, toggle_cmd):
            v = tk.BooleanVar(value=bool(var_get()))
            def _flip():
                toggle_cmd(); top.destroy()
            ttk.Checkbutton(inner, text=text, variable=v, style="Popover.TCheckbutton", command=_flip).pack(fill="x", padx=6, pady=2)
        # File / App
        add_item("Open...", self.app._open_file_dialog)
        add_item("Reload", self.app._reload_file)
        add_item("Exit", self.app.root.destroy)
        # View
        add_item("Zoom In", lambda: self.app._zoom(1))
        add_item("Zoom Out", lambda: self.app._zoom(-1))
        add_item("Reset Zoom", self.app._zoom_reset)
        add_toggle("Light Mode", lambda: self.app.theme_name == "light", self.app._toggle_theme)
        add_toggle("Focus-only Summary Colors", lambda: getattr(self.app, 'focus_summary_colors_exclusive', True), self.app._toggle_focus_summary_colors)
        add_item("Clear Focus", lambda: self.app._set_focus_category(None))
        # Search / Blocks
        add_item("Find...", self.app._open_search)
        add_item("Find Next (F3)", self.app._find_next)
        add_item("Find Prev (Shift+F3)", self.app._find_prev)
        add_item("Go To...", self.app._open_goto)
        add_item("Jump Palette...", self.app._open_jump_palette)
        add_item("Collapse All", self.app._collapse_all)
        add_item("Expand All", self.app._expand_all)
        # position below the More button
        try:
            if more_btn:
                more_btn.update_idletasks()
                top.update_idletasks()
                pop_width = top.winfo_reqwidth()
                btn_left = more_btn.winfo_rootx()
                btn_right = btn_left + more_btn.winfo_width()
                x = max(0, btn_right - pop_width)
                y = more_btn.winfo_rooty() + more_btn.winfo_height()
            else:
                top.update_idletasks()
                pop_width = top.winfo_reqwidth()
                base_left = self.winfo_rootx()
                x = max(0, base_left + self.winfo_width() - pop_width)
                y = self.winfo_rooty() + self.winfo_height()
            top.geometry(f"+{int(x)}+{int(y)}")
        except tk.TclError:
            pass
        try:
            top.lift()
        except tk.TclError:
            pass
        # Dismiss on focus out or click elsewhere
        def _dismiss(_e=None):
            try:
                top.destroy()
            except tk.TclError:
                pass
        top.bind("<FocusOut>", _dismiss)
        self.bind_all("<Button-1>", lambda e: _dismiss(), add=True)
        top.focus_set()
