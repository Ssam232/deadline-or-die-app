"""
🎨 Car art — stylized side profiles drawn to scale from each real car's proportions (no badges or logos). Every upgrade is visible on the car.

Front of the car faces right. Pure functions returning SVG strings.
"""
from __future__ import annotations

import html
import math

GROUND = 124
R_TIRE = 19

# Upper body profile (rear-bottom → over the top → front-bottom), glass, light positions, wheel x's.
# ── side profiles from real proportions (metres) — stylized and badge-free, but shaped like the real cars ──
# L length · H height · WB wheelbase · FO front overhang · TD tyre diameter · SILL rocker height
# OUT: the body outline from the FRONT bumper's bottom, over the top, to the REAR bumper's bottom: (f, z) where
#      f = metres back from the front bumper and z = metres above the ground. A third item "c" = a sharp corner.
# DLO: the side glass (day-light opening) the same way. Everything else is placed from these numbers.
PROFILES = {
    "sedan": dict(  # noqa
        WHEEL=("twin", "#3a3d44", 5), LAMP="slim", EXH="twin",   # Civic Si: long hood, sleek fastback-style sedan roof, short decklid
        L=4.67, H=1.41, WB=2.735, FO=0.97, TD=0.65, SILL=0.21,
        OUT=[(0.04, 0.25, "c"), (0.0, 0.42), (0.03, 0.62), (0.16, 0.75), (0.6, 0.83), (1.15, 0.95, "c"),
             (1.55, 1.18), (1.92, 1.37), (2.45, 1.41), (3.0, 1.37), (3.55, 1.2), (3.98, 1.04, "c"), (4.42, 1.0),
             (4.63, 0.97, "c"), (4.67, 0.8), (4.66, 0.45), (4.62, 0.26, "c")],
        DLO=[(1.27, 0.98), (1.92, 1.31), (2.98, 1.31), (3.62, 1.07), (1.27, 0.96)],
        B=2.42, DOORS=[1.25, 2.42, 3.35], BELT=0.98, HEAD=(0.03, 0.34, 0.66, 0.73), TAIL=(4.45, 4.67, 0.84, 0.93),
        HOOD=(0.25, 1.05), ROOF=(2.0, 2.95), DECK=4.4, CAP=4.0),
    "coupe": dict(  # noqa
        WHEEL=("spoke", "#efeee8", 5), LAMP="tall", EXH="single",   # Integra Type R (DC2): low three-door with a sloping hatch and a factory wing
        L=4.38, H=1.32, WB=2.57, FO=0.92, TD=0.60, SILL=0.2,
        OUT=[(0.04, 0.23, "c"), (0.0, 0.40), (0.03, 0.57), (0.2, 0.68), (0.62, 0.76), (1.12, 0.88, "c"),
             (1.45, 1.08), (1.78, 1.29), (2.3, 1.32), (2.78, 1.29), (3.45, 1.07), (3.88, 0.99, "c"), (4.3, 0.96),
             (4.38, 0.8), (4.37, 0.45), (4.33, 0.25, "c")],
        DLO=[(1.17, 0.9), (1.78, 1.23), (2.7, 1.23), (3.3, 1.03), (1.17, 0.88)],
        B=2.6, DOORS=[1.15, 2.6], BELT=0.9, HEAD=(0.03, 0.36, 0.59, 0.65), TAIL=(4.18, 4.38, 0.82, 0.92),
        HOOD=(0.25, 1.0), ROOF=(1.95, 2.75), DECK=4.02, CAP=3.6, WING=3),
    "roadster": dict(  # noqa
        WHEEL=("spoke", "#c9ccd2", 6), LAMP="tall", EXH="twin",   # S2000: long hood, cockpit set far back, roll hoops, short tail
        L=4.12, H=1.27, WB=2.40, FO=0.83, TD=0.63, SILL=0.19, OPEN=True,
        OUT=[(0.04, 0.23, "c"), (0.0, 0.42), (0.04, 0.58), (0.26, 0.7), (0.8, 0.8), (1.55, 0.92, "c"),
             (2.02, 1.11, "c"), (2.08, 1.11, "c"), (2.2, 0.95, "c"), (3.2, 0.95), (3.5, 0.97), (3.98, 0.98, "c"),
             (4.11, 0.92), (4.12, 0.74), (4.11, 0.42), (4.07, 0.24, "c")],
        DLO=[(1.6, 0.93), (2.0, 1.1), (2.06, 1.1), (1.72, 0.93)],
        B=None, DOORS=[1.6, 2.75], BELT=0.94, HEAD=(0.04, 0.42, 0.6, 0.67), TAIL=(3.95, 4.12, 0.8, 0.9),
        HOOD=(0.35, 1.45), ROOF=None, DECK=3.9, CAP=None, HOOPS=(2.82, 3.02), HOOP_Z=1.12),
    "hatch": dict(  # noqa
        WHEEL=("spoke", "#1e1f23", 10), LAMP="slim", EXH="center3",   # Civic Type R (FL5): fastback five-door, flared arches, wing on tall stands
        L=4.59, H=1.41, WB=2.735, FO=1.0, TD=0.68, SILL=0.18,
        OUT=[(0.04, 0.21, "c"), (0.0, 0.38), (0.03, 0.6), (0.18, 0.74), (0.62, 0.82), (1.15, 0.94, "c"),
             (1.55, 1.17), (1.92, 1.37), (2.45, 1.41), (3.05, 1.36), (3.85, 1.13), (4.3, 1.03, "c"), (4.53, 0.99),
             (4.59, 0.82), (4.58, 0.45), (4.54, 0.22, "c")],
        DLO=[(1.27, 0.97), (1.92, 1.31), (3.0, 1.3), (3.72, 1.09), (1.27, 0.95)],
        B=2.42, DOORS=[1.25, 2.42, 3.3], BELT=0.97, HEAD=(0.03, 0.36, 0.64, 0.71), TAIL=(4.4, 4.59, 0.86, 0.96),
        HOOD=(0.25, 1.05), ROOF=(2.0, 3.0), DECK=4.25, CAP=3.9, WING=4, FLARE=True),
    "super": dict(  # noqa
        WHEEL=("spoke", "#c9ccd2", 7), LAMP="popup", EXH="twin",   # NSX (NA1): very low, cab-forward canopy, long rear deck, full-width tail light
        L=4.43, H=1.17, WB=2.53, FO=1.0, TD=0.63, SILL=0.16, MID=True,
        OUT=[(0.04, 0.19, "c"), (0.0, 0.33), (0.04, 0.5), (0.35, 0.62), (0.95, 0.74), (1.4, 0.84, "c"),
             (1.7, 1.02), (1.97, 1.15), (2.55, 1.17), (2.88, 1.13), (3.3, 0.99), (3.75, 0.93, "c"), (4.33, 0.9),
             (4.43, 0.84), (4.43, 0.55), (4.4, 0.23, "c")],
        DLO=[(1.47, 0.86), (1.97, 1.1), (2.82, 1.1), (3.08, 0.97), (2.95, 0.88), (1.47, 0.83)],
        B=None, DOORS=[1.5, 2.85], BELT=0.84, HEAD=(0.08, 0.42, 0.52, 0.56), TAIL=(4.4, 4.43, 0.66, 0.8),
        HOOD=(0.3, 1.3), ROOF=(2.05, 2.8), DECK=4.1, CAP=4.1,
        INTAKE=[(2.72, 0.66), (3.1, 0.72), (3.08, 0.44), (2.76, 0.42)]),
    "super2": dict(  # noqa
        WHEEL=("twin", "#2e3036", 5), LAMP="slim", EXH="quad",   # NSX (NC1) Type S: low wedge nose, flying-buttress rear, huge side scoop
        L=4.535, H=1.215, WB=2.63, FO=1.03, TD=0.68, SILL=0.14, MID=True,
        OUT=[(0.03, 0.18, "c"), (0.0, 0.32), (0.02, 0.48, "c"), (0.32, 0.62), (0.95, 0.77), (1.38, 0.87, "c"),
             (1.72, 1.06), (1.98, 1.19), (2.55, 1.215), (2.95, 1.18), (3.45, 1.02), (3.85, 0.97, "c"), (4.38, 0.98),
             (4.53, 0.93, "c"), (4.535, 0.6), (4.49, 0.22, "c")],
        DLO=[(1.46, 0.9), (1.98, 1.14), (2.9, 1.14), (3.22, 0.99), (1.46, 0.86)],
        B=None, DOORS=[1.48, 2.92], BELT=0.87, HEAD=(0.05, 0.42, 0.53, 0.58), TAIL=(4.47, 4.535, 0.83, 0.88),
        HOOD=(0.3, 1.25), ROOF=(2.05, 2.85), DECK=4.15, CAP=4.2,
        INTAKE=[(2.78, 0.82), (3.2, 0.88), (3.16, 0.4), (2.82, 0.4)]),
    "rsx": dict(  # noqa
        WHEEL=("spoke", "#c9ccd2", 5), LAMP="tall", EXH="single",   # RSX Type-S: wedge three-door, beltline kicking up, long sloping hatch with a spoiler
        L=4.37, H=1.40, WB=2.57, FO=0.94, TD=0.62, SILL=0.2,
        OUT=[(0.04, 0.23, "c"), (0.0, 0.41), (0.03, 0.62), (0.18, 0.74), (0.55, 0.82), (1.05, 0.95, "c"),
             (1.42, 1.17), (1.75, 1.37), (2.3, 1.4), (2.75, 1.36), (3.6, 1.12), (3.96, 1.04, "c"), (4.3, 0.99),
             (4.37, 0.86), (4.36, 0.46), (4.32, 0.25, "c")],
        DLO=[(1.15, 0.97), (1.75, 1.31), (2.7, 1.3), (3.45, 1.1), (3.2, 1.08), (1.15, 0.95)],
        B=2.62, DOORS=[1.13, 2.62], BELT=0.97, HEAD=(0.03, 0.38, 0.64, 0.72), TAIL=(4.15, 4.37, 0.88, 0.98),
        HOOD=(0.22, 0.95), ROOF=(1.9, 2.7), DECK=3.98, CAP=3.75, WING=2),
    "tsx": dict(  # noqa
        WHEEL=("spoke", "#c9ccd2", 7), LAMP="tall", EXH="single",   # TSX: a classic three-box sport sedan, upright glass, short high decklid
        L=4.66, H=1.455, WB=2.67, FO=0.95, TD=0.63, SILL=0.21,
        OUT=[(0.04, 0.25, "c"), (0.0, 0.43), (0.02, 0.64), (0.15, 0.78), (0.6, 0.86), (1.15, 0.98, "c"),
             (1.55, 1.22), (1.9, 1.42), (2.35, 1.455), (3.05, 1.44), (3.45, 1.3), (3.78, 1.1, "c"), (3.9, 1.06),
             (4.55, 1.04), (4.66, 0.98, "c"), (4.66, 0.8), (4.64, 0.45), (4.6, 0.27, "c")],
        DLO=[(1.27, 1.0), (1.9, 1.38), (3.04, 1.38), (3.38, 1.24), (3.62, 1.08), (1.27, 0.99)],
        B=2.45, DOORS=[1.25, 2.45, 3.4], BELT=1.0, HEAD=(0.02, 0.33, 0.68, 0.77), TAIL=(4.48, 4.66, 0.86, 0.98),
        HOOD=(0.25, 1.05), ROOF=(2.05, 3.0), DECK=4.4, CAP=3.3, C=3.3),
    "integra_s": dict(  # noqa
        WHEEL=("spoke", "#3a3d44", 10), LAMP="slim", EXH="center3",   # Integra Type S: long fastback liftback roof, wide flares, small ducktail
        L=4.73, H=1.39, WB=2.735, FO=1.0, TD=0.67, SILL=0.18,
        OUT=[(0.04, 0.21, "c"), (0.0, 0.38), (0.03, 0.6), (0.18, 0.73), (0.6, 0.82), (1.18, 0.95, "c"),
             (1.58, 1.17), (1.95, 1.35), (2.45, 1.39), (3.0, 1.36), (3.95, 1.12), (4.45, 1.03, "c"), (4.66, 1.0, "c"),
             (4.73, 0.86), (4.72, 0.45), (4.68, 0.22, "c")],
        DLO=[(1.3, 0.97), (1.95, 1.3), (3.0, 1.3), (3.82, 1.1), (3.55, 1.05), (1.3, 0.96)],
        B=2.45, DOORS=[1.28, 2.45, 3.35], BELT=0.97, HEAD=(0.03, 0.36, 0.63, 0.7), TAIL=(4.5, 4.73, 0.88, 0.97),
        HOOD=(0.25, 1.08), ROOF=(2.05, 2.95), DECK=4.45, CAP=3.9, WING=2, FLARE=True),
    "tlx": dict(  # noqa
        WHEEL=("twin", "#4a4e57", 5), LAMP="slim", EXH="quad",   # TLX Type S: long hood with a long dash-to-axle, cabin pushed back, coupe-like roof, ducktail
        L=4.94, H=1.43, WB=2.87, FO=0.95, TD=0.68, SILL=0.18,
        OUT=[(0.04, 0.21, "c"), (0.0, 0.4), (0.03, 0.63), (0.2, 0.77), (0.75, 0.86), (1.42, 1.0, "c"),
             (1.85, 1.24), (2.22, 1.4), (2.72, 1.43), (3.28, 1.4), (4.05, 1.13), (4.38, 1.05, "c"), (4.82, 1.02, "c"),
             (4.94, 0.94), (4.93, 0.45), (4.89, 0.22, "c")],
        DLO=[(1.53, 1.02), (2.22, 1.35), (3.25, 1.34), (3.95, 1.1), (1.53, 1.0)],
        B=2.78, DOORS=[1.5, 2.78, 3.65], BELT=1.01, HEAD=(0.03, 0.4, 0.67, 0.72), TAIL=(4.78, 4.94, 0.88, 0.95),
        HOOD=(0.3, 1.32), ROOF=(2.3, 3.2), DECK=4.62, CAP=4.1),
    "proto": dict(  # noqa
        LAMP="slim", EXH="none",   # endurance prototype: splitter, tall wheel fenders, bubble canopy, fin, long tail
        L=5.1, H=1.06, WB=3.15, FO=1.0, TD=0.71, SILL=0.14, MID=True, GT3=True, PROTO=True,
        OUT=[(0.0, 0.1, "c"), (0.03, 0.3), (0.3, 0.44), (0.72, 0.68), (1.0, 0.8), (1.3, 0.76), (1.7, 0.78, "c"),
             (2.05, 1.0), (2.5, 1.06), (2.92, 1.0), (3.35, 0.88), (3.85, 0.84), (4.15, 0.86), (4.55, 0.8),
             (5.02, 0.72, "c"), (5.1, 0.42), (5.08, 0.14, "c")],
        DLO=[(1.82, 0.84), (2.1, 1.0), (2.58, 1.01), (2.86, 0.92), (1.82, 0.84)],
        B=None, DOORS=[1.75, 2.85], BELT=0.84, HEAD=(0.12, 0.45, 0.42, 0.46), TAIL=(5.0, 5.1, 0.58, 0.64),
        CUTS=[(1.4, 0.76), (3.72, 0.86)],
        HOOD=None, ROOF=None, DECK=4.85, CAP=None, WING=5,
        FIN=[(2.8, 1.02), (4.55, 1.0), (4.6, 0.84), (3.35, 0.88)],
        INTAKE=[(3.05, 0.62), (3.62, 0.66), (3.6, 0.38), (3.1, 0.36)]),
}
PROFILES.update({
    "crx": dict(  # noqa
        WHEEL=("spoke", "#c9ccd2", 4), LAMP="slim", EXH="single",   # CR-X SiR (EF8): tiny two-seater, long flat roof, chopped Kamm tail
        L=3.755, H=1.27, WB=2.30, FO=0.78, TD=0.58, SILL=0.19,
        OUT=[(0.04, 0.22, "c"), (0.0, 0.38), (0.03, 0.55), (0.2, 0.64), (0.6, 0.72), (1.05, 0.82, "c"),
             (1.4, 1.04), (1.72, 1.24), (2.2, 1.27), (2.75, 1.24), (3.35, 1.1), (3.62, 1.02, "c"), (3.72, 0.98),
             (3.755, 0.8), (3.75, 0.45), (3.71, 0.24, "c")],
        DLO=[(1.1, 0.85), (1.72, 1.19), (2.65, 1.19), (3.2, 1.03), (1.1, 0.83)],
        B=2.35, DOORS=[1.08, 2.35], BELT=0.85, HEAD=(0.03, 0.36, 0.52, 0.6), TAIL=(3.62, 3.755, 0.78, 0.92),
        HOOD=(0.2, 0.95), ROOF=(1.85, 2.6), DECK=3.6, CAP=3.3),
    "s660": dict(  # noqa
        WHEEL=("twin", "#2e3036", 5), LAMP="slim", EXH="single",   # S660: a kei mid-engine roadster, cockpit forward, hoops, engine cover
        L=3.395, H=1.18, WB=2.285, FO=0.6, TD=0.58, SILL=0.15, OPEN=True, MID=True,
        OUT=[(0.04, 0.2, "c"), (0.0, 0.36), (0.04, 0.52), (0.3, 0.62), (0.75, 0.72), (1.1, 0.8, "c"),
             (1.3, 0.85, "c"), (2.05, 0.86), (2.45, 0.92), (2.9, 0.92), (3.32, 0.86, "c"),
             (3.395, 0.7), (3.39, 0.4), (3.35, 0.22, "c")],
        DLO=[(1.05, 0.83), (1.47, 1.14), (1.6, 1.15), (1.63, 0.86)],  # raked screen, short header, quarter glass
        B=None, DOORS=[1.15, 2.2], BELT=0.82, HEAD=(0.05, 0.38, 0.52, 0.58), TAIL=(3.25, 3.395, 0.72, 0.82),
        HOOD=(0.3, 1.0), ROOF=None, DECK=3.2, CAP=None, HOOPS=(2.15, 2.35), HOOP_Z=1.1,
        INTAKE=[(2.3, 0.7), (2.6, 0.74), (2.58, 0.45), (2.32, 0.44)]),
    "prelude": dict(  # noqa
        WHEEL=("spoke", "#c9ccd2", 5), LAMP="tall", EXH="single",   # Prelude (5th gen): low notchback coupe, upright tail, short deck
        L=4.52, H=1.315, WB=2.585, FO=0.95, TD=0.62, SILL=0.2,
        OUT=[(0.04, 0.23, "c"), (0.0, 0.41), (0.03, 0.6), (0.2, 0.7), (0.65, 0.78), (1.15, 0.9, "c"),
             (1.5, 1.1), (1.85, 1.29), (2.35, 1.315), (2.9, 1.28), (3.45, 1.1), (3.75, 0.98, "c"), (4.4, 0.96),
             (4.52, 0.9, "c"), (4.52, 0.75), (4.51, 0.45), (4.47, 0.25, "c")],
        DLO=[(1.22, 0.92), (1.85, 1.24), (2.85, 1.23), (3.35, 1.06), (1.22, 0.9)],
        B=2.75, DOORS=[1.2, 2.75], BELT=0.92, HEAD=(0.03, 0.37, 0.6, 0.68), TAIL=(4.35, 4.52, 0.8, 0.92),
        HOOD=(0.25, 1.05), ROOF=(2.0, 2.85), DECK=4.3, CAP=3.75),
    "legend": dict(  # noqa
        WHEEL=("spoke", "#d8d8d8", 7), LAMP="slim", EXH="twin",   # Legend coupe (2nd gen): long hood, formal roof, long flat deck
        L=4.88, H=1.37, WB=2.83, FO=0.95, TD=0.64, SILL=0.21,
        OUT=[(0.04, 0.24, "c"), (0.0, 0.42), (0.02, 0.62), (0.15, 0.75), (0.7, 0.83), (1.35, 0.95, "c"),
             (1.72, 1.15), (2.05, 1.34), (2.55, 1.37), (3.15, 1.35), (3.6, 1.18), (3.95, 1.03, "c"), (4.75, 1.0),
             (4.88, 0.93, "c"), (4.88, 0.78), (4.87, 0.45), (4.83, 0.26, "c")],
        DLO=[(1.45, 0.97), (2.05, 1.3), (3.1, 1.3), (3.55, 1.12), (3.72, 1.02), (1.45, 0.96)],
        B=2.95, DOORS=[1.42, 2.95], BELT=0.97, HEAD=(0.02, 0.34, 0.62, 0.7), TAIL=(4.7, 4.88, 0.82, 0.95),
        HOOD=(0.25, 1.25), ROOF=(2.15, 3.05), DECK=4.6, CAP=3.95),
})
PROFILES["super3"] = PROFILES["super2"]                               # Acura NSX: the same NC1 shape

