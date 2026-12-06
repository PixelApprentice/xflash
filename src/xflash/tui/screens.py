"""Screens: functions (app, width, height) -> list[str], registered by name.

Add one with:
    @screen("mine")
    def mine(app, w, h): return ["hello"]
and reach it with app.goto("mine"). Hardware detail pages need no code at all:
return a Page from the backend and it is drawn by the generic "page" screen.
"""
from __future__ import annotations

from typing import Callable

from .model import KV, Chart, Status  # noqa: F401
from .widgets import (bar, clamp, clip, cols, glyph, layout_page, pad, padl, render_block, render_blocks,
                      resample, sec, stext)
from .widgets import r_chart  # noqa: F401  (re-exported for custom screens)

SCREENS: dict = {}
PIXEL_SCREENS: dict = {}

_BAY_TITLES = {
    "BAT": "Battery wear & cycles",
    "SSD": "Storage SMART / NVMe",
    "MEM": "Installed vs usable RAM",
    "CPU": "Processor & temperature",
    "FAN": "Cooling & fan sensors",
    "DSP": "Display panel & EDID",
}


def screen(name: str, lens: str = "expert") -> Callable:
    def deco(fn):
        (PIXEL_SCREENS if lens == "pixel" else SCREENS)[name] = fn
        return fn
    return deco


