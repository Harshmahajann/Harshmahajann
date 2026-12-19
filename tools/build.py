"""Build the GitHub profile: banner, project cards, stats card and README.

Everything is generated from portfolio/projects.json and drawn as self-contained SVG
(Inter subset embedded as WOFF), so the profile depends on no third-party image service.

    python tools/build.py            # everything (stats need network; token optional)
    python tools/build.py --no-stats # skip the GitHub API call

Environment: GITHUB_TOKEN (optional) raises the API rate limit and enables the
contribution count.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import io
import json
import math
import os
import random
import re
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
DATA = json.loads((ROOT / "portfolio" / "projects.json").read_text(encoding="utf8"))

# ---------------------------------------------------------------- palette
C = {
    "bg0": "#070D1A",
    "bg1": "#0B1426",
    "bg2": "#101D36",
    "line": "#1C2E52",
    "blue": "#3D8BFF",
    "cyan": "#38BDF8",
    "violet": "#8B5CF6",
    "text": "#EEF3FF",
    "soft": "#A9B8D6",
    "mute": "#6F82A8",
}

FACES = {
    "display": ("HM Display", "InterDisplay-Black.otf"),
    "bold": ("HM Bold", "Inter-Bold.otf"),
    "semi": ("HM Semi", "Inter-SemiBold.otf"),
}
CHARSET = "".join(chr(c) for c in range(32, 127)) + "·—–→−²×…’‘“”•≈↗"
_font_cache: dict[str, tuple[str, TTFont]] = {}


def font(key: str) -> tuple[str, TTFont]:
    """Return (base64 WOFF subset, TTFont for measuring)."""
    if key not in _font_cache:
        path = FONTS / FACES[key][1]
        opts = subset.Options()
        opts.flavor = "woff"
        opts.layout_features = ["kern", "liga", "tnum"]
        opts.name_IDs = ["*"]
        opts.notdef_outline = True
        f = TTFont(path, recalcTimestamp=False)
        sub = subset.Subsetter(opts)
        sub.populate(text=CHARSET)
        sub.subset(f)
        buf = io.BytesIO()
        f.flavor = "woff"
        f.save(buf)
        _font_cache[key] = (base64.b64encode(buf.getvalue()).decode(), TTFont(path))
    return _font_cache[key]


def measure(text: str, key: str, size: float, tracking: float = 0) -> float:
    tt = font(key)[1]
    cmap = tt.getBestCmap()
    hmtx = tt["hmtx"]
    upm = tt["head"].unitsPerEm
    w = 0
    for ch in text:
        g = cmap.get(ord(ch))
        w += hmtx[g][0] if g else upm * 0.5
    return w * size / upm + tracking * max(len(text) - 1, 0)


def wrap(text: str, key: str, size: float, width: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if measure(trial, key, size) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def balanced(text: str, key: str, size: float, width: float) -> list[str]:
    """Wrap with the fewest lines, then narrow the measure so the last line is not a stub."""
    base = wrap(text, key, size, width)
    best = base
    w = width
    while len(base) > 1 and w > width * 0.55:
        w -= 10
        trial = wrap(text, key, size, w)
        if len(trial) > len(base):
            break
        best = trial
        if measure(trial[-1], key, size) >= 0.6 * measure(trial[0], key, size):
            break
    return best


def fit(text: str, key: str, size: float, width: float, minimum: float) -> float:
    while size > minimum and measure(text, key, size) > width:
        size -= 1
    return size


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def style(keys: list[str]) -> str:
    rules = []
    for k in keys:
        fam = FACES[k][0]
        rules.append(f"@font-face{{font-family:'{fam}';src:url(data:font/woff;base64,{font(k)[0]}) format('woff');}}")
    rules.append(".d{font-family:'HM Display',Inter,'Segoe UI',Helvetica,Arial,sans-serif}")
    rules.append(".b{font-family:'HM Bold',Inter,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:700}")
    rules.append(".s{font-family:'HM Semi',Inter,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:600}")
    return "<style>" + "".join(rules) + "</style>"


def common_defs(uid: str) -> str:
    return f"""
