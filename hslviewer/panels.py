from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from .theme import DARK


# ---------- Go To ----------
def open_goto(app):
    t = tk.Toplevel(app.root)
    t.title("Go To Line / Time")
    t.configure(bg=DARK["panel"]) ; t.resizable(False, False)
    row = tk.Frame(t, bg=DARK["panel"]) ; row.pack(padx=12, pady=12)
    tk.Label(row, text="Line #:", bg=DARK["panel"], fg=DARK["fg"]).grid(row=0, column=0, sticky="e")
    e_line = ttk.Entry(row, width=12) ; e_line.grid(row=0, column=1, padx=(6,18))
    tk.Label(row, text="Time:", bg=DARK["panel"], fg=DARK["fg"]).grid(row=0, column=2, sticky="e")
    time_values = _collect_time_strings(app, max_items=200)
    time_var = tk.StringVar()
    time_combo = ttk.Combobox(row, textvariable=time_var, values=time_values, width=28)
    time_combo.grid(row=0, column=3, padx=(6,0)) ; time_combo.configure(state="normal")
    hint = tk.Label(row, text="Formats: HH:MM:SS[.ms] or YYYY-MM-DD HH:MM:SS[.ms]", bg=DARK["panel"], fg=DARK["muted"]) ; hint.grid(row=1, column=0, columnspan=4, sticky="w", pady=(6,10))
    def go():
        _do_goto(app, e_line.get().strip(), time_var.get().strip())
    ttk.Button(row, text="Go", command=go).grid(row=2, column=3, sticky="e")
    e_line.focus_set(); time_combo.bind("<Return>", lambda e: go())


