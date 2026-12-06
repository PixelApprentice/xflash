"""Pixel-lens screens: the XFLASH banner, bay tiles, rules, detail pages and the live scan.

Designed for Unicode terminals of PIXEL_MIN (120 x 34)+ in auto mode, while also
adapting cleanly to narrow or shorter terminals if explicitly selected with `v`.
"""
from __future__ import annotations

from .model import KV, Status
from .pixel import (BAY_SPRITES, accent_role, bigtext, fan_deg, fit_big, panel, pixel_chart, segments,
                    side_by_side, sprite_lines)
from .screens import screen
from .widgets import clamp, clip, cols, glyph, pad, padl, render_blocks, stext, vlen

PIXEL_MIN = (120, 34)
BANNER_ROWS = 6

_BAY_DESCRIPTIONS = {
    "BAT": "Battery",
    "SSD": "Storage",
    "MEM": "Memory",
    "CPU": "Processor",
    "FAN": "Cooling",
    "DSP": "Display",
}


def _dim(th, s):
    return th.paint("t3", s)


def banner(app, W: int) -> list:
    """Laptop sprite + XFLASH wordmark on the left, live machine/verdict summary on the right."""
    th, s = app.th, app.session
    wordmark = bigtext(th, "XFLASH", "w", 2) + [_dim(th, "check before you pay · offline · read only")]
    left = side_by_side(sprite_lines(th, "laptop"), wordmark, gap=2) if W >= 108 else wordmark
    left = (left + [""] * BANNER_ROWS)[:BANNER_ROWS]
    lw = max(vlen(x) for x in left)
    if W - lw < 36:
        return ["  " + x for x in left]
    c = app.counts()
    info = [th.paint("t", s.title if s else (app.machine.get("Product") or app.machine.get("System") or "no session loaded"), bold=True),
            _dim(th, (f"session {s.id}" if s else "press s to inspect · :open <file> to load")
                 + f" · {app.backend.name} backend")]
    if s and s.verdict:
        info.append(th.chip(s.verdict_status.role, f" {s.verdict_status.word} ") + " " + th.paint("t", s.verdict))
        info.append(th.paint("c", f"{c['fail']} fail") + _dim(th, " · ") + th.paint("w", f"{c['warn']} warn")
                    + _dim(th, " · ") + _dim(th, f"{c['open']} open") + _dim(th, " · ") + th.paint("p", f"{c['pass']} pass")
                    + (_dim(th, " · " + s.verdict_note) if s.verdict_note and W >= 145 else ""))
    else:
        info += ["", ""]
    mini = "  ".join(th.paint("w" if i == app.bay else "t3", f"{i + 1}") + glyph(th, b.status, app.tick)
                     for i, b in enumerate(app.bays()))
    info += [mini + "  " + _dim(th, "7-9 specs/sys/cov · r rules"), (th.chip("c", " DEMO DATA ") if app.backend.is_demo else "")]
    return ["  " + pad(a, lw) + "   " + b for a, b in zip(left, info + [""] * BANNER_ROWS)]


