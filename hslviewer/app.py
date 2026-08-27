from __future__ import annotations

from dataclasses import dataclass, field
import logging
from queue import Empty, SimpleQueue
import re
from pathlib import Path
from threading import Thread
from time import perf_counter
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import tkinter.font as tkfont
from typing import Sequence

from .blocks import summarize_block
from .theme import (
    DEFAULT_FONT_FAMILY,
    DEFAULT_FONT_SIZE,
    DEFAULT_THEME,
    apply_base_style,
    apply_window_titlebar,
    category_color,
    normalize_theme_name,
    palette_for,
    retheme_widget_tree,
)
from .rules import CATEGORY_RULES, CategoryRule
from .pipetting import (
    PipettingBlockPresentation,
    PipettingSelectionSummary,
    SequenceStats,
    analyze_pipetting_selection,
    build_pipetting_presentation,
)
from .loading import (
    DocumentLoadFailed,
    DocumentParsed,
    DocumentRead,
    LoadMetrics,
    SliceStats,
    TimeSlicedRunner,
    next_line_chunk,
    read_document_in_worker,
)
from .parser import IncrementalLogParser
from .preferences import PreferenceError, load_theme, save_theme
from .time_index import build_time_index, format_time_of_day


LOGGER = logging.getLogger(__name__)
APPLICATION_NAME = "HSLViewer"


@dataclass
class _LoadSession:
    generation: int
    path: Path
    started_at: float
    read_result: DocumentRead | None = None
    parsed_result: DocumentParsed | None = None
    state_error: str | None = None
    phase: str = "reading"
    insert_cursor: int = 0
    block_cursor: int = 0
    pipetting_index: int = 0
    pipetting_line_index: int = 0
    highlight_index: int = 0
    first_paint_at: float | None = None
    first_paint_pending: bool = False
    parse_started_at: float | None = None
    chunk_count: int = 0
    max_chunk_ms: float = 0.0
    blocks: list[Block] = field(default_factory=list)
    incremental_parser: IncrementalLogParser | None = None
    pipetting_prepare_cursor: int = 0
    pipetting: list[PipettingBlockPresentation] = field(default_factory=list)
    pipetting_enrichment_skipped: bool = False

class Block:
    def __init__(self, start: int, end: int, category: str):
        self.start = start
        self.end = end
        self.category = category
        self.collapsed = False
        self.hidden = False
        self.tagname = f"block_{start}_{end}"
        self.tag_applied = False
        self.summary_text = ""
        self.summary_ready = False
        self.summary_inserted = False
        self.summary_chars = 0
        self.indent_tag: str | None = None

