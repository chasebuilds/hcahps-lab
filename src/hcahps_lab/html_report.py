"""Self-contained HTML report: inline SVG charts, tabs, light and dark, no external assets."""

from __future__ import annotations

import math
from html import escape
from typing import Any

from hcahps_lab import __version__
from hcahps_lab._style import CSS as BASE_CSS
from hcahps_lab.analysis import DIMENSIONS, Analysis, rule_counts
from hcahps_lab.items import Measure
from hcahps_lab.reports import NOTE, eq_text, p_text, story_rate
from hcahps_lab.rules import RULES
from hcahps_lab.stats import median

TABS = (("overview", "Overview"), ("scores", "Scores"), ("groups", "Groups"),
        ("units", "Units"), ("trends", "Trends"), ("drivers", "Drivers"),
        ("comments", "Comments"), ("quality", "Quality"))
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

EXTRA_CSS = """
.tb{fill:var(--ok)}.mb{fill:var(--warn)}.bb{fill:var(--bad)}
.sw.tb{background:var(--ok)}.sw.mb{background:var(--warn)}.sw.bb{background:var(--bad)}
.track{fill:var(--track)}
.vtabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.vtabs button{border:1px solid var(--edge);background:var(--pill);color:var(--ink);
border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
.vtabs button.on{background:var(--pill-on);color:var(--pill-on-ink)}
.callout{border-left:4px solid var(--accent);padding:8px 14px;margin:0 0 14px;font-size:14px}
.take{font-size:15px;font-weight:600;margin:0 0 10px}
.cl{stroke:var(--muted);stroke-width:1.2;stroke-dasharray:4 3}
.lim{fill:none;stroke:var(--blue);stroke-width:1.4}
.base{stroke:var(--muted);stroke-width:1}
.gap{stroke:var(--muted);stroke-width:2;stroke-linecap:round}
.dot{fill:var(--accent)}.dot.late{fill:var(--bad)}.dot.run{fill:var(--warn)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:12px}
.sup{color:var(--muted);font-style:italic}
.quad{fill:var(--muted);opacity:.08}
.dlab{paint-order:stroke;stroke:var(--halo);stroke-width:4px;stroke-linejoin:round}
.qlab{fill:var(--muted);font-size:11px;letter-spacing:.08em;text-transform:uppercase}
.fig{overflow-x:auto}.fig>svg{min-width:560px;display:block}
.onechart{max-width:420px}.onechart.wide{max-width:780px}
.ex{margin:2px 0;color:var(--muted);font-size:12.5px}
.swl{display:inline-block;width:18px;height:0;margin-right:5px;vertical-align:3px;
border-top:2px solid var(--accent)}
.swl.cl{border-top:1.5px dashed var(--muted)}.swl.lim{border-top:2px solid var(--blue)}
.swl.gap{width:2px;height:8px;border:0;background:var(--muted);vertical-align:-1px}
.sw.dot{border-radius:50%;background:var(--accent)}.sw.run{background:var(--warn)}
.sw.late{background:var(--bad)}
.legend+.vtabs{margin-top:12px}
"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=%TABS%;
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[href="#'+x+'"]');if(a)a.classList.toggle('on',x===id);});}
window.addEventListener('hashchange',function(){show(location.hash.slice(1));});
show(location.hash.slice(1));window.scrollTo(0,0);
setTimeout(function(){window.scrollTo(0,0);},0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
function group(sel,attr,panel){document.querySelectorAll(sel+' button').forEach(function(b){
b.addEventListener('click',function(){var k=b.getAttribute(attr);
document.querySelectorAll(sel+' button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll(panel).forEach(function(pn){pn.hidden=pn.getAttribute(attr)!==k;});});});}
group('#dfilter','data-d','.dpanel');
group('#sfilter','data-s','.spanel');
document.querySelectorAll('#rfilter button').forEach(function(b){
b.addEventListener('click',function(){var r=b.getAttribute('data-k');
document.querySelectorAll('#rfilter button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll('#issuetable tbody tr').forEach(function(tr){
tr.hidden=!(r==='all'||tr.getAttribute('data-rule')===r);});});});
})();
""".replace("%TABS%", "[" + ",".join(f"'{k}'" for k, _ in TABS) + "]")


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _f(v: float | None, nd: int = 1, suffix: str = "") -> str:
    return "-" if v is None else f"{v:.{nd}f}{suffix}"


def _pt(xy: tuple[float, float]) -> str:
    return f"{xy[0]:.1f},{xy[1]:.1f}"


