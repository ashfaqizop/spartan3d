"""Generate the animated README SVGs in assets/readme/.

  .venv/Scripts/python tools/readme_art.py

Pure SVG + CSS animation (works inside GitHub's <img> sandbox: no JS, no
external fonts or images; the logo is embedded as a data URI).
"""

from __future__ import annotations

import base64
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "readme"

BG = "#0B0E14"
PANEL = "#11161F"
RED = "#C0172A"
RED_HI = "#FF3B4E"
CREAM = "#F4E9CF"
MUTED = "#8A93A6"
GREEN = "#16B57F"
SANS = "'Segoe UI',Inter,system-ui,-apple-system,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,'Liberation Mono',Menlo,monospace"
REDUCED = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def svg(w: int, h: int, title: str, style: str, body: str, rx: int = 22) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t">'
        f'<title id="t">{title}</title>\n<style>{style}\n{REDUCED}</style>\n'
        f'<defs><clipPath id="frame"><rect width="{w}" height="{h}" rx="{rx}"/></clipPath></defs>\n'
        f'<g clip-path="url(#frame)">{body}</g>\n</svg>\n'
    )


def grid(w: int, h: int, step: int = 28, op: float = 0.025) -> str:
    p = "".join(f"M0,{y}H{w}" for y in range(step, h, step)) + "".join(f"M{x},0V{h}" for x in range(step, w, step))
    return f'<path d="{p}" stroke="#fff" stroke-opacity="{op}"/>'


def sparkle(cx: float, cy: float, r: float) -> str:
    k = r * 0.18
    return (
        f"M{cx},{cy - r}Q{cx + k},{cy - k} {cx + r},{cy}Q{cx + k},{cy + k} {cx},{cy + r}"
        f"Q{cx - k},{cy + k} {cx - r},{cy}Q{cx - k},{cy - k} {cx},{cy - r}Z"
    )


# ---------------------------------------------------------------- iso city

COS30, SIN30 = math.cos(math.radians(30)), 0.5


def iso(x, y, z, s, ox, oy):
    return ox + (x - y) * COS30 * s, oy + (x + y) * SIN30 * s - z * s


def pts(ps):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in ps)


