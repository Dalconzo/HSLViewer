from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from .theme import DARK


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

    # ---------- Panel ----------
    def open_panel(self):
        if self.panel and tk.Toplevel.winfo_exists(self.panel):
            self.panel.lift()
            return
        t = self.panel = tk.Toplevel(self.app.root)
        t.title("Find")
        t.configure(bg=DARK["panel"]) ; t.resizable(False, False)
        self._entry = entry = ttk.Entry(t, width=54) ; entry.pack(padx=10, pady=(10,6))
        entry.insert(0, self.query); entry.focus_set()
        row = tk.Frame(t, bg=DARK["panel"]) ; row.pack(padx=10, pady=(0,6))
        self._case_var = case = tk.BooleanVar(value=self.case)
        self._regex_var = regex = tk.BooleanVar(value=self.regex)
        self._whole_var = whole = tk.BooleanVar(value=self.whole)
        self._summ_var  = summ  = tk.BooleanVar(value=self.in_summaries)
        for text_, var in (("Match case", case), ("Regex", regex), ("Whole word", whole), ("Search summaries", summ)):
            ttk.Checkbutton(row, text=text_, variable=var).pack(side="left", padx=4)
        btns = tk.Frame(t, bg=DARK["panel"]) ; btns.pack(fill="x", padx=10, pady=(4,10))
        ttk.Button(btns, text="Find Next (F3)", style="Dialog.TButton", command=self.find_next_from_panel).pack(side="left", padx=2)
        ttk.Button(btns, text="Find Prev (Shift+F3)", style="Dialog.TButton", command=self.find_prev_from_panel).pack(side="left", padx=2)
        ttk.Button(btns, text="Find All", style="Dialog.TButton", command=lambda: self.find_all_from_panel(mark=False)).pack(side="left", padx=2)
        ttk.Button(btns, text="Mark All", style="Dialog.TButton", command=lambda: self.find_all_from_panel(mark=True)).pack(side="left", padx=2)
        ttk.Button(btns, text="Clear Marks", style="Dialog.TButton", command=self.clear_marks).pack(side="left", padx=2)
        def on_close():
            try: t.destroy()
            finally:
                self.panel = None
                self.clear_highlights()
        t.protocol("WM_DELETE_WINDOW", on_close)
        entry.bind("<Return>", lambda e: self.find_next_from_panel())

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
        except Exception:
            pass

    # ---------- Actions ----------
    def find_all_from_panel(self, mark=False):
        self.commit_from_panel(); self.find_all(mark=mark)

    def find_next_from_panel(self):
        self.commit_from_panel(); self.find_next()

    def find_prev_from_panel(self):
        self.commit_from_panel(); self.find_prev()

    # ---------- Core logic ----------
    def _pattern(self):
        if not self.query:
            return None
        pat = self.query
        if not self.regex:
            pat = re.escape(pat)
        if self.whole:
            pat = r"\b" + pat + r"\b"
        flags = 0 if self.case else re.IGNORECASE
        try:
            return re.compile(pat, flags)
        except re.error:
            self.app._set_status("Invalid regex")
            return None

    def clear_highlights(self):
        self.text.tag_remove("search_hit", "1.0", tk.END)
        self.text.tag_remove("search_current", "1.0", tk.END)
        self.hits.clear()
        self.current_index = -1

    def _record_hits(self, pat, add_tags=True):
        """Record match ranges into self.hits.

        If add_tags is True, also apply the 'search_hit' tag to each range.
        Always re-syncs to the app's current content epoch.
        """
        self.clear_highlights()
        include_summ = self.in_summaries
        for ln in range(1, self.app.total_lines + 1):
            line_text = self.text.get(f"{ln}.0", f"{ln}.0 lineend")
            skip = 0 if include_summ else self.app.summary_prefix_by_line.get(ln, 0)
            if skip >= len(line_text):
                continue
            target = line_text[skip:]
            for m in pat.finditer(target):
                s_off = skip + m.start(); e_off = skip + m.end()
                start = f"{ln}.0+{s_off}c"; end = f"{ln}.0+{e_off}c"
                self.hits.append((start, end))
                if add_tags:
                    self.text.tag_add("search_hit", start, end)
        self._last_epoch = getattr(self.app, 'content_epoch', None)

    def _ensure_visible(self, index_str):
        line = int(float(self.text.index(index_str)))
        for blk in self.app.blocks:
            if blk.collapsed and blk.start < line <= blk.end:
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

    def find_all(self, mark=False):
        pat = self._pattern()
        if not pat:
            return
        self._record_hits(pat, add_tags=True)
        if self.hits:
            self._goto_hit(0)
        if mark:
            self.mark_hits_as_lines()

    def find_next(self):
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