<linearGradient id="{uid}bg" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="{C['bg1']}"/><stop offset="1" stop-color="{C['bg0']}"/>
</linearGradient>
<linearGradient id="{uid}accent" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="{C['cyan']}"/><stop offset=".45" stop-color="{C['blue']}"/><stop offset="1" stop-color="{C['violet']}"/>
</linearGradient>
<radialGradient id="{uid}glowV" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(980 40) scale(520 360)">
  <stop offset="0" stop-color="{C['violet']}" stop-opacity=".30"/><stop offset="1" stop-color="{C['violet']}" stop-opacity="0"/>
</radialGradient>
<radialGradient id="{uid}glowB" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(120 420) scale(560 300)">
  <stop offset="0" stop-color="{C['blue']}" stop-opacity=".22"/><stop offset="1" stop-color="{C['blue']}" stop-opacity="0"/>
</radialGradient>
<pattern id="{uid}dots" width="24" height="24" patternUnits="userSpaceOnUse">
  <circle cx="2" cy="2" r="1" fill="{C['soft']}" fill-opacity=".07"/>
</pattern>"""


def frame(w: int, h: int, uid: str, r: int = 28) -> str:
    return f"""
<rect width="{w}" height="{h}" rx="{r}" fill="url(#{uid}bg)"/>
<rect width="{w}" height="{h}" rx="{r}" fill="url(#{uid}dots)"/>
<rect width="{w}" height="{h}" rx="{r}" fill="url(#{uid}glowV)"/>
<rect width="{w}" height="{h}" rx="{r}" fill="url(#{uid}glowB)"/>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="{r - .75}" fill="none" stroke="{C['line']}" stroke-width="1.5"/>
<rect x="{r}" y=".75" width="{w - 2 * r}" height="2.5" rx="1.25" fill="url(#{uid}accent)" opacity=".85"/>"""


def svg(w: int, h: int, title: str, body: str, keys: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title><defs>{style(keys)}{body[0]}</defs>{body[1]}</svg>\n'
    )


# ---------------------------------------------------------------- motifs (decorative)
def motif_graph(x0, y0, w, h, uid, seed=7, n=16, big=False):
    rnd = random.Random(seed)
    pts = []
    while len(pts) < n:
        p = (x0 + rnd.random() * w, y0 + rnd.random() * h)
        if all(math.dist(p, q) > (58 if big else 46) for q in pts):
            pts.append(p)
    out = []
    lim = 150 if big else 120
    for i, p in enumerate(pts):
        for q in pts[i + 1:]:
            d = math.dist(p, q)
            if d < lim:
                op = 0.55 * (1 - d / lim) + 0.08
                out.append(f'<line x1="{p[0]:.1f}" y1="{p[1]:.1f}" x2="{q[0]:.1f}" y2="{q[1]:.1f}" stroke="url(#{uid}accent)" stroke-opacity="{op:.2f}" stroke-width="1.4"/>')
    hub = max(range(n), key=lambda i: sum(math.dist(pts[i], q) < lim for q in pts))
    for i, (x, y) in enumerate(pts):
        r = 4.5 if i != hub else 7
        col = C["cyan"] if i % 3 == 0 else (C["violet"] if i % 3 == 1 else C["blue"])
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{col}"/>')
    hx, hy = pts[hub]
    out.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="16" fill="none" stroke="{C["cyan"]}" stroke-opacity=".45" stroke-width="1.5"/>')
    out.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="28" fill="none" stroke="{C["cyan"]}" stroke-opacity=".18" stroke-width="1.2"/>')
    return "".join(out)


def motif_forecast(x0, y0, w, h, uid):
    rnd = random.Random(3)
    n_hist, n_fc = 11, 4
    step = w / (n_hist + n_fc - 1)
    vals, v = [], 0.45
    for i in range(n_hist + n_fc):
        v += math.sin(i / 1.7) * 0.07 + (rnd.random() - 0.45) * 0.08
        vals.append(min(max(v, 0.15), 0.85))
    pts = [(x0 + i * step, y0 + h - vals[i] * h) for i in range(len(vals))]
    hist = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts[:n_hist])
    fc = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts[n_hist - 1:])
    up = [(x, y - 10 - 9 * k) for k, (x, y) in enumerate(pts[n_hist - 1:])]
    lo = [(x, y + 10 + 9 * k) for k, (x, y) in enumerate(pts[n_hist - 1:])]
    band = " ".join(f"{x:.1f},{y:.1f}" for x, y in up + lo[::-1])
    grid = "".join(f'<line x1="{x0}" y1="{y0 + h * f:.1f}" x2="{x0 + w}" y2="{y0 + h * f:.1f}" stroke="{C["soft"]}" stroke-opacity=".08"/>' for f in (0, .25, .5, .75, 1))
    split = pts[n_hist - 1][0]
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{C["blue"]}"/>' for x, y in pts[:n_hist])
    return (grid +
            f'<line x1="{split:.1f}" y1="{y0 - 6}" x2="{split:.1f}" y2="{y0 + h + 6}" stroke="{C["soft"]}" stroke-opacity=".25" stroke-dasharray="3 5"/>'
            f'<polygon points="{band}" fill="{C["violet"]}" fill-opacity=".18"/>'
            f'<polyline points="{hist}" fill="none" stroke="url(#{uid}accent)" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<polyline points="{fc}" fill="none" stroke="{C["violet"]}" stroke-width="3" stroke-dasharray="7 7" stroke-linecap="round"/>'
            + dots)


def motif_bars(x0, y0, w, h, uid):
    rnd = random.Random(11)
    groups = 6
    gw = w / groups
    out = [f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="{C["soft"]}" stroke-opacity=".2"/>']
    a, b = 0.35, 0.55
    for g in range(groups):
        a = min(max(a + (rnd.random() - 0.35) * 0.28, 0.18), 0.95)
        b = min(max(b + (rnd.random() - 0.55) * 0.22, 0.18), 0.95)
        bx = x0 + g * gw + gw * 0.14
        bwid = gw * 0.3
        out.append(f'<rect x="{bx:.1f}" y="{y0 + h - a * h:.1f}" width="{bwid:.1f}" height="{a * h:.1f}" rx="4" fill="{C["blue"]}" fill-opacity=".85"/>')
        out.append(f'<rect x="{bx + bwid + 8:.1f}" y="{y0 + h - b * h:.1f}" width="{bwid:.1f}" height="{b * h:.1f}" rx="4" fill="{C["violet"]}" fill-opacity=".7"/>')
    return "".join(out)


# ---------------------------------------------------------------- banner
def build_banner() -> str:
    p = DATA["profile"]
    W, H, uid = 1200, 340, "bn"
    name_size = fit(p["name"], "display", 86, 640, 56)
    tag_size = fit(p["tagline"], "bold", 36, 640, 24)
    meta = p["meta"]
    defs = common_defs(uid)
    body = frame(W, H, uid) + f"""