# Visual tiers per part level (0..5)
WHEEL_STYLES = [
    ("steel", "#4a4d55", 0), ("5-spoke", "#c9ccd2", 5), ("6-spoke", "#d7d9de", 6),
    ("10-spoke forged", "#5b5f68", 10), ("6-spoke bronze", "#b0823c", 6), ("center-lock", "#c19a49", 7),
]
CALIPER = [None, "#2a2a2a", "#d62828", "#d62828", "#f4c430", "#f4c430"]


def _hex(c: str) -> tuple[int, int, int]:
    c = (c or "#888888").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except ValueError:
        return 136, 136, 136


def _mix(c: str, to: str, t: float) -> str:
    a, b = _hex(c), _hex(to)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _uid(*bits) -> str:
    return "c" + format(abs(hash(bits)) % 10 ** 8, "x")


def _wheel(cx: float, cy: float, tires: int, brakes: int, gt3: bool, uid: str = "w", stock=None) -> str:
    style, rim, spokes = WHEEL_STYLES[min(tires, 5)]
    if stock and tires < 3 and not gt3:  # the car's own factory wheel design until you fit aftermarket ones
        style, rim, spokes = stock
    if gt3 and tires < 5:
        style, rim, spokes = WHEEL_STYLES[5]
    r_rim = 12.5 + min(tires, 5) * 0.35
    rt = R_TIRE + (1 if tires >= 3 else 0)
    lite, deep = _mix(rim, "#ffffff", .55), _mix(rim, "#000000", .45)
    out = [f'<defs><radialGradient id="{uid}t" cx=".5" cy=".5" r=".5"><stop offset=".72" stop-color="#16171b"/>'
           f'<stop offset=".9" stop-color="#25262b"/><stop offset="1" stop-color="#08080a"/></radialGradient>'
           f'<linearGradient id="{uid}r" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{lite}"/>'
           f'<stop offset=".5" stop-color="{rim}"/><stop offset="1" stop-color="{deep}"/></linearGradient></defs>',
           f'<circle cx="{cx}" cy="{cy}" r="{rt}" fill="url(#{uid}t)"/>',  # tyre with a rounded sidewall
           f'<path d="M{cx - rt + 3},{cy - 4} A{rt - 3},{rt - 3} 0 0 1 {cx - 4},{cy - rt + 3}" stroke="#ffffff" '
           f'stroke-opacity=".08" stroke-width="2" fill="none"/>',
           f'<circle cx="{cx}" cy="{cy}" r="{r_rim + 1}" fill="#0e0f12"/>',  # barrel depth
           f'<circle cx="{cx}" cy="{cy}" r="{r_rim}" fill="#1c1d22"/>']
    rotor = 7.5 + brakes * 0.7
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{rotor}" fill="#8a8e96"/>'
               f'<circle cx="{cx}" cy="{cy}" r="{rotor - 1.6}" fill="none" stroke="#a7abb2" stroke-width=".6"/>')
    if brakes >= 3:  # drilled / slotted discs
        for k in range(12):
            a = math.radians(k * 30)
            out.append(f'<circle cx="{cx + (rotor - 2.4) * math.cos(a):.1f}" cy="{cy + (rotor - 2.4) * math.sin(a):.1f}" '
                       f'r=".55" fill="#5c5f66"/>')
    cal = CALIPER[min(brakes, 5)] or "#45484f"  # factory calipers are a plain grey you can still see through the spokes
    if cal:
        a0, a1 = math.radians(-62), math.radians(-8)
        ro = rotor + 1.5
        x0, y0 = cx + ro * math.cos(a0), cy + ro * math.sin(a0)
        x1, y1 = cx + ro * math.cos(a1), cy + ro * math.sin(a1)
        out.append(f'<path d="M{x0:.1f},{y0:.1f} A{ro},{ro} 0 0 1 {x1:.1f},{y1:.1f}" stroke="{cal}" '
                   f'stroke-width="{3.2 + brakes * 0.45:.1f}" fill="none" stroke-linecap="round"/>'
                   f'<path d="M{x0:.1f},{y0:.1f} A{ro},{ro} 0 0 1 {x1:.1f},{y1:.1f}" stroke="#ffffff" stroke-opacity=".3" '
                   f'stroke-width=".8" fill="none" transform="translate(-.4,-.6)"/>')
    if style == "steel":
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r_rim}" fill="url(#{uid}r)"/>'
                   f'<circle cx="{cx}" cy="{cy}" r="{r_rim - 3}" fill="none" stroke="{deep}" stroke-width="1"/>')
        for k in range(5):
            a = math.radians(k * 72)
            out.append(f'<circle cx="{cx + 7 * math.cos(a):.1f}" cy="{cy + 7 * math.sin(a):.1f}" r="1.6" fill="#24262b"/>')
        out.append(f'<circle cx="{cx}" cy="{cy}" r="3" fill="#2a2c31"/>')
    else:
        w = 3.0 if spokes <= 6 else 1.6
        twin = style == "twin"
        if twin:
            w = 1.6
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r_rim}" fill="none" stroke="url(#{uid}r)" stroke-width="2.4"/>')
        angs = ([k * 360 / spokes + 18 + d for k in range(spokes) for d in (-6, 6)] if twin
                else [k * 360 / spokes + 18 for k in range(spokes)])
        for deg in angs:
            a = math.radians(deg)
            x_0, y_0 = cx + 3.2 * math.cos(a), cy + 3.2 * math.sin(a)
            x_1, y_1 = cx + (r_rim - 1) * math.cos(a), cy + (r_rim - 1) * math.sin(a)
            out.append(f'<line x1="{x_0:.1f}" y1="{y_0:.1f}" x2="{x_1:.1f}" y2="{y_1:.1f}" stroke="{deep}" '
                       f'stroke-width="{w + 1:.1f}" stroke-linecap="round"/>'
                       f'<line x1="{x_0:.1f}" y1="{y_0:.1f}" x2="{x_1:.1f}" y2="{y_1:.1f}" stroke="url(#{uid}r)" '
                       f'stroke-width="{w}" stroke-linecap="round"/>')
        hub = "#e9c46a" if style == "center-lock" else rim
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{4.2 if style == "center-lock" else 3.4}" fill="{hub}" stroke="{deep}" stroke-width=".6"/>')
        if style != "center-lock":  # lug nuts
            for k in range(5):
                a = math.radians(k * 72 + 36)
                out.append(f'<circle cx="{cx + 2 * math.cos(a):.1f}" cy="{cy + 2 * math.sin(a):.1f}" r=".5" fill="{deep}"/>')
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{r_rim + .2}" fill="none" stroke="{lite}" stroke-opacity=".55" stroke-width=".7"/>'
               f'<circle cx="{cx}" cy="{cy}" r="{(rt + r_rim) / 2 + 1:.1f}" fill="none" stroke="#000" stroke-opacity=".5" stroke-width=".6"/>'
               f'<circle cx="{cx}" cy="{cy}" r="{rt - .6}" fill="none" stroke="#3a3c42" stroke-opacity=".7" stroke-width=".5"/>')
    sw = (rt + r_rim) / 2 + 2.6  # sidewall lettering, a broken ring on the tyre
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{sw:.1f}" fill="none" stroke="#b9bdc6" stroke-opacity=".22" stroke-width="1.1" '
               f'stroke-dasharray="5 2.2 1.4 2.2 8 9" transform="rotate(-120 {cx} {cy})"/>')
    out.append(f'<ellipse cx="{cx - 4}" cy="{cy - 6}" rx="{r_rim * .55:.1f}" ry="{r_rim * .25:.1f}" fill="#ffffff" '
               f'opacity=".07" transform="rotate(-35 {cx - 4} {cy - 6})"/>')  # glint on the rim
    return "".join(out)


def _scaled(p: dict, fx: float, fz: float, **over) -> dict:
    """A profile stretched in length (fx) and height (fz): for the race versions of a road car."""
    def pt(r):
        return (r[0] * fx, r[1] * fz) + tuple(r[2:])
    q = dict(p)
    for k in ("OUT", "DLO", "INTAKE", "FIN"):
        if p.get(k):
            q[k] = [pt(r) for r in p[k]]
    for k in ("HEAD", "TAIL"):
        a, b, c, d = p[k]
        q[k] = (a * fx, b * fx, c * fz, d * fz)
    for k in ("B", "DECK", "CAP", "C"):
        if p.get(k):
            q[k] = p[k] * fx
    for k in ("DOORS",):
        q[k] = [x * fx for x in p[k]]
    for k in ("HOOD", "ROOF"):
        if p.get(k):
            q[k] = (p[k][0] * fx, p[k][1] * fx)
    q["BELT"] = p["BELT"] * fz
    q.update(over)
    return q


def _blunt(name: str, dz: float) -> None:
    """A modern front end: pedestrian-safety rules made noses taller and blunter than the 80s/90s wedges."""
    p = PROFILES[name]
    o = [tuple(r) for r in p["OUT"]]
    o[2] = (o[2][0], o[2][1] + dz) + o[2][2:]
    o[3] = (o[3][0] * 0.8, o[3][1] + dz * 0.9) + o[3][2:]
    o[4] = (o[4][0], o[4][1] + dz * 0.6) + o[4][2:]
    a, b, c, d = p["HEAD"]
    p.update(OUT=o, HEAD=(a, b, c + dz * 0.85, d + dz * 0.85))


for _n, _dz in (("sedan", .07), ("hatch", .08), ("tlx", .08), ("integra_s", .08), ("tsx", .04)):
    _blunt(_n, _dz)

PROFILES["gt3"] = _scaled(PROFILES["super2"], 4.64 / 4.535, 0.955, L=4.64, H=1.16, TD=0.71, SILL=0.14, GT3=True, WING=5)
PROFILES["gt3evo"] = dict(PROFILES["gt3"])
# Civic Type R TCR: the FL5 on stilts no more, wider, lower, a big wing; ARX-05: the shorter prototype before the ARX-06
PROFILES["tcr"] = _scaled(PROFILES["hatch"], 4.6 / 4.59, 1.36 / 1.41, L=4.6, H=1.36, TD=0.68, SILL=0.12, GT3=True,
                          WING=5, FLARE=True, WHEEL=("spoke", "#1e1f23", 6))
PROFILES["proto05"] = _scaled(PROFILES["proto"], 4.75 / 5.1, 1.03 / 1.06, L=4.75, H=1.03, WB=3.05, TD=0.70)