def iso_building(x, y, w, d, h, s, ox, oy, gable=False):
    """Return (wire_path, faces[list of (points, fill)], top_y) for a box (+ optional gable)."""
    P = lambda a, b, c: iso(a, b, c, s, ox, oy)
    A, B, C, D = (x, y), (x + w, y), (x + w, y + d), (x, y + d)
    # visible faces from this view: top, +x side (right), +y side (left)
    right = [P(*B, 0), P(*C, 0), P(*C, h), P(*B, h)]
    left = [P(*D, 0), P(*C, 0), P(*C, h), P(*D, h)]
    faces = [(left, "#1A2130"), (right, "#232C3E")]
    if gable:
        rh = min(w, d) * 0.55
        # ridge along x
        r0, r1 = P(x, y + d / 2, h + rh), P(x + w, y + d / 2, h + rh)
        roof_front = [P(*D, h), P(*C, h), r1, r0]
        gable_end = [P(*B, h), P(*C, h), r1]
        faces += [(gable_end, "#2C3850"), (roof_front, RED)]
        top_edges = [P(*A, h), P(*B, h), r1, r0, P(*A, h)]
        wire = (
            f"M{pts([P(*D,0),P(*C,0),P(*B,0)])}"
            f"M{pts([P(*D,0),P(*D,h)])}M{pts([P(*C,0),P(*C,h)])}M{pts([P(*B,0),P(*B,h)])}"
            f"M{pts([P(*D,h),P(*C,h),P(*B,h)])}M{pts([P(*D,h),r0,r1,P(*C,h)])}M{pts([P(*B,h),r1])}"
        )
    else:
        top = [P(*A, h), P(*B, h), P(*C, h), P(*D, h)]
        faces.append((top, "#2C3850"))
        wire = (
            f"M{pts([P(*D,0),P(*C,0),P(*B,0)])}"
            f"M{pts([P(*D,0),P(*D,h)])}M{pts([P(*C,0),P(*C,h)])}M{pts([P(*B,0),P(*B,h)])}"
            f"M{pts([P(*A,h),P(*B,h),P(*C,h),P(*D,h),P(*A,h)])}"
        )
    wire = wire.replace("M", "M").replace(" ", "L")
    # windows on the two visible faces (subtle cream ticks)
    win = []
    floors = int(h // 1.1)
    for f in range(floors):
        z = 0.55 + f * 1.1
        if z + 0.5 > h:
            break
        for i in range(max(1, int(w // 0.9))):
            xa = x + 0.3 + i * 0.9
            if xa + 0.35 > x + w:
                break
            a, b = P(xa, y + d, z), P(xa + 0.35, y + d, z)
            win.append(f"M{a[0]:.1f},{a[1]:.1f}L{b[0]:.1f},{b[1]:.1f}")
        for i in range(max(1, int(d // 0.9))):
            ya = y + 0.3 + i * 0.9
            if ya + 0.35 > y + d:
                break
            a, b = P(x + w, ya, z), P(x + w, ya + 0.35, z)
            win.append(f"M{a[0]:.1f},{a[1]:.1f}L{b[0]:.1f},{b[1]:.1f}")
    return wire, faces, "".join(win)


def city(ox, oy, s, seed=7, n=6, period=12.0):
    rng = random.Random(seed)
    blds = []
    for gx in range(n):
        for gy in range(n):
            if rng.random() < 0.18:
                continue
            w = rng.choice([1.6, 2.0, 2.4])
            d = rng.choice([1.6, 2.0, 2.4])
            h = rng.choice([1.6, 2.4, 3.2, 4.0, 5.2, 6.4]) * (1.25 if (gx + gy) in (4, 5, 6) else 1)
            blds.append((gx * 3.0, gy * 3.0, w, d, h, rng.random() < 0.35))
    blds.sort(key=lambda b: (b[0] + b[1], b[0]))
    out = []
    # ground plate + streets
    P = lambda a, b: iso(a, b, 0, s, ox, oy)
    L = n * 3.0 - 0.6
    out.append(f'<polygon points="{pts([P(-0.8,-0.8),P(L+0.4,-0.8),P(L+0.4,L+0.4),P(-0.8,L+0.4)])}" fill="#0F141D" stroke="{RED}" stroke-opacity=".35"/>')
    for k in range(n + 1):
        t = k * 3.0 - 0.7
        a, b = P(t, -0.8), P(t, L + 0.4)
        c, e = P(-0.8, t), P(L + 0.4, t)
        out.append(f'<path d="M{a[0]:.1f},{a[1]:.1f}L{b[0]:.1f},{b[1]:.1f}M{c[0]:.1f},{c[1]:.1f}L{e[0]:.1f},{e[1]:.1f}" stroke="{CREAM}" stroke-opacity=".07" stroke-dasharray="3 5"/>')
    for i, (x, y, w, d, h, gable) in enumerate(blds):
        wire, faces, win = iso_building(x, y, w, d, h, s, ox, oy, gable)
        delay = -(period - (i / len(blds)) * period * 0.45)
        face_svg = "".join(f'<polygon points="{pts(p)}" fill="{f}"/>' for p, f in faces)
        out.append(
            f'<g class="b" style="animation-delay:{delay:.2f}s">'
            f'<g class="bf" style="animation-delay:{delay:.2f}s">{face_svg}'
            f'<path d="{win}" stroke="{CREAM}" stroke-opacity=".55" stroke-width="1.4" stroke-linecap="round"/></g>'
            f'<path class="bw" style="animation-delay:{delay:.2f}s" d="{wire}" pathLength="100" fill="none" stroke="{RED_HI}" stroke-width="1.2" stroke-linejoin="round"/>'
            f"</g>"
        )
    return "".join(out)


CITY_CSS = (
    # wire draws in (0-25%), faces fade in (25-40%), hold, everything fades (88-100%)
    ".bw{stroke-dasharray:100;animation:bw 12s linear infinite}"
    "@keyframes bw{0%{stroke-dashoffset:100;opacity:1}22%{stroke-dashoffset:0;opacity:1}40%{opacity:.25}86%{stroke-dashoffset:0;opacity:.25}96%,100%{stroke-dashoffset:0;opacity:0}}"
    ".bf{animation:bf 12s ease-in-out infinite}"
    "@keyframes bf{0%,22%{opacity:0}38%,86%{opacity:1}96%,100%{opacity:0}}"
)


# ---------------------------------------------------------------- header

def header(logo_b64: str) -> str:
    W, H = 1300, 340
    style = (
        CITY_CSS
        + ".ttl{stroke-dasharray:1400;animation:ttl 9s ease-in-out infinite}"
        "@keyframes ttl{0%{stroke-dashoffset:1400;fill-opacity:0}22%{stroke-dashoffset:0;fill-opacity:0}34%,90%{stroke-dashoffset:0;fill-opacity:1}100%{stroke-dashoffset:0;fill-opacity:1}}"
        ".tg{animation:tg 9s ease-out infinite}@keyframes tg{0%,30%{opacity:0;transform:translateY(8px)}40%,100%{opacity:1;transform:translateY(0)}}"
        ".scan{animation:scan 6s ease-in-out infinite}@keyframes scan{0%{transform:translateY(-10px);opacity:0}10%{opacity:.9}90%{opacity:.9}100%{transform:translateY(300px);opacity:0}}"
        ".halo{animation:halo 4s ease-in-out infinite;transform-box:fill-box;transform-origin:center}@keyframes halo{0%,100%{opacity:.55;transform:scale(1)}50%{opacity:.95;transform:scale(1.04)}}"
        ".tw{animation:tw 3.4s ease-in-out infinite;transform-box:fill-box;transform-origin:center}@keyframes tw{0%,100%{opacity:.95;transform:scale(1)}50%{opacity:.2;transform:scale(.55)}}"
        ".ok{animation:ok 6s ease-in-out infinite}@keyframes ok{0%,55%{opacity:0}62%,90%{opacity:1}100%{opacity:0}}"
        ".cur{animation:cur 1s steps(1) infinite}@keyframes cur{50%{opacity:0}}"
    )
    body = [
        f'<rect width="{W}" height="{H}" fill="{BG}"/>',
        f'<defs><radialGradient id="g1"><stop stop-color="{RED}" stop-opacity=".38"/><stop offset="1" stop-color="{RED}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="g2"><stop stop-color="{CREAM}" stop-opacity=".10"/><stop offset="1" stop-color="{CREAM}" stop-opacity="0"/></radialGradient>'
        f'<clipPath id="lc"><circle cx="150" cy="170" r="104"/></clipPath>'
        f'<linearGradient id="sl" x1="0" x2="1"><stop stop-color="{RED_HI}" stop-opacity="0"/><stop offset=".5" stop-color="{RED_HI}"/><stop offset="1" stop-color="{RED_HI}" stop-opacity="0"/></linearGradient></defs>',
        f'<circle cx="150" cy="170" r="300" fill="url(#g1)"/><circle cx="1050" cy="170" r="300" fill="url(#g2)"/>',
        grid(W, H),
        # logo
        f'<circle class="halo" cx="150" cy="170" r="114" fill="none" stroke="{RED_HI}" stroke-width="2" stroke-opacity=".7"/>',
        f'<circle cx="150" cy="170" r="122" fill="none" stroke="{CREAM}" stroke-opacity=".12" stroke-dasharray="2 6"/>',
        f'<image href="data:image/jpeg;base64,{logo_b64}" x="46" y="66" width="208" height="208" clip-path="url(#lc)"/>',
        # title
        f'<text class="ttl" x="300" y="158" font-family="{SANS}" font-size="84" font-weight="800" letter-spacing="2" fill="{CREAM}" stroke="{CREAM}" stroke-width="1.4">SPARTAN<tspan fill="{RED_HI}" stroke="{RED_HI}">3D</tspan></text>',
        f'<g class="tg"><text x="304" y="204" font-family="{SANS}" font-size="25" fill="{CREAM}" fill-opacity=".92">Prompt or map in. Game-ready world out.</text>'
        f'<text x="304" y="240" font-family="{MONO}" font-size="16" fill="{MUTED}">open · self-improving · 3D as code · trained on free compute</text>'
        f'<rect x="304" y="262" width="168" height="30" rx="15" fill="{RED}" fill-opacity=".18" stroke="{RED_HI}" stroke-opacity=".6"/>'
        f'<circle class="cur" cx="322" cy="277" r="5" fill="{RED_HI}"/>'
        f'<text x="336" y="282" font-family="{MONO}" font-size="14" fill="{CREAM}">phase 0 · building</text></g>',
        # city
        city(1080, 104, 12),
        # critic scan line over city
        f'<g class="scan"><rect x="830" y="30" width="420" height="2" fill="url(#sl)"/>'
        f'<text x="1158" y="26" font-family="{MONO}" font-size="11" fill="{RED_HI}" fill-opacity=".9">critic</text></g>',
        f'<g class="ok"><rect x="868" y="292" width="132" height="28" rx="14" fill="{GREEN}" fill-opacity=".16" stroke="{GREEN}" stroke-opacity=".7"/>'
        f'<text x="934" y="311" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{GREEN}">✓ PASS · LOD0-3</text></g>',
        f'<path class="tw" fill="{CREAM}" d="{sparkle(268, 58, 9)}"/>',
        f'<path class="tw" style="animation-delay:-1.2s" fill="{RED_HI}" d="{sparkle(780, 300, 7)}"/>',
        f'<path class="tw" style="animation-delay:-2.1s" fill="{CREAM}" d="{sparkle(760, 70, 5)}"/>',
    ]
    return svg(W, H, "Spartan3D: prompt or map in, game-ready world out. Open, self-improving, 3D as code.", style, "".join(body))


# ---------------------------------------------------------------- 3D-as-code card

CODE = [
    [("k", "house"), ("p", " = Building(footprint=osm.way("), ("n", "123"), ("p", "))")],
    [("k", "house"), ("p", ".extrude(levels="), ("n", "4"), ("p", ", storey="), ("n", "3.1"), ("p", ")")],
    [("k", "house"), ("p", ".split_floors().split_bays(width="), ("n", "1.4"), ("p", ")")],
    [("k", "house"), ("p", ".bays.add("), ("f", "Window"), ("p", "(style="), ("s", '"sash"'), ("p", "))")],
    [("k", "house"), ("p", ".roof("), ("f", "Gable"), ("p", "(pitch="), ("n", "52"), ("p", ", bell="), ("n", "True"), ("p", "))")],
    [("k", "house"), ("p", ".material("), ("s", '"brick.ams.dark"'), ("p", ")")],
    [("k", "house"), ("p", ".export(lods="), ("n", "4"), ("p", ", collider="), ("s", '"convex"'), ("p", ")")],
]
COLORS = {"k": CREAM, "p": MUTED, "n": "#F5B83D", "s": GREEN, "f": RED_HI}


def code_card() -> str:
    W, H = 1300, 380
    T = 14.0
    n = len(CODE)
    style = (
        ".ln{opacity:0;animation:ln %ss steps(1) infinite}"
        "@keyframes ln{0%%{opacity:0}100%%{opacity:1}}"
    ) % T
    # each line i visible from t_i to 92%: use per-line keyframes for exact timing
    kf = []
    for i in range(n + 1):
        a = 6 + i * 11  # percent when step i appears
        kf.append(
            f".s{i}{{animation:s{i} {T}s linear infinite}}"
            f"@keyframes s{i}{{0%,{a - 0.1:.1f}%{{opacity:0}}{a}%,92%{{opacity:1}}96%,100%{{opacity:0}}}}"
        )
    style = "".join(kf) + (
        ".cur{animation:cur 1s steps(1) infinite}@keyframes cur{50%{opacity:0}}"
        ".spin{animation:spin 14s linear infinite;transform-origin:980px 220px}@keyframes spin{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px)}}"
    )
    body = [f'<rect width="{W}" height="{H}" fill="{BG}"/>', grid(W, H)]
    # editor panel
    body.append(f'<rect x="28" y="28" width="680" height="324" rx="14" fill="{PANEL}" stroke="#fff" stroke-opacity=".07"/>')
    for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        body.append(f'<circle cx="{52 + i * 18}" cy="50" r="5.5" fill="{c}" fill-opacity=".8"/>')
    body.append(f'<text x="368" y="55" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{MUTED}">canal_house.spartan.py · written by the model</text>')
    y0 = 100
    for i, parts in enumerate(CODE):
        y = y0 + i * 32
        spans = "".join(f'<tspan fill="{COLORS[k]}">{t.replace(chr(34), "&quot;")}</tspan>' for k, t in parts)
        body.append(f'<g class="s{i}"><text x="48" y="{y}" font-family="{MONO}" font-size="15.5" fill="{MUTED}"><tspan fill="#3B4558">{i + 1:>2}  </tspan>{spans}</text></g>')
    body.append(f'<g class="s{n}"><text x="48" y="{y0 + n * 32 + 6}" font-family="{MONO}" font-size="14" fill="{GREEN}">✓ compiled · 2,184 tris · UV ok · watertight · 4 LODs</text></g>')

    # building assembled in steps, right side
    s, ox, oy = 24, 1010, 150
    P = lambda a, b, c: iso(a, b, c, s, ox, oy)
    w, d, h = 3.2, 4.4, 4.6
    # step 0: footprint
    fp = [P(0, 0, 0), P(w, 0, 0), P(w, d, 0), P(0, d, 0)]
    body.append(f'<polygon points="{pts([P(-1.2,-1.2,0),P(w+1.2,-1.2,0),P(w+1.2,d+1.2,0),P(-1.2,d+1.2,0)])}" fill="#0F141D" stroke="#fff" stroke-opacity=".05"/>')
    body.append(f'<g class="s0"><polygon points="{pts(fp)}" fill="{RED}" fill-opacity=".15" stroke="{RED_HI}" stroke-width="1.5" stroke-dasharray="6 4"/></g>')
    # step 1: extrude
    right = [P(w, 0, 0), P(w, d, 0), P(w, d, h), P(w, 0, h)]
    left = [P(0, d, 0), P(w, d, 0), P(w, d, h), P(0, d, h)]
    body.append(f'<g class="s1"><polygon points="{pts(left)}" fill="#3A2A26"/><polygon points="{pts(right)}" fill="#4A332D"/></g>')
    # step 2: floor + bay lines
    lines = []
    for f in range(1, 4):
        z = f * h / 4
        lines += [P(0, d, z), P(w, d, z), P(w, 0, z)]
        lines.append(None)
    fl = "".join(
        f"M{pts([P(0,d,f*h/4),P(w,d,f*h/4),P(w,0,f*h/4)]).replace(' ','L')}" for f in range(1, 4)
    )
    body.append(f'<g class="s2"><path d="{fl}" fill="none" stroke="{CREAM}" stroke-opacity=".35" stroke-dasharray="4 3"/></g>')
    # step 3: windows
    wins = []
    for f in range(4):
        z0 = f * h / 4 + 0.35
        for i in range(2):
            xa = 0.45 + i * 1.45
            wins.append(pts([P(xa, d, z0), P(xa + 0.8, d, z0), P(xa + 0.8, d, z0 + 0.6), P(xa, d, z0 + 0.6)]))
        for i in range(3):
            ya = 0.4 + i * 1.4
            wins.append(pts([P(w, ya, z0), P(w, ya + 0.8, z0), P(w, ya + 0.8, z0 + 0.6), P(w, ya, z0 + 0.6)]))
    body.append('<g class="s3">' + "".join(f'<polygon points="{q}" fill="{CREAM}" fill-opacity=".85" stroke="#1A1A1A" stroke-width=".8"/>' for q in wins) + "</g>")
    # step 4: gable roof (ridge along y)
    rh = 2.0
    r0, r1 = P(w / 2, 0, h + rh), P(w / 2, d, h + rh)
    gable = [P(0, d, h), P(w, d, h), r1]
    roof_r = [P(w, 0, h), P(w, d, h), r1, r0]
    body.append(f'<g class="s4"><polygon points="{pts(roof_r)}" fill="{RED}"/><polygon points="{pts(gable)}" fill="#3A2A26"/>'
                f'<polygon points="{pts([P(w*0.38,d,h+0.5),P(w*0.62,d,h+0.5),P(w*0.62,d,h+1.1),P(w*0.38,d,h+1.1)])}" fill="{CREAM}" fill-opacity=".85"/></g>')
    # step 5: material tint (brick hatch)
    hatch = "".join(f"M{pts([P(0,d,z),P(w,d,z)]).replace(' ','L')}" for z in [k * 0.23 for k in range(1, int(h / 0.23))])
    body.append(f'<g class="s5"><path d="{hatch}" stroke="#000" stroke-opacity=".18"/></g>')
    # step 6: LOD badges + wire overlay
    wire = f"M{pts(fp).replace(' ','L')}Z"
    body.append(
        f'<g class="s6"><path d="{wire}" fill="none" stroke="{RED_HI}" stroke-opacity=".0"/>'
        + "".join(
            f'<g><rect x="{1080 + k * 50}" y="320" width="42" height="22" rx="11" fill="{GREEN}" fill-opacity="{0.35 - k * 0.07:.2f}" stroke="{GREEN}" stroke-opacity=".6"/>'
            f'<text x="{1101 + k * 50}" y="335" text-anchor="middle" font-family="{MONO}" font-size="11" fill="{CREAM}">LOD{k}</text></g>'
            for k in range(4)
        )
        + "</g>"
    )
    body.append(f'<text x="752" y="322" font-family="{SANS}" font-size="22" font-weight="700" fill="{CREAM}">3D as code</text>')
    body.append(f'<text x="752" y="346" font-family="{SANS}" font-size="13" fill="{MUTED}">Clean topology, real UVs, LODs, colliders.</text>')
    return svg(W, H, "3D as code: the model writes a shape program, the compiler builds a clean, game-ready building step by step.", style, "".join(body))


# ---------------------------------------------------------------- pipeline card

def pipeline_card() -> str:
    W, H = 1300, 300
    stages = [
        ("01", "Ground", "OSM · Mapillary · web"),
        ("02", "Plan", "world plan + style bible"),
        ("03", "Generate", "programs · image→3D · PBR"),
        ("04", "Critic", "render · compare · judge"),
        ("05", "Assemble", "glTF · Godot pack"),
    ]
    xs = [130 + i * 260 for i in range(5)]
    cy = 120
    T = 8
    style = (
        f".pk{{animation:pk {T}s cubic-bezier(.6,0,.4,1) infinite}}"
        "@keyframes pk{0%{transform:translateX(0);opacity:0}4%{opacity:1}"
        "20%{transform:translateX(260px)}40%{transform:translateX(520px)}55%{transform:translateX(780px)}"
        "62%{transform:translateX(780px)}"
        "80%{transform:translateX(1040px);opacity:1}88%,100%{transform:translateX(1040px);opacity:0}}"
        f".rt{{stroke-dasharray:8 8;animation:rt 1s linear infinite}}@keyframes rt{{to{{stroke-dashoffset:-16}}}}"
        f".fail{{animation:fail {T}s infinite}}@keyframes fail{{0%,46%{{opacity:0}}50%,58%{{opacity:1}}62%,100%{{opacity:0}}}}"
        f".pass{{animation:pass {T}s infinite}}@keyframes pass{{0%,60%{{opacity:0}}64%,76%{{opacity:1}}80%,100%{{opacity:0}}}}"
        ".glow{animation:glow 2.4s ease-in-out infinite}@keyframes glow{0%,100%{stroke-opacity:.35}50%{stroke-opacity:1}}"
        ".fw{stroke-dasharray:10 10;animation:fw 1.6s linear infinite}@keyframes fw{to{stroke-dashoffset:20}}"
    )
    body = [f'<rect width="{W}" height="{H}" fill="{BG}"/>', grid(W, H)]
    body.append(f'<path d="M{xs[0]},{cy}H{xs[-1]}" stroke="{CREAM}" stroke-opacity=".15" stroke-width="2"/>')
    # retry loop critic -> generate (above)
    body.append(f'<path class="rt" d="M{xs[3]},{cy - 46}C{xs[3]},{cy - 100} {xs[2]},{cy - 100} {xs[2]},{cy - 46}" fill="none" stroke="{RED_HI}" stroke-width="2"/>')
    body.append(f'<path d="M{xs[2] - 6},{cy - 56}L{xs[2]},{cy - 44}L{xs[2] + 6},{cy - 56}" fill="none" stroke="{RED_HI}" stroke-width="2"/>')
    body.append(f'<text x="{(xs[2] + xs[3]) / 2}" y="{cy - 92}" text-anchor="middle" font-family="{MONO}" font-size="12" fill="{RED_HI}">FAIL + reasons → retry</text>')
    for i, (num, name, sub) in enumerate(stages):
        x = xs[i]
        cls = ' class="glow"' if i == 3 else ""
        body.append(f'<rect x="{x - 100}" y="{cy - 40}" width="200" height="80" rx="16" fill="{PANEL}" stroke="{RED_HI if i == 3 else CREAM}" stroke-opacity=".35"{cls} stroke-width="1.5"/>')
        body.append(f'<text x="{x - 84}" y="{cy - 14}" font-family="{MONO}" font-size="12" fill="{RED_HI}">{num}</text>')
        body.append(f'<text x="{x}" y="{cy + 6}" text-anchor="middle" font-family="{SANS}" font-size="20" font-weight="700" fill="{CREAM}">{name}</text>')
        body.append(f'<text x="{x}" y="{cy + 28}" text-anchor="middle" font-family="{MONO}" font-size="11.5" fill="{MUTED}">{sub}</text>')
    # packet
    body.append(f'<g class="pk"><circle cx="{xs[0]}" cy="{cy + 40}" r="7" fill="{RED_HI}"/><circle cx="{xs[0]}" cy="{cy + 40}" r="14" fill="{RED_HI}" fill-opacity=".25"/></g>')
    body.append(f'<g class="fail"><rect x="{xs[3] - 34}" y="{cy + 50}" width="68" height="22" rx="11" fill="{RED}" fill-opacity=".3" stroke="{RED_HI}"/><text x="{xs[3]}" y="{cy + 65}" text-anchor="middle" font-family="{MONO}" font-size="12" fill="{CREAM}">✗ FAIL</text></g>')
    body.append(f'<g class="pass"><rect x="{xs[3] - 34}" y="{cy + 50}" width="68" height="22" rx="11" fill="{GREEN}" fill-opacity=".25" stroke="{GREEN}"/><text x="{xs[3]}" y="{cy + 65}" text-anchor="middle" font-family="{MONO}" font-size="12" fill="{CREAM}">✓ PASS</text></g>')
    # flywheel
    fy = 240
    lx0, lx1 = 330, 710
    body.append(f'<path class="fw" d="M{xs[3]},{cy + 80}V{fy}H{lx1}" fill="none" stroke="{GREEN}" stroke-opacity=".7" stroke-width="2"/>')
    body.append(f'<path class="fw" d="M{lx0},{fy}H{xs[0]}V{cy + 42}" fill="none" stroke="{GREEN}" stroke-opacity=".5" stroke-width="2"/>')
    body.append(f'<rect x="{lx0}" y="{fy - 20}" width="{lx1 - lx0}" height="40" rx="20" fill="{BG}" stroke="{GREEN}" stroke-opacity=".7"/>')
    body.append(f'<text x="{(lx0 + lx1) / 2}" y="{fy + 5}" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{GREEN}">every verdict → training data → better model</text>')
    return svg(W, H, "Pipeline: ground, plan, generate, critic (fail loops back to generate), assemble. Every verdict becomes training data.", style, "".join(body))


# ---------------------------------------------------------------- divider + footer

def divider() -> str:
    W, H = 1300, 44
    style = (
        ".tw{animation:tw 3.4s ease-in-out infinite;transform-box:fill-box;transform-origin:center}@keyframes tw{0%,100%{opacity:.95;transform:scale(1)}50%{opacity:.2;transform:scale(.55)}}"
        ".sw{animation:sw 4s ease-in-out infinite}@keyframes sw{0%{transform:translateX(-300px)}100%{transform:translateX(1300px)}}"
    )
    body = (
        f'<defs><linearGradient id="l" gradientUnits="userSpaceOnUse" x2="1300"><stop stop-color="{RED_HI}" stop-opacity="0"/><stop offset=".5" stop-color="{RED_HI}"/><stop offset="1" stop-color="{RED_HI}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="s"><stop stop-color="{CREAM}" stop-opacity="0"/><stop offset=".5" stop-color="{CREAM}"/><stop offset="1" stop-color="{CREAM}" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="ln"><path d="M0,20H612V24H0ZM688,20H1300V24H688Z"/></clipPath></defs>'
        f'<path d="M0,22H612M688,22H1300" stroke="url(#l)" stroke-width="2"/><g clip-path="url(#ln)"><rect class="sw" y="20" width="300" height="4" fill="url(#s)"/></g>'
        # tiny wireframe cube in the middle
        f'<g class="tw"><path d="M650,8L664,15V29L650,36L636,29V15Z" fill="{RED}" fill-opacity=".35" stroke="{RED_HI}" stroke-width="1.5"/>'
        f'<path d="M636,15L650,22L664,15M650,22V36" fill="none" stroke="{CREAM}" stroke-opacity=".8" stroke-width="1.2"/></g>'
        f'<path class="tw" style="animation-delay:-1s" fill="{CREAM}" d="{sparkle(622, 22, 5)}"/>'
        f'<path class="tw" style="animation-delay:-2s" fill="{CREAM}" d="{sparkle(678, 22, 5)}"/>'
    )
    return svg(W, H, "", style, body, rx=0)


def footer(logo_b64: str) -> str:
    W, H = 1300, 160
    style = (
        ".tw{animation:tw 3.4s ease-in-out infinite;transform-box:fill-box;transform-origin:center}@keyframes tw{0%,100%{opacity:.95;transform:scale(1)}50%{opacity:.2;transform:scale(.55)}}"
        ".fl{animation:fl 5s ease-in-out infinite}@keyframes fl{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}"
    )
    body = (
        f'<rect width="{W}" height="{H}" fill="{BG}"/>'
        f'<defs><radialGradient id="g"><stop stop-color="{RED}" stop-opacity=".35"/><stop offset="1" stop-color="{RED}" stop-opacity="0"/></radialGradient><clipPath id="lc"><circle cx="650" cy="62" r="34"/></clipPath></defs>'
        f'<circle cx="650" cy="80" r="260" fill="url(#g)"/>{grid(W, H)}'
        f'<g class="fl"><circle cx="650" cy="62" r="38" fill="none" stroke="{RED_HI}" stroke-opacity=".7" stroke-width="1.5"/>'
        f'<image href="data:image/jpeg;base64,{logo_b64}" x="616" y="28" width="68" height="68" clip-path="url(#lc)"/></g>'
        f'<text x="650" y="128" text-anchor="middle" font-family="{SANS}" font-size="18" fill="{CREAM}">Build worlds, not asset lists.</text>'
        f'<text x="650" y="150" text-anchor="middle" font-family="{MONO}" font-size="12" fill="{MUTED}">Apache-2.0 · map data © OpenStreetMap contributors</text>'
        f'<path class="tw" fill="{CREAM}" d="{sparkle(560, 70, 7)}"/><path class="tw" style="animation-delay:-1.5s" fill="{RED_HI}" d="{sparkle(740, 52, 6)}"/>'
    )
    return svg(W, H, "Spartan3D: build worlds, not asset lists. Apache-2.0.", style, body)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    logo = base64.b64encode((OUT / "logo-240.jpg").read_bytes()).decode()
    files = {
        "header.svg": header(logo),
        "card-code.svg": code_card(),
        "card-pipeline.svg": pipeline_card(),
        "divider.svg": divider(),
        "footer.svg": footer(logo),
    }
    for name, content in files.items():
        (OUT / name).write_text(content, encoding="utf-8")
        print(f"{name}: {len(content) // 1024} KB")


if __name__ == "__main__":
    main()