<g opacity=".95">{motif_graph(770, 60, 380, 230, uid, seed=21, n=19, big=True)}</g>
<text x="72" y="92" class="s" font-size="17" letter-spacing="4" fill="{C['cyan']}">PORTFOLIO</text>
<text x="72" y="178" class="d" font-size="{name_size}" fill="{C['text']}" letter-spacing="-1">{esc(p['name'])}</text>
<text x="74" y="232" class="b" font-size="{tag_size}" fill="url(#{uid}accent)">{esc(p['tagline'])}</text>
<rect x="74" y="262" width="56" height="2" rx="1" fill="{C['mute']}"/>
<text x="74" y="296" class="s" font-size="20" fill="{C['soft']}">{esc(meta)}</text>"""
    return svg(W, H, f"{p['name']} — {p['tagline']}", (defs, body), ["display", "bold", "semi"])


# ---------------------------------------------------------------- project card
def build_card(pr: dict) -> str:
    W, H, uid = 1200, 480, "c" + re.sub(r"[^a-z]", "", pr["id"])[:6]
    defs = common_defs(uid)
    motif = {"graph": lambda: motif_graph(800, 70, 340, 190, uid, seed=5),
             "forecast": lambda: motif_forecast(800, 80, 340, 170, uid),
             "bars": lambda: motif_bars(800, 80, 340, 175, uid)}[pr["motif"]]()
    title_size = fit(pr["title"], "display", 56, 700, 38)
    sub_lines = balanced(pr["subtitle"], "semi", 25, 680)[:2]
    sub = "".join(f'<text x="64" y="{214 + i * 36}" class="s" font-size="25" fill="{C["soft"]}">{esc(l)}</text>' for i, l in enumerate(sub_lines))
    # metric block
    metric_size = fit(pr["metric"], "display", 76, 330, 48)
    label_lines = balanced(pr["metric_label"], "semi", 21, 350)[:2]
    labels = "".join(f'<text x="64" y="{388 + i * 27}" class="s" font-size="21" fill="{C["text"]}">{esc(l)}</text>' for i, l in enumerate(label_lines))
    note_y = 388 + len(label_lines) * 27 + 2
    # chips, right column, wrapped
    chips, cx, cy = [], 476, 318
    for t in pr["tags"]:
        tw = measure(t, "semi", 20) + 34
        if cx + tw > 1140:
            cx, cy = 476, cy + 56
        chips.append(f'<rect x="{cx}" y="{cy}" width="{tw:.0f}" height="42" rx="21" fill="{C["bg2"]}" stroke="{C["line"]}" stroke-width="1.5"/>'
                     f'<text x="{cx + tw / 2:.1f}" y="{cy + 28}" text-anchor="middle" class="s" font-size="20" fill="{C["soft"]}">{esc(t)}</text>')
        cx += tw + 12
    body = frame(W, H, uid) + f"""