def _variant(base: str, L: float, H: float, WB: float, **over) -> dict:
    """An original body for another car of the same kind: the base outline re-proportioned to that car's published
    length, height and wheelbase (facts, not styling), with its own wheels and details."""
    b = PROFILES[base]
    fx, fz = L / b["L"], H / b["H"]
    return _scaled(b, fx, fz, **{"L": L, "H": H, "WB": WB, "FO": b["FO"] * fx * over.pop("fo", 1.0),
                                 "SILL": b["SILL"] * fz, **over})


# Three more body types, drawn from how those kinds of car are laid out (not from any one model's styling):
PROFILES["boxsedan"] = dict(  # rally sedan: upright three-box, tall glass, a real boot with a wing on it
    WHEEL=("spoke", "#c9a227", 10), LAMP="tall", EXH="single",
    L=4.5, H=1.46, WB=2.63, FO=0.93, TD=0.66, SILL=0.2,
    OUT=[(0.04, 0.24, "c"), (0.0, 0.42), (0.03, 0.64), (0.14, 0.78), (0.6, 0.88), (1.1, 0.97, "c"),
         (1.42, 1.22), (1.72, 1.42), (2.3, 1.46), (2.98, 1.44), (3.36, 1.28), (3.68, 1.08, "c"), (4.3, 1.06),
         (4.47, 1.02, "c"), (4.5, 0.85), (4.49, 0.45), (4.45, 0.25, "c")],
    DLO=[(1.2, 1.0), (1.74, 1.36), (2.96, 1.37), (3.52, 1.07), (1.2, 0.98)],
    B=2.35, DOORS=[1.18, 2.35, 3.3], BELT=1.0, HEAD=(0.03, 0.36, 0.68, 0.78), TAIL=(4.3, 4.5, 0.86, 0.98),
    HOOD=(0.25, 1.0), ROOF=(1.85, 2.9), DECK=4.22, CAP=3.7, WING=4, FLARE=True)
PROFILES["gtcoupe"] = dict(  # front-engine GT: long hood, cabin set well back, short fast tail
    WHEEL=("twin", "#2e3036", 5), LAMP="slim", EXH="twin",
    L=4.38, H=1.3, WB=2.5, FO=0.9, TD=0.68, SILL=0.17,
    OUT=[(0.04, 0.22, "c"), (0.0, 0.4), (0.04, 0.58), (0.25, 0.7), (0.9, 0.8), (1.7, 0.9, "c"),
         (2.05, 1.1), (2.4, 1.27), (2.8, 1.3), (3.2, 1.26), (3.75, 1.08), (4.1, 1.0, "c"), (4.32, 0.97),
         (4.38, 0.82), (4.37, 0.45), (4.33, 0.24, "c")],
    DLO=[(1.78, 0.92), (2.4, 1.22), (3.1, 1.21), (3.6, 1.02), (1.78, 0.9)],
    B=None, DOORS=[1.72, 2.95], BELT=0.92, HEAD=(0.03, 0.4, 0.6, 0.67), TAIL=(4.2, 4.38, 0.84, 0.94),
    HOOD=(0.3, 1.6), ROOF=(2.45, 3.15), DECK=4.15, CAP=3.8)
PROFILES["rearfast"] = dict(  # rear-engine coupe: short low nose, roof peak far forward, one long slope to the tail
    WHEEL=("spoke", "#c9ccd2", 10), LAMP="tall", EXH="twin",
    L=4.57, H=1.3, WB=2.46, FO=1.0, TD=0.7, SILL=0.16, MID=True,
    OUT=[(0.04, 0.2, "c"), (0.0, 0.36), (0.04, 0.56), (0.3, 0.7), (0.8, 0.8), (1.25, 0.9, "c"),
         (1.6, 1.12), (1.95, 1.28), (2.35, 1.3), (2.9, 1.24), (3.5, 1.1), (4.05, 0.98), (4.45, 0.9, "c"),
         (4.57, 0.8), (4.56, 0.45), (4.52, 0.22, "c")],
    DLO=[(1.32, 0.92), (1.95, 1.23), (2.6, 1.22), (3.25, 1.02), (1.32, 0.9)],
    B=2.5, DOORS=[1.3, 2.5], BELT=0.92, HEAD=(0.04, 0.38, 0.62, 0.74), TAIL=(4.4, 4.57, 0.82, 0.88),
    HOOD=(0.3, 1.15), ROOF=(1.95, 2.7), DECK=4.3, CAP=3.6)

# the rest of the paddock (each to its own size; shapes stay generic for the type of car, no badges)
PROFILES["mx5"] = _variant("roadster", 3.915, 1.235, 2.31, WHEEL=("spoke", "#3a3d44", 8), TD=0.60, EXH="twin")
PROFILES["gr86"] = _variant("coupe", 4.265, 1.31, 2.575, WHEEL=("twin", "#2e3036", 5), WING=2, EXH="twin")
PROFILES["wrx"] = _variant("boxsedan", 4.595, 1.475, 2.65, EXH="quad")
PROFILES["evo"] = _variant("boxsedan", 4.49, 1.45, 2.625, WHEEL=("spoke", "#efeee8", 6), LAMP="slim", fo=0.97)
PROFILES["zcar"] = _variant("gtcoupe", 4.38, 1.315, 2.55, fo=0.96)
PROFILES["supra"] = _variant("gtcoupe", 4.38, 1.29, 2.47, WHEEL=("twin", "#3a3d44", 5), WING=2, LAMP="tall", fo=1.06)
PROFILES["gtr"] = _variant("gtcoupe", 4.71, 1.37, 2.78, WHEEL=("spoke", "#2e3036", 10), TD=0.72, WING=3, FLARE=True,
                           EXH="quad", LAMP="tall")
PROFILES["z06"] = _variant("super2", 4.685, 1.235, 2.72, WHEEL=("spoke", "#1e1f23", 10), TD=0.70, WING=3, EXH="quad")
PROFILES["gt3rs"] = _variant("rearfast", 4.57, 1.32, 2.457, WING=5, FLARE=True)
PROFILES["m4gt3"] = _variant("gtcoupe", 5.02, 1.31, 2.917, WHEEL=("spoke", "#1e1f23", 6), TD=0.71, SILL=0.13, GT3=True,
                             WING=5, FLARE=True)
PROFILES["gt3r"] = _variant("rearfast", 4.62, 1.28, 2.507, WHEEL=("spoke", "#1e1f23", 6), TD=0.71, SILL=0.13, GT3=True,
                            WING=5, FLARE=True)
PROFILES["vsr"] = _variant("proto05", 5.1, 1.06, 3.148, TD=0.71)
PROFILES["p963"] = _variant("proto", 5.1, 1.04, 3.148, TD=0.71)

# ── Dec 2026: the cars that borrowed another car's outline get their own, traced from each car's side view to its
# published length, height and wheelbase. Shapes only: no badges, logos or wordmarks. ──
PROFILES["mx5"] = dict(  # ND MX-5: short overhangs, fenders that crest over the wheels, windscreen well back, tiny ducktail
    WHEEL=("spoke", "#3a3d44", 8), LAMP="slim", EXH="twin",
    L=3.915, H=1.235, WB=2.31, FO=0.78, TD=0.61, SILL=0.17, OPEN=True,
    OUT=[(0.04, 0.2, "c"), (0.0, 0.37), (0.06, 0.55), (0.3, 0.66), (0.62, 0.74), (0.95, 0.78), (1.32, 0.82, "c"),
         (1.84, 1.22, "c"), (1.9, 1.22, "c"), (1.98, 0.93, "c"), (2.9, 0.93), (3.4, 0.95), (3.78, 0.98, "c"),
         (3.9, 0.92), (3.915, 0.72), (3.9, 0.42), (3.86, 0.22, "c")],
    DLO=[(1.38, 0.85), (1.84, 1.19), (1.89, 1.19), (1.46, 0.85)],
    B=None, DOORS=[1.4, 2.42], BELT=0.86, HEAD=(0.04, 0.46, 0.58, 0.66), TAIL=(3.72, 3.915, 0.8, 0.9),
    HOOD=(0.35, 1.3), ROOF=None, DECK=3.62, CAP=None, HOOPS=(2.48, 2.62), HOOP_Z=1.03)
PROFILES["gr86"] = dict(  # GR86: long hood, cabin set back, fastback glass into a short notched boot with a ducktail
    WHEEL=("twin", "#2e3036", 5), LAMP="slim", EXH="twin",
    L=4.265, H=1.31, WB=2.575, FO=0.86, TD=0.63, SILL=0.18,
    OUT=[(0.04, 0.21, "c"), (0.0, 0.38), (0.05, 0.56), (0.3, 0.66), (0.8, 0.77), (1.38, 0.9, "c"),
         (1.72, 1.12), (2.02, 1.29), (2.4, 1.31), (2.78, 1.27), (3.25, 1.12), (3.62, 1.02, "c"), (4.08, 1.0),
         (4.16, 1.03, "c"), (4.265, 0.84), (4.25, 0.45), (4.21, 0.22, "c")],
    DLO=[(1.45, 0.93), (2.02, 1.24), (2.72, 1.23), (3.22, 1.05), (1.45, 0.91)],
    B=2.6, DOORS=[1.43, 2.6], BELT=0.93, HEAD=(0.03, 0.48, 0.6, 0.68), TAIL=(4.06, 4.265, 0.84, 0.95),
    HOOD=(0.3, 1.3), ROOF=(2.05, 2.75), DECK=4.12, CAP=3.65)
PROFILES["zcar"] = dict(  # Z (RZ34): long hood, roof peak early, one long slope to a sharp hatch lip, a tall flat tail
    WHEEL=("twin", "#2e3036", 5), LAMP="tall", EXH="twin",
    L=4.38, H=1.315, WB=2.55, FO=0.9, TD=0.67, SILL=0.17,
    OUT=[(0.04, 0.22, "c"), (0.0, 0.4), (0.04, 0.6), (0.3, 0.71), (0.9, 0.81), (1.5, 0.9, "c"),
         (1.86, 1.13), (2.15, 1.3), (2.45, 1.315), (2.9, 1.25), (3.45, 1.13), (3.95, 1.05), (4.22, 1.04, "c"),
         (4.38, 0.93), (4.37, 0.45), (4.33, 0.23, "c")],
    DLO=[(1.58, 0.94), (2.15, 1.25), (2.6, 1.26), (3.2, 1.13), (3.52, 1.04), (3.36, 1.0), (1.58, 0.92)],
    B=None, DOORS=[1.56, 2.92], BELT=0.94, HEAD=(0.03, 0.5, 0.62, 0.74), TAIL=(4.25, 4.38, 0.86, 0.98),
    HOOD=(0.3, 1.45), ROOF=(2.15, 2.85), DECK=4.15, CAP=3.75)
PROFILES["supra"] = dict(  # GR Supra (A90): low long nose, cabin pushed back, double-bubble roof, high haunches, ducktail
    WHEEL=("twin", "#3a3d44", 5), LAMP="slim", EXH="twin",
    L=4.38, H=1.292, WB=2.47, FO=0.95, TD=0.67, SILL=0.16, FLARE=True,
    OUT=[(0.04, 0.2, "c"), (0.0, 0.36), (0.05, 0.56), (0.35, 0.68), (0.95, 0.8), (1.58, 0.92, "c"),
         (1.92, 1.13), (2.22, 1.28), (2.55, 1.292), (2.9, 1.24), (3.4, 1.1), (3.92, 1.03), (4.12, 1.07, "c"),
         (4.38, 0.9), (4.37, 0.45), (4.33, 0.22, "c")],
    DLO=[(1.66, 0.95), (2.22, 1.24), (2.75, 1.22), (3.42, 1.0), (1.66, 0.93)],
    B=None, DOORS=[1.64, 2.88], BELT=0.95, HEAD=(0.03, 0.62, 0.6, 0.7), TAIL=(4.18, 4.38, 0.86, 0.96),
    HOOD=(0.35, 1.5), ROOF=(2.25, 2.8), DECK=4.12, CAP=3.6, WING=2)
PROFILES["gtr"] = dict(  # GT-R (R35): tall and square-shouldered, flat roof, the blade that kinks the rear window, high boot
    WHEEL=("spoke", "#2e3036", 10), LAMP="tall", EXH="quad",
    L=4.71, H=1.37, WB=2.78, FO=0.95, TD=0.71, SILL=0.17, FLARE=True,
    OUT=[(0.04, 0.22, "c"), (0.0, 0.42), (0.04, 0.66), (0.3, 0.78), (0.95, 0.88), (1.58, 0.99, "c"),
         (1.95, 1.2), (2.3, 1.36), (2.65, 1.37), (3.08, 1.35), (3.5, 1.2), (3.82, 1.12, "c"), (4.5, 1.1),
         (4.66, 1.06, "c"), (4.71, 0.88), (4.7, 0.45), (4.66, 0.23, "c")],
    DLO=[(1.64, 1.02), (2.3, 1.32), (3.02, 1.32), (3.4, 1.16), (3.26, 1.08), (1.64, 1.0)],
    B=2.92, DOORS=[1.62, 2.92], BELT=1.02, HEAD=(0.03, 0.52, 0.68, 0.8), TAIL=(4.55, 4.71, 0.9, 1.0),
    HOOD=(0.3, 1.5), ROOF=(2.3, 3.05), DECK=4.45, CAP=3.9, WING=3)
PROFILES["z06"] = dict(  # Corvette Z06 (C8): cab-forward, short low nose, big side intake, long flat engine deck, tall tail
    WHEEL=("spoke", "#1e1f23", 10), LAMP="slim", EXH="quad",
    L=4.685, H=1.235, WB=2.722, FO=1.02, TD=0.70, SILL=0.14, MID=True, FLARE=True,
    OUT=[(0.04, 0.18, "c"), (0.0, 0.33), (0.05, 0.5), (0.35, 0.61), (0.8, 0.71), (1.28, 0.82, "c"),
         (1.7, 1.06), (2.05, 1.225), (2.4, 1.235), (2.85, 1.18), (3.5, 1.1), (4.15, 1.04), (4.5, 1.02, "c"),
         (4.685, 0.92), (4.675, 0.45), (4.64, 0.2, "c")],
    DLO=[(1.36, 0.86), (2.05, 1.19), (2.62, 1.18), (2.95, 1.0), (1.36, 0.84)],
    B=None, DOORS=[1.36, 2.92], BELT=0.86, HEAD=(0.05, 0.5, 0.5, 0.58), TAIL=(4.52, 4.685, 0.84, 0.92),
    HOOD=(0.3, 1.2), ROOF=(2.05, 2.7), DECK=4.4, CAP=4.3, WING=3,
    INTAKE=[(2.98, 0.88), (3.5, 0.92), (3.46, 0.42), (3.02, 0.44)])
PROFILES["gt3rs"] = dict(  # 911 GT3 RS (992): fender lamps above a low bonnet, one arc from the roof to the tail, big wing
    WHEEL=("spoke", "#c9ccd2", 10), LAMP="tall", EXH="twin",
    L=4.572, H=1.322, WB=2.457, FO=0.98, TD=0.69, SILL=0.15, MID=True, FLARE=True,
    OUT=[(0.04, 0.19, "c"), (0.0, 0.34), (0.05, 0.54), (0.2, 0.7), (0.38, 0.78), (0.8, 0.82), (1.2, 0.87, "c"),
         (1.58, 1.1), (1.95, 1.3), (2.3, 1.322), (2.75, 1.27), (3.3, 1.15), (3.85, 1.02), (4.3, 0.96, "c"),
         (4.52, 0.9), (4.572, 0.78), (4.56, 0.45), (4.52, 0.21, "c")],
    DLO=[(1.28, 0.92), (1.95, 1.26), (2.45, 1.27), (2.95, 1.15), (3.2, 1.0), (1.28, 0.9)],
    B=2.55, DOORS=[1.26, 2.55], BELT=0.92, HEAD=(0.06, 0.44, 0.64, 0.78), TAIL=(4.36, 4.572, 0.82, 0.88),
    HOOD=(0.4, 1.1), ROOF=(1.95, 2.65), DECK=4.15, CAP=3.6, WING=5)