def _collect_time_strings(app, max_items=200):
    out = [] ; seen = set()
    # Prefer prebuilt time indexes if available
    if getattr(app, 'line_times', None) is not None or getattr(app, 'line_tod_seconds', None) is not None:
        def _fmt_dt(dt):
            if dt.microsecond:
                # trim trailing zeros for readability
                us = str(dt.microsecond).rstrip('0')
                return f"{dt.year:04d}-{dt.month:02d}-{dt.day:02d} {dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}.{us}"
            return f"{dt.year:04d}-{dt.month:02d}-{dt.day:02d} {dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}"
        def _fmt_tod(sec):
            h = int(sec // 3600); rem = sec - h * 3600
            m = int(rem // 60); s = rem - m * 60
            si = int(s); us = int(round((s - si) * 1_000_000))
            # handle rounding to next second
            if us >= 1_000_000:
                us = 0; si += 1; m += (si // 60); si %= 60; h += (m // 60); m %= 60
            if us:
                uss = str(us).rstrip('0')
                return f"{h:02d}:{m:02d}:{si:02d}.{uss}"
            return f"{h:02d}:{m:02d}:{si:02d}"
        for ln in range(1, app.total_lines + 1):
            val = None
            if getattr(app, 'line_times', None) and ln < len(app.line_times):
                dt = app.line_times[ln]
                if dt is not None:
                    val = _fmt_dt(dt)
            if val is None and getattr(app, 'line_tod_seconds', None) and ln < len(app.line_tod_seconds):
                s = app.line_tod_seconds[ln]
                if s is not None:
                    val = _fmt_tod(s)
            if val and val not in seen:
                seen.add(val); out.append(val)
                if len(out) >= max_items:
                    break
        return out
    # Fallback: read text and regex
    for ln in range(1, app.total_lines + 1):
        s = app.text.get(f"{ln}.0", f"{ln}.0 lineend")
        m = re.search(r'(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?)', s)
        if m:
            val = f"{m.group(1)} {m.group(2)}"
        else:
            m2 = re.search(r'\b(\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?)\b', s)
            if not m2:
                continue
            val = m2.group(1)
        if val not in seen:
            seen.add(val) ; out.append(val)
            if len(out) >= max_items:
                break
    return out


def _do_goto(app, line_str, time_str):
    if line_str:
        try:
            ln = int(line_str)
            ln = max(1, min(app.total_lines, ln))
            app._reveal_and_see_line(ln)
            return
        except Exception:
            pass
    if time_str:
        import datetime as _dt
        m = re.match(r'^\s*(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?\s*$', time_str)
        target_dt = None
        if m:
            ms = int((m.group(5) or '0').ljust(6, '0')[:6])
            try:
                target_dt = _dt.datetime(int(m.group(1)[:4]), int(m.group(1)[5:7]), int(m.group(1)[8:10]), int(m.group(2)), int(m.group(3)), int(m.group(4)), ms)
            except Exception:
                target_dt = None
        else:
            m2 = re.match(r'^\s*(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?\s*$', time_str)
            if m2:
                ms = int((m2.group(4) or '0').ljust(6, '0')[:6])
                try:
                    target_dt = _dt.datetime(1900, 1, 1, int(m2.group(1)), int(m2.group(2)), int(m2.group(3)), ms)
                except Exception:
                    target_dt = None
        if target_dt:
            if target_dt.year == 1900:
                tgt = target_dt.hour * 3600 + target_dt.minute * 60 + target_dt.second + target_dt.microsecond / 1e6
                best_ln = None; best_diff = None
                for ln in range(1, app.total_lines + 1):
                    s = app.line_tod_seconds[ln] if getattr(app, 'line_tod_seconds', None) and ln < len(app.line_tod_seconds) else None
                    if s is None:
                        continue
                    diff = abs(s - tgt)
                    if best_diff is None or diff < best_diff:
                        best_diff = diff; best_ln = ln
            else:
                best_ln = None; best_diff = None
                for ln in range(1, app.total_lines + 1):
                    dt = app.line_times[ln] if getattr(app, 'line_times', None) and ln < len(app.line_times) else None
                    if dt is None:
                        continue
                    diff = abs((dt - target_dt).total_seconds())
                    if best_diff is None or diff < best_diff:
                        best_diff = diff; best_ln = ln
            if best_ln:
                app._reveal_and_see_line(best_ln)
                return
    app._set_status("Go To: no valid line/time")


# ---------- Jump Palette ----------
def open_jump_palette(app):
    t = tk.Toplevel(app.root)
    t.title("Jump to Block")
    t.configure(bg=DARK["panel"]) ; t.geometry("+200+120") ; t.resizable(True, True)
    top = tk.Frame(t, bg=DARK["panel"]) ; top.pack(fill="x", padx=10, pady=(10,6))
    tk.Label(top, text="Filter:", bg=DARK["panel"], fg=DARK["fg"]).pack(side="left")
    entry = ttk.Entry(top, width=40) ; entry.pack(side="left", padx=(8,0), fill="x", expand=True)
    lst = tk.Listbox(t, bg=DARK["bg"], fg=DARK["fg"], selectbackground=DARK["accent_dim"], activestyle="none") ; lst.pack(fill="both", expand=True, padx=10, pady=(0,10))
    items = []
    for blk in app.blocks:
        header = app.text.get(f"{blk.start}.0", f"{blk.start}.0 lineend").strip()
        if blk.category == "USER Trace":
            # Show first trace command text, cleaned of framing characters
            trace_text = _extract_trace_text(header)
            label = f"[Trace] L{blk.start}-{blk.end}  {trace_text}"
        else:
            summ = blk.summary_text or ""
            label = f"[{blk.category}] L{blk.start}-{blk.end}  {summ or header}"
        items.append((label, blk.start))
    def refresh(filter_text):
        lst.delete(0, tk.END)
        ft = filter_text.strip().lower()
        for label, ln in items:
            if not ft:
                lst.insert(tk.END, label); continue
            pos = 0; ok = True; L = label.lower()
            for tok in ft.split():
                idx = L.find(tok, pos)
                if idx < 0:
                    ok = False; break
                pos = idx + len(tok)
            if ok:
                lst.insert(tk.END, label)
        if lst.size() > 0:
            lst.selection_set(0)
    def current_line_from_selection():
        sel = lst.curselection()
        if not sel:
            return None
        label = lst.get(sel[0])
        m = re.search(r'\bL(\d+)-', label)
        if not m:
            return None
        return int(m.group(1))
    def on_enter(_ev=None):
        ln = current_line_from_selection()
        if ln:
            app._reveal_and_see_line(ln); t.destroy()
    def on_key(_ev):
        refresh(entry.get())
    def on_click(_ev):
        on_enter()
    entry.bind("<KeyRelease>", on_key)
    lst.bind("<Double-1>", on_click)
    lst.bind("<Return>", on_enter)
    t.bind("<Return>", on_enter)
    refresh(""); entry.focus_set()


def _extract_trace_text(line: str) -> str:
    # Expect formats like: "USER : Trace ..."; capture text after 'Trace'
    m = re.search(r"USER\s*:\s*Trace\s*[:-]?\s*(.*)$", line, re.IGNORECASE)
    s = m.group(1).strip() if m else line
    # Remove framing characters and excessive dashes/equals/asterisks/underscores
    s = re.sub(r"^[\-=_*\s]+|[\-=_*\s]+$", "", s)
    s = re.sub(r"[\-=_*]{2,}", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


# ---------- Outline view ----------
def ensure_outline_widgets(app):
    if hasattr(app, "outline_frame"):
        return
    app.outline_frame = ttk.Frame(app.main_pane)
    top = tk.Frame(app.outline_frame, bg=DARK["panel"]) ; top.pack(fill="x")
    tk.Label(top, text="Outline", bg=DARK["panel"], fg=DARK["fg"], font=("Segoe UI", 11, "bold")).pack(side="left", padx=10, pady=6)
    app.outline_list = tk.Listbox(app.outline_frame, bg=DARK["bg"], fg=DARK["fg"], selectbackground=DARK["accent_dim"], activestyle="none", width=34)
    app.outline_list.pack(fill="both", expand=True, padx=8, pady=(0,8))
    app.outline_list.bind("<Double-1>", lambda e: outline_jump(app))
    app.outline_list.bind("<Return>", lambda e: outline_jump(app))
    app.main_pane.insert(0, app.outline_frame, weight=1)


def refresh_outline(app):
    if not getattr(app, "outline_list", None):
        return
    app.outline_list.delete(0, tk.END)
    for blk in app.blocks:
        header = app.text.get(f"{blk.start}.0", f"{blk.start}.0 lineend").strip()
        summ = blk.summary_text or ""
        tag = " (hidden)" if getattr(blk, "hidden", False) else (" (collapsed)" if blk.collapsed else "")
        label = f"[{blk.category}] L{blk.start}-{blk.end}{tag}  {summ or header}"
        app.outline_list.insert(tk.END, label)


def outline_jump(app):
    sel = app.outline_list.curselection()
    if not sel:
        return
    text = app.outline_list.get(sel[0])
    m = re.search(r'\bL(\d+)-', text)
    if not m:
        return
    ln = int(m.group(1))
    app._reveal_and_see_line(ln)