<g opacity=".9">{motif}</g>
<text x="64" y="86" class="s" font-size="18" letter-spacing="3" fill="{C['cyan']}">{esc(pr['kicker'])}</text>
<text x="62" y="160" class="d" font-size="{title_size}" fill="{C['text']}" letter-spacing="-.5">{esc(pr['title'])}</text>
{sub}
<line x1="64" y1="292" x2="1136" y2="292" stroke="{C['line']}" stroke-width="1.5"/>
<text x="60" y="356" class="d" font-size="{metric_size}" fill="url(#{uid}accent)">{esc(pr['metric'])}</text>
{labels}
<text x="64" y="{note_y + 18}" class="s" font-size="19" fill="{C['soft']}" fill-opacity=".8">{esc(pr['metric_note'])}</text>
<line x1="440" y1="318" x2="440" y2="446" stroke="{C['line']}" stroke-width="1.5"/>
{''.join(chips)}"""
    return svg(W, H, f"{pr['title']}: {pr['subtitle']}", (defs, body), ["display", "semi"])


# ---------------------------------------------------------------- stats
LANG_COLORS = {"Python": C["blue"], "Jupyter Notebook": C["violet"], "PowerShell": C["cyan"],
               "HTML": "#5B6B8C", "Shell": "#7DD3FC"}


def api(path: str, token: str | None, body: dict | None = None):
    url = "https://api.github.com" + path
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-builder"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def collect_stats() -> dict:
    token = os.environ.get("GITHUB_TOKEN")
    login = DATA["profile"]["login"]
    skip = set(DATA["profile"]["stats_exclude_repos"])
    repos = [r for r in api(f"/users/{login}/repos?per_page=100&type=owner", token)
             if not r["fork"] and not r["private"] and r["name"] not in skip and r["size"] > 0]
    langs: dict[str, int] = {}
    for r in repos:
        for k, v in api(f"/repos/{login}/{r['name']}/languages", token).items():
            langs[k] = langs.get(k, 0) + v
    contrib = None
    if token:
        q = {"query": "query($l:String!){user(login:$l){contributionsCollection{contributionCalendar{totalContributions}}}}",
             "variables": {"l": login}}
        try:
            contrib = api("/graphql", token, q)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
        except Exception:
            contrib = None
    return {"repos": len(repos), "langs": langs, "contrib": contrib,
            "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")}


def build_stats(st: dict) -> str:
    W, H, uid = 1200, 260, "st"
    defs = common_defs(uid)
    total = sum(st["langs"].values()) or 1
    top = sorted(st["langs"].items(), key=lambda kv: -kv[1])
    main = top[:4]
    other = total - sum(v for _, v in main)
    if other > 0:
        main.append(("Other", other))
    # numbers
    nums = [(str(st["repos"]), "public repositories")]
    if st["contrib"] is not None and DATA["profile"].get("show_contributions", True):
        nums.append((f"{st['contrib']:,}", "contributions, last 12 months"))
    blocks, x = [], 64
    for v, lab in nums:
        blocks.append(f'<text x="{x - 2}" y="132" class="d" font-size="60" fill="url(#{uid}accent)">{esc(v)}</text>'
                      f'<text x="{x}" y="166" class="s" font-size="18" fill="{C["soft"]}">{esc(lab)}</text>')
        x += 300
    # language bar
    bx, bw, by = 660, 476, 104
    seg, cur = [], bx
    legend, lx, ly = [], bx, 160
    for i, (k, v) in enumerate(main):
        frac = v / total
        sw = bw * frac
        col = LANG_COLORS.get(k, C["mute"])
        seg.append(f'<rect x="{cur:.1f}" y="{by}" width="{max(sw - 3, 2):.1f}" height="14" rx="3" fill="{col}"/>')
        cur += sw
        label = f"{k} {frac * 100:.0f}%" if frac >= 0.005 else f"{k} <1%"
        lw = measure(label, "semi", 17) + 34
        if lx + lw > bx + bw + 10:
            lx, ly = bx, ly + 30
        legend.append(f'<circle cx="{lx + 6}" cy="{ly - 6}" r="6" fill="{col}"/>'
                      f'<text x="{lx + 18}" y="{ly}" class="s" font-size="17" fill="{C["soft"]}">{esc(label)}</text>')
        lx += lw
    body = frame(W, H, uid, r=24) + f"""