PROFILES["gt3r"] = dict(PROFILES["gt3rs"], WHEEL=("spoke", "#1e1f23", 6), L=4.619, H=1.28, WB=2.507, TD=0.71,
                        SILL=0.13, GT3=True)
PROFILES["m4gt3"] = dict(  # M4 GT3: tall upright nose, long bonnet, coupe roof, the kink in the rear window line, short boot
    WHEEL=("spoke", "#1e1f23", 6), LAMP="slim", EXH="twin",
    L=5.02, H=1.31, WB=2.917, FO=1.14, TD=0.71, SILL=0.13, GT3=True, FLARE=True,
    OUT=[(0.04, 0.15, "c"), (0.0, 0.34), (0.02, 0.66), (0.14, 0.78), (0.65, 0.86), (1.65, 0.98, "c"),
         (2.1, 1.2), (2.52, 1.3), (2.95, 1.31), (3.45, 1.26), (3.9, 1.1), (4.28, 1.03, "c"), (4.84, 1.0),
         (4.98, 0.94, "c"), (5.02, 0.76), (5.0, 0.4), (4.95, 0.18, "c")],
    DLO=[(1.75, 1.0), (2.5, 1.26), (3.35, 1.23), (3.9, 1.06), (3.78, 1.02), (1.75, 0.98)],
    B=3.05, DOORS=[1.72, 3.05], BELT=1.0, HEAD=(0.03, 0.6, 0.64, 0.74), TAIL=(4.82, 5.02, 0.84, 0.94),
    HOOD=(0.3, 1.6), ROOF=(2.5, 3.35), DECK=4.6, CAP=4.0, WING=5)
PROFILES["wrx"] = dict(PROFILES["wrx"], HOODSCOOP=(0.5, 0.86))  # the STI's bonnet scoop
PROFILES["p963"] = _variant("proto", 5.1, 1.06, 3.148, TD=0.71)   # LMDh: 5,100 mm long, 1,060 mm tall, 3,148 mm wheelbase
# ── traced side profiles (car_traces.py) win over the hand-drawn ones above ──
from car_traces import TRACED as _TRACED  # noqa: E402
_TRACE_BASE = {"tlx1": "tlx"}
for _k, _v in _TRACED.items():
    PROFILES[_k] = {**PROFILES.get(_k, PROFILES[_TRACE_BASE.get(_k, "sedan")]), **_v}
PROFILES["super3"] = PROFILES["super2"]                                   # Acura NSX: the same NC1 shape
PROFILES["gt3rs"]["LAMP"] = "round"  # 911: round lamps set into the sloping front wings
PROFILES["gt3r"] = dict(PROFILES["gt3rs"], WHEEL=("spoke", "#1e1f23", 6), TD=0.71, SILL=0.13, GT3=True)
# race cars built on traced road cars: re-derive them now that their bases come from photos
_s2 = PROFILES["super2"]
PROFILES["gt3"] = _scaled(_s2, 4.64 / _s2["L"], 1.16 / _s2["H"], L=4.64, H=1.16, WB=2.665, TD=0.71, SILL=0.14, GT3=True,
                          WING=5, FLARE=True, WHEEL=PROFILES["gt3"].get("WHEEL"))
PROFILES["gt3evo"] = dict(PROFILES["gt3"])
_h = PROFILES["hatch"]
PROFILES["tcr"] = _scaled(_h, 4.6 / _h["L"], 1.36 / _h["H"], L=4.6, H=1.36, TD=0.68, SILL=0.12, GT3=True,
                          WING=5, FLARE=True, WHEEL=("spoke", "#1e1f23", 6))

# ── four-door cars: front door from the A-pillar to the B-pillar, rear door from the B-pillar to just ahead of the
# rear arch, a handle on each, and a pillar splitting the rear door glass from the fixed quarter glass where the car has one
for _k in ("sedan", "tsx", "tlx", "tlx1", "evo", "wrx", "integra_s", "hatch", "tcr"):
    _p = dict(PROFILES[_k])
    _b = _p.get("B") or _p["DOORS"][1]
    _r = min(_p["DOORS"][-1], _p["FO"] + _p["WB"] - _p["TD"] / 2 - .04)
    _p.update(DOORS4=True, B=_b, DOORS=[min(_p["DOORS"][0], min(q[0] for q in _p["DLO"]) - .02), _b, _r])
    if max(q[0] for q in _p["DLO"]) > _r + .12:
        _p["C"] = _r - .02
    PROFILES[_k] = _p
BODIES = PROFILES  # (older name, kept for callers)

K = 65.0          # SVG units per metre: every car is drawn to the same scale
CX = 178.0        # cars are centred on this x


def _geom(p: dict):
    x0 = CX - p["L"] * K / 2  # rear bumper x (front faces right)

    def P(f: float, z: float) -> tuple[float, float]:
        return x0 + (p["L"] - f) * K, GROUND - z * K
    return P