def _take(text: str) -> str:
    return f'<p class="take">{_e(text)}</p>'


def _tile(k: str, v: str, hi: bool = False) -> str:
    return (f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
            f'<div class="v">{_e(v)}</div></div>')


def _table(headers: list[str], rows: list[list[Any]], left: int = 1, ids: list[str] | None = None,
           table_id: str = "", raw: bool = False) -> str:
    """A table in a horizontal scroller; the first `left` columns are text, the rest numbers."""
    head = "".join(f'<th scope="col" class="{"" if i < left else "n"}">{_e(h)}</th>'
                   for i, h in enumerate(headers))
    body = ""
    for r, row in enumerate(rows):
        attr = f' data-rule="{_e(ids[r])}"' if ids else ""
        cells = "".join(f'<td class="{"" if i < left else "n"}">{c if raw else _e(c)}</td>'
                        for i, c in enumerate(row))
        body += f"<tr{attr}>{cells}</tr>"
    tid = f' id="{table_id}"' if table_id else ""
    return f'<div class="scroll"><table{tid}><thead><tr>{head}</tr></thead><tbody>{body}' \
           "</tbody></table></div>"


def _cell(c: dict[str, Any]) -> str:
    return (f'<span class="sup">n={c["n"]}, suppressed</span>' if c["suppressed"]
            else f'{c["top"]:.1f}')


def _fig(svg: str) -> str:
    """Wrap a wide chart so a phone scrolls it sideways instead of shrinking its text."""
    return f'<div class="fig">{svg}</div>'


def stack_svg(rows: list[tuple[str, dict[str, Any]]], label_w: int = 190) -> str:
    """Top, middle and bottom box as one horizontal stacked bar per row."""
    w, bar, gap = 640, 18, 10
    h = len(rows) * (bar + gap) + 8
    inner = w - label_w - 70
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" '
           'aria-label="Top, middle and bottom box by measure">']
    for i, (label, c) in enumerate(rows):
        y = 4 + i * (bar + gap)
        out.append(f'<text x="0" y="{y + 13}">{_e(label)}</text>')
        if c["suppressed"]:
            out.append(f'<rect class="track" x="{label_w}" y="{y}" width="{inner}" '
                       f'height="{bar}" rx="5"/><text class="muted" x="{label_w + 8}" '
                       f'y="{y + 13}">suppressed, n={c["n"]}</text>')
            continue
        x = float(label_w)
        for cls, key in (("tb", "top"), ("mb", "middle"), ("bb", "bottom")):
            wd = inner * c[key] / 100
            out.append(f'<rect class="{cls}" x="{x:.1f}" y="{y}" width="{wd:.1f}" '
                       f'height="{bar}"/>')
            x += wd
        out.append(f'<text x="{label_w + inner + 6}" y="{y + 13}">{c["top"]:.1f}%</text>')
    out.append("</svg>")
    return "".join(out)


def hbar_svg(items: list[tuple[str, float, str]], title: str, label_w: int = 170,
             maxv: float | None = None, suffix: str = "") -> str:
    """Plain horizontal bars: label, value, optional text override."""
    w, bar, gap = 640, 16, 9
    top = max([v for _, v, _ in items] + [1e-9]) if maxv is None else maxv
    inner = w - label_w - 90
    h = len(items) * (bar + gap) + 6
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(title)}">']
    for i, (label, v, txt) in enumerate(items):
        y = 3 + i * (bar + gap)
        out.append(f'<text x="0" y="{y + 12}">{_e(label)}</text>'
                   f'<rect class="track" x="{label_w}" y="{y}" width="{inner}" height="{bar}" '
                   f'rx="5"/><rect class="bar" x="{label_w}" y="{y}" '
                   f'width="{max(0.0, inner * v / top):.1f}" height="{bar}" rx="5"/>'
                   f'<text x="{label_w + inner + 6}" y="{y + 12}">{_e(txt or f"{v:g}{suffix}")}'
                   "</text>")
    out.append("</svg>")
    return "".join(out)


