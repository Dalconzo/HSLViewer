from __future__ import annotations

import re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import tkinter.font as tkfont

from .theme import DARK, DEFAULT_FONT_FAMILY, DEFAULT_FONT_SIZE, apply_base_style
from .rules import CATEGORY_RULES
from .pipetting import (
    PipettingSelectionSummary,
    SequenceStats,
    analyze_pipetting_selection,
)

class Block:
    def __init__(self, start: int, end: int, category: str):
        self.start = start
        self.end = end
        self.category = category
        self.collapsed = False
        self.hidden = False
        self.tagname = f"block_{start}_{end}"
        self.summary_text = ""
        self.summary_inserted = False
        self.summary_chars = 0
        self.indent_tag: str | None = None

class HighlighterApp:
    def __init__(self, root: tk.Tk, initial_file: Path | None):
        self.root = root
        self.filepath = initial_file

        # Data/state
        self.blocks: list[Block] = []
        self.blocks_by_start: dict[int, Block] = {}
        self.total_lines = 0
        self.summary_prefix_by_line: dict[int, int] = {}
        self.line_times: list | None = None
        self.line_tod_seconds: list | None = None
        self.content_epoch = 0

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

        self._setup_style()
        self._setup_widgets()
        self._bind_keys()
        # Remove native menubar in favor of CommandBar
        self._load_state()
        if self.filepath and self.filepath.exists():
            self.open_path(self.filepath)

    # ---------- Styling ----------
    def _setup_style(self):
        self.root.configure(bg=DARK["bg"])
        apply_base_style(self.root)

    # ---------- Menubar ----------
    def _build_menubar(self):
        # Menubar disabled in favor of CommandBar
        try:
            self.root.config(menu="")
        except Exception:
            pass
        return

        filem = tk.Menu(m, tearoff=False)
        filem.add_command(label="Open...", accelerator="Ctrl+O", command=self._open_file_dialog)
        filem.add_command(label="Reload", accelerator="Ctrl+R", command=self._reload_file)
        filem.add_separator(); filem.add_command(label="Exit", command=self.root.destroy)
        m.add_cascade(label="File", menu=filem)

        viewm = tk.Menu(m, tearoff=False)
        viewm.add_command(label="Zoom In", accelerator="Ctrl+Plus", command=lambda: self._zoom(1))
        viewm.add_command(label="Zoom Out", accelerator="Ctrl+-", command=lambda: self._zoom(-1))
        viewm.add_command(label="Reset Zoom", accelerator="Ctrl+0", command=self._zoom_reset)
        viewm.add_separator()
        viewm.add_checkbutton(label="Focus-only Summary Colors", command=self._toggle_focus_summary_colors)
        viewm.add_checkbutton(label="Compact Lines", command=self._toggle_compact)
        viewm.add_checkbutton(label="Hover Highlight", command=self._toggle_hover_highlight)
        viewm.add_checkbutton(label="Color Summaries", command=self._toggle_color_summaries)
        viewm.add_checkbutton(label="Collapsed Stripes", command=self._toggle_collapsed_stripes)
        viewm.add_separator(); viewm.add_command(label="Clear Focus", command=lambda: self._set_focus_category(None))
        m.add_cascade(label="View", menu=viewm)

        searchm = tk.Menu(m, tearoff=False)
        searchm.add_command(label="Find...", accelerator="Ctrl+F", command=self._open_search)
        searchm.add_command(label="Find Next", accelerator="F3", command=lambda: (self._commit_search_from_panel(), self._find_next()))
        searchm.add_command(label="Find Prev", accelerator="Shift+F3", command=lambda: (self._commit_search_from_panel(), self._find_prev()))
        searchm.add_separator(); searchm.add_command(label="Go To...", accelerator="Ctrl+G", command=self._open_goto)
        searchm.add_command(label="Jump Palette...", accelerator="Ctrl+P", command=self._open_jump_palette)
        m.add_cascade(label="Search", menu=searchm)

        blocksm = tk.Menu(m, tearoff=False)
        blocksm.add_command(label="Collapse All", command=self._collapse_all)
        blocksm.add_command(label="Expand All", command=self._expand_all)
        m.add_cascade(label="Blocks", menu=blocksm)
        self.root.config(menu=m)

        self.root.bind("<Control-o>", lambda e: self._open_file_dialog())
        self.root.bind("<Control-r>", lambda e: self._reload_file())

    # ---------- Main widgets ----------
    def _setup_widgets(self):
        self.root.title("Hamilton Log Highlighter")
        # Ensure no native menubar is displayed
        try:
            self.root.config(menu="")
        except Exception:
            pass
        # Top command bar (dark, ttk-based) -- keeps native menu for now
        try:
            from .ui.commandbar import CommandBar
            self.commandbar = CommandBar(self.root, self)
            self.commandbar.pack(side="top", fill="x")
        except Exception:
            self.commandbar = None
        self.main_pane = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        self.main_pane.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(self.main_pane)
        self.gutter_width = 72
        self.gutter = tk.Canvas(left, width=self.gutter_width, highlightthickness=0, bd=0, bg=DARK["gutter_bg"])
        self.gutter.grid(row=0, column=0, sticky="ns")
        self.gutter.bind("<Button-1>", self._on_gutter_click)
        self.gutter.bind("<Motion>", lambda e: self._on_text_motion(type("E", (), {"x": self.gutter_width+1, "y": e.y})))
        self.gutter.bind("<Leave>", lambda e: self._clear_hover())

        self.text = tk.Text(left, wrap=tk.NONE, font=self.base_font, bg=DARK["bg"], fg=DARK["fg"], insertbackground=DARK["fg"], selectbackground=DARK["selection"], highlightthickness=0, bd=0, padx=2, pady=2)
        try:
            # Use dark selection colors instead of OS default
            self.text.configure(selectforeground=DARK["fg"])
        except Exception:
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
        hdr = tk.Frame(right, bg=DARK["panel"], bd=0, highlightthickness=0)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Legend", bg=DARK["panel"], fg=DARK["fg"], font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=10, pady=(10, 6))
        tk.Frame(right, height=1, bg=DARK["border"]).pack(fill="x")

        body = tk.Frame(right, bg=DARK["panel"], bd=0, highlightthickness=0)
        body.pack(fill="both", expand=True, padx=10, pady=8)

        for rule in CATEGORY_RULES:
            wrapper = tk.Frame(body, bg=DARK["panel"])
            wrapper.pack(fill="x", pady=(6, 2), anchor="w")
            row1 = tk.Frame(wrapper, bg=DARK["panel"]) ; row1.pack(fill="x")
            sw = tk.Canvas(row1, width=16, height=16, highlightthickness=1, highlightbackground=DARK["border"], bg=DARK["panel"]) ; sw.pack(side="left", padx=(0,8))
            sw.create_rectangle(2, 2, 14, 14, fill=rule.fg, outline=rule.fg)
            lbl = tk.Label(row1, text=rule.name, bg=DARK["panel"], fg=DARK["fg"], cursor="hand2") ; lbl.pack(side="left", anchor="w")
            lbl.bind("<Button-1>", lambda e, name=rule.name: self._set_focus_category(name))
            lbl.bind("<Button-3>", lambda e: self._set_focus_category(None))

            row2 = tk.Frame(wrapper, bg=DARK["panel"]) ; row2.pack(fill="x", pady=(4, 0))
            c_btn = tk.Label(row2, text="Collapse this category", bg=DARK["panel_alt"], fg=DARK["fg"], padx=8, pady=4, cursor="hand2")
            e_btn = tk.Label(row2, text="Expand this category",  bg=DARK["panel_alt"], fg=DARK["fg"], padx=8, pady=4, cursor="hand2")
            c_btn.pack(side="left", padx=(0,8)); e_btn.pack(side="left")
            def hover_in(w): w.config(bg=DARK["border_soft"]) ;
            def hover_out(w): w.config(bg=DARK["panel_alt"]) ;
            c_btn.bind("<Enter>", lambda e, w=c_btn: hover_in(w)); c_btn.bind("<Leave>", lambda e, w=c_btn: hover_out(w))
            e_btn.bind("<Enter>", lambda e, w=e_btn: hover_in(w)); e_btn.bind("<Leave>", lambda e, w=e_btn: hover_out(w))
            c_btn.bind("<Button-1>", lambda e, name=rule.name: self._collapse_category(name))
            e_btn.bind("<Button-1>", lambda e, name=rule.name: self._expand_category(name))

            row3 = tk.Frame(wrapper, bg=DARK["panel"]) ; row3.pack(fill="x", pady=(4, 0))
            h_btn = tk.Label(row3, text="Hide this category", bg=DARK["panel_alt"], fg=DARK["fg"], padx=8, pady=4, cursor="hand2")
            s_btn = tk.Label(row3, text="Show this category", bg=DARK["panel_alt"], fg=DARK["fg"], padx=8, pady=4, cursor="hand2")
            h_btn.pack(side="left", padx=(0,8)); s_btn.pack(side="left")
            for btmp in (h_btn, s_btn):
                btmp.bind("<Enter>", lambda e, w=btmp: hover_in(w))
                btmp.bind("<Leave>", lambda e, w=btmp: hover_out(w))
            h_btn.bind("<Button-1>", lambda e, name=rule.name: self._hide_category(name))
            s_btn.bind("<Button-1>", lambda e, name=rule.name: self._show_category(name))

        # Bottom toolbar
        bottom_div = tk.Frame(self.root, height=1, bg=DARK["border"]) ; bottom_div.pack(side="bottom", fill="x")
        bottom = tk.Frame(self.root, bg=DARK["panel"]) ; bottom.pack(side="bottom", fill="x")
        btns = [
            ("Collapse All", self._collapse_all),
            ("Expand All", self._expand_all),
            ("Compact Lines", self._toggle_compact),
            ("Color Summaries", self._toggle_color_summaries),
            ("Hover Highlight", self._toggle_hover_highlight),
            ("Collapsed Stripes", self._toggle_collapsed_stripes),
        ]
        for text_s, fn in btns:
            b = tk.Label(bottom, text=text_s, bg=DARK["panel_alt"], fg=DARK["fg"], padx=10, pady=6, cursor="hand2")
            b.pack(side="left", padx=(0,8))
            b.bind("<Enter>", lambda e, w=b: w.config(bg=DARK["border_soft"]))
            b.bind("<Leave>", lambda e, w=b: w.config(bg=DARK["panel_alt"]))
            b.bind("<Button-1>", lambda e, f=fn: f())

        # Overall metrics label (total and total minus error time)
        try:
            self.metrics_label = tk.Label(bottom, text="", bg=DARK["panel"], fg=DARK["muted"], padx=10, pady=6, anchor="e")
            self.metrics_label.pack(side="right", padx=(8, 10))
        except Exception:
            self.metrics_label = None

        # Status bar
        self.status_div = tk.Frame(self.root, height=1, bg=DARK["border"]); self.status_div.pack(side="bottom", fill="x")
        self.status = tk.Label(self.root, text="Ready", anchor="w", bg=DARK["panel"], fg=DARK["muted"], padx=8, pady=4)
        self.status.pack(side="bottom", fill="x")

        # Tag styles
        for rule in CATEGORY_RULES:
            opts = {"foreground": rule.fg}
            if getattr(rule, "font_kind", None) == "bold":
                opts["font"] = self.bold_font
            elif getattr(rule, "font_kind", None) == "italic":
                opts["font"] = self.italic_font
            self.text.tag_configure(rule.tag, **opts)
        self.text.tag_configure("marker_space", lmargin1=24, lmargin2=24)
        self.text.tag_configure("search_hit", background=DARK["search_hit_bg"])
        self.text.tag_configure("search_current", background=DARK["search_current_bg"])
        self.text.tag_configure("hoverline", background="#161b22")
        self.text.tag_configure("pipette_lab", foreground=DARK["pipette_lab_fg"])
        self.text.tag_configure("pipette_src", foreground=DARK["pipette_src_fg"])
        self.text.tag_configure("pipette_dst", foreground=DARK["pipette_dst_fg"])
        self.text.tag_configure("pipette_volume", foreground=DARK["pipette_volume_fg"])
        # Dark-mode selection styling
        try:
            self.text.tag_configure("sel", background=DARK["selection"], foreground=DARK["fg"])  # selection highlight
        except Exception:
            pass
        # Summary + dim tags
        try:
            self.text.tag_configure("summary_text", foreground=DARK["fg"])
            for rule in CATEGORY_RULES:
                slug = re.sub(r"[^a-zA-Z0-9_]+", "_", rule.name)
                self.text.tag_configure("summary_cat_" + slug, foreground=rule.fg)
            self.text.tag_configure("dim_all", foreground=DARK["muted"])  # used to dim when focusing a category
        except Exception:
            pass

        try:
            from .search import SearchController
            self.search = SearchController(self, self.text)
        except Exception:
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
        except Exception: ln=None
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
        except Exception:
            pass

    # ---------- Scroll sync ----------
    def _on_vertical_scroll(self, *args): self.text.yview(*args); self._schedule_line_number_redraw()
    def _yscroll_wrapper(self, first, last): self.v_scroll.set(first, last); self._schedule_line_number_redraw()

    # ---------- File ops ----------
    def _open_file_dialog(self):
        path = filedialog.askopenfilename(filetypes=[("Trace logs", "*.trc *.log *.txt"), ("All files", "*.*")])
        if path: self.open_path(Path(path))
    def _reload_file(self):
        if self.filepath: self.open_path(self.filepath)
        else: messagebox.showinfo("Hamilton Log Highlighter", "No file loaded. Use File -> Open...")

    def open_path(self, path: Path):
        try: text = path.read_text(errors="replace")
        except Exception as e: messagebox.showerror("Hamilton Log Highlighter", f"Failed to read file:\n{e}"); return
        self.text.config(state=tk.NORMAL); self.text.delete("1.0", tk.END); self.text.insert("1.0", text); self.text.tag_add("marker_space", "1.0", tk.END); self.text.config(state=tk.DISABLED)
        self.filepath = path; self.root.title(f"Hamilton Log Highlighter -- {path.name}")
        self._set_status(f"Loaded: {path} ({len(text.splitlines())} lines)")
        self._apply_highlighting_and_blocks(); self._clear_search_highlights(); self.marked_lines.clear(); self._draw_line_numbers(); self._save_state(); self.content_epoch += 1

    def _set_status(self, s: str): self.status.config(text=s)

    # ---------- Highlight + Blocks + Summaries ----------
    def _apply_highlighting_and_blocks(self):
        self.text.config(state=tk.NORMAL)
        for rule in CATEGORY_RULES: self.text.tag_remove(rule.tag, "1.0", tk.END)
        from .blocks import classify_lines, block_ranges, summarize_block
        lines = self.text.get("1.0", tk.END).splitlines(); self.total_lines = len(lines)
        # Reset any prior summary prefix offsets and rebuild time index for Go To
        self.summary_prefix_by_line = {}
        try:
            self._build_time_index(lines)
        except Exception:
            self.line_times = None; self.line_tod_seconds = None
        cats = classify_lines(lines)
        for i in range(1, self.total_lines+1): self.text.tag_add(self._rule_for(cats[i]).tag, f"{i}.0", f"{i}.0 lineend")
        self.blocks = [Block(a,b,c) for (a,b,c) in block_ranges(cats)]
        for blk in self.blocks:
            blk.hidden = (blk.category in self.hidden_categories)
            blk.summary_text = summarize_block(lines[blk.start-1:blk.end], blk.category)
            if blk.end >= blk.start + 1:
                self.text.tag_configure(blk.tagname, elide=blk.hidden)
                self.text.tag_add(blk.tagname, f"{blk.start+1}.0", f"{blk.end}.0 lineend")
        self.blocks_by_start = {blk.start: blk for blk in self.blocks}
        self._annotate_all_pipetting()
        self.text.config(state=tk.DISABLED)
        # Update overall timing metrics
        try:
            self._update_overall_metrics_label()
        except Exception:
            pass

    def _rule_for(self, name: str):
        for r in CATEGORY_RULES:
            if r.name == name: return r
        return CATEGORY_RULES[-1]

    # ---------- Inline summary helpers ----------
    def _apply_summary_inline(self, blk: Block):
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
            except Exception: pass
            blk.indent_tag=None
        self.text.config(state=tk.DISABLED); blk.summary_inserted=False; self.summary_prefix_by_line.pop(blk.start, None); blk.summary_chars=0; self.content_epoch+=1

    # ---------- Collapse/Expand ----------
    def _toggle_block(self, blk: Block):
        if blk.end < blk.start + 1: return
        blk.collapsed = not blk.collapsed; self.text.tag_configure(blk.tagname, elide=blk.collapsed or blk.hidden)
        if blk.collapsed and not blk.hidden: self._apply_summary_inline(blk)
        else: self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _collapse_all(self):
        for blk in self.blocks:
            if blk.end >= blk.start + 1 and not blk.collapsed:
                blk.collapsed=True; self.text.tag_configure(blk.tagname, elide=True)
                if not blk.hidden: self._apply_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _expand_all(self):
        for blk in self.blocks:
            if blk.end >= blk.start + 1 and blk.collapsed:
                blk.collapsed=False; self.text.tag_configure(blk.tagname, elide=blk.hidden); self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _collapse_category(self, name:str):
        for blk in self.blocks:
            if blk.category==name and blk.end >= blk.start + 1 and not blk.collapsed:
                blk.collapsed=True; self.text.tag_configure(blk.tagname, elide=True)
                if not blk.hidden: self._apply_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _expand_category(self, name:str):
        for blk in self.blocks:
            if blk.category==name and blk.end >= blk.start + 1 and blk.collapsed:
                blk.collapsed=False; self.text.tag_configure(blk.tagname, elide=blk.hidden); self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _hide_category(self, name:str):
        self.hidden_categories.add(name)
        for blk in self.blocks:
            if blk.category==name:
                blk.hidden=True; self.text.tag_configure(blk.tagname, elide=True); self._remove_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()
    def _show_category(self, name:str):
        if name in self.hidden_categories: self.hidden_categories.remove(name)
        for blk in self.blocks:
            if blk.category==name:
                blk.hidden=False; self.text.tag_configure(blk.tagname, elide=blk.collapsed)
                if blk.collapsed: self._apply_summary_inline(blk)
        self._schedule_line_number_redraw(); self._save_state()

    # ---------- Search glue ----------
    def _open_search(self):
        try:
            if self.search: self.search.open_panel()
        except Exception: pass
    def _commit_search_from_panel(self):
        try:
            if self.search: self.search.commit_from_panel()
        except Exception: pass
    def _clear_search_highlights(self):
        try:
            if self.search: self.search.clear_highlights()
        except Exception: pass
    def _find_all(self, mark=False):
        try:
            if self.search: self.search.find_all(mark=mark)
        except Exception: pass
    def _find_next(self):
        try:
            if self.search: self.search.find_next()
        except Exception: pass
    def _find_prev(self):
        try:
            if self.search: self.search.find_prev()
        except Exception: pass

    # ---------- Line numbers + gutter ----------
    def _draw_line_numbers(self):
        if not self.text.winfo_ismapped(): return
        c = self.gutter; c.delete("all"); c.configure(bg=DARK["gutter_bg"])
        h = c.winfo_height(); c.create_line(self.gutter_width-1, 0, self.gutter_width-1, h, fill=DARK["border"])
        first_index = self.text.index("@0,0"); last_index = self.text.index(f"@0,{self.text.winfo_height()}")
        try: first_line = int(first_index.split(".")[0]); last_line = int(last_index.split(".")[0]) + 1
        except Exception: return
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
            c.create_text(num_x, y, anchor="ne", text=str(label_num), fill=DARK["gutter_fg"], font=self.gutter_font)
            blk = self.blocks_by_start.get(ln)
            if blk:
                if self.hover_line == ln:
                    y0 = y + 2
                    y1 = y + 14
                    c.create_rectangle(btn_x0, y0, btn_x1, y1, outline=DARK["border"], fill=DARK["gutter_bg"])
                    c.create_text((btn_x0+btn_x1)//2, (y0+y1)//2-1, text=("+" if blk.collapsed else "-"), fill=DARK["fg"], font=("Segoe UI",10,"bold"))
                    self.gutter_hit_zones.append((y0-2, y1+2, blk))
                if blk.collapsed and self.show_collapsed_stripes:
                    d = self.text.dlineinfo(f"{ln}.0")
                    h_line = d[3] if d else 16
                    y0s = y + 2
                    y1s = y + h_line
                    c.create_rectangle(self.gutter_width-3, y0s, self.gutter_width-1, y1s, outline="", fill=self._rule_for(blk.category).fg)

    def _on_gutter_click(self, event):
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
        except Exception:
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
            c.create_text((btn_x0+btn_x1)//2, (y0+y1)//2-1, text=glyph, fill=DARK["fg"], font=("Segoe UI",10,"bold"))

    # ---------- View toggles ----------
    def _set_focus_category(self, name: str | None):
        self.focus_category = None if self.focus_category == name else name
        self._apply_focus_dim(); self._save_state()
    def _apply_focus_dim(self):
        try:
            self.text.tag_remove("dim_all", "1.0", tk.END)
        except Exception:
            pass
        if not self.focus_category:
            self._set_status("Focus: off")
            return
        # Dim all text first, then raise the focused category tag
        self.text.tag_add("dim_all", "1.0", tk.END)
        self.text.tag_raise(self._rule_for(self.focus_category).tag)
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
                except Exception:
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
                    except Exception:
                        pass
                    self._sel_after = None
                self._set_status("")
                self._current_pipette_summary = None
                return
        except Exception:
            pass
        # throttle updates during drag/keyboard selection
        try:
            if getattr(self, "_sel_after", None):
                self.root.after_cancel(self._sel_after)
        except Exception:
            pass
        self._sel_after = self.root.after(50, self._update_selection_time_span)

    def _update_selection_time_span(self):
        self._sel_after = None
        # Ensure selection exists
        try:
            idx_first = self.text.index("sel.first")
            idx_last = self.text.index("sel.last")
        except Exception:
            return
        try:
            start_line = int(float(idx_first))
            end_line = int(float(idx_last))
        except Exception:
            return
        if end_line < start_line:
            start_line, end_line = end_line, start_line

        # Prefer datetime index; fallback to time-of-day seconds
        first_dt = None; last_dt = None
        first_tod = None; last_tod = None
        ltimes = self.line_times if isinstance(self.line_times, list) else None
        ltod = self.line_tod_seconds if isinstance(self.line_tod_seconds, list) else None

        if ltimes:
            for i in range(start_line, end_line + 1):
                t = ltimes[i] if i < len(ltimes) else None
                if t is not None:
                    if first_dt is None:
                        first_dt = t
                    last_dt = t
        if first_dt is None and ltod:
            for i in range(start_line, end_line + 1):
                s = ltod[i] if i < len(ltod) else None
                if s is not None:
                    if first_tod is None:
                        first_tod = s
                    last_tod = s

        # If no index, perform a lightweight regex scan over the selected lines
        if first_dt is None and first_tod is None:
            try:
                import datetime as _dt, re as _re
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
            except Exception:
                pass

        # Compute and show span
        span_s = None; label_from = None; label_to = None
        if first_dt is not None and last_dt is not None:
            try:
                delta = last_dt - first_dt
                span_s = max(0.0, delta.total_seconds())
                label_from = first_dt.strftime("%H:%M:%S.%f")[:-3]
                label_to = last_dt.strftime("%H:%M:%S.%f")[:-3]
            except Exception:
                span_s = None
        elif first_tod is not None and last_tod is not None:
            try:
                span_s = last_tod - first_tod
                if span_s < 0:
                    # Assume midnight wrap across selection
                    span_s += 24 * 3600
                label_from = self._format_tod_label(first_tod)
                label_to = self._format_tod_label(last_tod)
            except Exception:
                span_s = None

        if span_s is None:
            return
        lines_count = end_line - start_line + 1
        pretty = self._format_duration(span_s)
        if label_from and label_to:
            self._set_status(f"Selection span: {pretty} ({label_from} -> {label_to}) - lines {start_line}-{end_line} ({lines_count})")
        else:
            self._set_status(f"Selection span: {pretty} - lines {start_line}-{end_line} ({lines_count})")

    def _format_tod_label(self, seconds: float) -> str:
        try:
            h = int(seconds // 3600)
            m = int((seconds % 3600) // 60)
            s = int(seconds - (h * 3600 + m * 60))
            if s >= 60:
                s = 59
            return f"{h:02d}:{m:02d}:{s:02d}"
        except Exception:
            return ""

    def _format_duration(self, seconds: float) -> str:
        try:
            sign = "-" if seconds < 0 else ""
            s = abs(seconds)
            h = int(s // 3600)
            m = int((s % 3600) // 60)
            rem = int(s - (h * 3600 + m * 60))
            if h > 0:
                return f"{sign}{h}h {m}m {rem:d}s"
            if m > 0:
                return f"{sign}{m}m {rem:d}s"
            return f"{sign}{int(s):d}s"
        except Exception:
            try:
                return f"{int(seconds)}s"
            except Exception:
                return "0s"

    # ---------- Timing helpers and overrides ----------
    def _get_time_bounds(self, start_line: int, end_line: int):
        first_dt = last_dt = None
        first_tod = last_tod = None
        ltimes = self.line_times if isinstance(self.line_times, list) else None
        ltod = self.line_tod_seconds if isinstance(self.line_tod_seconds, list) else None
        try:
            if ltimes:
                for i in range(start_line, end_line + 1):
                    t = ltimes[i] if i < len(ltimes) else None
                    if t is not None:
                        if first_dt is None:
                            first_dt = t
                        last_dt = t
            if first_dt is None and ltod:
                for i in range(start_line, end_line + 1):
                    s = ltod[i] if i < len(ltod) else None
                    if s is not None:
                        if first_tod is None:
                            first_tod = s
                        last_tod = s
            if first_dt is None and first_tod is None:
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
        except Exception:
            pass
        return first_dt, last_dt, first_tod, last_tod

    def _span_seconds_from_bounds(self, first_dt, last_dt, first_tod, last_tod) -> float | None:
        try:
            if first_dt is not None and last_dt is not None:
                return max(0.0, (last_dt - first_dt).total_seconds())
            if first_tod is not None and last_tod is not None:
                span = last_tod - first_tod
                if span < 0:
                    span += 24 * 3600
                return span
        except Exception:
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
        except Exception:
            return None
        try:
            start_line = int(float(idx_first))
            end_line = int(float(idx_last))
        except Exception:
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
            label_from = fdt.strftime("%H:%M:%S")
            label_to = ldt.strftime("%H:%M:%S")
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
        try:
            summary = analyze_pipetting_selection(lines)
        except Exception:
            summary = None
        else:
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
        except Exception:
            return []
        if not block and expected == 1:
            try:
                block_lines = [widget.get(start_index, f"{start_line}.0 lineend")]
            except Exception:
                return []
        else:
            block_lines = block.split("\n")
            if len(block_lines) < expected:
                missing_start = start_line + len(block_lines)
                for line_no in range(missing_start, end_line + 1):
                    try:
                        block_lines.append(widget.get(f"{line_no}.0", f"{line_no}.0 lineend"))
                    except Exception:
                        break
            if len(block_lines) > expected:
                block_lines = block_lines[:expected]
        return [(start_line + offset, text) for offset, text in enumerate(block_lines[:expected])]

    def _annotate_all_pipetting(self) -> None:
        self._clear_pipette_tags()
        self._current_pipette_summary = None
        state = str(self.text.cget("state"))
        restore_state = state != tk.NORMAL
        if restore_state:
            self.text.config(state=tk.NORMAL)
        try:
            if not getattr(self, "blocks", None):
                return
            for blk in self.blocks:
                if blk.category != "Pipetting":
                    continue
                if blk.end < blk.start:
                    continue
                self._align_pipette_block(blk.start, blk.end, blk.tagname)
                summary = self._pipetting_summary_for_range(blk.start, blk.end)
                if summary:
                    self._apply_pipette_highlights(summary)
        finally:
            if restore_state:
                self.text.config(state=state)

    def _align_pipette_block(self, start_line: int, end_line: int, block_tag: str | None = None) -> None:
        channel_pattern = re.compile(
            r'(?P<prefix>>\s*channel\s*\d+\s*:\s*)(?P<labware>[^,>]+),\s*(?P<position>[^,>]+),\s*(?P<volume>[\d\.]+)\s*(?P<unit>[^\s>]+)',
            re.IGNORECASE,
        )
        entries_by_line: dict[int, list[re.Match[str]]] = {}
        lab_width = 0
        pos_width = 0
        vol_width = 0
        for line_no in range(start_line, end_line + 1):
            line_text = self.text.get(f"{line_no}.0", f"{line_no}.0 lineend")
            matches = list(channel_pattern.finditer(line_text))
            if not matches:
                continue
            entries_by_line[line_no] = matches
            for match in matches:
                lab = match.group("labware").strip()
                pos = match.group("position").strip()
                vol = match.group("volume").strip()
                lab_width = max(lab_width, len(lab))
                pos_width = max(pos_width, len(pos))
                vol_width = max(vol_width, len(vol))
        if not entries_by_line:
            return
        pip_tag = self._rule_for("Pipetting").tag
        for line_no, matches in entries_by_line.items():
            original = self.text.get(f"{line_no}.0", f"{line_no}.0 lineend")
            rebuilt: list[str] = []
            last = 0
            for match in matches:
                rebuilt.append(original[last:match.start()])
                prefix = match.group("prefix")
                lab = match.group("labware").strip()
                pos = match.group("position").strip()
                vol = match.group("volume").strip()
                unit = match.group("unit").strip()
                formatted = (
                    f"{prefix}{lab.ljust(lab_width)} , {pos.ljust(pos_width)} , "
                    f"{vol.rjust(vol_width)} {unit}"
                )
                rebuilt.append(formatted)
                last = match.end()
            rebuilt.append(original[last:])
            new_line = ''.join(rebuilt)
            if new_line != original:
                self.text.delete(f"{line_no}.0", f"{line_no}.0 lineend")
                self.text.insert(f"{line_no}.0", new_line)
                self.text.tag_add("marker_space", f"{line_no}.0", f"{line_no}.0 lineend")
                self.text.tag_add(pip_tag, f"{line_no}.0", f"{line_no}.0 lineend")
                if block_tag:
                    self.text.tag_add(block_tag, f"{line_no}.0", f"{line_no}.0 lineend")

    def _apply_pipette_highlights(self, summary: PipettingSelectionSummary) -> None:
        text = self.text
        seen: set[tuple[str, int, int, int]] = set()
        for seq, kind in ((summary.aspirate, "aspirate"), (summary.dispense, "dispense")):
            if not seq:
                continue
            position_tag = "pipette_src" if kind == "aspirate" else "pipette_dst"
            for event in seq.events:
                line = event.line
                try:
                    line_text = text.get(f"{line}.0", f"{line}.0 lineend")
                except Exception:
                    line_text = ""
                for channel in event.channels:
                    if channel.labware_span:
                        l_start, l_end = channel.labware_span
                        if l_start < l_end:
                            key = ("pipette_lab", line, l_start, l_end)
                            if key not in seen:
                                seen.add(key)
                                text.tag_add("pipette_lab", f"{line}.0+{l_start}c", f"{line}.0+{l_end}c")
                    if channel.position_span:
                        p_start, p_end = channel.position_span
                        if p_start < p_end:
                            key = (position_tag, line, p_start, p_end)
                            if key not in seen:
                                seen.add(key)
                                text.tag_add(position_tag, f"{line}.0+{p_start}c", f"{line}.0+{p_end}c")
                    if channel.volume_span:
                        v_start, v_end = channel.volume_span
                        if v_start < v_end:
                            segment_end = v_end
                            if line_text and v_end + 3 <= len(line_text):
                                suffix = line_text[v_end:v_end + 3]
                                if suffix.replace("\N{MICRO SIGN}", "u").lower() == " ul":
                                    segment_end = v_end + 3
                            key = ("pipette_volume", line, v_start, segment_end)
                            if key not in seen:
                                seen.add(key)
                                text.tag_add("pipette_volume", f"{line}.0+{v_start}c", f"{line}.0+{segment_end}c")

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
        panel.configure(bg=DARK["panel"])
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
        except Exception:
            pass

    def _close_pipette_panel(self, event=None):
        panel = getattr(self, "_pipette_panel", None)
        if panel and panel.winfo_exists():
            try:
                panel.destroy()
            except Exception:
                pass
        self._pipette_panel = None
        self._pipette_table_infos = []
        self._pipette_syncing = False
        self._pipette_selection_syncing = None
        def _focus_text() -> None:
            try:
                self.text.focus_set()
            except Exception:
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
        style = ttk.Style(self.root)
        style_name_seed = f"PipetteTree{column}"
        tree_style = f"{style_name_seed}.Treeview"
        header_style = f"{style_name_seed}.Heading"
        style.configure(
            tree_style,
            background=DARK["tree_bg"],
            foreground=DARK["tree_fg"],
            fieldbackground=DARK["tree_bg"],
            relief="flat",
            rowheight=22,
        )
        style.map(
            tree_style,
            background=[("selected", DARK["tree_sel_bg"]), ("!selected", DARK["tree_bg"])],
            foreground=[("selected", DARK["tree_sel_fg"]), ("!selected", DARK["tree_fg"])],
        )
        style.configure(
            header_style,
            background=DARK["tree_hdr_bg"],
            foreground=DARK["tree_hdr_fg"],
            relief="flat",
            borderwidth=0,
        )
        style.map(
            header_style,
            background=[("active", DARK["border_soft"]), ("!disabled", DARK["tree_hdr_bg"])],
            foreground=[("disabled", DARK["muted"]), ("!disabled", DARK["tree_hdr_fg"])],
        )
        tree = ttk.Treeview(
            table,
            columns=columns,
            show="headings",
            height=14,
            selectmode="browse",
            style=tree_style,
        )
        tree.tag_configure("odd", background=DARK["pipette_row_odd"], foreground=DARK["tree_fg"])
        tree.tag_configure("even", background=DARK["pipette_row_even"], foreground=DARK["tree_fg"])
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
        return {"tree": tree, "yscroll": yscroll, "xscroll": xscroll, "rows": rows, "row_meta": row_meta, "channel_items": channel_items}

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
            except Exception:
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
    def _state_path(self):
        try: return self.filepath.with_suffix(self.filepath.suffix+".state.json") if self.filepath else None
        except Exception: return None
    def _save_state(self):
        try: from . import state as _state; _state.save(self)
        except Exception: pass
    def _load_state(self):
        try: from . import state as _state; _state.load(self)
        except Exception: pass

    # ---------- Time index ----------
    def _build_time_index(self, lines: list[str]) -> None:
        """Build per-line datetime and time-of-day indexes for fast Go To.

        Populates `self.line_times` with datetimes (1-based) and
        `self.line_tod_seconds` with seconds since midnight (floats, 1-based).
        """
        import datetime as _dt
        dt_pat = re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?")
        tod_pat = re.compile(r"\b(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?\b")
        n = len(lines)
        self.line_times = [None] * (n + 1)
        self.line_tod_seconds = [None] * (n + 1)
        for i, ln in enumerate(lines, start=1):
            try:
                m = dt_pat.search(ln)
                if m:
                    us = int(((m.group(5) or "0").ljust(6, "0"))[:6])
                    y = int(m.group(1)[0:4]); mo = int(m.group(1)[5:7]); d = int(m.group(1)[8:10])
                    hh = int(m.group(2)); mm = int(m.group(3)); ss = int(m.group(4))
                    self.line_times[i] = _dt.datetime(y, mo, d, hh, mm, ss, us)
                m2 = tod_pat.search(ln)
                if m2:
                    us2 = int(((m2.group(4) or "0").ljust(6, "0"))[:6])
                    hh2 = int(m2.group(1)); mm2 = int(m2.group(2)); ss2 = int(m2.group(3))
                    self.line_tod_seconds[i] = hh2 * 3600 + mm2 * 60 + ss2 + us2 / 1e6
            except Exception:
                pass