def _spline(pts: list, closed: bool = False) -> str:
    """Smooth Catmull-Rom through the points (corners marked "c" stay sharp), as SVG cubic segments."""
    out = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
    n = len(pts)
    for i in range(n - 1 if not closed else n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        p0 = pts[i - 1] if (i > 0 or closed) else p1
        p3 = pts[(i + 2) % n] if (i + 2 < n or closed) else p2
        if len(p1) > 2:  # sharp corner: no tangent from behind
            p0 = p1
        if len(p2) > 2:
            p3 = p2
        t = 0.235  # rounder sheet metal: real panels have crown, not creases everywhere
        c1 = (p1[0] + (p2[0] - p0[0]) * t, p1[1] + (p2[1] - p0[1]) * t)
        c2 = (p2[0] - (p3[0] - p1[0]) * t, p2[1] - (p3[1] - p1[1]) * t)
        out.append(f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    return " ".join(out) + (" Z" if closed else "")


def _z_at(p: dict, f: float) -> float:
    """Height of the body's top line at f (linear between outline points)."""
    pts = [(r[0], r[1]) for r in p["OUT"]]
    top = pts[2:-2]
    best = max((z for ff, z in top if abs(ff - f) < 0.35), default=p["BELT"])
    for (a, za), (b, zb) in zip(top, top[1:]):
        if min(a, b) <= f <= max(a, b) and a != b:
            return za + (zb - za) * (f - a) / (b - a)
    return best


def _lip(p: dict, wx: float, wy: float, sill: float, r: float, close: bool = False) -> str:
    """The edge of a wheel arch of radius r, from sill to sill. Cars with fully traced details (HUB_ARCH) have it
    centred on the hub like the real thing; the others keep a half circle standing on the sill."""
    if p.get("HUB_ARCH") or close:
        d = math.sqrt(max(1, r * r - (sill - wy) ** 2))
        return f"M{wx - d:.1f},{sill:.1f} A{r:.1f},{r:.1f} 0 1 1 {wx + d:.1f},{sill:.1f}" + (" Z" if close else "")
    return f"M{wx - r:.1f},{sill:.1f} A{r:.1f},{r:.1f} 0 0 1 {wx + r:.1f},{sill:.1f}"


def _skin(p: dict, P, f0: float, f1: float, under) -> str:
    """A panel lying in the car's top surface from f0 back to f1: the outline itself above, under(f) metres deep below."""
    fs = [f0 + (f1 - f0) * k / 14 for k in range(15)]
    pts = [P(f, _z_at(p, f)) for f in fs] + [P(f, _z_at(p, f) - under(f)) for f in reversed(fs)]
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"


def _poly(P, pts: list) -> str:
    return _spline([P(*r[:2]) + ("c",) for r in pts], closed=True)


def _swan(P, f0: float, zt: float, zb) -> str:
    """Side view of a swan-neck wing mount: a wide foot on the panel ahead of the blade, up and over, landing on its top."""
    q = [(f0 - .14, zb(f0 - .14), "c"), (f0 - .1, zt - .1), (f0 - .05, zt + .04), (f0 + .05, zt + .1), (f0 + .16, zt + .095), (f0 + .23, zt + .02, "c"),
         (f0 + .1, zt + .02, "c"), (f0 + .03, zt - .02), (f0, zt - .1), (f0 + .06, zb(f0 + .06), "c")]
    return _spline([P(*r[:2]) + tuple(r[2:]) for r in q], closed=True)


STYLE = "flat"  # "lit": soft 3D shading · "flat": clean banded vector paint · "line": blueprint line art


def _linework(p, P, u, rx, fx, arch, wy, sill, belt_y, front, rear, gt3, aero, color="#888888") -> str:
    """Panel and character lines over the paint: a dark ink line with a faint light edge under it, so each crease
    reads as a fold in the metal. One weight everywhere so it stays clean at phone size."""
    r_, g_, b_ = _hex(color)
    dark_paint = (.299 * r_ + .587 * g_ + .114 * b_) < 70  # on near-black paint a black line vanishes: draw it lighter
    ic, hl = ("#9aa0aa", .1) if dark_paint else ("#0b0c0e", .24)
    ink = lambda d, w=1.1, o=.85: (f'<path d="{d}" fill="none" stroke="{ic}" stroke-opacity="{o * (.75 if dark_paint else 1):.2f}" stroke-width="{w}" '
                                  f'stroke-linecap="round" stroke-linejoin="round"/>'
                                  f'<path d="{d}" fill="none" stroke="#fff" stroke-opacity="{hl}" stroke-width=".6" '
                                  f'stroke-linecap="round" transform="translate(0,.9)"/>')
    proto = p.get("PROTO")
    out = [f'<g clip-path="url(#{u}c)">']
    a_h, b_h, c_h, d_h = p["HEAD"]
    a_t, b_t, c_t, d_t = p["TAIL"]
    dlo_f = [q[0] for q in p["DLO"]]
    for pts, w_, o_ in p.get("LINES", []):  # shut lines traced from photos, in place of the generic ones below
        out.append(ink(_spline([P(*q) for q in pts]), w_, o_))
    if not proto and not p.get("LINES"):
        # shoulder line: from the top of the tail lamp to the top of the headlamp, dipping just under the glass
        (sx0, sy0), (sx1, sy1) = P(a_t - .05, d_t - .03), P(b_h + .06, d_h - .02)
        out.append(ink(f'M{sx0:.1f},{sy0:.1f} C{sx0 + (sx1 - sx0) * .3:.1f},{belt_y + 5:.1f} {sx0 + (sx1 - sx0) * .7:.1f},'
                       f'{belt_y + 5:.1f} {sx1:.1f},{sy1:.1f}', .9, .5))
        # hood shut line: just inside the bonnet edge, from the headlamp back to the base of the windscreen
        f0, f1 = b_h + .03, min(dlo_f) - .02
        if f1 - f0 > .25:
            pts = [P(f0 + (f1 - f0) * k / 6, _z_at(p, f0 + (f1 - f0) * k / 6) - .045) for k in range(7)]
            out.append(ink("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)))
        # boot / engine lid shut line behind the glass
        f0, f1 = max(max(dlo_f) + .14, p.get("CAP") or 0), a_t - .03
        if f1 - f0 > .2 and not p.get("OPEN"):
            pts = [P(f0 + (f1 - f0) * k / 5, _z_at(p, f0 + (f1 - f0) * k / 5) - .045) for k in range(6)]
            out.append(ink("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)))
        # bumper seams: from the lamps down to the wheel arches
        hx, hy = P(b_h + .05, c_h - .02)
        out.append(ink(f'M{hx:.1f},{hy:.1f} Q{(hx + fx + arch * .7) / 2 + 2:.1f},{(hy + wy - arch * .7) / 2:.1f} '
                       f'{fx + arch * .72:.1f},{wy - arch * .68:.1f}', .9, .6))
        tx, ty = P(a_t - .05, c_t - .02)
        out.append(ink(f'M{tx:.1f},{ty:.1f} Q{(tx + rx - arch * .7) / 2 - 2:.1f},{(ty + wy - arch * .7) / 2:.1f} '
                       f'{rx - arch * .72:.1f},{wy - arch * .68:.1f}', .9, .6))
    # fender lip: a light edge just outside each arch, a crease line outside that
    for wx in (rx, fx):
        out.append(f'<path d="{_lip(p, wx, wy, sill, arch + 2.2)}" '
                   f'fill="none" stroke="#fff" stroke-opacity=".2" stroke-width=".8"/>'
                   f'<path d="{_lip(p, wx, wy, sill, arch + 3.6)}" '
                   f'fill="none" stroke="#0b0c0e" stroke-opacity=".3" stroke-width=".7"/>')
    # rocker / side skirt between the arches
    out.append(ink(f'M{rx + arch + 1:.1f},{sill - 6:.1f} L{fx - arch - 1:.1f},{sill - 6.5:.1f}', .9, .6))
    if gt3 or aero >= 4 or p.get("WING", 0) >= 5:  # race cars: louvres over the front wheel, a dive plane ahead of it
        for k in range(4):
            f_ = p["FO"] - .22 + k * .13
            x_, y_ = P(f_, _z_at(p, f_) - (.095 if p.get("LINES") else .05))  # in the wing, below the bonnet's edge
            out.append(f'<path d="M{x_:.1f},{y_:.1f} l-3.2,3.4" stroke="#0b0c0e" stroke-opacity=".75" stroke-width="1.2" stroke-linecap="round"/>')
    out.append('</g>')
    return "".join(out)


def car_svg(model_body: str, color: str, number, parts: dict, condition: int, width: int = 440,
            studio: bool = False, style: str | None = None) -> str:
    """Side profile drawn to scale from the car's real proportions, with paint shading, glass, lights and every
    upgrade visible. studio=True adds a showroom floor, spotlight and reflection (for the Showroom)."""
    style = style or STYLE
    p = PROFILES.get(model_body, PROFILES["sedan"])
    P = _geom(p)
    gt3 = bool(p.get("GT3"))
    lv = {k: min(5, int(v)) for k, v in (parts or {}).items()}
    aero, eng, tires, brakes, turbo, weight = (lv.get(k, 0) for k in ("aero", "engine", "tires", "brakes", "turbo", "weight"))
    L, FO, WB = p["L"], p["FO"], p["WB"]
    rt = p["TD"] / 2 * K + (0.8 if tires >= 3 else 0)
    arch = rt + 3.2 + (1.6 if p.get("FLARE") or gt3 else 0)
    fx, _ = P(FO, 0)
    rx, _ = P(FO + WB, 0)
    front, rear = P(0, 0)[0], P(L, 0)[0]
    sill = GROUND - p["SILL"] * K
    wy = GROUND - rt
    drop = min(5, (tires + aero) // 2 + (2 if gt3 else 0))
    num = html.escape(str(number))
    dark = "#15161a"
    u = _uid(model_body, color, str(sorted(lv.items())), condition, studio, "v6", style)
    hi, lo, sh = _mix(color, "#ffffff", .16), _mix(color, "#000000", .34), _mix(color, "#000000", .6)  # the light does the rest
    out_pts = [P(r[0], r[1]) + tuple(r[2:]) for r in p["OUT"]]
    top = _spline(out_pts)
    # bottom: from the rear bumper along the sill, cutting the wheel arches, back to the front bumper
    fb, rb = out_pts[0], out_pts[-1]
    bottom = (f" Q{rb[0] + 1:.1f},{sill:.1f} {rb[0] + 9:.1f},{sill:.1f} L{rx - arch:.1f},{sill:.1f} A{arch:.1f},{arch:.1f} 0 0 1 {rx + arch:.1f},{sill:.1f}"
              f" L{fx - arch:.1f},{sill:.1f} A{arch:.1f},{arch:.1f} 0 0 1 {fx + arch:.1f},{sill:.1f} L{fb[0] - 9:.1f},{sill:.1f} Q{fb[0] - 1:.1f},{sill:.1f} {fb[0]:.1f},{fb[1]:.1f} Z")
    if p.get("HUB_ARCH"):  # bumpers keep their own lower edges and the arches are cut round the hubs
        def _cut(wx_, yl, yr):
            dl, dr = (math.sqrt(max(1, arch ** 2 - (y_ - wy) ** 2)) for y_ in (yl, yr))
            return f" L{wx_ - dl:.1f},{yl:.1f} A{arch:.1f},{arch:.1f} 0 1 1 {wx_ + dr:.1f},{yr:.1f}"
        bottom = _cut(rx, rb[1], sill) + _cut(fx, sill, fb[1]) + " Z"
    body = top + bottom
    roof_y = GROUND - p["H"] * K
    belt_y = GROUND - p["BELT"] * K
    g = [f'<defs>'
         + (f'<linearGradient id="{u}b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{hi}"/>'
            f'<stop offset=".42" stop-color="{color}"/><stop offset=".74" stop-color="{lo}"/><stop offset="1" stop-color="{sh}"/>'
            f'</linearGradient>' if style != "flat" else
            f'<linearGradient id="{u}b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{_mix(color, "#ffffff", .22)}"/>'
            f'<stop offset=".44" stop-color="{_mix(color, "#ffffff", .1)}"/><stop offset=".44" stop-color="{color}"/>'
            f'<stop offset=".7" stop-color="{color}"/><stop offset=".7" stop-color="{_mix(color, "#000000", .28)}"/>'
            f'<stop offset="1" stop-color="{_mix(color, "#000000", .42)}"/></linearGradient>')
         + f'<linearGradient id="{u}g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4a5f78"/>'
         f'<stop offset=".5" stop-color="#151c26"/><stop offset="1" stop-color="#0a0d12"/></linearGradient>'
         f'<radialGradient id="{u}h" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fffbe6"/>'
         f'<stop offset=".5" stop-color="#ffe9a8" stop-opacity=".55"/><stop offset="1" stop-color="#ffe9a8" stop-opacity="0"/>'
         f'</radialGradient>'
         f'<radialGradient id="{u}t" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#ff4d4d"/>'
         f'<stop offset=".55" stop-color="#d90429" stop-opacity=".5"/><stop offset="1" stop-color="#d90429" stop-opacity="0"/>'
         f'</radialGradient><clipPath id="{u}c"><path d="{body}"/></clipPath>'
         # 💡 lit bodywork: the silhouette is treated as a rounded 3D surface (a blurred height map) and lit from above
         # and slightly ahead, so highlights and shading follow the shape instead of being painted on as flat bands
         f'<filter id="{u}L" x="-4%" y="-12%" width="108%" height="124%" color-interpolation-filters="sRGB">'
         f'<feGaussianBlur in="SourceAlpha" stdDeviation="4.2" result="hm"/>'
         f'<feDiffuseLighting in="hm" surfaceScale="7" diffuseConstant="1.05" lighting-color="#ffffff" result="dif">'
         f'<feDistantLight azimuth="262" elevation="58"/></feDiffuseLighting>'
         f'<feComposite in="SourceGraphic" in2="dif" operator="arithmetic" k1="1.0" k2=".1" k3="0" k4="0" result="lit"/>'
         f'<feSpecularLighting in="hm" surfaceScale="7" specularConstant=".85" specularExponent="26" '
         f'lighting-color="#ffffff" result="sp"><feDistantLight azimuth="258" elevation="50"/></feSpecularLighting>'
         f'<feComposite in="sp" in2="lit" operator="arithmetic" k1="0" k2=".42" k3="1" k4="0" result="shine"/>'
         f'<feComposite in="shine" in2="SourceAlpha" operator="in"/></filter>'
         f'<filter id="{u}S" x="-10%" y="-200%" width="120%" height="500%"><feGaussianBlur stdDeviation="3.2 1.6"/></filter>'
         f'<linearGradient id="{u}r" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#cfe2f5" stop-opacity=".0"/>'
         f'<stop offset=".46" stop-color="#cfe2f5" stop-opacity=".16"/><stop offset=".5" stop-color="#000" stop-opacity=".2"/>'
         f'<stop offset="1" stop-color="#000" stop-opacity=".0"/></linearGradient></defs>']
    # paint, then light and shadow clipped to the body: shoulder highlight band, lower-body shadow, a soft sweep
    for wx in (rx, fx):  # wheel wells: dark inside the arch, so the tyre sits in the body instead of floating
        g.append(f'<path d="{_lip(p, wx, wy, sill, arch - .4, close=True)}" fill="#060608"/>')  # stops at the sill: nothing shows under a lowered car
    g.append(f'<path d="{body}" fill="url(#{u}b)"' + (f' filter="url(#{u}L)"' if style != "flat" else '') + '/>'
             f'<path d="{body}" fill="none" stroke="#0b0c0e" stroke-width="1.1" stroke-linejoin="round"/>'
             # the horizon: sky reflecting in the upper flanks, the ground in the lower ones, meeting at a soft line
             f'<rect x="{rear - 5}" y="{belt_y - 2:.1f}" width="{front - rear + 10:.1f}" height="{sill - belt_y + 4:.1f}" '
             f'fill="url(#{u}r)" clip-path="url(#{u}c)"/>')
    g.append(f'<g clip-path="url(#{u}c)">'
             f'<path d="M{rear - 5},{belt_y + 6:.1f} C{rear + 90},{belt_y + 2:.1f} {front - 90},{belt_y + 2:.1f} {front + 5},{belt_y + 7:.1f} '
             f'L{front + 5},{belt_y + 11:.1f} C{front - 90},{belt_y + 6:.1f} {rear + 90},{belt_y + 6:.1f} {rear - 5},{belt_y + 10:.1f} Z" '
             f'fill="#ffffff" opacity=".07"/>'
             f'<rect x="{rear - 5}" y="{sill - 7:.1f}" width="{front - rear + 10:.1f}" height="12" fill="#000" opacity=".22"/>'
             f'<path d="M{CX + 30},{roof_y - 5:.1f} L{CX + 70},{roof_y - 5:.1f} L{CX - 40},{sill + 4:.1f} L{CX - 80},{sill + 4:.1f} Z" '
             f'fill="#ffffff" opacity=".05"/>'
             + (f'<path d="M{rx - arch - 4:.1f},{sill:.1f} Q{rx:.1f},{wy - arch - 7:.1f} {rx + arch + 4:.1f},{sill:.1f}" '
                f'fill="none" stroke="#ffffff" stroke-opacity=".14" stroke-width="2.5"/>'
                f'<path d="M{fx - arch - 4:.1f},{sill:.1f} Q{fx:.1f},{wy - arch - 7:.1f} {fx + arch + 4:.1f},{sill:.1f}" '
                f'fill="none" stroke="#ffffff" stroke-opacity=".14" stroke-width="2.5"/>' if p.get("FLARE") or gt3 else "")
             + '</g>')
    g.append(f'<path d="{top}" fill="none" stroke="#ffffff" stroke-opacity=".16" stroke-width=".9" transform="translate(0,1.6)"/>' if not p.get("HUB_ARCH") else
             f'<g clip-path="url(#{u}c)"><path d="{top}" fill="none" stroke="#ffffff" stroke-opacity=".3" stroke-width="2.6"/>'
             f'<path d="{top}" fill="none" stroke="#0b0c0e" stroke-width="1.1"/></g>')
    cl_y = belt_y + (sill - belt_y) * .42  # character line: a light edge over a soft shadow, front to rear
    g.append(f'<g clip-path="url(#{u}c)"><path d="M{rx + arch + 2:.1f},{cl_y + 1.5:.1f} Q{CX:.1f},{cl_y - 1.5:.1f} {fx - arch - 2:.1f},{cl_y - 3:.1f}" '
             f'stroke="#ffffff" stroke-opacity=".22" stroke-width="1" fill="none"/>'
             f'<path d="M{rx + arch + 2:.1f},{cl_y + 3:.1f} Q{CX:.1f},{cl_y:.1f} {fx - arch - 2:.1f},{cl_y - 1.5:.1f}" '
             f'stroke="#000" stroke-opacity=".22" stroke-width="1.4" fill="none"/></g>')
    for wx in (rx, fx):  # arch lip depth
        g.append(f'<path d="{_lip(p, wx, wy, sill, arch)}" fill="none" '
                 f'stroke="#000" stroke-opacity=".55" stroke-width="3"/>')
    # prototype fin and side pods
    if p.get("FIN"):
        fin = _spline([P(*r[:2]) + ("c",) for r in p["FIN"]], closed=True)
        g.append(f'<path d="{fin}" fill="{lo}" stroke="#0b0c0e" stroke-width="1"/>')
    # carbon roof (weight 2+)
    if weight >= 2 and p.get("ROOF") and p.get("LINES"):
        g.append(f'<path d="{_skin(p, P, p["ROOF"][0], p["ROOF"][1], lambda f: .032)}" fill="#1d1e22"/>')
    elif weight >= 2 and p.get("ROOF") and not p.get("OPEN"):
        (ax, ay), (bx, by) = P(p["ROOF"][0], _z_at(p, p["ROOF"][0]) - .01), P(p["ROOF"][1], _z_at(p, p["ROOF"][1]) - .01)
        g.append(f'<path d="M{ax:.1f},{ay + 1.5:.1f} L{bx:.1f},{by + 1.5:.1f}" stroke="#1d1e22" stroke-width="4" stroke-linecap="round"/>'
                 f'<path d="M{ax:.1f},{ay + 1:.1f} L{bx:.1f},{by + 1:.1f}" stroke="#ffffff" stroke-opacity=".18" stroke-width=".7" '
                 f'stroke-dasharray="2 1.4"/>')
    # windscreen and rear hatch glass seen from the side, with the black cowl at the foot of the windscreen
    if p.get("COWL"):
        g.append(f'<path d="{_poly(P, p["COWL"])}" fill="#0b0c0f"/>')
    for pane in p.get("GLASS", []):
        d_ = _poly(P, pane)
        g.append(f'<path d="{d_}" fill="url(#{u}g)" stroke="#0b0c0f" stroke-width="1.6" stroke-linejoin="round"/>'
                 f'<path d="M{" L".join(f"{x:.1f},{y + 1.3:.1f}" for x, y in (P(*q) for q in pane[:len(pane) // 2]))}" fill="none" '
                 f'stroke="#cfe2f5" stroke-opacity=".5" stroke-width=".7" stroke-linecap="round"/>')
    # glass with glare
    dlo = _spline([P(*r[:2]) + ("c",) for r in p["DLO"]], closed=True)
    g.append(f'<path d="{dlo}" fill="#0b0c0f" stroke="#0b0c0f" stroke-width="3.2" stroke-linejoin="round"/>'
             f'<path d="{dlo}" fill="url(#{u}g)" stroke="#5d6573" stroke-width=".6"/>'
             f'<path d="{dlo}" fill="none" stroke="#ffffff" stroke-opacity=".14" stroke-width=".5" transform="translate(0,-.7)"/>')
    g.append(f'<clipPath id="{u}w"><path d="{dlo}"/></clipPath><g clip-path="url(#{u}w)">'
             f'<path d="M{CX - 30},{roof_y - 4:.1f} L{CX - 12},{roof_y - 4:.1f} L{CX - 52},{belt_y + 2:.1f} L{CX - 70},{belt_y + 2:.1f} Z" fill="#ffffff" opacity=".2"/>'
             f'<path d="M{CX - 2},{roof_y - 4:.1f} L{CX + 6},{roof_y - 4:.1f} L{CX - 34},{belt_y + 2:.1f} L{CX - 42},{belt_y + 2:.1f} Z" fill="#ffffff" opacity=".1"/>'
             f'<path d="M{CX + 30},{roof_y - 4:.1f} L{CX + 64},{roof_y - 4:.1f} L{CX + 30},{belt_y + 2:.1f} L{CX - 4},{belt_y + 2:.1f} Z" fill="#9fc3e6" opacity=".08"/>'
             + (f'<rect x="{P(p["B"], 0)[0] - 2.4:.1f}" y="{roof_y - 4:.1f}" width="4.8" height="{belt_y - roof_y + 6:.1f}" fill="#0b0c0f"/>'
                if p.get("B") else "")
             + (f'<path d="M{P(p["C"], 0)[0] - 2.2:.1f},{roof_y - 4:.1f} L{P(p["C"], 0)[0] + 2.2:.1f},{roof_y - 4:.1f} '
                f'L{P(p["C"], 0)[0] + 3.4:.1f},{belt_y + 4:.1f} L{P(p["C"], 0)[0] - 1:.1f},{belt_y + 4:.1f} Z" fill="#0b0c0f"/>'
                if p.get("C") else "")
             + '</g>')
    # roll cage through the glass (weight 4+)
    if weight >= 4 and not p.get("OPEN"):
        a_, b_ = P(max(p["DOORS"][0] + .25, min(q[0] for q in p["DLO"]) + .14), 0)[0], P(p["DOORS"][-1] - .1, 0)[0]
        g.append(f'<g clip-path="url(#{u}w)"><path d="M{a_:.1f},{belt_y:.1f} L{a_ - 10:.1f},{roof_y + 7:.1f} L{b_ + 8:.1f},{roof_y + 7:.1f} L{b_:.1f},{belt_y:.1f}" '
                 f'stroke="#e5e5e5" stroke-width="1.5" fill="none" opacity=".75"/></g>')  # inside the cabin, so only through the glass
    if p.get("OPEN"):  # roadster: windscreen frame, seats, headrests, roll hoops behind them
        g.append(f'<path d="{dlo}" fill="none" stroke="#111318" stroke-width="2.2" stroke-linejoin="round"/>')
        h0, h1 = p["HOOPS"]
        hz = p["HOOP_Z"]
        for f_ in (h0, h1):
            x_, y_ = P(f_, hz)
            g.append(f'<path d="M{x_ - 8:.1f},{belt_y:.1f} Q{x_ - 8:.1f},{y_:.1f} {x_:.1f},{y_:.1f} Q{x_ + 8:.1f},{y_:.1f} {x_ + 8:.1f},{belt_y:.1f} Z" '
                     f'fill="#202227" stroke="#0b0c0e" stroke-width=".8"/>')
        sx, sy = P(h0 - .35, p["BELT"] + .2)
        g.append(f'<path d="M{sx - 10:.1f},{belt_y:.1f} Q{sx - 6:.1f},{sy:.1f} {sx + 6:.1f},{sy:.1f} L{sx + 8:.1f},{belt_y:.1f} Z" fill="#7a1d1d"/>')
    # door cuts, handle, mirror, fuel door, side marker
    def _seam_end(x_):  # a seam stops at the wheel arch if it reaches it, the sill otherwise
        for wx in (rx, fx):
            if abs(x_ - wx) < arch:
                return min(sill - 6, wy - (arch ** 2 - (x_ - wx) ** 2) ** .5 - 4)
        return sill - 6
    in_f = sorted(q[0] for q in p["INTAKE"]) if p.get("INTAKE") else None
    for k_, f_ in enumerate(p["DOORS"] if not p.get("LINES") else []):
        if in_f and in_f[0] - .03 < f_ < in_f[-1] + .03:
            f_ = in_f[0] - .03  # the door ends where the side intake starts
        x_ = P(f_, 0)[0]
        ye = _seam_end(x_)
        g.append(f'<path d="M{x_:.1f},{belt_y + 1:.1f} L{x_ + (1.5 if k_ == 0 else -1.5):.1f},{ye:.1f}" stroke="#0b0c0e" stroke-opacity=".72" stroke-width="1.1" stroke-linecap="round"/>'
                 f'<path d="M{x_ + 1:.1f},{belt_y + 1:.1f} L{x_ + 2.5:.1f},{ye:.1f}" stroke="#fff" stroke-opacity=".1" stroke-width=".6"/>')
    for f_, z_ in p.get("CUTS", []):  # prototype: wheel fenders are separate panels standing off the tub
        x_, y_ = P(f_, z_)
        g.append(f'<path d="M{x_:.1f},{y_:.1f} Q{x_ - 3:.1f},{(y_ + sill) / 2:.1f} {x_ + 1:.1f},{sill:.1f}" stroke="#000" '
                 f'stroke-opacity=".55" stroke-width="1.4" fill="none"/><path d="M{x_ + 1.5:.1f},{y_ + 1:.1f} Q{x_ - 1.5:.1f},{(y_ + sill) / 2:.1f} '
                 f'{x_ + 2.5:.1f},{sill:.1f}" stroke="#fff" stroke-opacity=".12" stroke-width=".8" fill="none"/>')
    handles = [d_ - .25 for d_ in p["DOORS"][1:]] if p.get("DOORS4") else \
        [p.get("HANDLE", (0,))[0] or (p["DOORS"][1] - .25 if len(p["DOORS"]) > 1 else p["DOORS"][0] + .5)]
    hy_ = P(0, p["HANDLE"][1])[1] if p.get("HANDLE") else belt_y + 6
    for hf in handles:  # one handle per door
        hx = P(hf, 0)[0]
        g.append(f'<rect x="{hx:.1f}" y="{hy_:.1f}" width="10" height="2.4" rx="1.2" fill="#000" opacity=".45"/>'
                 f'<rect x="{hx:.1f}" y="{hy_:.1f}" width="10" height=".9" rx=".45" fill="#fff" opacity=".22"/>')
    f_min = min(q[0] for q in p["DLO"])
    fa_, za_ = min((q for q in p["DLO"] if q[0] < f_min + .3), key=lambda q: q[1])[:2]  # mirror sits on the door at the foot of the A-pillar
    mx, my = P(fa_ + .14, za_ + .03)
    g.append(f'<path d="M{mx - 1:.1f},{my + 1.5:.1f} l5,-2" stroke="#0b0c0e" stroke-width="1.6"/>'
             f'<path d="M{mx + 2:.1f},{my - 1:.1f} l8.5,-3.4 q3.6,.2 2.8,4.4 l-9,2.8 q-2.6,-.6 -2.3,-3.8 Z" fill="url(#{u}b)" '
             f'stroke="#0b0c0e" stroke-width=".8"/><path d="M{mx + 3.2:.1f},{my - .6:.1f} l7.6,-3" stroke="#fff" stroke-opacity=".35" stroke-width=".7"/>')
    if p.get("FUEL"):  # square filler flap and side repeater where the photos have them
        (x0_, y0_), (x1_, y1_) = P(p["FUEL"][1][0], p["FUEL"][0][1]), P(p["FUEL"][0][0], p["FUEL"][1][1])
        qx, qy = P(*p["REPEATER"])
        g.append(f'<rect x="{x0_:.1f}" y="{y0_:.1f}" width="{x1_ - x0_:.1f}" height="{y1_ - y0_:.1f}" rx="2.6" fill="none" '
                 f'stroke="#0b0c0e" stroke-opacity=".6" stroke-width=".8"/>'
                 f'<rect x="{qx - 2.4:.1f}" y="{qy - 1.3:.1f}" width="4.8" height="2.6" rx="1.2" fill="#ff9f1c" stroke="#0b0c0e" stroke-width=".5"/>')
    elif not p.get("PROTO"):
        seam_x = [P(f_, 0)[0] for f_ in p["DOORS"]]
        cand = ([P(FO + WB + .12, 0)[0]] if p.get("DOORS4") else []) + [rx + arch + 9, rx + arch * .3, rx - arch * .3]
        fdx = next((x_ for x_ in cand if min(abs(x_ - sx_) for sx_ in seam_x) > 9), cand[0])  # fuel door clear of seams
        fdy = belt_y + 11
        if not p.get("INTAKE"):  # mid-engine cars show the side intake there instead
            g.append(f'<circle cx="{fdx:.1f}" cy="{fdy:.1f}" r="3.2" fill="none" stroke="#0b0c0e" stroke-opacity=".6" stroke-width=".8"/>'
                     f'<circle cx="{fdx:.1f}" cy="{fdy + .8:.1f}" r="3.2" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width=".5"/>')
        g.append(f'<rect x="{fx + arch + 3:.1f}" y="{belt_y + 10:.1f}" width="6" height="2.2" rx="1" fill="#ff9f1c" opacity=".85"/>')
    # ✏️ line work: shut lines, character lines, bumper seams, arch lips and rocker, one ink weight throughout
    if style != "line":
        g.append(_linework(p, P, u, rx, fx, arch, wy, sill, belt_y, front, rear, gt3, aero, color))
    if p.get("INTAKE"):
        ip = _spline([P(*r) + ("c",) for r in p["INTAKE"]], closed=True)
        g.append(f'<path d="{ip}" fill="#0c0d10"/><path d="{ip}" fill="none" stroke="#fff" stroke-opacity=".14" stroke-width=".8"/>')
        a_ = P(p["INTAKE"][0][0], 0)[0]
        b_ = P(p["INTAKE"][1][0], 0)[0]
        ty = P(0, (p["INTAKE"][0][1] + p["INTAKE"][3][1]) / 2)[1]
        for k_ in range(4):
            xx = a_ + (b_ - a_) * (k_ + 1) / 5
            g.append(f'<path d="M{xx:.1f},{ty - 5:.1f} l-3,10" stroke="#2a2c31" stroke-width="1.2"/>')
    fby = fb[1]
    # front intake / grille shadow and rear reflector, placed from the bumper heights
    gx, gy = P(0.02, 0.36)
    if p.get("BUMPERLAMP"):  # no grille to see from the side on this one: the lamp set into the bumper instead
        d_ = _poly(P, p["BUMPERLAMP"])
        g.append(f'<path d="{d_}" fill="#c9d3de" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>'
                 f'<path d="{d_}" fill="#ff9f1c" opacity=".28"/>')
    else:
        g.append(f'<path d="M{gx - 26:.1f},{gy - 3:.1f} L{gx + 1:.1f},{gy - 2:.1f} L{gx:.1f},{gy + 8:.1f} L{gx - 30:.1f},{gy + 8:.1f} Z" fill="#0c0d10" opacity=".45"/>'
                 f'<path d="M{gx - 24:.1f},{gy:.1f} L{gx - 1:.1f},{gy + .5:.1f} M{gx - 26:.1f},{gy + 3:.1f} L{gx - 1:.1f},{gy + 3.5:.1f} '
             f'M{gx - 27:.1f},{gy + 6:.1f} L{gx - 1:.1f},{gy + 6.5:.1f}" stroke="#4a4e57" stroke-width=".7"/>'
             f'<path d="M{gx - 26:.1f},{gy - 3:.1f} L{gx + 1:.1f},{gy - 2:.1f} L{gx:.1f},{gy + 8:.1f} L{gx - 30:.1f},{gy + 8:.1f} Z" '
             f'fill="none" stroke="#0b0c0e" stroke-opacity=".6" stroke-width=".8"/>')
    bz = P(0, p["HEAD"][2] - .05)[1]  # bumper line: just under the lamps, round to the front arch
    if not p.get("LINES"):
        g.append(f'<g clip-path="url(#{u}c)">'
             f'<path d="M{front + 2:.1f},{bz:.1f} Q{(front + fx + arch) / 2:.1f},{bz + 2.5:.1f} {fx + arch + 1:.1f},{bz + 5:.1f}" '
             f'stroke="#000" stroke-opacity=".4" stroke-width=".9" fill="none"/>'
             f'<path d="M{front + 2:.1f},{bz + 1:.1f} Q{(front + fx + arch) / 2:.1f},{bz + 3.5:.1f} {fx + arch + 1:.1f},{bz + 6:.1f}" '
             f'stroke="#fff" stroke-opacity=".12" stroke-width=".6" fill="none"/>'
             f'<rect x="{fx + arch:.1f}" y="{fby - 3:.1f}" width="{front - fx - arch + 4:.1f}" height="5" fill="#08090b" opacity=".35"/>'
             f'<path d="M{rear - 2:.1f},{P(0, p["TAIL"][2] - .07)[1]:.1f} L{rx - arch - 1:.1f},{P(0, p["TAIL"][2] - .1)[1]:.1f}" '
             f'stroke="#000" stroke-opacity=".4" stroke-width=".9"/>'
             f'<rect x="{rear - 4:.1f}" y="{rb[1] - 4:.1f}" width="{rx - arch - rear + 4:.1f}" height="6" fill="#08090b" opacity=".4"/></g>')
    ex, ey = P(L - .02, 0.42)
    if not p.get("LINES"):
        g.append(f'<rect x="{ex + 1:.1f}" y="{ey:.1f}" width="7" height="2" rx="1" fill="#b3121f" opacity=".85"/>')
    # engine: hood vents → stripe → bulge → carbon hood
    if p.get("BONNET"):  # traced bonnet: its real edge is known, so upgrades fill the panel instead of lying on top as a bar
        bl = p["BONNET"]
        def _edge(f):  # depth of the bonnet panel at f
            for (a, za), (b, zb) in zip(bl, bl[1:]):
                if a <= f <= b:
                    return max(.012, _z_at(p, f) - (za + (zb - za) * (f - a) / (b - a)))
            return .012
        hood_c = "#202124" if eng >= 5 else hi
        if eng >= 5:
            g.append(f'<g clip-path="url(#{u}c)"><path d="{_skin(p, P, bl[0][0], bl[-1][0], _edge)}" fill="{hood_c}"/></g>')
        if eng >= 4:  # power bulge standing proud of the bonnet
            (b0x, b0y), (b1x, b1y) = P(1.05, _z_at(p, 1.05)), P(.5, _z_at(p, .5))
            g.append(f'<path d="M{b0x:.1f},{b0y + .8:.1f} Q{b0x + 5:.1f},{b0y - 1.4:.1f} {(b0x + b1x) / 2:.1f},{(b0y + b1y) / 2 - 2.6:.1f} '
                     f'Q{b1x - 6:.1f},{b1y - 2.6:.1f} {b1x:.1f},{b1y + .8:.1f} Z" fill="{hood_c}" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>')
        if eng >= 2:
            vx, vy = P(.92, _z_at(p, .92) - .034)
            g.append(f'<path d="M{vx:.1f},{vy:.1f} l7,1.5 M{vx + 9:.1f},{vy + 1.9:.1f} l7,1.7" stroke="{"#000" if eng >= 5 else dark}" stroke-width="1.3" stroke-linecap="round"/>')
        if eng >= 5:
            pts = [P(f, _z_at(p, f) - .012) for f in (.3 + .11 * k for k in range(9))]
            g.append('<path d="M' + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '" fill="none" stroke="#fff" stroke-opacity=".28" stroke-width=".7" stroke-dasharray="2 1.4"/>')
    elif p.get("HOOD"):
        (h0x, h0y), (h1x, h1y) = P(p["HOOD"][0], _z_at(p, p["HOOD"][0])), P(p["HOOD"][1], _z_at(p, p["HOOD"][1]))
        if eng >= 2:
            mxh, myh = (h0x + h1x) / 2, (h0y + h1y) / 2
            g.append(f'<path d="M{mxh - 6:.1f},{myh + 2:.1f} l9,-1 M{mxh - 3:.1f},{myh + 4:.1f} l9,-1" stroke="{dark}" stroke-width="2"/>')
        if eng >= 4:
            g.append(f'<path d="M{h1x + 4:.1f},{h1y + 1:.1f} Q{(h0x + h1x) / 2:.1f},{min(h0y, h1y) - 5:.1f} {h0x - 6:.1f},{h0y + 1:.1f}" '
                     f'fill="none" stroke="{dark}" stroke-width="2.4"/>')
        if eng >= 5:
            g.append(f'<path d="M{h1x:.1f},{h1y + .5:.1f} L{h0x:.1f},{h0y + .5:.1f}" stroke="#202124" stroke-width="5" stroke-linecap="round"/>'
                     f'<path d="M{h1x:.1f},{h1y:.1f} L{h0x:.1f},{h0y:.1f}" stroke="#fff" stroke-opacity=".15" stroke-width=".7" stroke-dasharray="2 1.4"/>')
    if eng >= 3:
        sy_ = (belt_y + sill) / 2 + 3
        g.append(f'<g clip-path="url(#{u}c)"><path d="M{rear:.1f},{sy_:.1f} L{front:.1f},{sy_:.1f}" stroke="#fff" stroke-opacity=".9" stroke-width="3"/>'
                 f'<path d="M{rear:.1f},{sy_ + 3.4:.1f} L{front:.1f},{sy_ + 3.4:.1f}" stroke="#fff" stroke-opacity=".5" stroke-width=".8"/></g>')
    # lights with glow
    a, b, c, d = p["HEAD"]
    (hx0, hy0), (hx1, hy1) = P(b, d), P(a, c)
    hw, hh = hx1 - hx0, hy1 - hy0
    lamp = p.get("LAMP", "tall")
    if lamp == "shape":  # the lens as traced, set into the nose
        d_ = _poly(P, p["HEADPTS"])
        g.append(f'<ellipse cx="{(hx0 + hx1) / 2:.1f}" cy="{(hy0 + hy1) / 2:.1f}" rx="{hw * .7:.1f}" ry="{hh * .75:.1f}" fill="url(#{u}h)" opacity=".4"/>'
                 f'<path d="{d_}" fill="#dfe8f2" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>'
                 f'<circle cx="{hx1 - hw * .36:.1f}" cy="{hy0 + hh * .62:.1f}" r="1.5" fill="#fff" stroke="#6b7280" stroke-width=".6"/>'
                 f'<circle cx="{hx1 - hw * .62:.1f}" cy="{hy0 + hh * .34:.1f}" r="1.1" fill="#fff" stroke="#6b7280" stroke-width=".5"/>')
    elif lamp == "popup":  # closed pop-up covers: a seam on the nose, plus the small lamps in the bumper
        (sx0, sy0), (sx1, sy1) = P(0.62, _z_at(p, 0.62)), P(0.12, _z_at(p, 0.12))
        g.append(f'<path d="M{sx0:.1f},{sy0 + 1:.1f} L{sx1:.1f},{sy1 + 1:.1f} L{sx1 + 1:.1f},{sy1 + 4:.1f} L{sx0:.1f},{sy0 + 3.4:.1f}" '
                 f'fill="none" stroke="#000" stroke-opacity=".5" stroke-width=".9"/>')
        hy0, hy1 = P(0, 0.4)[1], P(0, 0.35)[1]
        hx0, hx1 = P(0.32, 0)[0], P(0.02, 0)[0]
        hw, hh = hx1 - hx0, hy1 - hy0
    elif lamp == "slim":
        g.append(f'<path d="M{hx0 - 3:.1f},{hy0 + hh * .2:.1f} L{hx1:.1f},{hy0 + hh * .55:.1f}" stroke="#fff6d8" stroke-width="1.1" opacity=".9"/>')
    if lamp == "round":  # an oval lamp lying in the wing's slope, with a projector and a ring light
        fm_ = (a + b) / 2
        ang = math.degrees(math.atan2(P(a, _z_at(p, a))[1] - P(b, _z_at(p, b))[1], P(a, 0)[0] - P(b, 0)[0]))
        ox_, oy_ = P(fm_, min(d, _z_at(p, fm_) - .06))
        rxl, ryl = max(5, hw * .42), max(3, hh * .5)
        tr = f'transform="rotate({ang:.1f} {ox_:.1f} {oy_:.1f})"'
        g.append(f'<ellipse cx="{ox_:.1f}" cy="{oy_:.1f}" rx="{rxl + 3:.1f}" ry="{ryl + 2.5:.1f}" fill="url(#{u}h)" opacity=".35" {tr}/>'
                 f'<ellipse cx="{ox_:.1f}" cy="{oy_:.1f}" rx="{rxl:.1f}" ry="{ryl:.1f}" fill="#3b424c" stroke="#0b0c0e" stroke-width=".9" {tr}/>'
                 f'<ellipse cx="{ox_:.1f}" cy="{oy_:.1f}" rx="{rxl * .78:.1f}" ry="{ryl * .72:.1f}" fill="none" stroke="#f6fbff" stroke-width="1.1" {tr}/>'
                 f'<circle cx="{ox_ + rxl * .2:.1f}" cy="{oy_:.1f}" r="{max(1.4, ryl * .38):.1f}" fill="#eef4ff" stroke="#6b7280" stroke-width=".5"/>')
    lens = (f'M{hx0:.1f},{hy0 + hh * .35:.1f} L{hx1 - 1:.1f},{hy0:.1f} Q{hx1 + 1:.1f},{hy0:.1f} {hx1:.1f},{hy1 - 1:.1f} '
            f'L{hx0 + 2:.1f},{hy1:.1f} Z')
    box_ = [] if lamp in ("round", "shape") else g
    box_.append(f'<ellipse cx="{hx1 - hw * .25:.1f}" cy="{(hy0 + hy1) / 2:.1f}" rx="{hw * .3 + 3:.1f}" ry="{hh * .5 + 2.5:.1f}" fill="url(#{u}h)" opacity=".4"/>'
             f'<path d="{lens}" fill="#3b424c" stroke="#0b0c0e" stroke-width=".7"/>'
             f'<path d="{lens}" fill="#dfe8f2" opacity=".42"/>')
    if lamp in ("round", "shape"):
        pass
    elif lamp == "tall":  # a round projector and a marker lamp behind the glass
        g.append(f'<circle cx="{hx1 - hw * .32:.1f}" cy="{(hy0 + hy1) / 2 + .3:.1f}" r="{max(1.6, hh * .3):.1f}" fill="#f4f8ff" stroke="#6b7280" stroke-width=".5"/>'
                 f'<circle cx="{hx0 + hw * .3:.1f}" cy="{(hy0 + hy1) / 2 + hh * .12:.1f}" r="{max(1.1, hh * .2):.1f}" fill="#ffd9a0" opacity=".85"/>')
    else:  # a light blade along the top of the lens
        g.append(f'<path d="M{hx0 + 2:.1f},{hy0 + hh * .42:.1f} L{hx1 - 1.5:.1f},{hy0 + hh * .2:.1f}" stroke="#f6fbff" stroke-width="1.5" stroke-linecap="round"/>'
                 f'<circle cx="{hx1 - hw * .3:.1f}" cy="{hy0 + hh * .68:.1f}" r="{max(1.1, hh * .2):.1f}" fill="#eef4ff" opacity=".9"/>')
    box_.append(f'<path d="{lens}" fill="none" stroke="#fff" stroke-opacity=".22" stroke-width=".5" transform="translate(0,.5)"/>'
             f'<path d="{lens}" fill="none" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>'
             f'<path d="M{hx0 + hw * .5:.1f},{hy0 + hh * .2:.1f} L{hx0 + hw * .47:.1f},{hy1 - 1:.1f}" stroke="#7b8494" stroke-width=".5"/>')
    a, b, c, d = p["TAIL"]
    (tx0, ty0), (tx1, ty1) = P(b, d), P(a, c)
    tw = max(3, tx1 - tx0)
    wedge = (f'M{tx0:.1f},{ty0:.1f} L{tx1:.1f},{ty0 + 1:.1f} L{tx1 - tw * .18:.1f},{ty1:.1f} L{tx0 + 1:.1f},{ty1 - 1:.1f} Z')
    g.append(f'<ellipse cx="{tx0 + 3:.1f}" cy="{(ty0 + ty1) / 2:.1f}" rx="{tw * .6 + 3:.1f}" ry="{ty1 - ty0 + 2:.1f}" fill="url(#{u}t)" opacity=".28"/>'
             + (f'<path d="{_poly(P, p["TAILPTS"])}" fill="#9a0e1a" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>'
                f'<path d="M{" L".join(f"{x:.1f},{y + 1.3:.1f}" for x, y in (P(*q) for q in p["TAILPTS"][:3]))}" fill="none" stroke="#ff5c5c" '
                f'stroke-width="1.1" stroke-linecap="round"/>' if p.get("TAILPTS") else
             f'<path d="{wedge}" fill="#9a0e1a" stroke="#0b0c0e" stroke-width=".7" stroke-linejoin="round"/>'
             f'<path d="M{tx0 + 1:.1f},{ty0 + 1.4:.1f} L{tx1 - 1.5:.1f},{ty0 + 2:.1f}" stroke="#ff5c5c" stroke-width="1.3" stroke-linecap="round"/>'
             f'<path d="{wedge}" fill="#fff" opacity=".08"/>'
             f'<path d="M{tx0 + tw * .36:.1f},{ty0 + 1:.1f} L{tx0 + tw * .33:.1f},{ty1 - 1:.1f} M{tx0 + tw * .68:.1f},{ty0 + 1.3:.1f} '
             f'L{tx0 + tw * .62:.1f},{ty1 - 1:.1f}" stroke="#4a0710" stroke-width=".6"/>'
             f'<path d="M{tx0 + 1.5:.1f},{ty1 - 2:.1f} L{tx1 - tw * .22:.1f},{ty1 - 1.6:.1f}" stroke="#ffb3b3" stroke-opacity=".5" stroke-width=".5"/>'))
    if p.get("TRIM"):  # chrome window surround
        g.append(f'<path d="{dlo}" fill="none" stroke="{p["TRIM"]}" stroke-width="1.1" stroke-linejoin="round" opacity=".9"/>')
    # number roundel on the door
    seams = sorted(P(f_, 0)[0] for f_ in p["DOORS"])
    hxs = [P(hf, 0)[0] + 5 for hf in handles]
    d0, d1 = (P(p["DOORS"][0], 0)[0], P(p["B"], 0)[0]) if p.get("B") else (seams[-1], seams[0])
    lo_, hi_ = min(d0, d1), max(d0, d1)
    want = (lo_ + hi_) / 2
    rny = belt_y + (sill - belt_y) * .58
    def _clear(x_):
        return min([abs(x_ - sx_) - 11 for sx_ in seams] + [abs(x_ - hx_) - 16 for hx_ in hxs]
                   + [abs(x_ - wx_) - arch - 11 for wx_ in (rx, fx)])
    cands = [lo_ + 11 + k for k in range(max(1, int(hi_ - lo_ - 21)))] or [want]
    ok_ = [x_ for x_ in cands if _clear(x_) >= 0]
    rnx = min(ok_, key=lambda x_: abs(x_ - want)) if ok_ else max(cands, key=_clear)
    g.append(f'<circle cx="{rnx:.1f}" cy="{rny:.1f}" r="9.5" fill="#fff" stroke="#111" stroke-width="1.2"/>'
             f'<text x="{rnx:.1f}" y="{rny + 3.8:.1f}" font-size="10.5" font-family="Arial,sans-serif" font-weight="700" '
             f'text-anchor="middle" fill="#111">{num}</text>')
    # aero: splitter → skirts → canards → diffuser → rear wing tiers (factory wing on some cars)
    if aero >= 1 or gt3:
        ext = 10 if (aero >= 5 or gt3) else 5
        g.append(f'<path d="M{front - 40:.1f},{fby:.1f} L{front + ext:.1f},{fby:.1f} L{front + ext - 2:.1f},{fby + 3:.1f} L{front - 40:.1f},{fby + 3:.1f} Z" fill="{dark}"/>')
    if aero >= 2 or gt3:
        g.append(f'<path d="M{rx + arch:.1f},{sill + 1:.1f} L{fx - arch:.1f},{sill + 1:.1f}" stroke="{dark}" stroke-width="4"/>')
    if aero >= 3 or gt3:
        cx_, cy_ = P(0.05, 0.45) if not p.get("BUMPERLAMP") else P(.1, .265)  # clear of the lamp in the bumper
        g.append(f'<path d="M{cx_ - 9:.1f},{cy_ - 2:.1f} l11,-2.2 M{cx_ - 7:.1f},{cy_ + 4:.1f} l10,-1.6" stroke="#1b1c20" '
                 f'stroke-width="2" stroke-linecap="round"/>')  # canards: thin blades on the bumper corner
    if aero >= 5 or gt3:
        dx_, dy_ = P(*p["REARLOW"]) if p.get("REARLOW") else rb[:2]
        g.append(f'<path d="M{dx_:.1f},{dy_:.1f} L{dx_ + 30:.1f},{dy_:.1f} M{dx_ + 6:.1f},{dy_:.1f} L{dx_ + 2:.1f},{dy_ + 6:.1f} '
                 f'M{dx_ + 16:.1f},{dy_:.1f} L{dx_ + 12:.1f},{dy_ + 6:.1f} M{dx_ + 26:.1f},{dy_:.1f} L{dx_ + 22:.1f},{dy_ + 6:.1f}" '
                 f'stroke="#111" stroke-width="2.4" fill="none"/>')
    if p.get("HOODSCOOP"):  # bonnet scoop
        (s0x, s0y), (s1x, s1y) = P(p["HOODSCOOP"][1], _z_at(p, p["HOODSCOOP"][1])), P(p["HOODSCOOP"][0], _z_at(p, p["HOODSCOOP"][0]))
        g.append(f'<path d="M{s0x:.1f},{s0y + .5:.1f} L{s0x + 3:.1f},{s0y - 4:.1f} L{s1x - 6:.1f},{s1y - 3:.1f} L{s1x:.1f},{s1y + .5:.1f} Z" '
                 f'fill="url(#{u}b)" stroke="#0b0c0e" stroke-width=".8"/>'
                 f'<path d="M{s0x + 3:.1f},{s0y - 3.4:.1f} L{s0x + 3:.1f},{s0y:.1f}" stroke="#08090b" stroke-width="2"/>')
    dark = "#2a2c32"  # wings, splitters and skirts: carbon that still reads on a dark page
    if p.get("DECK"):
        dx, dy = P(p["DECK"], _z_at(p, p["DECK"]))
        _surf = lambda x_: P((front - x_) / K, _z_at(p, (front - x_) / K))[1]  # top of the body at this x
        tier = max(aero, int(p.get("WING", 0)))
        if p.get("WINGPTS") and tier <= 3:  # the factory wing: painted, one loop from corner to corner of the hatch
            far, near = (_poly(P, q) for q in p["WINGPTS"])
            hx_, hy1_ = zip(*(P(*q) for q in p["WINGPTS"][1][-4:-1]))
            g.append(f'<path d="{far}" fill="{lo}" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>'
                     f'<path d="{near}" fill="{_mix(color, "#ffffff", .1)}" stroke="#0b0c0e" stroke-width=".9" stroke-linejoin="round"/>'
                     f'<path d="M{hx_[0] + .8:.1f},{hy1_[0] + 1.2:.1f} L{hx_[1]:.1f},{hy1_[1] + 1.2:.1f}" stroke="#fff" stroke-opacity=".5" '
                     f'stroke-width=".8" stroke-linecap="round"/>')
        elif p.get("HATCHWING"):  # swan-neck GT wing bolted to the hatch: feet on the panel, blade hung from above, trailing edge high
            up = .06 if tier >= 5 else 0.0
            f0, f1 = p["HATCHWING"]  # leading and trailing edge
            zt = 1.2 + up
            zb = lambda f: _z_at(p, f) - .012
            neck = _swan(P, f0, zt, zb)
            rake = lambda f: zt + (f - f0) * .16  # the trailing edge sits higher: that is what pushes the tail down
            plate = _poly(P, [(f0 - .04, rake(f0) + .035), (f1, rake(f1) + .045), (f1, rake(f1) - .1), (f1 - .06, rake(f1) - .13), (f0, rake(f0) - .085)])
            (e0x, e0y), (e1x, e1y) = P(f0 + .03, rake(f0 + .03)), P(f1, rake(f1))
            g.append(f'<path d="{neck}" fill="{dark}" stroke="#8a8f99" stroke-width=".7" stroke-linejoin="round"/>'
                     f'<path d="{plate}" fill="#3a3d45" stroke="#a3a8b2" stroke-width=".8" stroke-linejoin="round"/>'
                     f'<path d="M{e0x:.1f},{e0y:.1f} Q{(e0x + e1x) / 2:.1f},{(e0y + e1y) / 2 + 2.2:.1f} {e1x + .6:.1f},{e1y:.1f}" fill="none" '
                     f'stroke="#c9ced8" stroke-opacity=".7" stroke-width="1" stroke-linecap="round"/>')
        elif tier == 2:
            g.append(f'<path d="M{dx - 12:.1f},{dy + 1:.1f} L{dx + 14:.1f},{dy - 3:.1f} L{dx + 16:.1f},{dy + 1:.1f} Z" fill="{dark}"/>')
        elif tier == 3:
            wx0 = max(dx - 16, rear + 3)  # the wing stays over the boot lid
            for px_ in (wx0 + 9, wx0 + 24):
                g.append(f'<rect x="{px_:.1f}" y="{dy - 8:.1f}" width="3" height="{_surf(px_) - dy + 9:.1f}" fill="{dark}"/>')
            g.append(f'<rect x="{wx0:.1f}" y="{dy - 11:.1f}" width="36" height="4" rx="2" fill="{dark}"/>'
                     f'<rect x="{wx0:.1f}" y="{dy - 11:.1f}" width="36" height="1.2" rx=".6" fill="#fff" opacity=".18"/>')
        elif tier >= 4:
            big = tier >= 5
            ty_ = dy - (19 if big else 15)
            span = 54 if big else 44
            x_l = max(dx - 26, rear + 2)  # over the boot, not hanging off the back
            g.append(f'<path d="M{x_l:.1f},{ty_:.1f} L{x_l + span:.1f},{ty_ - 3:.1f} L{x_l + span:.1f},{ty_ + 2:.1f} L{x_l:.1f},{ty_ + 4:.1f} Z" '
                     f'fill="{dark}" stroke="#8a8f99" stroke-width=".7"/>'
                     f'<rect x="{x_l - 2:.1f}" y="{ty_ - 5:.1f}" width="3" height="13" fill="{dark}"/>'
                     + "".join(f'<path d="M{px_:.1f},{ty_ + 3:.1f} L{px_ + 1.5:.1f},{_surf(px_ + 1.5) + 1:.1f}" stroke="{dark}" '
                               f'stroke-width="3" stroke-linecap="square"/>' for px_ in (x_l + 13, x_l + span - 17)))
    # exhaust → intercooler → anti-lag flames
    ey_ = rb[1] - 7
    exr = rear
    if p.get("REARLOW"):  # the silencer hangs below this bumper instead of poking through it
        exr, ey_ = P(*p["REARLOW"])
        exr, ey_ = exr - 1, ey_ - 1.6
    exh = p.get("EXH", "single")
    if exh != "none" or turbo >= 1:
        tip = 2 + turbo
        n_ = {"single": 1, "twin": 1, "quad": 2, "center3": 3}.get(exh, 1)  # side view: tips you can see
        for j in range(n_):
            yy = ey_ - j * 4.2 if exh != "center3" else ey_ - 2 + (j - 1) * 3.6
            g.append(f'<rect x="{exr - tip:.1f}" y="{yy:.1f}" width="{tip + 8:.1f}" height="{3.4 if n_ > 1 else 4.6}" rx="1.7" '
                     f'fill="#c4c7cd" stroke="#555" stroke-width=".6"/>'
                     f'<ellipse cx="{exr - tip + 1:.1f}" cy="{yy + (1.7 if n_ > 1 else 2.3):.1f}" rx="1" ry="1.4" fill="#2a2b30"/>')
    if turbo >= 3 and not p.get("MID"):
        ix_, iy_ = P(0.03, 0.34) if not p.get("BUMPERLAMP") else P(.05, .3)
        g.append(f'<path d="M{ix_ - 14:.1f},{iy_:.1f} L{ix_:.1f},{iy_:.1f} L{ix_:.1f},{iy_ + 7:.1f} L{ix_ - 14:.1f},{iy_ + 7:.1f} Z" fill="#3b3f46"/>'
                 f'<path d="M{ix_ - 12:.1f},{iy_ + 2:.1f} L{ix_ - 2:.1f},{iy_ + 2:.1f} M{ix_ - 12:.1f},{iy_ + 4.5:.1f} L{ix_ - 2:.1f},{iy_ + 4.5:.1f}" stroke="#7d828c" stroke-width=".8"/>')
    if turbo >= 4:
        size = 6 + (turbo - 3) * 5
        fx0 = exr - 3 - turbo
        g.append(f'<path d="M{fx0:.1f},{ey_ + 2.3:.1f} l-{size},-3 l{size * .4},3 l-{size},3 Z" fill="#ff9f1c"/>'
                 f'<path d="M{fx0:.1f},{ey_ + 2.3:.1f} l-{size * .55},-1.5 l{size * .2},1.5 l-{size * .55},1.5 Z" fill="#ffe66d"/>')
    if weight >= 3:
        g.append(f'<path d="M{front + 1:.1f},{fby - 6:.1f} l6,0 l0,4 l-6,0" stroke="#d62828" stroke-width="2" fill="none"/>')
    if condition < 60:
        g.append(f'<path d="M{CX + 20},{belt_y + 8:.1f} l18,8 M{CX + 60},{belt_y + 6:.1f} l10,14 M{CX - 70},{belt_y + 12:.1f} l14,6" stroke="#111" stroke-width="2"/>')
    if condition < 30:
        g.append(f'<circle cx="{front - 40:.1f}" cy="{roof_y + 4:.1f}" r="9" fill="#777" opacity=".5"/>'
                 f'<circle cx="{front - 26:.1f}" cy="{roof_y - 10:.1f}" r="12" fill="#777" opacity=".35"/>')
    s_ = rt / R_TIRE
    wheels = "".join(f'<g transform="translate({wx:.1f},{wy:.1f}) scale({s_:.3f}) translate({-wx:.1f},{-wy:.1f})">'
                     f'{_wheel(wx, wy, tires, brakes, gt3, u + tag, p.get("WHEEL"))}</g>' for wx, tag in ((rx, "a"), (fx, "f")))
    car_g = f'<g transform="translate(0,{drop})">{"".join(g)}</g>{wheels}'
    shadow = (f'<g filter="url(#{u}S)"><ellipse cx="{CX:.1f}" cy="{GROUND + 1.5}" rx="{(front - rear) / 2 + 2:.1f}" ry="4.6" fill="#000" opacity=".6"/>'
              f'<ellipse cx="{rx:.1f}" cy="{GROUND + .5}" rx="{rt + 3:.1f}" ry="2.6" fill="#000" opacity=".75"/>'
              f'<ellipse cx="{fx:.1f}" cy="{GROUND + .5}" rx="{rt + 3:.1f}" ry="2.6" fill="#000" opacity=".75"/></g>')
    if style == "line":  # blueprint: the same drawing traced to its edges, in the paint colour, with real dimensions
        ink = _mix(color, "#ffffff", .45)
        bp = (f'<defs><filter id="{u}B" x="-2%" y="-10%" width="104%" height="120%" color-interpolation-filters="sRGB">'
              f'<feColorMatrix in="SourceGraphic" type="saturate" values="0" result="g"/>'
              f'<feConvolveMatrix in="g" order="3" kernelMatrix="-1 -1 -1 -1 8 -1 -1 -1 -1" preserveAlpha="true" result="e"/>'
              f'<feColorMatrix in="e" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  2.2 2.2 2.2 0 -.12" result="ea"/>'
              f'<feMorphology in="SourceAlpha" operator="erode" radius="1" result="er"/>'
              f'<feComposite in="SourceAlpha" in2="er" operator="out" result="ol"/>'
              f'<feMerge result="m"><feMergeNode in="ea"/><feMergeNode in="ol"/></feMerge>'
              f'<feFlood flood-color="{ink}"/><feComposite in2="m" operator="in"/></filter>'
              f'<pattern id="{u}G" width="10" height="10" patternUnits="userSpaceOnUse"><path d="M10,0 L0,0 L0,10" fill="none" '
              f'stroke="#7fb4ff" stroke-opacity=".09" stroke-width=".5"/></pattern></defs>')
        dim = lambda x0, x1, y, t: (f'<path d="M{x0:.1f},{y:.1f} L{x1:.1f},{y:.1f} M{x0:.1f},{y - 3:.1f} l0,6 M{x1:.1f},{y - 3:.1f} l0,6" '
                                    f'stroke="#9cc4ff" stroke-opacity=".55" stroke-width=".6"/><text x="{(x0 + x1) / 2:.1f}" y="{y - 2:.1f}" '
                                    f'font-size="6" font-family="Arial,sans-serif" text-anchor="middle" fill="#9cc4ff" fill-opacity=".8">{t}</text>')
        hy = GROUND - p["H"] * K
        dims = (dim(rear, front, GROUND + 12, f'{L:.2f} m') + dim(rx, fx, GROUND + 4.5, f'{WB:.2f} m wheelbase')
                + f'<path d="M{rear - 8:.1f},{hy:.1f} L{rear - 8:.1f},{GROUND:.1f}" stroke="#9cc4ff" stroke-opacity=".55" stroke-width=".6"/>'
                f'<text x="{rear - 10:.1f}" y="{(hy + GROUND) / 2:.1f}" font-size="6" font-family="Arial,sans-serif" text-anchor="end" '
                f'fill="#9cc4ff" fill-opacity=".8">{p["H"]:.2f}</text>'
                f'<path d="M-20,{GROUND:.1f} L380,{GROUND:.1f}" stroke="#9cc4ff" stroke-opacity=".35" stroke-width=".6" stroke-dasharray="3 2"/>')
        return (f'<svg viewBox="-14 14 384 132" width="100%" style="max-width:{width}px;border-radius:12px" xmlns="http://www.w3.org/2000/svg">'
                f'{bp}<rect x="-14" y="14" width="384" height="132" fill="#0d1a2e"/><rect x="-14" y="14" width="384" height="132" fill="url(#{u}G)"/>'
                f'<g filter="url(#{u}B)">{car_g}</g>{dims}</svg>')
    if not studio:
        return (f'<svg viewBox="-6 20 368 112" width="100%" style="max-width:{width}px" xmlns="http://www.w3.org/2000/svg">'
                f'{shadow}{car_g}</svg>')
    floor = (f'<defs><radialGradient id="{u}s" cx=".5" cy=".35" r=".75"><stop offset="0" stop-color="#3a3f4c"/>'
             f'<stop offset=".55" stop-color="#1a1d24"/><stop offset="1" stop-color="#0d0f13"/></radialGradient>'
             f'<linearGradient id="{u}f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity=".18"/>'
             f'<stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>'
             f'<linearGradient id="{u}m" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".22"/>'
             f'<stop offset=".6" stop-color="#fff" stop-opacity="0"/></linearGradient>'
             f'<mask id="{u}k"><rect x="-20" y="{GROUND}" width="400" height="60" fill="url(#{u}m)"/></mask></defs>'
             f'<rect x="-20" y="-10" width="400" height="200" fill="url(#{u}s)"/>'
             f'<path d="M110,-10 L250,-10 L320,{GROUND} L40,{GROUND} Z" fill="url(#{u}f)" opacity=".5"/>'
             f'<rect x="-20" y="{GROUND}" width="400" height="60" fill="#0b0c10"/>'
             f'<path d="M-20,{GROUND} L380,{GROUND}" stroke="#ffffff" stroke-opacity=".08"/>')
    reflection = f'<g mask="url(#{u}k)"><g transform="translate(0,{2 * GROUND}) scale(1,-1)">{car_g}</g></g>'
    return (f'<svg viewBox="-14 6 384 158" width="100%" style="max-width:{width}px;border-radius:14px" '
            f'xmlns="http://www.w3.org/2000/svg">{floor}{reflection}{shadow}{car_g}</svg>')


# ── top-down sprite for the focus-timer track: same paint, number and body as your Garage car ──
TOP = {  # length, width, cabin (x0, x1) from the rear, nose taper, open cockpit
    "sedan": (24, 11, (-5, 5), 3, False), "coupe": (23, 11, (-3, 5), 3.5, False),
    "hatch": (21, 11, (-7, 5), 2.5, False), "roadster": (21, 10, (-3, 3), 3.5, True),
    "super": (25, 12, (-1, 7), 4.5, False), "super2": (25, 12, (-1, 7), 5, False),
    "gt3": (26, 13, (-1, 7), 4.5, False),
    "rsx": (22, 11, (-4, 5), 3, False), "tsx": (24, 11, (-5, 5), 3, False), "integra_s": (24, 11, (-4, 5), 3.2, False),
    "tlx": (26, 12, (-5, 6), 3.5, False), "tlx1": (25.5, 12, (-5, 6), 3.5, False), "super3": (25, 12, (-1, 7), 5, False), "gt3evo": (26, 13, (-1, 7), 4.5, False),
    "proto": (30, 13, (1, 8), 7, False),
    "crx": (19, 10, (-4, 4), 3, False), "s660": (17, 9, (-2, 3), 3, True), "prelude": (23, 11, (-3, 5), 3.2, False),
    "legend": (25, 11, (-4, 5), 3.2, False), "tcr": (23, 13, (-7, 5), 2.5, False), "proto05": (28, 13, (1, 8), 6.5, False),
    "mx5": (20, 10, (-3, 3), 3.2, True), "gr86": (22, 11, (-3, 5), 3.4, False), "wrx": (24, 11, (-5, 5), 3, False),
    "evo": (23, 11, (-5, 5), 2.8, False), "zcar": (23, 11, (-4, 4), 3.6, False), "supra": (23, 12, (-4, 4), 3.8, False),
    "gtr": (25, 12, (-4, 5), 3.2, False), "z06": (25, 13, (-1, 7), 5, False), "gt3rs": (24, 12, (-5, 4), 3.6, False),
    "m4gt3": (27, 13, (-5, 4), 3.4, False), "gt3r": (25, 13, (-5, 4), 3.6, False), "vsr": (30, 13, (1, 8), 6.5, False),
    "p963": (30, 13, (1, 8), 7, False),
}


def car_topdown(model_body: str, color: str, number, parts: dict) -> str:
    """SVG <g> content centred on (0,0), nose pointing +x. Rear wing from aero 3+ (always on a GT3); wider tyres
    from tyres 3+; a stripe from engine 4+."""
    L, W, (c0, c1), taper, open_ = TOP.get(model_body, TOP["sedan"])
    p = {k: int(v) for k, v in (parts or {}).items()}
    gt3 = model_body in ("gt3", "gt3evo", "proto")
    h, w = L / 2, W / 2
    tw = 1.4 if p.get("tires", 0) >= 3 or gt3 else 1.0
    num = html.escape(str(number))[:3]
    out = []
    for x in (-h + 4.5, h - 5):  # tyres peeking out at the four corners
        for y in (-w - tw + .6, w - .6):
            out.append(f'<rect x="{x - 2.4:.1f}" y="{y:.1f}" width="4.8" height="{tw:.1f}" rx=".6" fill="#0e1015"/>')
    body = (f"M{-h:.1f},{-w + 1.5:.1f} Q{-h:.1f},{-w:.1f} {-h + 2:.1f},{-w:.1f} L{h - taper:.1f},{-w:.1f} "
            f"Q{h:.1f},{-w + 1:.1f} {h:.1f},{-w + 3:.1f} L{h:.1f},{w - 3:.1f} Q{h:.1f},{w - 1:.1f} {h - taper:.1f},{w:.1f} "
            f"L{-h + 2:.1f},{w:.1f} Q{-h:.1f},{w:.1f} {-h:.1f},{w - 1.5:.1f} Z")
    out.append(f'<path d="{body}" fill="{color}" stroke="#0d0e10" stroke-width=".6"/>')
    if p.get("engine", 0) >= 4 or gt3:
        out.append(f'<rect x="{-h + 1:.1f}" y="-.9" width="{L - 2:.1f}" height="1.8" fill="#ffffff" opacity=".85"/>')
    if open_:
        out.append(f'<rect x="{c0:.1f}" y="{-w + 2:.1f}" width="{c1 - c0:.1f}" height="{W - 4:.1f}" rx="1.5" fill="#14161c"/>')
        out.append(f'<rect x="{c1 - .6:.1f}" y="{-w + 1.6:.1f}" width="1.2" height="{W - 3.2:.1f}" rx=".5" fill="#9fb3c8"/>')
    else:
        out.append(f'<rect x="{c0:.1f}" y="{-w + 1.6:.1f}" width="{c1 - c0:.1f}" height="{W - 3.2:.1f}" rx="2" fill="#1a1e26"/>')
        out.append(f'<rect x="{c1 - 2.2:.1f}" y="{-w + 2.2:.1f}" width="2" height="{W - 4.4:.1f}" rx=".8" fill="#8fb0cc" opacity=".55"/>')
        out.append(f'<circle cx="{(c0 + c1) / 2 - .5:.1f}" cy="0" r="2.9" fill="#ffffff"/>'
                   f'<text x="{(c0 + c1) / 2 - .5:.1f}" y="1.25" font-size="{3.6 if len(num) < 3 else 2.8}" '
                   f'font-weight="800" text-anchor="middle" fill="#111" font-family="system-ui,sans-serif">{num}</text>')
    if p.get("aero", 0) >= 3 or gt3:
        out.append(f'<rect x="{-h - 2.2:.1f}" y="{-w - .4:.1f}" width="1.8" height="{W + .8:.1f}" rx=".5" fill="#111318"/>')
    out.append(f'<rect x="{h - 1.3:.1f}" y="{-w + 1.6:.1f}" width="1" height="2" fill="#fff6c8"/>'
               f'<rect x="{h - 1.3:.1f}" y="{w - 3.6:.1f}" width="1" height="2" fill="#fff6c8"/>')
    return "".join(out)
