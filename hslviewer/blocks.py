import re
from typing import Iterable, List, Sequence, Tuple

from .rules import CATEGORY_RULES, PIPETTING_PATTERN


def classify_line(line: str, rules=CATEGORY_RULES) -> str:
    for rule in rules:
        if rule.pattern.search(line):
            return rule.name
    # Fallback for pipetting (kept from original logic)
    if re.search(PIPETTING_PATTERN, line, re.IGNORECASE):
        return "Pipetting"
    return "System/Other"


def classify_lines(lines: Sequence[str], rules=CATEGORY_RULES) -> List[str]:
    # 1-based categories list for easier integration with Tk text indices
    cats = [""] * (len(lines) + 1)
    for i, line in enumerate(lines, start=1):
        cats[i] = classify_line(line, rules)
    return cats


def block_ranges(categories_1based: Sequence[str]) -> List[Tuple[int, int, str]]:
    n = len(categories_1based) - 1
    out: List[Tuple[int, int, str]] = []
    if n <= 0:
        return out
    start = 1
    curr = categories_1based[1]
    for i in range(2, n + 1):
        if categories_1based[i] != curr:
            out.append((start, i - 1, curr))
            start = i
            curr = categories_1based[i]
    out.append((start, n, curr))
    return out


def summarize_block(block_lines: Iterable[str], category: str) -> str:
    blines = list(block_lines)
    try:
        if category == "CO-RE Gripper":
            return _summ_core(blines)
        if category == "Pipetting":
            return _summ_pipetting(blines)
        if category == "Heater/Shaker (HSL)":
            return _summ_hsl(blines)
        if category == "USER Trace":
            return ""  # suppress summaries for USER Trace
        if category == "Critical":
            return "Critical event(s)"
        return ""
    except Exception:
        return ""


def _summ_core(blines: Sequence[str]) -> str:
    events = []
    barcodes = []
    transports = 0
    for ln in blines:
        if "Transport - complete" in ln:
            transports += 1
        if "CO-RE Grip" not in ln or " - complete;" not in ln:
            continue
        # Collect event label
        m = re.search(r"CO-RE\s*Grip\s*:\s*([^;]+)\s*;", ln)
        if m:
            ev = m.group(1).strip()
            ev = re.sub(r"\s+", " ", ev)
            events.append(ev)
        # Collect barcode (if present)
        m2 = re.search(r"\bBarcode\s*:\s*([A-Za-z0-9_-]+)", ln)
        if m2:
            barcodes.append(m2.group(1).strip())
    parts = []
    if events:
        uniq = []
        seen = set()
        for e in events:
            if e not in seen:
                seen.add(e)
                uniq.append(e)
        parts.append(", ".join(uniq[:2]) + (" …" if len(uniq) > 2 else ""))
    if barcodes:
        parts.append(f"BC {barcodes[0]}" + (" …" if len(barcodes) > 1 else ""))
    if transports:
        parts.append(f"Transport ×{transports}")
    return "; ".join(parts) if parts else "Gripper activity"