class HighlighterApp:
    def __init__(self, root: tk.Tk, initial_file: Path | None):
        self.root = root
        self.filepath = initial_file

        # Appearance state is initialized before widgets so every surface uses
        # the same palette from first paint onward.
        try:
            self.theme_name = load_theme()
        except PreferenceError as exc:
            LOGGER.warning("appearance_preference_load_failed error=%s", exc)
            self.theme_name = DEFAULT_THEME
        self.palette = palette_for(self.theme_name)

        # Data/state
        self.blocks: list[Block] = []
        self.blocks_by_start: dict[int, Block] = {}
        self._document_lines: tuple[str, ...] = ()
        self.total_lines = 0
        self.summary_prefix_by_line: dict[int, int] = {}
        self.line_times: Sequence | None = None
        self.line_tod_seconds: Sequence | None = None
        self.content_epoch = 0
        self.last_load_metrics: LoadMetrics | None = None
        self._load_generation = 0
        self._load_queue: SimpleQueue[
            DocumentRead | DocumentParsed | DocumentLoadFailed
        ] = SimpleQueue()
        self._load_session: _LoadSession | None = None
        self._load_runner: TimeSlicedRunner | None = None
        self._load_poll_after: object | None = None

        # Fonts
        self.base_font_size = DEFAULT_FONT_SIZE
        self.base_font = tkfont.Font(family=DEFAULT_FONT_FAMILY, size=self.base_font_size)
        self.bold_font = tkfont.Font(family=DEFAULT_FONT_FAMILY, size=self.base_font_size, weight="bold")
        self.italic_font = tkfont.Font(family=DEFAULT_FONT_FAMILY, size=self.base_font_size, slant="italic")
        self.gutter_font = tkfont.Font(family=DEFAULT_FONT_FAMILY, size=max(8, self.base_font_size - 1))

        # UI state
        self.marked_lines: set[int] = set()
        self.hover_line: int | None = None
        self._hover_after = None
        self.compact_lines = False
        self.focus_category: str | None = None
        self.hidden_categories: set[str] = set()
        self.hover_enabled = True
        self.show_collapsed_stripes = True
        self.colorize_summaries = True
        self.focus_summary_colors_exclusive = True
        self.outline_visible = False
        self.search = None
        self._pipette_panel = None
        self._current_pipette_summary: PipettingSelectionSummary | None = None
        self._pipette_table_infos: list[dict] = []
        self._pipette_syncing = False
        self._pipette_selection_syncing: tuple[tk.Widget, str | None] | None = None
        self._pipette_trace_enabled = False
        self._pipette_summary_cache_key: tuple[int, int, int] | None = None
        self._pipette_summary_cache_value: PipettingSelectionSummary | None = None
        self._pipette_summary_cache_valid = False
        # Modal dialog state flag to avoid lifting panels above system dialogs
        self._modal_dialog_open: bool = False

        self._setup_style()
        self._setup_widgets()
        self._bind_keys()
        # Remove native menubar in favor of CommandBar
        self._load_state()
        if self.filepath and self.filepath.exists():
            self.open_path(self.filepath)

    # ---------- Styling ----------
    def _setup_style(self):
        self.root.configure(bg=self.palette["bg"])
        apply_base_style(
            self.root,
            self.palette,
            dark_titlebar=self.theme_name == "dark",
        )

    def _category_color(self, rule: CategoryRule) -> str:
        """Return the active-theme color for a classification rule."""

        return category_color(self.palette, rule.name, rule.fg)

    def _configure_text_tags(self) -> None:
        """Apply theme-aware semantic colors to the document text widget."""

        for rule in CATEGORY_RULES:
            options = {"foreground": self._category_color(rule)}
            if getattr(rule, "font_kind", None) == "bold":
                options["font"] = self.bold_font
            elif getattr(rule, "font_kind", None) == "italic":
                options["font"] = self.italic_font
            self.text.tag_configure(rule.tag, **options)
        palette = self.palette
        self.text.tag_configure("marker_space", lmargin1=24, lmargin2=24)
        self.text.tag_configure("search_hit", background=palette["search_hit_bg"], foreground=palette["fg"])
        self.text.tag_configure("search_current", background=palette["search_current_bg"], foreground=palette["fg"])
        self.text.tag_configure("mark", background=palette["mark_bg"], foreground=palette["fg"])
        self.text.tag_configure("hoverline", background=palette["hover_bg"])
        self.text.tag_configure("pipette_lab", foreground=palette["pipette_lab_fg"])
        self.text.tag_configure("pipette_src", foreground=palette["pipette_src_fg"])
        self.text.tag_configure("pipette_dst", foreground=palette["pipette_dst_fg"])
        self.text.tag_configure("pipette_volume", foreground=palette["pipette_volume_fg"])
        self.text.tag_configure("sel", background=palette["selection"], foreground=palette["fg"])
        self.text.tag_configure("summary_text", foreground=palette["fg"])
        for rule in CATEGORY_RULES:
            slug = re.sub(r"[^a-zA-Z0-9_]+", "_", rule.name)
            self.text.tag_configure("summary_cat_" + slug, foreground=self._category_color(rule))
        self.text.tag_configure("dim_all", foreground=palette["muted"])
        self._raise_interaction_tags()

    def _raise_interaction_tags(self) -> None:
        """Keep transient highlights readable above semantic category tags."""

        for tag_name in ("hoverline", "mark", "search_hit", "search_current", "sel"):
            self.text.tag_raise(tag_name)

    def _apply_theme(self, theme_name: object) -> None:
        """Retheme existing widgets and semantic text without reloading data."""

        old_palette = self.palette
        self.theme_name = normalize_theme_name(theme_name)
        self.palette = palette_for(self.theme_name)
        apply_base_style(
            self.root,
            self.palette,
            dark_titlebar=self.theme_name == "dark",
        )
        retheme_widget_tree(
            self.root,
            old_palette,
            self.palette,
            dark_titlebar=self.theme_name == "dark",
        )
        self.text.configure(
            bg=self.palette["bg"],
            fg=self.palette["fg"],
            insertbackground=self.palette["fg"],
            selectbackground=self.palette["selection"],
            selectforeground=self.palette["fg"],
        )
        self._configure_text_tags()
        self._retheme_pipette_tables()
        self._schedule_line_number_redraw()
        commandbar = getattr(self, "commandbar", None)
        if commandbar and hasattr(commandbar, "sync_from_app"):
            commandbar.sync_from_app()

    # ---------- Menubar ----------
    def _build_menubar(self):
        """Deprecated stub: CommandBar replaces the native menubar.

        Keep this method to avoid breaking callers; ensure any native
        menubar is cleared so the custom CommandBar is the only surface.
        """
        try:
            self.root.config(menu="")
        except tk.TclError:
            pass

    # ---------- Main widgets ----------
    def _setup_widgets(self):
        self.root.title(APPLICATION_NAME)
        # Ensure no native menubar is displayed
        try:
            self.root.config(menu="")
        except tk.TclError:
            pass
        # Top command bar (dark, ttk-based) -- keeps native menu for now
        try:
            from .ui.commandbar import CommandBar
            self.commandbar = CommandBar(self.root, self)
            self.commandbar.pack(side="top", fill="x")
        except (ImportError, tk.TclError):
            self.commandbar = None
        self.main_pane = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        self.main_pane.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(self.main_pane)
        self.gutter_width = 72
        self.gutter = tk.Canvas(left, width=self.gutter_width, highlightthickness=0, bd=0, bg=self.palette["gutter_bg"])
        self.gutter.grid(row=0, column=0, sticky="ns")
        self.gutter.bind("<Button-1>", self._on_gutter_click)
        self.gutter.bind("<Motion>", lambda e: self._on_text_motion(type("E", (), {"x": self.gutter_width+1, "y": e.y})))
        self.gutter.bind("<Leave>", lambda e: self._clear_hover())

        self.text = tk.Text(
            left,
            wrap=tk.NONE,
            font=self.base_font,
            bg=self.palette["bg"],
            fg=self.palette["fg"],
            insertbackground=self.palette["fg"],
            selectbackground=self.palette["selection"],
            highlightthickness=0,
            bd=0,
            padx=2,
            pady=2,
        )
        try:
            # Use palette selection colors instead of the OS default.
            self.text.configure(selectforeground=self.palette["fg"])
        except tk.TclError:
            pass
        self.text.config(state=tk.DISABLED)
        self.text.grid(row=0, column=1, sticky="nsew")
        # Selection span: compute time delta between first/last timestamps in selection
        self._sel_after = None
        self.text.bind("<<Selection>>", self._on_selection_event)
        self.text.bind("<ButtonRelease-1>", self._on_selection_event)

        self.v_scroll = ttk.Scrollbar(left, orient=tk.VERTICAL, command=self._on_vertical_scroll, style="Vertical.TScrollbar")
        self.h_scroll = ttk.Scrollbar(left, orient=tk.HORIZONTAL, command=self.text.xview, style="Horizontal.TScrollbar")
        self.text.configure(yscrollcommand=self._yscroll_wrapper, xscrollcommand=self.h_scroll.set)
        self.v_scroll.grid(row=0, column=2, sticky="ns")
        self.h_scroll.grid(row=1, column=1, sticky="we")
        left.rowconfigure(0, weight=1); left.columnconfigure(1, weight=1)
        self.main_pane.add(left, weight=5)

        # Right legend pane
        right = ttk.Frame(self.main_pane)
        self.main_pane.add(right, weight=2)
        hdr = tk.Frame(right, bg=self.palette["panel"], bd=0, highlightthickness=0)
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text="Legend",
            bg=self.palette["panel"],
            fg=self.palette["fg"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", padx=10, pady=(10, 6))
        tk.Frame(right, height=1, bg=self.palette["border"]).pack(fill="x")

        body = tk.Frame(right, bg=self.palette["panel"], bd=0, highlightthickness=0)
        body.pack(fill="both", expand=True, padx=10, pady=8)

        for rule in CATEGORY_RULES:
            wrapper = tk.Frame(body, bg=self.palette["panel"])
            wrapper.pack(fill="x", pady=(6, 2), anchor="w")
            row1 = tk.Frame(wrapper, bg=self.palette["panel"]) ; row1.pack(fill="x")
            sw = tk.Canvas(row1, width=16, height=16, highlightthickness=1, highlightbackground=self.palette["border"], bg=self.palette["panel"]) ; sw.pack(side="left", padx=(0,8))
            rule_color = self._category_color(rule)
            sw.create_rectangle(2, 2, 14, 14, fill=rule_color, outline=rule_color)
            lbl = tk.Label(row1, text=rule.name, bg=self.palette["panel"], fg=self.palette["fg"], cursor="hand2") ; lbl.pack(side="left", anchor="w")
            lbl.bind("<Button-1>", lambda e, name=rule.name: self._set_focus_category(name))
            lbl.bind("<Button-3>", lambda e: self._set_focus_category(None))

            row2 = tk.Frame(wrapper, bg=self.palette["panel"]) ; row2.pack(fill="x", pady=(4, 0))
            c_btn = tk.Label(row2, text="Collapse this category", bg=self.palette["panel_alt"], fg=self.palette["fg"], padx=8, pady=4, cursor="hand2")
            e_btn = tk.Label(row2, text="Expand this category",  bg=self.palette["panel_alt"], fg=self.palette["fg"], padx=8, pady=4, cursor="hand2")
            c_btn.pack(side="left", padx=(0,8)); e_btn.pack(side="left")
            def hover_in(w): w.config(bg=self.palette["border_soft"]) ;
            def hover_out(w): w.config(bg=self.palette["panel_alt"]) ;
            c_btn.bind("<Enter>", lambda e, w=c_btn: hover_in(w)); c_btn.bind("<Leave>", lambda e, w=c_btn: hover_out(w))
            e_btn.bind("<Enter>", lambda e, w=e_btn: hover_in(w)); e_btn.bind("<Leave>", lambda e, w=e_btn: hover_out(w))
            c_btn.bind("<Button-1>", lambda e, name=rule.name: self._collapse_category(name))
            e_btn.bind("<Button-1>", lambda e, name=rule.name: self._expand_category(name))

            row3 = tk.Frame(wrapper, bg=self.palette["panel"]) ; row3.pack(fill="x", pady=(4, 0))
            h_btn = tk.Label(row3, text="Hide this category", bg=self.palette["panel_alt"], fg=self.palette["fg"], padx=8, pady=4, cursor="hand2")
            s_btn = tk.Label(row3, text="Show this category", bg=self.palette["panel_alt"], fg=self.palette["fg"], padx=8, pady=4, cursor="hand2")
            h_btn.pack(side="left", padx=(0,8)); s_btn.pack(side="left")
            for btmp in (h_btn, s_btn):
                btmp.bind("<Enter>", lambda e, w=btmp: hover_in(w))
                btmp.bind("<Leave>", lambda e, w=btmp: hover_out(w))
            h_btn.bind("<Button-1>", lambda e, name=rule.name: self._hide_category(name))
            s_btn.bind("<Button-1>", lambda e, name=rule.name: self._show_category(name))

        # Bottom toolbar
        bottom_div = tk.Frame(self.root, height=1, bg=self.palette["border"]) ; bottom_div.pack(side="bottom", fill="x")
        bottom = tk.Frame(self.root, bg=self.palette["panel"]) ; bottom.pack(side="bottom", fill="x")
        btns = [
            ("Collapse All", self._collapse_all),
            ("Expand All", self._expand_all),
            ("Compact Lines", self._toggle_compact),
            ("Color Summaries", self._toggle_color_summaries),
            ("Hover Highlight", self._toggle_hover_highlight),
            ("Collapsed Stripes", self._toggle_collapsed_stripes),
        ]
        for text_s, fn in btns:
            b = tk.Label(bottom, text=text_s, bg=self.palette["panel_alt"], fg=self.palette["fg"], padx=10, pady=6, cursor="hand2")
            b.pack(side="left", padx=(0,8))
            b.bind("<Enter>", lambda e, w=b: w.config(bg=self.palette["border_soft"]))
            b.bind("<Leave>", lambda e, w=b: w.config(bg=self.palette["panel_alt"]))
            b.bind("<Button-1>", lambda e, f=fn: f())

        # Overall metrics label (total and total minus error time)
        try:
            self.metrics_label = tk.Label(bottom, text="", bg=self.palette["panel"], fg=self.palette["muted"], padx=10, pady=6, anchor="e")
            self.metrics_label.pack(side="right", padx=(8, 10))
        except tk.TclError:
            self.metrics_label = None

        # Status bar
        self.status_div = tk.Frame(self.root, height=1, bg=self.palette["border"]); self.status_div.pack(side="bottom", fill="x")
        self.status = tk.Label(self.root, text="Ready", anchor="w", bg=self.palette["panel"], fg=self.palette["muted"], padx=8, pady=4)
        self.status.pack(side="bottom", fill="x")

        try:
            self._configure_text_tags()
        except tk.TclError:
            pass

        try:
            from .search import SearchController
            self.search = SearchController(self, self.text)
        except (ImportError, tk.TclError):
            self.search = None

    # ---------- Key bindings ----------
    def _bind_keys(self):
        self.root.bind("<Control-equal>", lambda e: self._zoom(1))
        self.root.bind("<Control-plus>", lambda e: self._zoom(1))
        self.root.bind("<Control-KP_Add>", lambda e: self._zoom(1))
        self.root.bind("<Control-minus>", lambda e: self._zoom(-1))
        self.root.bind("<Control-KP_Subtract>", lambda e: self._zoom(-1))
        self.root.bind("<Control-0>", lambda e: self._zoom_reset())
        self.root.bind("<Control-o>", lambda e: self._open_file_dialog())
        self.root.bind("<Control-r>", lambda e: self._reload_file())
        self.root.bind("<Control-f>", lambda e: self._open_search())
        self.root.bind("<F3>", lambda e: (self._commit_search_from_panel(), self._find_next()))
        self.root.bind("<Shift-F3>", lambda e: (self._commit_search_from_panel(), self._find_prev()))
        import hslviewer.panels as panels
        self.root.bind("<Control-g>", lambda e: panels.open_goto(self))
        self.root.bind("<Control-G>", lambda e: panels.open_goto(self))
        self.root.bind("<Control-p>", lambda e: panels.open_jump_palette(self))
        self.root.bind("<Control-P>", lambda e: panels.open_jump_palette(self))
        self.root.bind("<Control-Shift-L>", lambda e: self._show_pipette_selection_panel())
        self.root.bind("<Control-Shift-l>", lambda e: self._show_pipette_selection_panel())
        self.root.bind("<Control-Shift-T>", lambda e: self._toggle_theme())
        self.root.bind("<Control-Shift-t>", lambda e: self._toggle_theme())
        # Keep Find panel above the main window when focus changes within the app
        try:
            self.root.bind_all("<FocusIn>", self._maybe_lift_search_panel, add=True)
        except tk.TclError:
            pass

    def _maybe_lift_search_panel(self, event=None):
        """Lift the search panel when the app regains focus.

        Guarded to avoid raising above native modal dialogs (e.g., Open File).
        """
        try:
            if self._modal_dialog_open:
                return
            sc = getattr(self, "search", None)
            if sc and getattr(sc, "panel", None) and tk.Toplevel.winfo_exists(sc.panel):
                try:
                    sc.panel.transient(self.root)
                except tk.TclError:
                    pass
                try:
                    sc.panel.lift(self.root)
                except tk.TclError:
                    try:
                        sc.panel.lift()
                    except tk.TclError:
                        pass
        except tk.TclError:
            pass

    # ---------- Zoom ----------
    def _zoom(self, d: int):
        new_size = max(8, min(48, self.base_font_size + d))
        if new_size == self.base_font_size:
            return
        self.base_font_size = new_size
        self.base_font.configure(size=new_size); self.bold_font.configure(size=new_size); self.italic_font.configure(size=new_size)
        self.gutter_font.configure(size=max(8, new_size-1))
        self._schedule_line_number_redraw(); self._save_state()

    def _zoom_reset(self):
        self.base_font_size = DEFAULT_FONT_SIZE
        self.base_font.configure(size=self.base_font_size); self.bold_font.configure(size=self.base_font_size); self.italic_font.configure(size=self.base_font_size)
        self.gutter_font.configure(size=max(8, self.base_font_size-1))
        self._schedule_line_number_redraw(); self._save_state()

    # ---------- Hover helpers ----------
    def _on_text_motion(self, event):
        if getattr(self, "_hover_after", None): self.root.after_cancel(self._hover_after); self._hover_after=None
        self._hover_after = self.root.after(16, lambda: self._update_hover(event))
    def _update_hover(self, event):
        self._hover_after=None
        try: ln = int(float(self.text.index(f"@{event.x},{event.y}")))
        except (tk.TclError, ValueError): ln=None
        if ln != getattr(self, "hover_line", None): self._apply_hover_line(ln)
    def _apply_hover_line(self, ln: int | None):
        self.text.tag_remove("hoverline", "1.0", tk.END); self.hover_line = ln
        if ln and self.hover_enabled: self.text.tag_add("hoverline", f"{ln}.0", f"{ln}.0 lineend")
        self._schedule_line_number_redraw()
    def _clear_hover(self):
        self.hover_line=None; self.text.tag_remove("hoverline", "1.0", tk.END); self._schedule_line_number_redraw()

    # ---------- Gutter redraw throttle ----------
    def _schedule_line_number_redraw(self):
        if getattr(self, "_gutter_pending", False): return
        self._gutter_pending = True; self.root.after(20, self._do_line_number_redraw)
    def _do_line_number_redraw(self):
        self._gutter_pending=False; self._draw_line_numbers()
        # Ensure crisp +/- glyph rendering regardless of font/locale artifacts
        try:
            self._overlay_gutter_glyphs()
        except tk.TclError:
            pass

    # ---------- Scroll sync ----------
    def _on_vertical_scroll(self, *args): self.text.yview(*args); self._schedule_line_number_redraw()
    def _yscroll_wrapper(self, first, last): self.v_scroll.set(first, last); self._schedule_line_number_redraw()

    # ---------- File ops ----------
    def _open_file_dialog(self):
        # Mark modal dialog active to keep tool panels beneath it
        self._modal_dialog_open = True
        try:
            path = filedialog.askopenfilename(filetypes=[("Trace logs", "*.trc *.log *.txt"), ("All files", "*.*")])
        finally:
            self._modal_dialog_open = False
        if path: self.open_path(Path(path))
    def _reload_file(self):
        if self.filepath: self.open_path(self.filepath)
        else:
            messagebox.showinfo(APPLICATION_NAME, "No file loaded. Use File -> Open...")

    def open_path(self, path: Path) -> None:
        """Load *path* without running file or parsing work on the Tk thread."""

        self._cancel_active_load()
        self._load_generation += 1
        generation = self._load_generation
        started_at = perf_counter()
        self._load_session = _LoadSession(generation, path, started_at)
        self._set_status(f"Loading: {path}")
        worker = Thread(
            target=read_document_in_worker,
            args=(path, generation, self._load_queue.put),
            kwargs={"started_at": started_at},
            name=f"hslviewer-load-{generation}",
            daemon=True,
        )
        worker.start()
        self._schedule_load_poll()

    def _cancel_active_load(self) -> None:
        runner = self._load_runner
        self._load_runner = None
        if runner and runner.active:
            try:
                runner.cancel()
            except (tk.TclError, RuntimeError):
                pass
        self._load_session = None

    def _schedule_load_poll(self) -> None:
        if self._load_poll_after is not None:
            return
        self._load_poll_after = self.root.after(5, self._poll_load_queue)

    def _poll_load_queue(self) -> None:
        self._load_poll_after = None
        while True:
            try:
                result = self._load_queue.get_nowait()
            except Empty:
                break
            if result.generation != self._load_generation:
                continue
            if isinstance(result, DocumentRead):
                self._begin_document_render(result)
            elif isinstance(result, DocumentParsed):
                self._accept_parsed_document(result)
            else:
                self._fail_document_load(result.message)
        if self._load_session is not None:
            self._schedule_load_poll()

    def _begin_document_render(self, result: DocumentRead) -> None:
        session = self._current_load_session(result.generation)
        if session is None:
            return
        session.read_result = result
        session.phase = "inserting"
        self.filepath = result.path
        session.state_error = self._load_state()
        self.blocks = []
        self.blocks_by_start = {}
        self._document_lines = result.lines
        self.total_lines = len(result.lines)
        self.summary_prefix_by_line = {}
        self.line_times = None
        self.line_tod_seconds = None
        self.content_epoch += 1
        self._invalidate_document_caches()
        self._apply_loaded_preferences()
        self.text.config(state=tk.NORMAL)
        self.text.delete("1.0", tk.END)
        self.text.config(state=tk.DISABLED)
        self.root.title(f"{APPLICATION_NAME} -- {result.path.name}")
        self._start_load_runner()

    def _accept_parsed_document(self, result: DocumentParsed) -> None:
        session = self._current_load_session(result.generation)
        if session is None:
            return
        session.parsed_result = result

    def _current_load_session(self, generation: int) -> _LoadSession | None:
        session = self._load_session
        if session is None or session.generation != generation:
            return None
        return session

    def _invalidate_document_caches(self) -> None:
        self._clear_search_highlights()
        self.marked_lines.clear()
        self._current_pipette_summary = None
        self._pipette_summary_cache_key = None
        self._pipette_summary_cache_value = None
        self._pipette_summary_cache_valid = False

    def _start_load_runner(self) -> None:
        session = self._load_session
        if session is None or self._load_runner is not None:
            return
        runner = TimeSlicedRunner(
            self.root,
            self._run_load_step,
            self._complete_load_pass,
            self._handle_render_error,
            budget_ms=8.0,
            delay_ms=1,
        )
        self._load_runner = runner
        runner.start()

    def _run_load_step(self) -> bool:
        session = self._load_session
        if session is None:
            return False
        if session.phase == "inserting":
            return self._insert_document_chunk(session)
        if session.phase == "parsing":
            return self._parse_next_line(session)
        if session.phase == "blocks":
            return self._apply_next_block(session)
        if session.phase == "pipetting_prepare":
            return self._prepare_next_pipetting_block(session)
        if session.phase == "pipetting_lines":
            return self._apply_next_pipetting_line(session)
        if session.phase == "pipetting_highlights":
            return self._apply_next_pipetting_highlight(session)
        return False

    def _insert_document_chunk(self, session: _LoadSession) -> bool:
        read_result = session.read_result
        if read_result is None:
            session.phase = "reading"
            return False
        lines = read_result.lines
        chunk, next_cursor = next_line_chunk(lines, session.insert_cursor)
        if chunk:
            if session.insert_cursor:
                chunk = "\n" + chunk
            self.text.config(state=tk.NORMAL)
            self.text.insert(tk.END, chunk)
            self.text.config(state=tk.DISABLED)
        session.insert_cursor = next_cursor
        if session.first_paint_at is None and not session.first_paint_pending:
            session.first_paint_pending = True
            self.root.after_idle(
                lambda generation=session.generation: self._record_first_paint(
                    generation
                )
            )
            if self._load_runner is not None:
                self._load_runner.request_yield()
        if next_cursor < len(lines):
            return True
        if lines:
            self.text.tag_add("marker_space", "1.0", tk.END)
        session.parse_started_at = perf_counter()
        session.incremental_parser = IncrementalLogParser(
            lines, summarize_blocks=False
        )
        session.phase = "parsing"
        return True

    def _record_first_paint(self, generation: int) -> None:
        session = self._current_load_session(generation)
        if session is None or session.first_paint_at is not None:
            return
        session.first_paint_at = perf_counter()

    def _parse_next_line(self, session: _LoadSession) -> bool:
        parser = session.incremental_parser
        if parser is None:
            raise RuntimeError("incremental parser was not initialized")
        if not parser.complete:
            parser.step()
            return True
        parsed = parser.finish()
        completed_at = perf_counter()
        session.parsed_result = DocumentParsed(
            session.generation,
            session.path,
            parsed,
            (),
            session.parse_started_at or completed_at,
            completed_at,
        )
        self._prepare_enrichment(session)
        return True

    def _prepare_enrichment(self, session: _LoadSession) -> None:
        parsed_result = session.parsed_result
        if parsed_result is None:
            session.phase = "waiting_parse"
            return
        parsed = parsed_result.parsed_log
        self.line_times = parsed.time_index.datetimes
        self.line_tod_seconds = parsed.time_index.seconds_since_midnight
        self.blocks = []
        self.blocks_by_start = {}
        self._clear_pipette_tags()
        for rule in CATEGORY_RULES:
            self.text.tag_remove(rule.tag, "1.0", tk.END)
        session.blocks.clear()
        session.block_cursor = 0
        session.phase = "blocks"

    def _apply_next_block(self, session: _LoadSession) -> bool:
        assert session.parsed_result is not None
        parsed_blocks = session.parsed_result.parsed_log.blocks
        if session.block_cursor >= len(parsed_blocks):
            self.blocks = session.blocks
            self.blocks_by_start = {block.start: block for block in self.blocks}
            session.pipetting_prepare_cursor = 0
            session.phase = "pipetting_prepare"
            return True
        parsed = parsed_blocks[session.block_cursor]
        block = Block(parsed.start_line, parsed.end_line, parsed.category)
        block.hidden = block.category in self.hidden_categories
        block.summary_text = parsed.summary
        block.summary_ready = bool(parsed.summary)
        category_tag = self._rule_for(block.category).tag
        self.text.tag_add(
            category_tag,
            f"{block.start}.0",
            f"{block.end}.0 lineend",
        )
        if block.end > block.start:
            if block.hidden:
                self._ensure_block_tag(block)
                self.text.tag_configure(block.tagname, elide=True)
        session.blocks.append(block)
        session.block_cursor += 1
        return True

    def _prepare_next_pipetting_block(self, session: _LoadSession) -> bool:
        assert session.parsed_result is not None
        parsed = session.parsed_result.parsed_log
        blocks = parsed.blocks
        if len(parsed.lines) > 250_000 and not session.pipetting_enrichment_skipped:
            session.pipetting_prepare_cursor = len(blocks)
            session.pipetting_enrichment_skipped = True
            LOGGER.info(
                "pipetting_enrichment_deferred lines=%d threshold=%d",
                len(parsed.lines),
                250_000,
            )
            return True
        if session.pipetting_prepare_cursor >= len(blocks):
            session.pipetting_index = 0
            session.pipetting_line_index = 0
            session.phase = "pipetting_lines"
            return True
        block = blocks[session.pipetting_prepare_cursor]
        session.pipetting_prepare_cursor += 1
        if block.category != "Pipetting":
            return True
        line_count = block.end_line - block.start_line + 1
        if line_count > 2_000:
            LOGGER.warning(
                "pipetting_enrichment_skipped start=%d end=%d lines=%d",
                block.start_line,
                block.end_line,
                line_count,
            )
            return True
        numbered_lines = tuple(
            (line_number, parsed.lines[line_number - 1])
            for line_number in range(block.start_line, block.end_line + 1)
        )
        presentation = build_pipetting_presentation(numbered_lines)
        if presentation is not None:
            session.pipetting.append(presentation)
        return True

    def _apply_next_pipetting_line(self, session: _LoadSession) -> bool:
        presentations = self._pipetting_presentations(session)
        if session.pipetting_index >= len(presentations):
            session.pipetting_index = 0
            session.highlight_index = 0
            session.phase = "pipetting_highlights"
            return True
        presentation = presentations[session.pipetting_index]
        if session.pipetting_line_index >= len(presentation.aligned_lines):
            session.pipetting_index += 1
            session.pipetting_line_index = 0
            return True
        line_number, aligned = presentation.aligned_lines[session.pipetting_line_index]
        session.pipetting_line_index += 1
        original = session.parsed_result.parsed_log.lines[line_number - 1]
        if aligned != original:
            self._replace_pipetting_line(line_number, aligned, presentation.start_line)
        return True

    def _replace_pipetting_line(
        self, line_number: int, line_text: str, block_start: int
    ) -> None:
        block = self.blocks_by_start[block_start]
        self.text.config(state=tk.NORMAL)
        self.text.delete(f"{line_number}.0", f"{line_number}.0 lineend")
        self.text.insert(f"{line_number}.0", line_text)
        self.text.tag_add("marker_space", f"{line_number}.0", f"{line_number}.0 lineend")
        self.text.tag_add(
            self._rule_for("Pipetting").tag,
            f"{line_number}.0",
            f"{line_number}.0 lineend",
        )
        if line_number > block.start and block.tag_applied:
            self.text.tag_add(
                block.tagname,
                f"{line_number}.0",
                f"{line_number}.0 lineend",
            )
        self.text.config(state=tk.DISABLED)

    def _apply_next_pipetting_highlight(self, session: _LoadSession) -> bool:
        presentations = self._pipetting_presentations(session)
        if session.pipetting_index >= len(presentations):
            session.phase = "finishing"
            return False
        presentation = presentations[session.pipetting_index]
        if session.highlight_index >= len(presentation.highlights):
            session.pipetting_index += 1
            session.highlight_index = 0
            return True
        span = presentation.highlights[session.highlight_index]
        session.highlight_index += 1
        tags = {
            "labware": "pipette_lab",
            "source": "pipette_src",
            "destination": "pipette_dst",
            "volume": "pipette_volume",
        }
        self.text.tag_add(
            tags[span.kind],
            f"{span.line}.0+{span.start}c",
            f"{span.line}.0+{span.end}c",
        )
        return True

    def _pipetting_presentations(
        self,
        session: _LoadSession,
    ) -> Sequence[PipettingBlockPresentation]:
        return session.pipetting

    def _complete_load_pass(self, stats: SliceStats) -> None:
        session = self._load_session
        self._load_runner = None
        if session is None:
            return
        session.chunk_count += stats.chunk_count
        session.max_chunk_ms = max(session.max_chunk_ms, stats.max_chunk_ms)
        if session.phase == "finishing":
            self._finish_document_load(session)

    def _handle_render_error(self, error: Exception, stats: SliceStats) -> None:
        session = self._load_session
        self._load_runner = None
        if session is not None:
            session.chunk_count += stats.chunk_count
            session.max_chunk_ms = max(session.max_chunk_ms, stats.max_chunk_ms)
        self._fail_document_load(f"Unable to render log: {error}")

    def _fail_document_load(self, message: str) -> None:
        self._load_runner = None
        self._load_session = None
        try:
            self.text.config(state=tk.DISABLED)
        except tk.TclError:
            pass
        self._set_status(message)
        messagebox.showerror(APPLICATION_NAME, message)

    def _finish_document_load(self, session: _LoadSession) -> None:
        if self._current_load_session(session.generation) is None:
            return
        self._update_overall_metrics_label()
        if self.focus_category:
            self._apply_focus_dim()
        self._draw_line_numbers()
        if self.outline_visible:
            import hslviewer.panels as panels

            panels.refresh_outline(self)
        save_error = None if session.state_error else self._save_state()
        completed_at = perf_counter()
        metrics = self._build_load_metrics(session, completed_at)
        self.last_load_metrics = metrics
        status = self._completed_load_status(session, metrics, save_error)
        self._set_status(status)
        LOGGER.info("document_load_complete %s", metrics.as_dict())
        self._load_session = None

    @staticmethod
    def _build_load_metrics(
        session: _LoadSession, completed_at: float
    ) -> LoadMetrics:
        assert session.read_result is not None
        assert session.parsed_result is not None
        first_paint_at = session.first_paint_at or completed_at
        return LoadMetrics(
            path=str(session.path),
            outcome="success",
            byte_size=session.read_result.byte_size,
            line_count=len(session.read_result.lines),
            read_ms=(session.read_result.completed_at - session.started_at) * 1000.0,
            parse_ms=(
                session.parsed_result.completed_at - session.parsed_result.started_at
            )
            * 1000.0,
            first_paint_ms=(first_paint_at - session.started_at) * 1000.0,
            total_ms=(completed_at - session.started_at) * 1000.0,
            chunk_count=session.chunk_count,
            max_chunk_ms=session.max_chunk_ms,
        )

    @staticmethod
    def _completed_load_status(
        session: _LoadSession,
        metrics: LoadMetrics,
        save_error: str | None,
    ) -> str:
        status = (
            f"Loaded: {session.path} ({metrics.line_count} lines) | "
            f"first paint {metrics.first_paint_ms:.0f} ms; ready {metrics.total_ms:.0f} ms"
        )
        if session.state_error:
            status += (
                f" | {session.state_error}; existing settings were not overwritten"
            )
        if save_error:
            status += f" | {save_error}"
        if session.pipetting_enrichment_skipped:
            status += " | pipetting detail deferred for large file"
        return status

    def _set_status(self, s: str): self.status.config(text=s)

    def _document_actions_ready(self) -> bool:
        if self._load_session is None:
            return True
        self._set_status("The document is still loading; try again when it is ready")
        return False

    # ---------- Highlight + Blocks + Summaries ----------
    def _rule_for(self, name: str):
        for r in CATEGORY_RULES:
            if r.name == name: return r
        return CATEGORY_RULES[-1]

    # ---------- Inline summary helpers ----------
    def _apply_summary_inline(self, blk: Block):
        self._ensure_block_summary(blk)
        if not blk.summary_text or getattr(blk, "summary_inserted", False): return
        self.text.config(state=tk.NORMAL)
        display = "  "+blk.summary_text+"  "; idx0=f"{blk.start}.0"; self.text.insert(idx0, display)
        if self.colorize_summaries:
            self.text.tag_add("summary_text", idx0, f"{idx0}+{len(display)}c")
            self.text.tag_add("summary_cat_"+re.sub(r"[^a-zA-Z0-9_]+","_", blk.category), idx0, f"{idx0}+{len(display)}c")
        else:
            self.text.tag_add("summary_text", idx0, f"{idx0}+{len(display)}c")
        px = self.gutter_font.measure(display); indent_tag = f"indent_{blk.start}_{blk.end}"
        self.text.tag_configure(indent_tag, lmargin1=px, lmargin2=px); self.text.tag_add(indent_tag, f"{idx0}+{len(display)}c", f"{blk.start}.0 lineend")
        self.text.config(state=tk.DISABLED); blk.summary_inserted=True; blk.summary_chars=len(display); blk.indent_tag=indent_tag; self.summary_prefix_by_line[blk.start]=blk.summary_chars; self.content_epoch+=1

    def _remove_summary_inline(self, blk: Block):
        if not getattr(blk, "summary_inserted", False): return
        self.text.config(state=tk.NORMAL); idx0=f"{blk.start}.0"; self.text.delete(idx0, f"{idx0}+{blk.summary_chars}c")
        if getattr(blk, "indent_tag", None):
            try: self.text.tag_remove(blk.indent_tag, f"{blk.start}.0", f"{blk.start}.0 lineend"); self.text.tag_delete(blk.indent_tag)
            except tk.TclError: pass
            blk.indent_tag=None
        self.text.config(state=tk.DISABLED); blk.summary_inserted=False; self.summary_prefix_by_line.pop(blk.start, None); blk.summary_chars=0; self.content_epoch+=1

    def _ensure_block_summary(self, block: Block) -> None:
        if block.summary_ready:
            return
        block.summary_ready = True
        line_count = block.end - block.start + 1
        if block.category == "USER Trace":
            return
        if line_count > 2_000:
            block.summary_text = f"{block.category} activity ({line_count:,} lines)"
            return
        block.summary_text = summarize_block(
            self._document_lines[block.start - 1 : block.end],
            block.category,
        )

    # ---------- Collapse/Expand ----------
    def _ensure_block_tag(self, block: Block) -> None:
        if block.tag_applied or block.end <= block.start:
            return
        self.text.tag_add(
            block.tagname,
            f"{block.start + 1}.0",
            f"{block.end}.0 lineend",
        )
        block.tag_applied = True

    def _toggle_block(self, blk: Block):
        if not self._document_actions_ready(): return
        if blk.end < blk.start + 1: return
        self._ensure_block_tag(blk)
        blk.collapsed = not blk.collapsed; self.text.tag_configure(blk.tagname, elide=blk.collapsed or blk.hidden)
        if blk.collapsed and not blk.hidden: self._apply_summary_inline(blk)
        else: self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _collapse_all(self):
        if not self._document_actions_ready(): return
        for blk in self.blocks:
            if blk.end >= blk.start + 1 and not blk.collapsed:
                self._ensure_block_tag(blk)
                blk.collapsed=True; self.text.tag_configure(blk.tagname, elide=True)
                if not blk.hidden: self._apply_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _expand_all(self):
        if not self._document_actions_ready(): return
        for blk in self.blocks:
            if blk.end >= blk.start + 1 and blk.collapsed:
                blk.collapsed=False; self.text.tag_configure(blk.tagname, elide=blk.hidden); self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _collapse_category(self, name:str):
        if not self._document_actions_ready(): return
        for blk in self.blocks:
            if blk.category==name and blk.end >= blk.start + 1 and not blk.collapsed:
                self._ensure_block_tag(blk)
                blk.collapsed=True; self.text.tag_configure(blk.tagname, elide=True)
                if not blk.hidden: self._apply_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _expand_category(self, name:str):
        if not self._document_actions_ready(): return
        for blk in self.blocks:
            if blk.category==name and blk.end >= blk.start + 1 and blk.collapsed:
                blk.collapsed=False; self.text.tag_configure(blk.tagname, elide=blk.hidden); self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _hide_category(self, name:str):
        if not self._document_actions_ready(): return
        self.hidden_categories.add(name)
        for blk in self.blocks:
            if blk.category==name:
                self._ensure_block_tag(blk)
                blk.hidden=True; self.text.tag_configure(blk.tagname, elide=True); self._remove_summary_inline(blk)
        self.content_epoch += 1
        self._schedule_line_number_redraw(); self._save_state()
    def _show_category(self, name:str):
        if not self._document_actions_ready(): return
        if name in self.hidden_categories: self.hidden_categories.remove(name)
        for blk in self.blocks:
            if blk.category==name:
                blk.hidden=False; self.text.tag_configure(blk.tagname, elide=blk.collapsed)
                if blk.collapsed: self._apply_summary_inline(blk)
        self.content_epoch += 1
        self._schedule_line_number_redraw(); self._save_state()

    # ---------- Search glue ----------
    def _open_search(self):
        try:
            if self.search: self.search.open_panel()
        except tk.TclError: pass
    def _commit_search_from_panel(self):
        try:
            if self.search: self.search.commit_from_panel()
        except tk.TclError: pass
    def _clear_search_highlights(self):
        try:
            if self.search: self.search.clear_highlights()
        except tk.TclError: pass
    def _find_all(self, mark=False):
        try:
            if self.search: self.search.find_all(mark=mark)
        except tk.TclError: pass
    def _find_next(self):
        try:
            if self.search: self.search.find_next()
        except tk.TclError: pass
    def _find_prev(self):
        try:
            if self.search: self.search.find_prev()
        except tk.TclError: pass

    # ---------- Line numbers + gutter ----------
    def _draw_line_numbers(self):
        if not self.text.winfo_ismapped(): return
        c = self.gutter; c.delete("all"); c.configure(bg=self.palette["gutter_bg"])
        h = c.winfo_height(); c.create_line(self.gutter_width-1, 0, self.gutter_width-1, h, fill=self.palette["border"])
        first_index = self.text.index("@0,0"); last_index = self.text.index(f"@0,{self.text.winfo_height()}")
        try: first_line = int(first_index.split(".")[0]); last_line = int(last_index.split(".")[0]) + 1
        except ValueError: return
        collapsed_starts = {blk.start: blk.end for blk in self.blocks if blk.collapsed and blk.end >= blk.start + 1}
        collapsed_ranges = [(blk.start, blk.end) for blk in self.blocks if blk.collapsed and blk.end >= blk.start + 1]
        def in_collapsed_range(ln):
            for a,b in collapsed_ranges:
                if a < ln <= b: return True
            return False
        self.gutter_hit_zones = []; num_x = self.gutter_width - 8; btn_x0=6; btn_x1=22
        for ln in range(first_line, last_line+1):
            if in_collapsed_range(ln):
                continue
            dline = self.text.dlineinfo(f"{ln}.0")
            if not dline:
                continue
            y = dline[1]
            label_num = collapsed_starts.get(ln, ln)
            c.create_text(num_x, y, anchor="ne", text=str(label_num), fill=self.palette["gutter_fg"], font=self.gutter_font)
            blk = self.blocks_by_start.get(ln)
            if blk:
                if self.hover_line == ln:
                    y0 = y + 2
                    y1 = y + 14
                    c.create_rectangle(btn_x0, y0, btn_x1, y1, outline=self.palette["border"], fill=self.palette["gutter_bg"])
                    c.create_text((btn_x0+btn_x1)//2, (y0+y1)//2-1, text=("+" if blk.collapsed else "-"), fill=self.palette["fg"], font=("Segoe UI",10,"bold"))
                    self.gutter_hit_zones.append((y0-2, y1+2, blk))
                if blk.collapsed and self.show_collapsed_stripes:
                    d = self.text.dlineinfo(f"{ln}.0")
                    h_line = d[3] if d else 16
                    y0s = y + 2
                    y1s = y + h_line
                    rule = self._rule_for(blk.category)
                    c.create_rectangle(self.gutter_width-3, y0s, self.gutter_width-1, y1s, outline="", fill=self._category_color(rule))

    def _on_gutter_click(self, event):
        if not self._document_actions_ready(): return
        if not hasattr(self, "gutter_hit_zones"): return
        y = event.y
        for y0,y1,blk in self.gutter_hit_zones:
            if y0 <= y <= y1: self._toggle_block(blk); return

    def _overlay_gutter_glyphs(self):
        """Overlay clean '+' or '-' glyph for the hovered block row in the gutter."""
        if not self.text.winfo_ismapped():
            return
        c = self.gutter
        try:
            first_index = self.text.index("@0,0"); last_index = self.text.index(f"@0,{self.text.winfo_height()}")
            first_line = int(first_index.split(".")[0]); last_line = int(last_index.split(".")[0]) + 1
        except ValueError:
            return
        btn_x0=6; btn_x1=22
        for ln in range(first_line, last_line+1):
            if self.hover_line != ln:
                continue
            dline = self.text.dlineinfo(f"{ln}.0")
            if not dline:
                continue
            blk = self.blocks_by_start.get(ln)
            if not blk:
                continue
            y = dline[1]
            y0 = y + 2; y1 = y + 14
            glyph = "+" if blk.collapsed else "-"
            c.create_text((btn_x0+btn_x1)//2, (y0+y1)//2-1, text=glyph, fill=self.palette["fg"], font=("Segoe UI",10,"bold"))

    # ---------- View toggles ----------
    def _toggle_theme(self) -> None:
        next_theme = "light" if self.theme_name == "dark" else "dark"
        self._apply_theme(next_theme)
        try:
            save_theme(next_theme)
        except PreferenceError as exc:
            self._set_status(f"Appearance: {next_theme} mode | {exc}")
            return
        self._set_status(f"Appearance: {next_theme} mode")

    def _set_focus_category(self, name: str | None):
        self.focus_category = None if self.focus_category == name else name
        self._apply_focus_dim(); self._save_state()
    def _apply_focus_dim(self):
        try:
            self.text.tag_remove("dim_all", "1.0", tk.END)
        except tk.TclError:
            pass
        if not self.focus_category:
            self._set_status("Focus: off")
            return
        # Dim all text first, then raise the focused category tag
        self.text.tag_add("dim_all", "1.0", tk.END)
        self.text.tag_raise(self._rule_for(self.focus_category).tag)
        self._raise_interaction_tags()
        # Optionally restrict summary colors to the focused category only
        if self.colorize_summaries and self.focus_summary_colors_exclusive:
            for blk in self.blocks:
                if not getattr(blk, "summary_inserted", False) or blk.summary_chars <= 0:
                    continue
                idx0 = f"{blk.start}.0"; idx1 = f"{idx0}+{blk.summary_chars}c"
                ctag = "summary_cat_" + re.sub(r"[^a-zA-Z0-9_]+", "_", blk.category)
                try:
                    if blk.category == self.focus_category:
                        self.text.tag_add(ctag, idx0, idx1)
                    else:
                        self.text.tag_remove(ctag, idx0, idx1)
                except tk.TclError:
                    pass
        self._set_status(f"Focus: {self.focus_category}")
    def _toggle_focus_summary_colors(self):
        self.focus_summary_colors_exclusive = not self.focus_summary_colors_exclusive; self._apply_focus_dim(); self._save_state()
    def _toggle_compact(self):
        self.compact_lines = not self.compact_lines; spacing1 = 0 if self.compact_lines else 2; spacing3 = 1 if self.compact_lines else 2
        self.text.configure(spacing1=spacing1, spacing3=spacing3); self._schedule_line_number_redraw(); self._save_state()
    def _toggle_hover_highlight(self):
        self.hover_enabled = not self.hover_enabled
        if not self.hover_enabled: self._clear_hover()
        self._save_state()
    def _toggle_color_summaries(self):
        self.colorize_summaries = not self.colorize_summaries
        for blk in self.blocks:
            if blk.collapsed and blk.summary_inserted and blk.summary_chars > 0:
                idx0=f"{blk.start}.0"; idx1=f"{idx0}+{blk.summary_chars}c"; ctag = "summary_cat_"+re.sub(r"[^a-zA-Z0-9_]+","_", blk.category)
                if self.colorize_summaries: self.text.tag_add(ctag, idx0, idx1)
                else: self.text.tag_remove(ctag, idx0, idx1)
        self._apply_focus_dim(); self._save_state()
    def _toggle_collapsed_stripes(self):
        self.show_collapsed_stripes = not self.show_collapsed_stripes; self._schedule_line_number_redraw(); self._save_state()

    # ---------- Panels glue ----------
    def _open_goto(self):
        import hslviewer.panels as panels
        return panels.open_goto(self)
    def _open_jump_palette(self):
        import hslviewer.panels as panels
        return panels.open_jump_palette(self)

    # ---------- Selection time span ----------
    def _on_selection_event(self, event=None):
        # If no selection, hide the selection readout
        try:
            if not self.text.tag_ranges("sel"):
                if getattr(self, "_sel_after", None):
                    try:
                        self.root.after_cancel(self._sel_after)
                    except tk.TclError:
                        pass
                    self._sel_after = None
                self._set_status("")
                self._current_pipette_summary = None
                return
        except tk.TclError:
            pass
        # throttle updates during drag/keyboard selection
        try:
            if getattr(self, "_sel_after", None):
                self.root.after_cancel(self._sel_after)
        except tk.TclError:
            pass
        self._sel_after = self.root.after(50, self._update_selection_time_span)

    def _format_tod_label(self, seconds: float) -> str:
        try:
            return format_time_of_day(seconds)
        except (TypeError, ValueError, OverflowError):
            return ""

    def _format_duration(self, seconds: float) -> str:
        try:
            sign = "-" if seconds < 0 else ""
            s = abs(seconds)
            h = int(s // 3600)
            m = int((s % 3600) // 60)
            rem = s - (h * 3600 + m * 60)
            seconds_text = f"{rem:.6f}".rstrip("0").rstrip(".")
            if h > 0:
                return f"{sign}{h}h {m}m {seconds_text}s"
            if m > 0:
                return f"{sign}{m}m {seconds_text}s"
            return f"{sign}{seconds_text}s"
        except (TypeError, ValueError, OverflowError):
            try:
                return f"{int(seconds)}s"
            except (TypeError, ValueError, OverflowError):
                return "0s"

    # ---------- Timing helpers and overrides ----------
    def _get_time_bounds(self, start_line: int, end_line: int):
        first_dt = last_dt = None
        first_tod = last_tod = None
        ltimes = self.line_times
        ltod = self.line_tod_seconds
        try:
            if ltimes is not None:
                first_dt, last_dt = self._indexed_bounds(
                    ltimes, start_line, end_line
                )
            if first_dt is None and ltod is not None:
                first_tod, last_tod = self._indexed_bounds(
                    ltod, start_line, end_line
                )
            if ltimes is None and ltod is None:
                import re as _re, datetime as _dt
                dt_pat = _re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?")
                tod_pat = _re.compile(r"\b(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?\b")
                text = self.text.get(f"{start_line}.0", f"{end_line}.0 lineend")
                dts = list(dt_pat.finditer(text))
                if dts:
                    m0, m1 = dts[0], dts[-1]
                    us0 = int(((m0.group(5) or "0").ljust(6, "0"))[:6])
                    us1 = int(((m1.group(5) or "0").ljust(6, "0"))[:6])
                    y0 = int(m0.group(1)[0:4]); mo0 = int(m0.group(1)[5:7]); d0 = int(m0.group(1)[8:10])
                    y1 = int(m1.group(1)[0:4]); mo1 = int(m1.group(1)[5:7]); d1 = int(m1.group(1)[8:10])
                    first_dt = _dt.datetime(y0, mo0, d0, int(m0.group(2)), int(m0.group(3)), int(m0.group(4)), us0)
                    last_dt = _dt.datetime(y1, mo1, d1, int(m1.group(2)), int(m1.group(3)), int(m1.group(4)), us1)
                else:
                    tods = list(tod_pat.finditer(text))
                    if tods:
                        m0, m1 = tods[0], tods[-1]
                        us0 = int(((m0.group(4) or "0").ljust(6, "0"))[:6])
                        us1 = int(((m1.group(4) or "0").ljust(6, "0"))[:6])
                        first_tod = int(m0.group(1)) * 3600 + int(m0.group(2)) * 60 + int(m0.group(3)) + us0 / 1e6
                        last_tod = int(m1.group(1)) * 3600 + int(m1.group(2)) * 60 + int(m1.group(3)) + us1 / 1e6
        except (tk.TclError, TypeError, ValueError, OverflowError):
            pass
        return first_dt, last_dt, first_tod, last_tod

    @staticmethod
    def _indexed_bounds(
        values: Sequence, start_line: int, end_line: int
    ) -> tuple[object | None, object | None]:
        upper = min(end_line, len(values) - 1)
        lower = max(1, start_line)
        first = next(
            (values[index] for index in range(lower, upper + 1) if values[index] is not None),
            None,
        )
        last = next(
            (values[index] for index in range(upper, lower - 1, -1) if values[index] is not None),
            None,
        )
        return first, last

    def _span_seconds_from_bounds(self, first_dt, last_dt, first_tod, last_tod) -> float | None:
        try:
            if first_dt is not None and last_dt is not None:
                return max(0.0, (last_dt - first_dt).total_seconds())
            if first_tod is not None and last_tod is not None:
                span = last_tod - first_tod
                if span < 0:
                    span += 24 * 3600
                return span
        except (TypeError, ValueError, OverflowError):
            return None
        return None

    def _sum_error_block_durations(self, start_line: int | None = None, end_line: int | None = None) -> float:
        total = 0.0
        for blk in self.blocks:
            if blk.category != "Critical":
                continue
            if start_line is not None and end_line is not None:
                if blk.end < start_line or blk.start > end_line:
                    continue
            fdt, ldt, ft, lt = self._get_time_bounds(blk.start, blk.end)
            span = self._span_seconds_from_bounds(fdt, ldt, ft, lt)
            if span is not None:
                total += span
        return total

    # Override selection updater to include error exclusion metric
    def _update_selection_time_span(self):
        self._sel_after = None
        bounds = self._selection_line_bounds()
        if not bounds:
            return
        start_line, end_line = bounds
        lines_count = end_line - start_line + 1

        time_info = self._selection_time_info(start_line, end_line)
        pipette_info = self._selection_pipetting_summary(start_line, end_line)

        status_parts: list[str] = []
        if time_info:
            pretty = self._format_duration(time_info["span"])
            pretty_wo = self._format_duration(time_info["span_wo_err"])
            if time_info["label_from"] and time_info["label_to"]:
                time_part = (
                    f"Selection span: {pretty} (-errors -> {pretty_wo}) "
                    f"[{time_info['label_from']} -> {time_info['label_to']}] "
                    f"lines {start_line}-{end_line} ({lines_count})"
                )
            else:
                time_part = (
                    f"Selection span: {pretty} (-errors -> {pretty_wo}) "
                    f"lines {start_line}-{end_line} ({lines_count})"
                )
            status_parts.append(time_part)
        elif lines_count > 0:
            status_parts.append(f"Selection lines {start_line}-{end_line} ({lines_count})")

        if pipette_info:
            status_parts.append(pipette_info)

        if status_parts:
            self._set_status(" | ".join(status_parts))
        else:
            self._set_status("")

    def _selection_line_bounds(self) -> tuple[int, int] | None:
        try:
            idx_first = self.text.index("sel.first")
            idx_last = self.text.index("sel.last")
        except tk.TclError:
            return None
        try:
            start_line = int(float(idx_first))
            end_line = int(float(idx_last))
        except ValueError:
            return None
        if end_line < start_line:
            start_line, end_line = end_line, start_line
        return start_line, end_line

    def _selection_time_info(self, start_line: int, end_line: int) -> dict[str, float | str | None] | None:
        fdt, ldt, ft, lt = self._get_time_bounds(start_line, end_line)
        span_s = self._span_seconds_from_bounds(fdt, ldt, ft, lt)
        if span_s is None:
            return None
        err_s = self._sum_error_block_durations(start_line, end_line)
        label_from: str | None = None
        label_to: str | None = None
        if fdt is not None and ldt is not None:
            first_seconds = (
                fdt.hour * 3600 + fdt.minute * 60 + fdt.second + fdt.microsecond / 1e6
            )
            last_seconds = (
                ldt.hour * 3600 + ldt.minute * 60 + ldt.second + ldt.microsecond / 1e6
            )
            label_from = format_time_of_day(first_seconds)
            label_to = format_time_of_day(last_seconds)
        elif ft is not None and lt is not None:
            label_from = self._format_tod_label(ft)
            label_to = self._format_tod_label(lt)
        return {
            "span": span_s,
            "span_wo_err": max(0.0, span_s - err_s),
            "label_from": label_from,
            "label_to": label_to,
        }

    def _selection_pipetting_summary(self, start_line: int, end_line: int) -> str | None:
        summary = self._pipetting_summary_for_range(start_line, end_line)
        self._current_pipette_summary = summary
        if not summary:
            return None
        return self._format_pipette_summary(summary)

    def _pipetting_summary_for_range(self, start_line: int, end_line: int) -> PipettingSelectionSummary | None:
        cache_key = (self.content_epoch, start_line, end_line)
        if self._pipette_summary_cache_valid and self._pipette_summary_cache_key == cache_key:
            return self._pipette_summary_cache_value
        lines = self._gather_text_lines(start_line, end_line)
        if not lines:
            self._pipette_summary_cache_key = cache_key
            self._pipette_summary_cache_value = None
            self._pipette_summary_cache_valid = True
            return None
        summary = analyze_pipetting_selection(lines)
        if summary and not summary.aspirate and not summary.dispense:
            summary = None
        self._pipette_summary_cache_key = cache_key
        self._pipette_summary_cache_value = summary
        self._pipette_summary_cache_valid = True
        return summary

    def _gather_text_lines(self, start_line: int, end_line: int) -> list[tuple[int, str]]:
        """Return contiguous (line_no, text) pairs with minimal Tk round-trips."""
        if start_line > end_line:
            return []
        expected = end_line - start_line + 1
        if expected <= 0:
            return []
        widget = self.text
        start_index = f"{start_line}.0"
        end_index = f"{end_line}.0 lineend +1c"
        try:
            block = widget.get(start_index, end_index)
        except tk.TclError:
            return []
        if not block and expected == 1:
            try:
                block_lines = [widget.get(start_index, f"{start_line}.0 lineend")]
            except tk.TclError:
                return []
        else:
            block_lines = block.split("\n")
            if len(block_lines) < expected:
                missing_start = start_line + len(block_lines)
                for line_no in range(missing_start, end_line + 1):
                    try:
                        block_lines.append(widget.get(f"{line_no}.0", f"{line_no}.0 lineend"))
                    except tk.TclError:
                        break
            if len(block_lines) > expected:
                block_lines = block_lines[:expected]
        return [(start_line + offset, text) for offset, text in enumerate(block_lines[:expected])]

    def _clear_pipette_tags(self) -> None:
        for tag in ("pipette_lab", "pipette_src", "pipette_dst", "pipette_volume"):
            self.text.tag_remove(tag, "1.0", tk.END)

    def _format_pipette_summary(self, summary: PipettingSelectionSummary) -> str:
        parts: list[str] = []
        if summary.aspirate:
            parts.append(self._format_sequence_summary("aspirate", summary.aspirate))
        if summary.dispense:
            parts.append(self._format_sequence_summary("dispense", summary.dispense))
        return "Pipetting: " + "; ".join(parts)

    def _format_sequence_summary(self, kind: str, stats: SequenceStats) -> str:
        count = len(stats.events)
        verb = "aspirate" if kind == "aspirate" else "dispense"
        preposition = "from" if kind == "aspirate" else "to"
        fragments = [f"{verb}x{count}"]
        lab_desc = self._format_labware_list(stats.labware)
        if count <= 1:
            details: list[str] = ['single step']
            if lab_desc:
                details.append(f"{preposition} {lab_desc}")
            fragments.append("(" + '; '.join(details) + ")")
            return " ".join(fragments)
        if lab_desc:
            fragments.append(f"{preposition} {lab_desc}")
        inc = self._format_increment_suffix(stats)
        if inc:
            fragments.append(inc)
        return " ".join(fragments)

    @staticmethod
    def _format_labware_list(labware: tuple[str, ...]) -> str | None:
        if not labware:
            return None
        if len(labware) <= 2:
            return ", ".join(labware)
        return ", ".join(labware[:2]) + f" +{len(labware) - 2} more"

    def _format_increment_suffix(self, stats: SequenceStats) -> str | None:
        per_channel = stats.increments_by_channel
        if not per_channel:
            return "positions missing"
        good = sorted(ch for ch, ok in per_channel.items() if ok)
        bad = sorted(ch for ch, ok in per_channel.items() if not ok)
        if bad:
            good_label = self._compress_channels(good)
            bad_label = self._compress_channels(bad)
            if good_label:
                return f"inc mixed (ok {good_label}; stalled {bad_label})"
            return f"inc stalled ({bad_label})"
        good_label = self._compress_channels(good)
        if good_label:
            return f"inc OK ({good_label})"
        return "inc OK"

    @staticmethod
    def _compress_channels(channels: list[int]) -> str:
        if not channels:
            return ""
        channels = sorted(channels)
        ranges: list[tuple[int, int]] = []
        start = prev = channels[0]
        for ch in channels[1:]:
            if ch == prev + 1:
                prev = ch
                continue
            ranges.append((start, prev))
            start = prev = ch
        ranges.append((start, prev))
        labels = []
        for a, b in ranges:
            if a == b:
                labels.append(f"ch{a}")
            else:
                labels.append(f"ch{a}-{b}")
        return ", ".join(labels)

    def _show_pipette_selection_panel(self, event=None):
        bounds = self._selection_line_bounds()
        if not bounds:
            self._set_status("Select pipetting steps to inspect")
            return
        start_line, end_line = bounds
        info = self._selection_pipetting_summary(start_line, end_line)
        summary = getattr(self, "_current_pipette_summary", None)
        if not summary:
            self._set_status("Selection has no pipetting steps")
            self._close_pipette_panel()
            return
        message = info or self._format_pipette_summary(summary)
        self._close_pipette_panel()
        panel = tk.Toplevel(self.root)
        panel.title("Pipetting Selection")
        panel.configure(bg=self.palette["panel"])
        apply_window_titlebar(panel, self.theme_name == "dark")
        panel.resizable(True, True)
        panel.transient(self.root)
        self._pipette_panel = panel

        ttk.Label(panel, text=f"Lines {start_line}-{end_line}", anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        ttk.Label(panel, text=message, anchor="w", wraplength=620, justify="left").pack(fill="x", padx=12, pady=(0, 8))

        container = ttk.Frame(panel)
        container.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        container.rowconfigure(0, weight=1)

        column = 0
        tables: list[dict] = []
        aspirate_info = self._add_pipette_table(container, "Aspirate", summary.aspirate, column)
        if aspirate_info:
            tables.append(aspirate_info)
            container.columnconfigure(column, weight=1)
            column += 1
        dispense_info = self._add_pipette_table(container, "Dispense", summary.dispense, column)
        if dispense_info:
            tables.append(dispense_info)
            container.columnconfigure(column, weight=1)
            column += 1

        if not tables:
            ttk.Label(container, text="No pipetting steps detected in selection.", anchor="w").grid(row=0, column=0, sticky="w")
        else:
            self._configure_pipette_table_sync(tables)

        panel.bind("<Escape>", self._close_pipette_panel)
        panel.protocol("WM_DELETE_WINDOW", self._close_pipette_panel)
        try:
            panel.focus_set()
        except tk.TclError:
            pass

    def _close_pipette_panel(self, event=None):
        panel = getattr(self, "_pipette_panel", None)
        if panel and panel.winfo_exists():
            try:
                panel.destroy()
            except tk.TclError:
                pass
        self._pipette_panel = None
        self._pipette_table_infos = []
        self._pipette_syncing = False
        self._pipette_selection_syncing = None
        def _focus_text() -> None:
            try:
                self.text.focus_set()
            except tk.TclError:
                pass
        _focus_text()
        self.root.after_idle(_focus_text)
        if event is not None:
            return "break"

    def _add_pipette_table(self, parent: ttk.Frame, title: str, stats: SequenceStats | None, column: int) -> dict | None:
        if not stats:
            return None
        frame = ttk.Frame(parent)
        pad_left = 0 if column == 0 else 12
        frame.grid(row=0, column=column, sticky="nsew", padx=(pad_left, 0))
        ttk.Label(frame, text=f"{title} ({len(stats.events)})", anchor="w").pack(fill="x", pady=(0, 4))

        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True)

        columns = ("step", "line", "channel", "labware", "position", "volume")
        style_name_seed = f"PipetteTree{column}"
        tree_style = f"{style_name_seed}.Treeview"
        header_style = f"{tree_style}.Heading"
        tree = ttk.Treeview(
            table,
            columns=columns,
            show="headings",
            height=14,
            selectmode="browse",
            style=tree_style,
        )
        self._configure_pipette_tree_theme(tree, tree_style, header_style)
        headings = {
            "step": "Step",
            "line": "Line",
            "channel": "Channel",
            "labware": "Labware",
            "position": "Position",
            "volume": "Volume",
        }
        for col, heading in headings.items():
            tree.heading(col, text=heading)
        tree.column("step", width=60, anchor="center", stretch=False)
        tree.column("line", width=70, anchor="center", stretch=False)
        tree.column("channel", width=80, anchor="center", stretch=False)
        tree.column("labware", width=220, anchor="w")
        tree.column("position", width=130, anchor="w", stretch=False)
        tree.column("volume", width=110, anchor="e", stretch=False)

        yscroll = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(table, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)

        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)

        rows: list[str] = []
        row_meta: dict[str, tuple[int, int, int]] = {}
        channel_items: dict[int, list[str]] = {}
        row_index = 0
        for step_index, event in enumerate(stats.events, start=1):
            for channel in event.channels:
                tag = "even" if row_index % 2 == 0 else "odd"
                item = tree.insert(
                    "",
                    "end",
                    values=(
                        step_index,
                        event.line,
                        channel.channel,
                        channel.labware or "",
                        channel.position or "",
                        self._format_volume(channel.volume_ul),
                    ),
                    tags=(tag,),
                )
                rows.append(item)
                occurrences = channel_items.setdefault(channel.channel, [])
                occurrence_index = len(occurrences)
                occurrences.append(item)
                row_meta[item] = (row_index, channel.channel, occurrence_index)
                row_index += 1
        return {
            "tree": tree,
            "tree_style": tree_style,
            "header_style": header_style,
            "yscroll": yscroll,
            "xscroll": xscroll,
            "rows": rows,
            "row_meta": row_meta,
            "channel_items": channel_items,
        }

    def _configure_pipette_tree_theme(
        self,
        tree: ttk.Treeview,
        tree_style: str,
        header_style: str,
    ) -> None:
        """Apply the active palette to one pipetting table."""

        palette = self.palette
        style = ttk.Style(self.root)
        style.configure(
            tree_style,
            background=palette["tree_bg"],
            foreground=palette["tree_fg"],
            fieldbackground=palette["tree_bg"],
            relief="flat",
            rowheight=22,
        )
        style.map(
            tree_style,
            background=[
                ("selected", palette["tree_sel_bg"]),
                ("!selected", palette["tree_bg"]),
            ],
            foreground=[
                ("selected", palette["tree_sel_fg"]),
                ("!selected", palette["tree_fg"]),
            ],
        )
        style.configure(
            header_style,
            background=palette["tree_hdr_bg"],
            foreground=palette["tree_hdr_fg"],
            relief="flat",
            borderwidth=0,
        )
        style.map(
            header_style,
            background=[
                ("active", palette["border_soft"]),
                ("!disabled", palette["tree_hdr_bg"]),
            ],
            foreground=[
                ("disabled", palette["muted"]),
                ("!disabled", palette["tree_hdr_fg"]),
            ],
        )
        tree.tag_configure(
            "odd",
            background=palette["pipette_row_odd"],
            foreground=palette["tree_fg"],
        )
        tree.tag_configure(
            "even",
            background=palette["pipette_row_even"],
            foreground=palette["tree_fg"],
        )

    def _retheme_pipette_tables(self) -> None:
        """Update any open selection tables after an appearance change."""

        for info in getattr(self, "_pipette_table_infos", ()):
            tree = info.get("tree")
            if not tree:
                continue
            try:
                self._configure_pipette_tree_theme(
                    tree,
                    info["tree_style"],
                    info["header_style"],
                )
            except (KeyError, tk.TclError):
                continue

    def _configure_pipette_table_sync(self, tables: list[dict]) -> None:
        self._pipette_table_infos = tables
        self._pipette_selection_syncing = None
        if len(tables) < 2:
            return
        info_a, info_b = tables[0], tables[1]
        tree_a, tree_b = info_a["tree"], info_b["tree"]
        scroll_a, scroll_b = info_a["yscroll"], info_b["yscroll"]

        def make_yscroll(this_info: dict, other_info: dict):
            tree = this_info["tree"]
            scroll = this_info["yscroll"]
            other_tree = other_info["tree"]

            def yscroll(first: str, last: str) -> None:
                scroll.set(first, last)
                if self._pipette_syncing:
                    return
                self._pipette_syncing = True
                try:
                    if other_tree.winfo_exists():
                        try:
                            other_tree.yview_moveto(first)
                        except tk.TclError:
                            pass
                finally:
                    self._pipette_syncing = False
            return yscroll

        tree_a.configure(yscrollcommand=make_yscroll(info_a, info_b))
        tree_b.configure(yscrollcommand=make_yscroll(info_b, info_a))

        def make_scroll_cmd(this_info: dict, other_info: dict):
            tree = this_info["tree"]
            other_tree = other_info["tree"]

            def scroll_cmd(*args) -> None:
                if tree.winfo_exists():
                    try:
                        tree.yview(*args)
                    except tk.TclError:
                        pass
                if other_tree.winfo_exists():
                    try:
                        other_tree.yview(*args)
                    except tk.TclError:
                        pass
            return scroll_cmd

        scroll_a.config(command=make_scroll_cmd(info_a, info_b))
        scroll_b.config(command=make_scroll_cmd(info_b, info_a))

        def bind_mousewheel(tree: ttk.Treeview, other: ttk.Treeview) -> None:
            def on_mousewheel(event):
                if not tree.winfo_exists() or not other.winfo_exists():
                    return None
                delta = getattr(event, "delta", 0)
                if delta:
                    step = -int(delta / 120) if delta % 120 == 0 else (-1 if delta > 0 else 1)
                    try:
                        tree.yview_scroll(step, "units")
                        other.yview_scroll(step, "units")
                    except tk.TclError:
                        return None
                    return "break"
                num = getattr(event, "num", None)
                if num == 4:
                    try:
                        tree.yview_scroll(-1, "units")
                        other.yview_scroll(-1, "units")
                    except tk.TclError:
                        return None
                    return "break"
                if num == 5:
                    try:
                        tree.yview_scroll(1, "units")
                        other.yview_scroll(1, "units")
                    except tk.TclError:
                        return None
                    return "break"
                return None

            tree.bind("<MouseWheel>", on_mousewheel, add=True)
            tree.bind("<Shift-MouseWheel>", on_mousewheel, add=True)
            tree.bind("<Button-4>", on_mousewheel, add=True)
            tree.bind("<Button-5>", on_mousewheel, add=True)

        bind_mousewheel(tree_a, tree_b)
        bind_mousewheel(tree_b, tree_a)



        def bind_selection(this_info: dict, other_info: dict) -> None:
            tree = this_info["tree"]
            other_tree = other_info["tree"]
            row_meta = this_info.get("row_meta", {})
            channel_items_other = other_info.get("channel_items", {})
            rows_other = other_info.get("rows", [])

            def resolve_target(row_index: int, channel_id: int, occurrence_index: int) -> str | None:
                channel_rows = channel_items_other.get(channel_id)
                if channel_rows:
                    return channel_rows[min(occurrence_index, len(channel_rows) - 1)]
                if rows_other:
                    return rows_other[min(row_index, len(rows_other) - 1)]
                return None

            def on_select(_event=None):
                self._trace_pipette_sync(f"{tree} select event; guard={self._pipette_selection_syncing}")
                guard_state = self._pipette_selection_syncing
                if guard_state and guard_state[0] is tree:
                    guarded_item = guard_state[1]
                    try:
                        current = tree.selection()
                    except tk.TclError:
                        current = ()
                    if guarded_item is None or (current and current[0] == guarded_item):
                        self._trace_pipette_sync("guard active for this tree, skipping sync")
                        return
                try:
                    selection = tree.selection()
                except tk.TclError as exc:
                    self._trace_pipette_sync(f"{tree} selection() raised {exc!r}")
                    return
                if not selection:
                    self._trace_pipette_sync(f"{tree} selection empty")
                    return
                item = selection[0]
                meta = row_meta.get(item)
                if not meta:
                    self._trace_pipette_sync(f"{tree} missing row meta for item {item}")
                    return
                row_index, channel_id, occurrence_index = meta
                target_item = resolve_target(row_index, channel_id, occurrence_index)
                self._trace_pipette_sync(
                    f"{tree} -> {other_tree}: item={item} row={row_index} ch={channel_id} occ={occurrence_index} target={target_item}"
                )
                if target_item:
                    try:
                        other_sel = other_tree.selection()
                    except tk.TclError:
                        other_sel = ()
                    if other_sel and other_sel[0] == target_item:
                        self._trace_pipette_sync("target already selected; skipping sync")
                        return

                def sync_other() -> None:
                    try:
                        if not tree.winfo_exists() or not other_tree.winfo_exists():
                            self._trace_pipette_sync("tree destroyed before sync")
                            return
                        try:
                            current = tree.selection()
                        except tk.TclError as exc:
                            self._trace_pipette_sync(f"{tree} selection() during sync raised {exc!r}")
                            return
                        if not current or current[0] != item:
                            self._trace_pipette_sync("selection changed before sync ran")
                            return
                        if target_item:
                            try:
                                other_tree.selection_set((target_item,))
                                other_tree.focus(target_item)
                                other_tree.see(target_item)
                                self._trace_pipette_sync(f"{other_tree} selection set to {target_item}")
                            except tk.TclError as exc:
                                self._trace_pipette_sync(f"{other_tree} selection_set failed: {exc!r}")
                        else:
                            try:
                                other_tree.selection_remove(other_tree.selection())
                                self._trace_pipette_sync(f"{other_tree} selection cleared (no target)")
                            except tk.TclError as exc:
                                self._trace_pipette_sync(f"{other_tree} selection_remove failed: {exc!r}")
                    finally:
                        guard_after = self._pipette_selection_syncing
                        if guard_after and guard_after[0] is other_tree:
                            self._pipette_selection_syncing = None
                        self._trace_pipette_sync("sync complete; guard cleared")

                self._pipette_selection_syncing = (other_tree, target_item)
                self.root.after_idle(sync_other)

            tree.bind("<<TreeviewSelect>>", on_select, add=True)

        bind_selection(info_a, info_b)
        bind_selection(info_b, info_a)

    def _trace_pipette_sync(self, message: str) -> None:
        """Emit pipette sync trace diagnostics to stdout when enabled."""
        if getattr(self, "_pipette_trace_enabled", False):
            try:
                print(f"[pipette-sync] {message}", flush=True)
            except OSError:
                pass

    @staticmethod
    def _format_volume(volume: float | None) -> str:
        if volume is None:
            return ""
        return f"{volume:g} uL"

    def _update_overall_metrics_label(self):
        if not getattr(self, "metrics_label", None):
            return
        if self.total_lines <= 0:
            self.metrics_label.config(text="")
            return
        fdt, ldt, ft, lt = self._get_time_bounds(1, self.total_lines)
        span = self._span_seconds_from_bounds(fdt, ldt, ft, lt)
        if span is None:
            self.metrics_label.config(text="")
            return
        err = self._sum_error_block_durations()
        wo_err = max(0.0, span - err)
        self.metrics_label.config(text=f"Total: {self._format_duration(span)}  |  w/o errors: {self._format_duration(wo_err)}")

    def _reveal_and_see_line(self, ln: int):
        # Ensure any collapsed block covering ln is expanded
        for blk in self.blocks:
            if blk.collapsed and blk.start < ln <= blk.end:
                blk.collapsed = False
                self.text.tag_configure(blk.tagname, elide=blk.hidden)
                self._remove_summary_inline(blk)
        self.text.see(f"{ln}.0")
        self._schedule_line_number_redraw()

    # ---------- Persistence ----------
    def _save_state(self) -> str | None:
        from . import state as _state

        try:
            _state.save(self)
        except _state.StateError as exc:
            error = str(exc)
            self._set_status(error)
            return error
        return None
    def _load_state(self) -> str | None:
        from . import state as _state

        try:
            _state.load(self)
        except _state.StateError as exc:
            _state.reset(self)
            return str(exc)
        return None

    def _apply_loaded_preferences(self) -> None:
        """Apply persisted non-data UI preferences after switching files."""

        self._apply_theme(self.theme_name)
        spacing1 = 0 if self.compact_lines else 2
        spacing3 = 1 if self.compact_lines else 2
        self.text.configure(spacing1=spacing1, spacing3=spacing3)
        commandbar = getattr(self, "commandbar", None)
        if commandbar and hasattr(commandbar, "sync_from_app"):
            commandbar.sync_from_app()
        if self.outline_visible:
            import hslviewer.panels as panels

            panels.ensure_outline_widgets(self)
            panels.refresh_outline(self)

    # ---------- Time index ----------
    def _build_time_index(self, lines: list[str]) -> None:
        """Build per-line datetime and time-of-day indexes for fast Go To.

        Populates `self.line_times` with datetimes (1-based) and
        `self.line_tod_seconds` with seconds since midnight (floats, 1-based).
        """
        time_index = build_time_index(lines)
        self.line_times = list(time_index.datetimes)
        self.line_tod_seconds = list(time_index.seconds_since_midnight)









