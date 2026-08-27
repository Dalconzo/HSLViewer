from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .searching import (
    SearchOptions,
    SearchQueryError,
    count_matches,
    compile_pattern,
    iter_matches,
)
from .theme import apply_window_titlebar


class SearchController:
    def __init__(self, app, text: tk.Text):
        self.app = app
        self.text = text
        # state
        self.panel = None
        self.query = ""
        self.regex = False
        self.case = False
        self.whole = False
        self.in_summaries = False
        self.hits: list[tuple[str, str]] = []
        self.current_index = -1
        self._last_state = None
        self._last_epoch = None
        self._last_start = None
        # UI vars set when panel opened
        self._entry = None
        self._case_var = None
        self._regex_var = None
        self._whole_var = None
        self._summ_var = None
        self._count_var: tk.StringVar | None = None
        self._count_label: ttk.Label | None = None
        self._count_after_id: str | None = None

    # ---------- Panel ----------
    def open_panel(self):
        if self.panel and tk.Toplevel.winfo_exists(self.panel):
            # Keep the panel visually above the main window without stealing focus
            try:
                self.panel.lift(self.app.root)
            except tk.TclError:
                self.panel.lift()
            return
        t = self.panel = tk.Toplevel(self.app.root)
        t.title("Find")
        t.configure(bg=self.app.palette["panel"]) ; t.resizable(False, False)
        apply_window_titlebar(t, self.app.theme_name == "dark")
        # Keep this panel above its parent window, but not globally topmost
        try:
            t.transient(self.app.root)
        except tk.TclError:
            pass
        # Treat as a lightweight tool window where supported (no global topmost)
        try:
            t.wm_attributes("-toolwindow", True)
        except tk.TclError:
            pass
        # Top row: entry + live match count
        top = ttk.Frame(t)
        top.pack(fill="x", padx=10, pady=(10, 6))
        self._entry = entry = ttk.Entry(top, width=54)
        entry.pack(side="left", fill="x", expand=True)
        self._count_var = tk.StringVar(value="")
        self._count_label = ttk.Label(top, textvariable=self._count_var)
        self._count_label.pack(side="right", padx=(8,0))
        # update count as the user types (throttled)
        entry.bind("<KeyRelease>", lambda e: self._schedule_count_update())
        entry.insert(0, self.query); entry.focus_set()
        row = ttk.Frame(t)
        row.pack(padx=10, pady=(0,6))
        self._case_var = case = tk.BooleanVar(value=self.case)
        self._regex_var = regex = tk.BooleanVar(value=self.regex)
        self._whole_var = whole = tk.BooleanVar(value=self.whole)
        self._summ_var  = summ  = tk.BooleanVar(value=self.in_summaries)
        for text_, var in (("Match case", case), ("Regex", regex), ("Whole word", whole), ("Search summaries", summ)):
            cb = ttk.Checkbutton(row, text=text_, variable=var)
            cb.pack(side="left", padx=4)
            cb.bind("<ButtonRelease-1>", lambda _e: self._schedule_count_update(), add=True)
        btns = ttk.Frame(t) ; btns.pack(fill="x", padx=10, pady=(4,10))
        ttk.Button(btns, text="Find Next (F3)", style="Dialog.TButton", command=self.find_next_from_panel).pack(side="left", padx=2)
        ttk.Button(btns, text="Find Prev (Shift+F3)", style="Dialog.TButton", command=self.find_prev_from_panel).pack(side="left", padx=2)
        ttk.Button(btns, text="Find All", style="Dialog.TButton", command=lambda: self.find_all_from_panel(mark=False)).pack(side="left", padx=2)
        ttk.Button(btns, text="Mark All", style="Dialog.TButton", command=lambda: self.find_all_from_panel(mark=True)).pack(side="left", padx=2)
        ttk.Button(btns, text="Clear Marks", style="Dialog.TButton", command=self.clear_marks).pack(side="left", padx=2)
        def on_close():
            try:
                # Clear the last query so next open starts blank
                self.query = ""
                t.destroy()
            finally:
                self.panel = None
                self.clear_highlights()
        t.protocol("WM_DELETE_WINDOW", on_close)
        entry.bind("<Return>", lambda e: self.find_next_from_panel())
        # initial count
        self._schedule_count_update()

    def commit_from_panel(self):
        try:
            if self.panel and tk.Toplevel.winfo_exists(self.panel) and self._entry is not None:
                q = self._entry.get()
                case = bool(self._case_var.get()) if self._case_var is not None else self.case
                regex = bool(self._regex_var.get()) if self._regex_var is not None else self.regex
                whole = bool(self._whole_var.get()) if self._whole_var is not None else self.whole
                summ  = bool(self._summ_var.get())  if self._summ_var  is not None else self.in_summaries
                new_state = (q, case, regex, whole, summ)
                if new_state != self._last_state:
                    self.clear_highlights()
                    self._last_state = new_state
                self.query, self.case, self.regex, self.whole, self.in_summaries = q, case, regex, whole, summ
                self._schedule_count_update()
        except tk.TclError:
            pass

    # ---------- Actions ----------
    def find_all_from_panel(self, mark=False):
        self.commit_from_panel(); self.find_all(mark=mark)

    def find_next_from_panel(self):
        self.commit_from_panel(); self.find_next()

    def find_prev_from_panel(self):
        self.commit_from_panel(); self.find_prev()

    # ---------- Core logic ----------
    def _document_ready(self) -> bool:
        if getattr(self.app, "_load_session", None) is None:
            return True
        self.app._set_status(
            "Search is available after the current document finishes loading"
        )
        return False

    def _pattern(self, *, from_panel: bool = False):
        query = self.query
        case_sensitive = self.case
        regular_expression = self.regex
        whole_word = self.whole
        if from_panel and self._entry is not None:
            query = self._entry.get()
            case_sensitive = bool(self._case_var.get()) if self._case_var else self.case
            regular_expression = bool(self._regex_var.get()) if self._regex_var else self.regex
            whole_word = bool(self._whole_var.get()) if self._whole_var else self.whole
        try:
            return compile_pattern(
                SearchOptions(
                    query=query,
                    case_sensitive=case_sensitive,
                    regular_expression=regular_expression,
                    whole_word=whole_word,
                )
            )
        except SearchQueryError as exc:
            self.app._set_status(f"Invalid regex: {exc}")
            return None

    def clear_highlights(self):
        self.text.tag_remove("search_hit", "1.0", tk.END)
        self.text.tag_remove("search_current", "1.0", tk.END)
        self.hits.clear()
        self.current_index = -1
        self._update_count_label()

    def _record_hits(self, pat, add_tags=True):
        """Record match ranges into self.hits.

        If add_tags is True, also apply the 'search_hit' tag to each range.
        Always re-syncs to the app's current content epoch.
        """
        self.clear_highlights()
        prefixes = {} if self.in_summaries else self.app.summary_prefix_by_line
        for match in iter_matches(
            self._text_lines(),
            pat,
            prefix_lengths=prefixes,
            excluded_ranges=self._hidden_ranges(),
        ):
            start = f"{match.line_number}.0+{match.start}c"
            end = f"{match.line_number}.0+{match.end}c"
            self.hits.append((start, end))
            if add_tags:
                self.text.tag_add("search_hit", start, end)
        self._last_epoch = getattr(self.app, 'content_epoch', None)

    def _ensure_visible(self, index_str):
        line = int(float(self.text.index(index_str)))
        for blk in self.app.blocks:
            if blk.collapsed and blk.start < line <= blk.end:
                if blk.hidden:
                    self.app._set_status("Match is in a hidden category")
                    return
                self.text.tag_configure(blk.tagname, elide=False)
                blk.collapsed = False
                self.app._remove_summary_inline(blk)
        self.app._schedule_line_number_redraw()

    def _goto_hit(self, idx):
        if not (0 <= idx < len(self.hits)):
            return
        self.current_index = idx
        start, end = self.hits[idx]
        self._last_start = start
        self._ensure_visible(start)
        self.text.see(start)
        self.text.tag_remove("search_current", "1.0", tk.END)
        self.text.tag_add("search_current", start, end)
        self._update_count_label()

    def find_all(self, mark=False):
        if not self._document_ready():
            return
        pat = self._pattern()
        if not pat:
            return
        self._record_hits(pat, add_tags=True)
        self.current_index = -1
        if mark:
            self.mark_hits_as_lines()
        else:
            self._update_count_label()

    def find_next(self):
        if not self._document_ready():
            return
        pat = self._pattern()
        if not pat:
            return
        epoch = getattr(self.app, 'content_epoch', None)
        if not self.hits or self._last_epoch != epoch:
            # Avoid expensive mass-highlighting when searching summaries
            self._record_hits(pat, add_tags=not self.in_summaries)
            if not self.hits:
                self.app._set_status("No matches"); return
            # Resume from next position after last_start if available
            if self._last_start:
                nxt = 0
                for j, (s, _e) in enumerate(self.hits):
                    if self.text.compare(s, '>', self._last_start):
                        nxt = j
                        break
                self.current_index = (nxt - 1)
        idx = (self.current_index + 1) % len(self.hits)
        self._goto_hit(idx)

    def find_prev(self):
        if not self._document_ready():
            return
        pat = self._pattern()
        if not pat:
            return
        epoch = getattr(self.app, 'content_epoch', None)
        if not self.hits or self._last_epoch != epoch:
            self._record_hits(pat, add_tags=not self.in_summaries)
            if not self.hits:
                self.app._set_status("No matches"); return
            if self._last_start:
                prv = len(self.hits) - 1
                for j in range(len(self.hits)-1, -1, -1):
                    s, _e = self.hits[j]
                    if self.text.compare(s, '<', self._last_start):
                        prv = j
                        break
                self.current_index = (prv + 1)
        idx = (self.current_index - 1) % len(self.hits)
        self._goto_hit(idx)

    def mark_hits_as_lines(self):
        for start, _ in self.hits:
            ln = int(float(self.text.index(start)))
            self.app.marked_lines.add(ln)
        self.text.tag_remove("mark", "1.0", tk.END)
        for ln in self.app.marked_lines:
            self.text.tag_add("mark", f"{ln}.0", f"{ln}.0 lineend")
        self.app._schedule_line_number_redraw()

    def clear_marks(self):
        self.app.marked_lines.clear()
        self.text.tag_remove("mark", "1.0", tk.END)
        self.app._schedule_line_number_redraw()

    # ---------- Count label maintenance ----------
    def _schedule_count_update(self):
        try:
            if not (self.panel and tk.Toplevel.winfo_exists(self.panel)):
                return
            if self._count_after_id:
                try:
                    self.panel.after_cancel(self._count_after_id)
                except tk.TclError:
                    pass
            # throttle to keep UI responsive
            self._count_after_id = self.panel.after(120, self._update_count_now)
        except tk.TclError:
            pass

    def _update_count_now(self):
        self._count_after_id = None
        if not self._document_ready():
            self._set_count_text(0, 0)
            return
        pat = self._pattern(from_panel=True)
        if not pat:
            self._set_count_text(0, 0)
            return
        include_summaries = (
            bool(self._summ_var.get()) if self._summ_var is not None else self.in_summaries
        )
        count = self._count_matches(
            pat, limit=20000, include_summaries=include_summaries
        )
        # If we have recorded hits, keep position awareness
        pos = (self.current_index + 1) if (self.hits and 0 <= self.current_index < len(self.hits)) else 0
        self._set_count_text(count, pos)

    def _count_matches(
        self, pat, limit: int = 20000, include_summaries: bool | None = None
    ) -> int:
        include = self.in_summaries if include_summaries is None else include_summaries
        prefixes = {} if include else self.app.summary_prefix_by_line
        return count_matches(
            self._text_lines(),
            pat,
            prefix_lengths=prefixes,
            excluded_ranges=self._hidden_ranges(),
            limit=limit,
        )

    def _text_lines(self) -> list[str]:
        """Read the document in one Tk round-trip for domain searching."""

        raw_text = self.text.get("1.0", "end-1c")
        lines = raw_text.split("\n")
        if len(lines) < self.app.total_lines:
            lines.extend([""] * (self.app.total_lines - len(lines)))
        return lines[: self.app.total_lines]

    def _hidden_ranges(self) -> tuple[tuple[int, int], ...]:
        """Return line ranges excluded from search by category visibility."""

        return tuple(
            (block.start, block.end)
            for block in self.app.blocks
            if getattr(block, "hidden", False)
        )

    def _set_count_text(self, total: int, position: int) -> None:
        try:
            if not self._count_var:
                return
            if total <= 0:
                self._count_var.set("")
                return
            # show position if available
            if position and 1 <= position <= total:
                self._count_var.set(f"{total} matches — {position} of {total}")
            else:
                self._count_var.set(f"{total} matches")
        except tk.TclError:
            pass

    def _update_count_label(self):
        if not self._count_var:
            return
        total = len(self.hits)
        pos = (self.current_index + 1) if (self.hits and 0 <= self.current_index < total) else 0
        self._set_count_text(total, pos)