def _y_range(vals: list[float]) -> tuple[float, float]:
    lo = max(0.0, (min(vals) // 10) * 10 - (10 if min(vals) % 10 < 3 else 0))
    hi = min(100.0, (max(vals) // 10 + 1) * 10)
    if hi - lo < 20:
        lo, hi = (lo, lo + 20) if lo + 20 <= 100 else (80.0, 100.0)
    return lo, hi


def pchart_svg(ch: dict[str, Any], label: str) -> str:
    """One p-chart. The line breaks at months too small to plot; those months get a grey tick
    on the axis instead of a point. Limits are drawn per month, since they depend on that n."""
    w, h, ml, mr, mt, mb = 360, 190, 34, 8, 10, 26
    pts = ch["points"]
    vals = [p[k] for p in pts for k in ("p", "ucl", "lcl") if p[k] is not None]
    if not vals:
        return (f'<div class="chartbox"><h3>{_e(label)}</h3><p class="note">Too few months '
                "above the minimum n for a chart.</p></div>")
    lo, hi = _y_range(vals)
    slot = (w - ml - mr) / len(pts)

    def xy(i: int, v: float) -> tuple[float, float]:
        return ml + slot * (i + 0.5), mt + (h - mt - mb) * (1 - (v - lo) / (hi - lo))

    base = h - mb
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" '
           f'aria-label="p-chart for {_e(label)}">']
    for g in range(int(lo), int(hi) + 1, 10 if hi - lo <= 60 else 20):
        _, y = xy(0, g)
        out.append(f'<line class="axis" x1="{ml}" x2="{w - mr}" y1="{y:.1f}" y2="{y:.1f}"/>'
                   f'<text class="muted" x="{ml - 4}" y="{y + 4:.1f}" text-anchor="end">{g}</text>')
    out.append(f'<line class="base" x1="{ml}" x2="{w - mr}" y1="{base}" y2="{base}"/>')
    for i, p in enumerate(pts):
        x, _ = xy(i, lo)
        mm = MONTHS[int(p["month"][5:]) - 1]
        out.append(f'<text class="muted" x="{x:.1f}" y="{h - 8}" text-anchor="middle">{mm}</text>')
    if ch["center"] is not None:
        _, y = xy(0, ch["center"])
        out.append(f'<line class="cl" x1="{ml}" x2="{w - mr}" y1="{y:.1f}" y2="{y:.1f}"/>')
        steps = []
        for i, p in enumerate(pts):
            if p["ucl"] is None:
                continue
            x0 = ml + slot * i + slot * 0.12
            for key in ("ucl", "lcl"):
                steps.append(f"M{x0:.1f},{xy(i, p[key])[1]:.1f}h{slot * 0.76:.1f}")
        out.append(f'<path class="lim" d="{"".join(steps)}"/>')
    segment: list[str] = []
    segments: list[list[str]] = []
    for i, p in enumerate(pts):
        if p["p"] is None:
            segments.append(segment)
            segment = []
        else:
            segment.append(_pt(xy(i, p["p"])))
    segments.append(segment)
    out += [f'<polyline class="ln l0" points="{" ".join(s)}"/>' for s in segments if len(s) > 1]
    gaps = []
    for i, p in enumerate(pts):
        x, y = xy(i, p["p"] if p["p"] is not None else lo)
        if p["p"] is None:
            gaps.append(MONTHS[int(p["month"][5:]) - 1])
            out.append(f'<line class="gap" x1="{x:.1f}" x2="{x:.1f}" y1="{base - 5}" '
                       f'y2="{base}"><title>{p["month"]}: n={p["n"]}, too few to plot'
                       "</title></line>")
            continue
        cls = {"limit": " late", "run": " run"}.get(p["signal"], "")
        out.append(f'<circle class="dot{cls}" cx="{x:.1f}" cy="{y:.1f}" r="4"><title>'
                   f'{p["month"]}: {p["p"]:.1f}% top-box, n={p["n"]}</title></circle>')
    out.append("</svg>")
    notes = []
    if ch["runs"]:
        r = ch["runs"][0]
        notes.append(f'Signal: {r["length"]} months {r["side"]} the center line, '
                     f'{r["start"]} to {r["end"]}.')
    beyond = [MONTHS[int(p["month"][5:]) - 1] for p in pts if p["signal"] == "limit"]
    if beyond:
        notes.append(f'Beyond a limit: {", ".join(beyond)}.')
    if gaps:
        notes.append(f'Not plotted, too few returns: {", ".join(gaps)}.')
    note = f'<p class="note">{" ".join(notes)}</p>' if notes else ""
    return f'<div class="chartbox"><h3>{_e(label)}</h3>{"".join(out)}{note}</div>'


def heat_svg(an: Analysis) -> str:
    ms = an.schema.measures
    cw, ch, lw, top = 74, 30, 70, 34
    w, h = lw + cw * len(ms), top + ch * len(an.policy.units) + 6
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" '
           'aria-label="Unit minus rest of hospital, top-box points">']
    for j, m in enumerate(ms):
        out.append(f'<text class="muted" x="{lw + cw * j + cw / 2}" y="{top - 14}" '
                   f'text-anchor="middle">{_e(m.short)}</text>')
    by = {(c["unit"], c["measure"]): c for c in an.comparisons}
    for i, u in enumerate(an.policy.units):
        y = top + ch * i
        out.append(f'<text x="0" y="{y + 19}">{_e(u)}</text>')
        for j, m in enumerate(ms):
            c = by[(u, m.id)]
            x = lw + cw * j
            if not c["tested"]:
                out.append(f'<rect class="track" x="{x + 2}" y="{y + 2}" width="{cw - 4}" '
                           f'height="{ch - 4}" rx="6"/><text class="muted" x="{x + cw / 2}" '
                           f'y="{y + 19}" text-anchor="middle">n/a</text>')
                continue
            col = "var(--ok)" if c["diff"] >= 0 else "var(--bad)"
            op = min(0.85, 0.12 + abs(c["diff"]) / 18)
            edge = ' stroke="var(--ink)" stroke-width="2"' if c["flag"] else ""
            out.append(f'<rect x="{x + 2}" y="{y + 2}" width="{cw - 4}" height="{ch - 4}" rx="6" '
                       f'fill="{col}" fill-opacity="{op:.2f}"{edge}><title>{_e(u)} {_e(m.label)}: '
                       f'{c["diff"]:+.1f} pts, q{eq_text(c["q"])}</title></rect>'
                       f'<text x="{x + cw / 2}" y="{y + 19}" text-anchor="middle">'
                       f'{c["diff"]:+.1f}{"*" if c["flag"] else ""}</text>')
    out.append("</svg>")
    return "".join(out)


def driver_svg(an: Analysis) -> str:
    """Importance (r) against performance (top-box %), split at the medians into quadrants."""
    ds = [d for d in an.drivers if d["r"] is not None]
    if not ds:
        return '<p class="note">Not enough data for a driver chart.</p>'
    w, h, ml, mr, mb, mt = 640, 340, 54, 20, 40, 14
    rs, ps = [d["r"] for d in ds], [d["performance"] for d in ds]
    rlo, rhi = min(rs) - 0.03, max(rs) + 0.03
    plo, phi = min(ps) - 4, max(ps) + 4

    def xy(r: float, p: float) -> tuple[float, float]:
        return (ml + (w - ml - mr) * (r - rlo) / (rhi - rlo),
                mt + (h - mt - mb) * (1 - (p - plo) / (phi - plo)))

    cx, cy = xy(median(rs), median(ps))
    right, bottom = w - mr, h - mb
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" '
           'aria-label="Importance against performance by composite">',
           f'<rect class="quad" x="{cx:.1f}" y="{mt}" width="{right - cx:.1f}" '
           f'height="{cy - mt:.1f}"/>',
           f'<line class="base" x1="{ml}" x2="{right}" y1="{bottom}" y2="{bottom}"/>',
           f'<line class="base" x1="{ml}" x2="{ml}" y1="{mt}" y2="{bottom}"/>']
    tick = math.ceil(rlo * 20) / 20
    while tick <= rhi:
        x, _ = xy(tick, plo)
        out.append(f'<text class="muted" x="{x:.1f}" y="{bottom + 14}" '
                   f'text-anchor="middle">{tick:.2f}</text>')
        tick = round(tick + 0.05, 2)
    for g in range(int(plo // 10 + 1) * 10, int(phi) + 1, 10):
        _, y = xy(rlo, g)
        out.append(f'<text class="muted" x="{ml - 6}" y="{y + 4:.1f}" text-anchor="end">{g}</text>')
    out += [f'<line class="cl" x1="{cx:.1f}" x2="{cx:.1f}" y1="{mt}" y2="{bottom}"/>',
            f'<line class="cl" x1="{ml}" x2="{right}" y1="{cy:.1f}" y2="{cy:.1f}"/>',
            f'<text class="qlab" x="{right - 6}" y="{mt + 14}" text-anchor="end">protect</text>',
            f'<text class="qlab" x="{right - 6}" y="{bottom - 8}" text-anchor="end">fix first'
            "</text>",
            f'<text class="qlab" x="{ml + 6}" y="{mt + 14}">maintain</text>',
            f'<text class="qlab" x="{ml + 6}" y="{bottom - 8}">watch</text>',
            f'<text class="muted" x="{(ml + right) / 2}" y="{h - 4}" text-anchor="middle">'
            "importance: correlation with an overall rating of 9 or 10</text>",
            f'<text class="muted" x="12" y="{(mt + bottom) / 2}" '
            f'transform="rotate(-90 12 {(mt + bottom) / 2})" text-anchor="middle">'
            "performance: top-box %</text>"]
    for d in ds:
        x, y = xy(d["r"], d["performance"])
        left = x > w * 0.7
        out.append(f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="6"><title>{_e(d["label"])}'
                   f': r={d["r"]:.3f}, {d["performance"]:.1f}% top-box</title></circle>'
                   f'<text class="dlab" x="{x + (-9 if left else 9):.1f}" y="{y - 7:.1f}" '
                   f'text-anchor="{"end" if left else "start"}">{_e(d["label"])}</text>')
    out.append("</svg>")
    return "".join(out)


def _story_block(an: Analysis) -> str:
    s = an.story
    if not s:
        return '<p class="note">No unit stands out below the hospital after the adjustment.</p>'
    if not s["start"]:
        return (f'<div class="callout">{_e(s["unit"])} is below the rest of the hospital on '
                f'{_e(s["label"])} ({s["diff"]:+.1f} points, q{eq_text(s["q"])}). No run signal.'
                "</div>")
    text = (f'{s["unit"]} {s["label"]} top-box fell from {story_rate(s["pre"])} to '
            f'{story_rate(s["post"])} from {s["start"]}, a run of {s["run_length"]} months below '
            "its center line.")
    if s.get("theme"):
        t = s["theme"]
        text += (f' {t["label"]} comments rose from {t["pre_share"]:.1f}% of that unit\'s '
                 f'comments to {t["post_share"]:.1f}%.')
    items = "".join(f'<span class="sub">{_e(i["label"])}: {_f(i["pre"], 1, "%")} to '
                    f'{_f(i["post"], 1, "%")}</span><br>' for i in s["items"])
    chart = pchart_svg(an.trends[s["unit"]][s["measure"]], f'{s["unit"]}, {s["label"]}')
    return f'<div class="callout">{_e(text)}<br>{items}</div><div class="onechart">{chart}</div>'


def _measure(an: Analysis, kind: str) -> Measure:
    return next(m for m in an.schema.measures if m.kind == kind)


def _composites(an: Analysis) -> list[Measure]:
    return [m for m in an.schema.measures if m.kind == "composite"]


def _signals(an: Analysis) -> list[str]:
    """Every p-chart signal as a short phrase, hospital first, then units in policy order."""
    label = {m.id: m.label for m in an.schema.measures}
    out = []
    for scope, charts in an.trends.items():
        name = "Hospital" if scope == "ALL" else scope
        for mid, ch in charts.items():
            out += [f'{name} {label[mid]}, {r["length"]} months {r["side"]} center from '
                    f'{r["start"]}' for r in ch["runs"]]
            out += [f'{name} {label[mid]}, {p["month"]} beyond a limit' for p in ch["points"]
                    if p["signal"] == "limit"]
    return out


def _overview(an: Analysis) -> str:
    t = an.totals
    ov, rec = an.hospital[_measure(an, "overall").id], an.hospital[_measure(an, "recommend").id]
    resp = t.get("response")
    tiles = "".join([
        _tile("Returns analysed", f'{t["analysed"]:,}'),
        _tile("Overall rating 9-10", _f(ov["top"], 1, "%"), True),
        _tile("Definitely recommend", _f(rec["top"], 1, "%"), True),
        _tile("Response rate", "-" if not resp else f'{resp["rate"]:.1f}%'),
        _tile("With a comment", f'{t["with_comment"]:,}'),
        _tile("Findings", str(t["issues"]))])
    flagged = sum(c["flag"] for c in an.comparisons)
    signals = len(_signals(an))
    take = (f'{_f(ov["top"], 1, "%")} rated the stay 9 or 10. {flagged} unit gap'
            f'{"" if flagged == 1 else "s"} and {signals} p-chart signal'
            f'{"" if signals == 1 else "s"} are worth a look'
            + (f', led by {an.story["unit"]} {an.story["label"]}.' if an.story else "."))
    stack = stack_svg([(m.label, an.hospital[m.id]) for m in an.schema.measures])
    legend = ('<div class="legend"><span><span class="sw tb"></span>top box</span><span>'
              '<span class="sw mb"></span>middle box</span><span><span class="sw bb"></span>'
              "bottom box</span></div>")
    return f"""
<section id="overview"><div class="panel"><h2>Overview</h2>{_take(take)}
<div class="tiles">{tiles}</div></div>
<div class="panel"><h2>Story</h2>{_story_block(an)}</div>
<div class="panel"><h2>Composites</h2><p class="note">Hospital-wide top, middle and bottom box.
A composite is the mean of its items' top-box rates. Cells under n={an.policy.min_n} are
suppressed.</p>{_fig(stack)}{legend}</div></section>"""


def _scores(an: Analysis) -> str:
    h = an.hospital
    rated = sorted((m for m in _composites(an) if not h[m.id]["suppressed"]),
                   key=lambda m: h[m.id]["top"])
    take = (f'Strongest composite: {rated[-1].label}, {h[rated[-1].id]["top"]:.1f}% top-box. '
            f'Weakest: {rated[0].label}, {h[rated[0].id]["top"]:.1f}%.' if rated
            else "Too few returns to rate any composite.")

    def interval(c: dict[str, Any]) -> str:
        return "-" if c["suppressed"] else f'{c["lo"]:.1f} to {c["hi"]:.1f}'

    comp_rows = [[m.label, h[m.id]["n"], "suppressed" if h[m.id]["suppressed"]
                  else _f(h[m.id]["top"]), _f(h[m.id]["middle"]), _f(h[m.id]["bottom"]),
                  interval(h[m.id])] for m in an.schema.measures]
    item_rows = [[i["label"], i["composite"], i["n"],
                  "suppressed" if i["suppressed"] else _f(i["top"]), _f(i["middle"]),
                  _f(i["bottom"]), interval(i)] for i in an.items]
    return f"""
<section id="scores" hidden><div class="panel"><h2>Composites</h2>{_take(take)}
{_table(["Measure", "n", "Top %", "Middle %", "Bottom %", "Top 95% interval"], comp_rows, 1)}
<p class="note">Wilson score interval. A composite is not a plain proportion: it uses its
smallest item n as an effective n, which makes its interval wider than an exact one.</p>
</div><div class="panel"><h2>Items</h2>
{_table(["Item", "Group", "n", "Top %", "Middle %", "Bottom %", "Top 95% interval"], item_rows,
        2)}</div></section>"""


def _groups(an: Analysis) -> str:
    ms = an.schema.measures
    spread = []
    for m in ms:
        vals = [(g["cells"][m.id]["top"], g["key"]) for g in an.groups["unit"]
                if not g["cells"][m.id]["suppressed"]]
        if len(vals) > 1:
            spread.append((max(vals)[0] - min(vals)[0], m, min(vals), max(vals)))
    if spread:
        _, m, lo, hi = max(spread, key=lambda s: s[0])
        take = (f"Widest spread across units: {m.label}, from {lo[0]:.1f}% ({lo[1]}) to "
                f"{hi[0]:.1f}% ({hi[1]}).")
    else:
        take = "Too few units above the minimum n to compare."
    dbuttons = "".join(f'<button class="{"on" if i == 0 else ""}" data-d="{d}">'
                       f'{d.replace("_", " ")}</button>' for i, d in enumerate(DIMENSIONS))
    dpanels = ""
    for i, d in enumerate(DIMENSIONS):
        rows = [[_e(g["key"]), g["n"], *[_cell(g["cells"][m.id]) for m in ms]]
                for g in an.groups[d]]
        dpanels += (f'<div class="dpanel" data-d="{d}"{"" if i == 0 else " hidden"}>'
                    f'{_table(["Group", "Returns", *[m.label for m in ms]], rows, 1, raw=True)}'
                    "</div>")
    return f"""
<section id="groups" hidden><div class="panel"><h2>Top-box by group</h2>{_take(take)}
<p class="note">Top-box percent. Month, quarter and weekday come from the discharge date. A group
under n={an.policy.min_n} shows its count and no rate.</p>
<div class="vtabs" id="dfilter">{dbuttons}</div>{dpanels}</div></section>"""


def _units(an: Analysis) -> str:
    label = {m.id: m.label for m in an.schema.measures}
    tested = [c for c in an.comparisons if c["tested"]]
    flagged = [c for c in tested if c["flag"]]
    if flagged:
        big = max(flagged, key=lambda c: (abs(c["diff"]), c["unit"]))
        take = (f'{len(flagged)} of {len(tested)} comparisons are marked. The largest gap is '
                f'{big["unit"]} on {label[big["measure"]]}, {big["diff"]:+.1f} points '
                f'(q{eq_text(big["q"])}).')
    else:
        take = "No unit differs from the rest of the hospital after the adjustment."
    rows = [[c["unit"], label[c["measure"]], c["n"], c["rest_n"], f'{c["diff"]:+.1f}',
             p_text(c["p"]), p_text(c["q"]), "yes" if c["flag"] else ""] for c in tested]
    return f"""
<section id="units" hidden><div class="panel"><h2>Unit against the rest of the hospital</h2>
{_take(take)}<p class="note">Exploratory. Top-box points, unit minus everyone else, pooled
two-proportion z-test, Benjamini-Hochberg q across all {len(tested)} comparisons. A composite is
tested as a proportion on its smallest item n, an approximation that overstates the standard
error, so it errs toward fewer marks. Outlined cells (*) have q below {an.policy.fdr_q:g}. Green
is above the rest, red is below; n/a is a unit under n={an.policy.min_n}.</p>
<div class="onechart wide">{_fig(heat_svg(an))}</div></div>
<div class="panel"><h2>Every comparison</h2>
{_table(["Unit", "Measure", "Unit n", "Rest n", "Diff pts", "p", "q", "Marked"], rows, 2)}
</div></section>"""


def _trends(an: Analysis) -> str:
    pol = an.policy
    signals = _signals(an)
    take = ("Signal" + ("s" if len(signals) > 1 else "") + ": " + "; ".join(signals) + "."
            if signals else "No month breaks a limit and no run signal fires.")
    scopes = ["ALL", *pol.units]
    first = an.story["unit"] if an.story else "ALL"
    sbuttons = "".join(f'<button class="{"on" if s == first else ""}" data-s="{_e(s)}">'
                       f'{_e(s)}</button>' for s in scopes)
    spanels = "".join(
        f'<div class="spanel" data-s="{_e(s)}"{"" if s == first else " hidden"}><div class="grid">'
        + "".join(pchart_svg(an.trends[s][m.id], m.label) for m in _composites(an))
        + "</div></div>" for s in scopes)
    legend = ('<div class="legend"><span><span class="swl"></span>top-box %</span>'
              '<span><span class="swl cl"></span>center line</span>'
              f'<span><span class="swl lim"></span>{pol.sigma:g}-sigma limits</span>'
              f'<span><span class="sw dot run"></span>in a run of {pol.run_length}+</span>'
              '<span><span class="sw dot late"></span>beyond a limit</span>'
              f'<span><span class="swl gap"></span>under n={pol.min_n}, not plotted</span></div>')
    return f"""
<section id="trends" hidden><div class="panel"><h2>Monthly p-charts</h2>{_take(take)}
<p class="note">Top-box % by discharge month for each composite. The center line is the
response-weighted mean; limits move with each month's n. A run is {pol.run_length} or more
plotted months in a row on one side of the center line.</p>{legend}
<div class="vtabs" id="sfilter">{sbuttons}</div>{spanels}</div></section>"""


def _drivers(an: Analysis) -> str:
    ds = [d for d in an.drivers if d["r"] is not None]
    fix = [d["label"] for d in ds if d["quadrant"] == "fix first"]
    take = (f'{ds[0]["label"]} has the strongest link to a 9 or 10 (r={ds[0]["r"]:.3f}). '
            + (f'Fix first: {", ".join(fix)}.' if fix else "No composite is in fix first.")
            if ds else "Too few answers for a driver view.")
    rows = [[d["label"], _f(d["r"], 3), d["pairs"], _f(d["performance"]), d["quadrant"] or "-"]
            for d in an.drivers]
    return f"""
<section id="drivers" hidden><div class="panel"><h2>Key drivers</h2>{_take(take)}
<p class="note">Importance is the correlation of each respondent's composite top-box share with
an overall rating of 9 or 10. Performance is the composite top-box rate. The quadrant lines are
the medians: fix first is high importance and low performance. Association, not cause.</p>
<div class="onechart wide">{_fig(driver_svg(an))}</div>
{_table(["Composite", "r", "Pairs", "Top-box %", "Quadrant"], rows, 1)}</div></section>"""


def _comments(an: Analysis) -> str:
    cm = an.comments
    th = [x for x in cm["themes"] if x["n"]]
    if th:
        top = max(th, key=lambda x: x["n"])
        neg = max(th, key=lambda x: (x["negative"] / x["n"], x["n"]))
        take = (f'Most frequent theme: {top["label"]}, {top["share"]:.1f}% of comments. Most '
                f'negative: {neg["label"]}, {neg["negative"]} of {neg["n"]} negative.')
    else:
        take = "No comment matched a theme."
    chart = hbar_svg([(x["label"], x["n"], f'{x["n"]} ({x["share"]:.1f}%)')
                      for x in cm["themes"]], "Comments by theme")
    rows = [[x["label"], x["n"], f'{x["share"]:.1f}', x["positive"], x["negative"],
             x["neutral"], f'{x["mean_polarity"]:+.2f}'] for x in cm["themes"]]
    examples = "".join(
        f'<h3>{_e(x["label"])}</h3>' + "".join(
            f'<p class="ex">{_e(e["unit"])}, {e["polarity"]}: {_e(e["text"])}</p>'
            for e in x["examples"]) for x in cm["themes"] if x["examples"])
    return f"""
<section id="comments" hidden><div class="panel"><h2>Comment themes</h2>{_take(take)}
<p class="note">{cm["comments"]} synthetic comments, {cm["tagged"]} matched at least one theme.
Matching is the keyword list in the lexicon file; polarity is a tiny word count, not a sentiment
model. A comment can carry several themes.</p>{_fig(chart)}
{_table(["Theme", "Comments", "Share %", "Positive", "Negative", "Neutral", "Mean polarity"],
        rows, 1)}</div>
<div class="panel"><h2>Examples</h2>{examples}</div></section>"""


def _quality(an: Analysis) -> str:
    t = an.totals
    counts = rule_counts(an)
    dropped = t["duplicates"] + t["unknown_unit"] + t["all_blank"]
    fired = [r for r in RULES if counts[r]]
    take = (f'{t["issues"]} findings ({t["errors"]} error, {t["warnings"]} warning) and {dropped} '
            f'returns dropped.' + (f' Most frequent: {max(fired, key=lambda r: counts[r])}.'
                                   if fired else ""))
    rule_rows = [[r.id, r.severity, r.title, counts[r.id]] for r in RULES.values()]
    filt = '<button class="on" data-k="all">all</button>' + "".join(
        f'<button data-k="{r}">{r}</button>' for r in fired)
    issue_rows = [[i.file, i.line, i.survey or "-", i.rule, i.severity, i.field, i.text]
                  for i in an.issues]
    resp = ""
    if an.response:
        tot = t.get("response")
        left = (f" The overall {tot['rate']:.1f}% leaves out {', '.join(tot['left_out'])}."
                if tot and tot["left_out"] else "")
        bars = [(r["unit"], r["rate"] or 0.0, "n/a, HC011" if r["rate"] is None
                 else f'{r["rate"]:.1f}%') for r in an.response]
        rrows = [[r["unit"], r["sent"], r["returns"], _f(r["rate"], 1, "%")]
                 for r in an.response]
        resp = ('<div class="panel"><h2>Response rate by unit</h2><p class="note">Returns '
                f"divided by sent. A unit with more returns than sent has no rate (HC011).{left}"
                f'</p>{_fig(hbar_svg(bars, "Response rate by unit", 70, 100))}'
                f'{_table(["Unit", "Sent", "Returns", "Rate"], rrows, 1)}</div>')
    return f"""
<section id="quality" hidden><div class="panel"><h2>Rules</h2>{_take(take)}
{_table(["Rule", "Severity", "Title", "Count"], rule_rows, 3)}</div>{resp}
<div class="panel"><h2>Every finding</h2><div class="filters" id="rfilter">{filt}</div>
{_table(["File", "Line", "Survey", "Rule", "Severity", "Field", "Text"], issue_rows, 7,
        [i.rule for i in an.issues], "issuetable")}</div></section>"""


def to_html(an: Analysis) -> str:
    nav = "".join(f'<a href="#{k}">{v}</a>' for k, v in TABS)
    head = ('<header><div><h1>hcahps-lab report</h1><div class="sub">Synthetic survey returns, '
            f'{_e(an.policy.name)}, hcahps-lab {__version__}</div></div><nav>{nav}'
            '<button id="theme" type="button">Theme</button></nav></header>')
    sections = "".join(f(an) for f in (_overview, _scores, _groups, _units, _trends, _drivers,
                                       _comments, _quality))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>hcahps-lab report</title><style>{BASE_CSS}{EXTRA_CSS}</style></head><body>"
            f'<div class="wrap">{head}{sections}<footer>{_e(NOTE)}</footer></div>'
            f"<script>{JS}</script></body></html>\n")