@screen("home")
def home(app, w, h):
    th = app.th
    machine = (app.session.machine if app.session and app.session.machine else app.machine)
    left = render_block(th, KV("Machine", list(machine.items())), min(44, w)) if machine else [th.paint("t3", "no machine info")]

    if app.session:
        s = app.session
        c = app.counts()
        summary = [
            th.chip(s.verdict_status.role, f" {s.verdict_status.word} ") + " " + th.paint("t", s.verdict, bold=True),
            th.paint("t2", clip(s.verdict_note or f"{c['fail']} fail · {c['warn']} warn · {c['open']} open · {c['pass']} pass", w)),
            "",
            th.paint("t", "Navigate", bold=True) + th.paint("t3", "  (Tab cycles views · 1-9 jumps directly)"),
        ]
        for i, b in enumerate(app.bays()):
            summary.append(
                f"  {th.paint('w', str(i + 1))} {pad(b.name, 4)} {th.paint('t2', pad(_BAY_TITLES.get(b.name, b.name), 24))} "
                f"{stext(th, b.status, app.tick, True)}"
            )
        summary.append(
            f"  {th.paint('w', '7')} SPECS · Listing Check    {th.paint('w', '8')} SYS · OS/Boot    "
            f"{th.paint('w', '9')} COV · Test Coverage    {th.paint('w', 'r')} Rules"
        )
    else:
        summary = [
            th.paint("t", "Quick Start (Read-Only · Zero Disk Writes)", bold=True),
            th.paint("t2", "  Press s or Enter       Run live hardware inspection on this laptop"),
            th.paint("t2", "  :scan --claim-ram 16   Check seller listing claims vs real hardware"),
            th.paint("t2", "  :open <file.json>      Inspect a saved snapshot file"),
            th.paint("t2", "  v                      Switch between Pixel and Expert views"),
        ]

    sessions = [th.paint("t", "Saved Sessions", bold=True), th.paint("t3", "offline local storage"), ""]
    for r in app.history:
        sessions.append(th.chip("t3", f" {r.date} ") + th.paint("t3", f" {r.id}  ") + th.paint("c", f"{r.fail}f")
                        + th.paint("w", f"{r.warn}w"))
    if not app.history:
        sessions.append(th.paint("t3", "none yet · run :save after a scan"))
    sessions += ["", th.paint("t3", "Press d to diff two sessions." if app.command_available("diff")
                              else "Type :open <session-id> or :open <file.json>.")]

    cmds = [th.paint("t", "Commands", bold=True), ""]
    for name, desc in (("scan", "inspect now"), ("open", "load session"), ("specs", "listing check"),
                       ("coverage", "test coverage"), ("export", "json or html"),
                       ("save", "save to DB/USB"), ("serve", "local dashboard")):
        ok = app.command_available(name)
        cmds.append(th.chip("w" if ok else "t3", f" :{pad(name, 8)}") + th.paint("t3", " " + desc))

    if w < 104:
        out = [*summary, "", *left, "", *sessions, "", *cmds]
    else:
        top = summary + [""]
        grid = cols([left, sessions, cmds], [44, max(24, (w - 50) // 2)])
        out = [*top, *grid]
    vis, note = app.scroll_window(out, h)
    if note:
        app._scroll_note = note
    return vis


@screen("rules")
def rules(app, w, h):
    th = app.th
    if not app.session:
        return [th.paint("t3", "no session loaded, press s or type :scan to inspect this laptop")]
    shown = app.rules_filtered()
    app.sel = clamp(app.sel, 0, max(0, len(shown) - 1))
    c = app.counts()
    lw = min(54, w)
    stacked = w < lw + 46
    vw = clamp(max([4] + [len(f.value) for f in shown]), 4, 11)
    top_verdict = []
    if app.session and app.session.verdict:
        top_verdict = [th.chip(app.session.verdict_status.role, f" {app.session.verdict_status.word} ")
                       + " " + th.paint("t", app.session.verdict)]
    filter_note = " · issues only (!)" if app.issues_only else (f' · "{app.filter}"' if app.filter else "")
    left_head = top_verdict + [
        sec(th, "w", "RULES", f"{c['fail']} fail · {c['warn']} warn · {c['open']} open · {c['pass']} pass{filter_note}"),
        "",
    ]

    list_budget = max(3, (max(4, h // 3) if stacked else h) - len(left_head))
    top_idx = clamp(app.sel - list_budget // 2, 0, max(0, len(shown) - list_budget))
    left = list(left_head)
    for i in range(top_idx, min(len(shown), top_idx + list_budget)):
        f = shown[i]
        nw = max(8, lw - 2 - 2 - 6 - 2 - vw - 1)
        name = f.name if len(f.name) <= nw else f.name[:max(0, nw - 1)] + th.g["ell"]
        row = f"{th.paint('w', th.g['sel']) if i == app.sel else '  '}{glyph(th, f.status)} {pad(f.id, 6)}  " \
              f"{pad(name, nw)} {padl(f.value, vw)}"
        left.append(th.selected(row, lw) if i == app.sel else row)
    if not shown:
        left.append(th.paint("t3", f'  no rules match "{app.filter}"' if app.filter else "  no findings match current filter (press a for all)"))

    right = []
    if shown:
        f = shown[app.sel]
        blocks = f.blocks or [KV("Evaluation", [("Observed", f.value), ("Result", "@" + f.status.value)])]
        detail_w = min(62, w if stacked else w - lw - 3)
        detail_body = render_blocks(th, blocks, detail_w)
        avail = max(3, (h - len(left) - 2) if stacked else (h - 2))
        vis_detail, dnote = app.scroll_window(detail_body, avail, "detail_scroll", "_detail_max")
        hint = th.paint("t3", f"  [{dnote} · PgUp/Dn]") if dnote else ""
        right = [th.chip("w" if f.status in (Status.WARN, Status.FAIL, Status.CLAIM) else "t3", f" {f.id} ")
                 + " " + th.paint("t", f.title or f.name, bold=True) + hint, ""] + vis_detail
    return [*left, "", *right] if stacked else cols([left, right], [lw])


@screen("page")
def page(app, w, h):
    p = app.current_page()
    if p is None:
        return [app.th.paint("t3", "this page is not available")]
    th = app.th
    nav = th.paint("t3", f"Viewing: {p.title}  ·  [←/→] prev/next view  ·  [r] rules  ·  [7] specs  [8] sys  [9] cov  ·  [0/Esc] home")
    out = [nav, ""] + layout_page(th, p, w)
    if p.note:
        out += ["", th.paint("t3", p.note)]
    vis, note = app.scroll_window(out, h)
    if note:
        app._scroll_note = note
    return vis


@screen("scan")
def scan(app, w, h):
    th, sc = app.th, app.scan
    checks = sc.checks if sc else []
    done = sum(c.status not in (Status.QUEUED, Status.RUNNING) for c in checks)
    out = [
        sec(th, "w", "LIVE SCAN", "read-only probes · battery, SMART/NVMe, memory, CPU, thermals, display, OS"),
        "",
    ]
    for c in checks:
        if c.status is Status.RUNNING:
            t, text = "", th.paint("t", "reading hardware sensors...")
        elif c.status is Status.QUEUED:
            t, text = "", th.paint("t3", "queued")
        else:
            t, text = f"{c.seconds:g}s", th.paint("t2", c.text)
        out.append(f"{glyph(th, c.status, app.tick)} {pad(c.name, 16)} {padl(t, 4)}   {text}")
    if not checks:
        out.append(th.paint("t3", "waiting for the backend"))
    frac = done / len(checks) if checks else 0
    out += [""]
    if sc and len(sc.pulse) >= 2:
        out += render_block(th, Chart("PULSE", sc.pulse, 40, 60, "package temperature, °C", "0 s", "5 s"), w)
        out += [""]
    out += [f"overall  {bar(th, frac, 24, 'w')}  {round(frac * 100)} %  {done} of {len(checks)}",
            th.paint("t3", "no write is made to this machine · press Esc to stop and keep partial results")]
    return out