def tile(app, i: int, bay, tw: int, selected: bool) -> list:
    th = app.th
    inner = tw - 4
    spr_name = bay.sprite or BAY_SPRITES.get(bay.name, "chip")
    spinning = spr_name == "fan" and bay.status not in (Status.IDLE, Status.QUEUED, Status.OPEN)
    use_sprite = tw >= 32
    desc = _BAY_DESCRIPTIONS.get(bay.name, "")
    if use_sprite:
        spr = sprite_lines(th, spr_name, accent_role(bay.status), fan_deg(app.tick) if spinning else 0)
        sw = 17
        role = bay.value_role or (bay.status.role if bay.status.role != "t3" else "t")
        big, rest = fit_big(th, bay.big or bay.value, inner - sw, role)
        head_tag = f"{i + 1} {bay.name}" + (f" · {desc}" if desc and not rest and tw >= 38 else "")
        label = th.paint("w" if selected else "t2", head_tag, bold=True) + (("  " + _dim(th, rest)) if rest else "")
        right = [label] + big + [_dim(th, bay.sub)]
        top = (side_by_side([pad(x, sw - 1) for x in spr], right, 1) + [""] * 5)[:5]
    else:
        role = bay.value_role or (bay.status.role if bay.status.role != "t3" else "t")
        label = th.paint("w" if selected else "t2", f"{i + 1} {bay.name} {desc}".strip(), bold=True)
        top = [label, th.paint(role, bay.big or bay.value, bold=True), _dim(th, bay.sub)]
    g = bay.gauge if bay.gauge is not None else bay.bar
    gauge_cells = max(4, (inner + 1) // 3)
    gauge = segments(th, g, gauge_cells, accent_role(bay.status), None) if g is not None else _dim(th, " ")
    status = stext(th, bay.status, app.tick, True) + ((" " + _dim(th, bay.note)) if bay.note else "")
    return panel(th, top + [gauge, status], tw, "w" if selected else "ls")


@screen("home", lens="pixel")
def p_home(app, w, h):
    th, bays = app.th, app.bays()
    ncols = 3 if w >= 102 else (2 if w >= 64 else 1)
    tw = max(20, (w - (ncols - 1)) // ncols)
    out = []
    for r in range(0, len(bays), ncols):
        tiles = [tile(app, r + k, b, tw, r + k == app.bay) for k, b in enumerate(bays[r:r + ncols])]
        out += cols(tiles, [tw] * len(tiles), gap=1)

    if app.session:
        s = app.session
        summary = th.paint("t2", "NAVIGATE ", bold=True) + _dim(th, "1-6 Hardware Bays · r Findings · 7 Listing Specs · 8 System/OS · 9 Test Coverage · Tab cycle")
        verdict_line = th.paint("t2", "SUMMARY  ", bold=True) + th.paint("t", s.verdict_note or s.verdict)
        footer_rows = [verdict_line, summary]
    else:
        footer_rows = [
            th.paint("t2", "QUICK START ", bold=True) + th.paint("t", "Press s or Enter for live read-only scan · :scan --claim-ram 16 to verify a listing"),
        ]
    sess = "  ".join(th.chip("t3", f" {x.date} ") + _dim(th, f" {x.id} ") + th.paint("c", f"{x.fail}f")
                     + th.paint("w", f"{x.warn}w") for x in app.history) or _dim(th, "none yet (press :save after scan)")
    cmds = "  ".join(th.paint("w" if app.command_available(n) else "t3", ":" + n)
                     for n in ("scan", "open", "specs", "coverage", "export", "save", "serve"))
    footer_rows += [th.paint("t2", "SESSIONS ", bold=True) + sess, th.paint("t2", "COMMANDS ", bold=True) + cmds]
    out += panel(th, footer_rows, w)

    vis, note = app.scroll_window(out, h)
    if note:
        app._scroll_note = note
    return vis


@screen("rules", lens="pixel")
def p_rules(app, w, h):
    th = app.th
    if not app.session:
        return panel(th, [_dim(th, "no session loaded, press s or type :scan to inspect this laptop")], w)
    shown = app.rules_filtered()
    app.sel = clamp(app.sel, 0, max(0, len(shown) - 1))
    c = app.counts()
    stacked = w < 100
    filter_tag = " · issues only (!)" if app.issues_only else (f' · "{app.filter}"' if app.filter else "")
    head_left = th.paint("w", "RULES", bold=True) + " " + _dim(th, f"{c['fail']} fail · {c['warn']} warn · {c['open']} open{filter_tag}")

    if stacked:
        top_ph = clamp(min(len(shown) + 3, max(5, h // 3)), 5, max(5, h - 8))
        bot_ph = max(4, h - top_ph - 2)
        li = w - 4
        idw = clamp(max([6] + [len(f.id) for f in shown]), 6, 20)
        vw = clamp(max([4] + [len(f.value) for f in shown]), 4, 11)
        left = [head_left, ""]
        visible = max(2, top_ph - len(left))
        top = clamp(app.sel - visible // 2, 0, max(0, len(shown) - visible))
        for i in range(top, min(len(shown), top + visible)):
            f = shown[i]
            nw = max(8, li - 2 - 2 - idw - 2 - vw - 1)
            name = f.name if len(f.name) <= nw else f.name[:nw - 1] + th.g["ell"]
            row = (th.paint("w", th.g["sel"]) if i == app.sel else "  ") + glyph(th, f.status) + " " + th.paint("t", pad(f.id, idw)) \
                + "  " + pad(name, nw) + " " + _dim(th, padl(f.value, vw))
            left.append(th.selected(row, li) if i == app.sel else row)
        if not shown:
            left.append(_dim(th, "  no findings match filter (press a for all)"))
        right, role = [], "ls"
        if shown:
            f = shown[app.sel]
            role = {Status.WARN: "w", Status.FAIL: "c", Status.CLAIM: "c"}.get(f.status, "ls")
            blocks = f.blocks or [KV("", [("Observed", f.value), ("Result", "@" + f.status.value)])]
            body = render_blocks(th, blocks, w - 4, "pixel", app.tick)
            vis_body, dnote = app.scroll_window(body, max(2, bot_ph - 2), "detail_scroll", "_detail_max")
            dtag = _dim(th, f" [{dnote} · PgUp/Dn]") if dnote else _dim(th, " [Enter opens bay]")
            right = [th.chip("w" if role == "w" else "t3", f" {f.id} ") + " " + th.paint("t", f.title or f.name, bold=True) + dtag, ""] + vis_body
        return panel(th, (left + [""] * top_ph)[:top_ph], w, "ls") + panel(th, (right + [""] * bot_ph)[:bot_ph], w, role)

    ph = max(4, h - 2)
    idw = clamp(max([6] + [len(f.id) for f in shown]), 6, 24)
    lw = clamp(int(w * 0.44), 46, 62)
    li = lw - 4
    vw = clamp(max([4] + [len(f.value) for f in shown]), 4, 11)
    left = [head_left, ""]
    visible = max(3, ph - len(left))
    top = clamp(app.sel - visible // 2, 0, max(0, len(shown) - visible))
    for i in range(top, min(len(shown), top + visible)):
        f = shown[i]
        nw = max(8, li - 2 - 2 - idw - 2 - vw - 1)
        name = f.name if len(f.name) <= nw else f.name[:nw - 1] + th.g["ell"]
        row = (th.paint("w", th.g["sel"]) if i == app.sel else "  ") + glyph(th, f.status) + " " + th.paint("t", pad(f.id, idw)) \
            + "  " + pad(name, nw) + " " + _dim(th, padl(f.value, vw))
        left.append(th.selected(row, li) if i == app.sel else row)
    if not shown:
        left.append(_dim(th, f'  no rules match "{app.filter}"' if app.filter else "  no findings match filter (press a for all)"))
    right, role = [], "ls"
    if shown:
        f = shown[app.sel]
        role = {Status.WARN: "w", Status.FAIL: "c", Status.CLAIM: "c"}.get(f.status, "ls")
        blocks = f.blocks or [KV("", [("Observed", f.value), ("Result", "@" + f.status.value)])]
        body = render_blocks(th, blocks, w - lw - 1 - 4, "pixel", app.tick)
        vis_body, dnote = app.scroll_window(body, max(2, ph - 2), "detail_scroll", "_detail_max")
        dtag = _dim(th, f" [{dnote} · PgUp/Dn]") if dnote else _dim(th, " [Enter bay]")
        right = [th.chip("w" if role == "w" else "t3", f" {f.id} ") + " " + th.paint("t", f.title or f.name, bold=True) + dtag, ""] + vis_body
    lp = panel(th, (left + [""] * ph)[:ph], lw, "ls")
    rp = panel(th, (right + [""] * ph)[:ph], w - lw - 1, role)
    return cols([lp, rp], [lw], gap=1)


@screen("page", lens="pixel")
def p_page(app, w, h):
    th, p = app.th, app.current_page()
    if p is None:
        return panel(th, [_dim(th, "this page is not available")], w)
    columns = [c for c in (p.pixel_columns or p.columns) if c]
    ph = max(4, h - 2)
    if not columns:
        return panel(th, [_dim(th, "this page has no content")], w)
    n = len(columns)
    if n == 1 or w < 96:
        all_blocks = [b for col in columns for b in col] if (n > 1 and w < 96) else columns[0]
        lines = render_blocks(th, all_blocks, w - 4, "pixel", app.tick)
        if p.rules_hint:
            lines += ["", _dim(th, f"press r for the related finding ({p.rules_hint})")]
        if p.note:
            lines += ["", _dim(th, p.note)]
        vis, note = app.scroll_window(lines, max(2, ph - 1))
        if note:
            app._scroll_note = note
        nav = _dim(th, f"{p.title}" + (f" [{note} · ↑/↓/PgDn]" if note else "") + "  ←/→ prev/next  7-9 specs/sys/cov")
        return panel(th, ([nav] + vis + [""] * ph)[:ph], w, p.accent or "ls")
    elif n == 2:
        lw = max(40, min(w - 40, int(w * 0.52)))
        widths = [lw, w - lw - 1]
    else:
        widths = [(w - (n - 1)) // n] * n

    rendered = []
    for i, col in enumerate(columns):
        lines = render_blocks(th, col, widths[i] - 4, "pixel", app.tick)
        if i == n - 1 and p.rules_hint:
            lines += ["", _dim(th, f"press r for the related finding ({p.rules_hint})")]
        if i == n - 1 and p.note:
            lines += ["", _dim(th, p.note)]
        rendered.append(lines)

    tallest = max((len(lines) for lines in rendered), default=0)
    max_off = max(0, tallest - ph)
    app._scroll_max = max_off
    app.scroll = clamp(app.scroll, 0, max_off)
    if max_off > 0:
        app._scroll_note = f"lines {app.scroll + 1}-{min(tallest, app.scroll + ph)}/{tallest}"

    panels = []
    for i, lines in enumerate(rendered):
        role = p.accent if (i == n - 1 and p.accent) else "ls"
        slice_off = min(app.scroll, max(0, len(lines) - ph))
        vis = lines[slice_off:slice_off + ph]
        panels.append(panel(th, (vis + [""] * ph)[:ph], widths[i], role))
    return cols(panels, widths[:-1] + [widths[-1]], gap=1)


@screen("scan", lens="pixel")
def p_scan(app, w, h):
    th, sc = app.th, app.scan
    checks = sc.checks if sc else []
    ph = max(4, h - 2)
    done = sum(c.status not in (Status.QUEUED, Status.RUNNING) for c in checks)
    frac = done / len(checks) if checks else 0
    left = [th.paint("w", "LIVE SCAN LOG", bold=True) + " " + _dim(th, "read-only hardware probes"), ""]
    for c in checks:
        if c.status is Status.RUNNING:
            t, text = "", th.paint("t", "reading sensors...")
        elif c.status is Status.QUEUED:
            t, text = "", _dim(th, "queued")
        else:
            t, text = f"{c.seconds:g}s", _dim(th, c.text)
        left.append(f"{glyph(th, c.status, app.tick)} {pad(c.name, 16)} {padl(t, 4)}   {text}")
    if not checks:
        left.append(_dim(th, "waiting for backend..."))

    if w < 96:
        left += ["", th.paint("t2", "overall", bold=True) + f"  {round(frac * 100)} %  {done} of {len(checks)}",
                 segments(th, frac, max(6, (w - 8) // 3), "w"), "", _dim(th, "no write is made to this machine")]
        return panel(th, (left + [""] * ph)[:ph], w, "ls")

    lw = clamp(int(w * 0.55), 48, w - 40)
    rw = w - lw - 1
    right = [th.paint("w", "PULSE", bold=True) + " " + _dim(th, "package temperature, °C")]
    if sc and len(sc.pulse) >= 2:
        right += pixel_chart(th, sc.pulse, 40, 60, rw - 4, 8, "w", "0 s", "5 s")
    else:
        right += [_dim(th, "Probing battery ACPI/WMI, NVMe/SATA SMART, memory,"),
                  _dim(th, "CPU topology, display EDID, thermals, and OS/boot.")]
    right += ["", th.paint("t2", "overall", bold=True) + f"  {round(frac * 100)} %  {done} of {len(checks)}",
              segments(th, frac, max(6, (rw - 4 + 1) // 3), "w"), "",
              _dim(th, "no write is made to this machine · Esc stops")]
    return cols([panel(th, (left + [""] * ph)[:ph], lw, "ls"), panel(th, (right + [""] * ph)[:ph], rw, "w")], [lw], gap=1)