<text x="64" y="66" class="s" font-size="16" letter-spacing="3" fill="{C['cyan']}">AT A GLANCE</text>
<text x="660" y="66" class="s" font-size="16" letter-spacing="3" fill="{C['cyan']}">LANGUAGES, ORIGINAL REPOS</text>
{''.join(blocks)}
{''.join(seg)}
{''.join(legend)}
<text x="64" y="226" class="s" font-size="15" fill="{C['mute']}">From the GitHub API, updated {st['date']}. Forks, empty repos and mirrored websites are excluded.</text>"""
    return svg(W, H, "GitHub statistics", (defs, body), ["display", "semi"])


# ---------------------------------------------------------------- README
def build_readme(has_stats: bool) -> str:
    login = DATA["profile"]["login"]
    tpl = (ROOT / "portfolio" / "README.template.md").read_text(encoding="utf8")
    feat = []
    for pr in DATA["featured"]:
        url = f"https://github.com/{login}/{pr['repo']}"
        feat.append(
            f'<a href="{url}"><img src="assets/projects/{pr["id"]}.svg" width="100%" alt="{esc(pr["title"])}: {esc(pr["subtitle"])}"></a>\n\n'
            f"{pr['summary']}\n\n"
            f"*{pr['note']}*\n\n"
            f"**[Open the repository →]({url})**\n")
    more = "\n".join(f"- **[{m['title']}](https://github.com/{login}/{m['repo']})** · {m['line']}" for m in DATA["more"])
    show = DATA["profile"].get("show_stats", True)
    stats = '<img src="assets/stats.svg" width="100%" alt="GitHub statistics: public repositories, contributions and languages">' if has_stats and show else ""
    return (tpl.replace("{{FEATURED}}", "\n<br>\n\n".join(feat))
               .replace("{{MORE}}", more)
               .replace("{{STATS}}", stats))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-stats", action="store_true")
    a = ap.parse_args()
    (ASSETS / "projects").mkdir(parents=True, exist_ok=True)
    (ASSETS / "banner.svg").write_text(build_banner(), encoding="utf8", newline="\n")
    for pr in DATA["featured"]:
        (ASSETS / "projects" / f"{pr['id']}.svg").write_text(build_card(pr), encoding="utf8", newline="\n")
    has_stats = (ASSETS / "stats.svg").exists()
    if not a.no_stats and DATA["profile"].get("show_stats", True):
        try:
            (ASSETS / "stats.svg").write_text(build_stats(collect_stats()), encoding="utf8", newline="\n")
            has_stats = True
        except Exception as e:  # keep the last good card if the API is unavailable
            print("stats skipped:", e)
    (ROOT / "README.md").write_text(build_readme(has_stats), encoding="utf8", newline="\n")
    print("built:", ", ".join(p.name for p in sorted(ASSETS.rglob("*.svg")) if "icons" not in p.parts))


if __name__ == "__main__":
    main()