def _summ_pipetting(blines: Sequence[str]) -> str:
    chan_pat = re.compile(
        r"channel\s*(\d+)\s*:\s*([^,>]+)\s*,\s*([A-Za-z]?\d+)\s*,\s*([\d\.]+)\s*uL",
        re.I,
    )
    asp_src = {}
    asp_vol = {}
    disp_dst = {}
    disp_vol = {}
    tip_ups = 0
    a96 = []  # (lab, wells)
    d96 = []  # (lab, wells)
    for ln in blines:
        if re.search(r"Aspirate", ln, re.I):
            for m in chan_pat.finditer(ln):
                ch, lab, well, vol = m.groups()
                lab = lab.strip()
                volf = float(vol) if re.match(r"^\d+(\.\d+)?$", vol) else 0.0
                asp_src[lab] = asp_src.get(lab, 0) + 1
                asp_vol[lab] = asp_vol.get(lab, 0.0) + volf
        elif re.search(r"Dispense", ln, re.I):
            for m in chan_pat.finditer(ln):
                ch, lab, well, vol = m.groups()
                lab = lab.strip()
                volf = float(vol) if re.match(r"^\d+(\.\d+)?$", vol) else 0.0
                disp_dst[lab] = disp_dst.get(lab, 0) + 1
                disp_vol[lab] = disp_vol.get(lab, 0.0) + volf
        if re.search(r"Tip\s*Pick\s*Up", ln, re.I) and re.search(r"complete\s*;", ln, re.I):
            chans = set(int(c) for c in re.findall(r"channel\s*(\d+)\s*:", ln, re.I))
            if chans:
                tip_ups += len(chans)
            elif re.search(r"\b96\s*Head\b", ln, re.I):
                tip_ups += 96
            elif re.search(r"\b8\s*Channel\b", ln, re.I):
                tip_ups += 8
            else:
                tip_ups += 1
        # 96-head aspirate/dispense capture
        if re.search(r"CO-RE\s*96\s*Head\s*Aspirate", ln, re.I) and re.search(
            r"complete\s*;", ln, re.I
        ):
            mlab = re.search(r"CO-RE\s*96\s*Head:\s*([^,>]+)", ln)
            lab = mlab.group(1).strip() if mlab else None
            wells = re.findall(r"channel\s*\d+\s*:\s*([A-H]\d{1,2})", ln, re.I)
            a96.append((lab, wells))
        if re.search(r"CO-RE\s*96\s*Head\s*Dispense", ln, re.I) and re.search(
            r"complete\s*;", ln, re.I
        ):
            mlab = re.search(r"CO-RE\s*96\s*Head:\s*([^,>]+)", ln)
            lab = mlab.group(1).strip() if mlab else None
            wells = re.findall(r"channel\s*\d+\s*:\s*([A-H]\d{1,2})", ln, re.I)
            d96.append((lab, wells))

    def summarize_top(dcount, dvol):
        if not dcount:
            return None
        top = sorted(dcount.items(), key=lambda kv: kv[1], reverse=True)[:2]
        parts = []
        for lab, n in top:
            avg = (dvol.get(lab, 0.0) / max(1, n))
            parts.append(f"{lab} (×{n}, ~{avg:.0f}µL)")
        return "; ".join(parts)

    s_src = summarize_top(asp_src, asp_vol)
    s_dst = summarize_top(disp_dst, disp_vol)
    pieces = []
    if a96 or d96:
        pairs = []
        n = max(len(a96), len(d96))
        for i in range(n):
            a = a96[i] if i < len(a96) else (None, [])
            d = d96[i] if i < len(d96) else (None, [])

            def span(ws):
                if not ws:
                    return None
                return (ws[0], ws[-1]) if len(ws) >= 2 else (ws[0], ws[0])

            sp = span(a[1]) or span(d[1])
            sp_s = f" ({sp[0]}–{sp[1]})" if sp else ""
            if a[0] and d[0]:
                pairs.append(f"{a[0]} → {d[0]}{sp_s}")
            elif a[0]:
                pairs.append(f"Aspirate {a[0]}{sp_s}")
            elif d[0]:
                pairs.append(f"Dispense {d[0]}{sp_s}")
        if pairs:
            pieces.append("; ".join(pairs[:2]) + (" …" if len(pairs) > 2 else ""))
    if s_src and s_dst:
        pieces.append(f"{s_src} → {s_dst}")
    elif s_dst:
        pieces.append(f"Dispense to {s_dst}")
    elif s_src:
        pieces.append(f"Aspirate from {s_src}")
    if tip_ups:
        pieces.append(f"tips ×{tip_ups}")
    return "; ".join(pieces) if pieces else "Pipetting"


def _summ_hsl(blines: Sequence[str]) -> str:
    ops = []
    nodes = []
    first_ts = last_ts = None
    dt_pat = re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?")
    for ln in blines:
        if "SetPlateLock" in ln:
            ops.append("Lock")
        if "StartShaker" in ln:
            ops.append("Start")
        if "StopAllShaker" in ln or "Terminate" in ln:
            ops.append("Stop")
        for m in re.finditer(r"USB node\s*\(\s*(\d+)\s*\)", ln):
            nodes.append(m.group(1))
        mdt = dt_pat.search(ln)
        if mdt:
            if not first_ts:
                first_ts = mdt.group(1) + " " + mdt.group(2)
            last_ts = mdt.group(1) + " " + mdt.group(2)
    ops_s = ", ".join(sorted(set(ops), key=ops.index)) or "HSL"
    nodes_s = (f" nodes {', '.join(sorted(set(nodes)))}" if nodes else "")
    dur_s = ""
    if first_ts and last_ts and last_ts != first_ts:
        dur_s = f" ({first_ts} → {last_ts})"
    return f"{ops_s}{nodes_s}{dur_s}"

