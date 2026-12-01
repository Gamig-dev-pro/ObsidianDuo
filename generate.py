#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Obsidian Duo — générateur du pack de curseurs Windows (.cur / .ani / .inf / preview.html)

Dépendances : Python 3.9+, Pillow, numpy      ->  pip install pillow numpy
(aucune bibliothèque Cairo à installer : le rendu vectoriel est fait à la main,
 par champs de distance signés analytiques, puis supersamplé x8 et réduit en BOX.)

Usage
    python generate.py                       # génère rouge, cyan, violet, blanc (cursors/) + docs/preview.html
    python generate.py --only rouge          # une seule variante
    python generate.py --accent "#FF8800" --name orange     # nouvelle couleur -> cursors/orange/
    python generate.py --stroke 2.0          # contour plus épais (à 32 px)
    python generate.py --verify              # relit les fichiers déjà générés et les contrôle
"""
from __future__ import annotations

import argparse
import base64
import io
import math
import struct
import sys
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# ═══════════════════════════════════════════════════════════════════════════
#  RÉGLAGES — à modifier ici
# ═══════════════════════════════════════════════════════════════════════════
ACCENT = "#00D4FF"          # couleur d'accent par défaut (cyan glacé)
STROKE = 1.5                # épaisseur du contour d'accent, en px à 32 px (mise à l'échelle ensuite)
FILL = "#0B0B0F"            # remplissage noir profond
SHADOW_OFFSET = 1.0         # décalage de l'ombre portée (px à 32 px)
SHADOW_OPACITY = 0.30       # opacité de l'ombre portée
SIZES = (32, 48, 64, 96, 128)   # tailles embarquées dans chaque .cur (100 % -> 300 %)
SUPERSAMPLE = 8             # supersampling avant réduction
VARIANTS = {                # dossier -> couleur d'accent (la première est celle par défaut)
    "rouge": "#AD0900",
    "cyan": ACCENT,
    "violet": "#8B5CF6",
    "blanc": "#F2F2F2",
}
# Les 3 modes d'installation : rôles animés (.ani) ; tous les autres utilisent la version fixe (*_static.cur)
MODES = {                   # mode -> (suffixe du dossier / du schéma, rôles animés ; None = tous)
    "complet": ("", None),
    "sobre": (" (Sobre)", ("Wait", "AppStarting")),
    "eco": (" (Eco)", ()),
}
PACK_NAME = "Obsidian Duo"
# animations : rôle -> (nombre d'images, durée d'une image en jiffies ; 1 jiffy = 1/60 s)
ANIMS = {"Wait": (40, 2), "AppStarting": (40, 2), "Hand": (24, 3),
         "Arrow": (24, 3), "Help": (24, 3), "Crosshair": (24, 3), "IBeam": (24, 3), "NWPen": (30, 3),
         "No": (24, 3), "SizeNS": (24, 3), "SizeWE": (24, 3), "SizeNWSE": (24, 3), "SizeNESW": (24, 3),
         "SizeAll": (24, 3), "UpArrow": (24, 3), "Pin": (24, 3), "Person": (24, 3)}   # les 17 curseurs sont animés
ANI_SIZES = (48,)           # tailles par image dans les .ani (une seule = le plus compatible, cf. README)
STATIC_T = {"Wait": 0.0, "AppStarting": 0.0, "Hand": 0.5,
            "Arrow": 0.5, "Help": 0.5, "Crosshair": 0.5, "IBeam": 0.5, "NWPen": 0.0, "No": 0.5,
            "SizeNS": 0.5, "SizeWE": 0.5, "SizeNWSE": 0.5, "SizeNESW": 0.5, "SizeAll": 0.5,
            "UpArrow": 0.5, "Pin": 0.5, "Person": 0.5}   # image utilisée pour les versions sans animation
ARC_SPAN = 270.0            # étendue (°) de l'arc du anneau de chargement
TAIL_POWER = 1.15           # courbe d'estompage de la queue
EASE = 0.30                 # easing de la rotation (0 = vitesse constante)
HERE = Path(__file__).resolve().parent
OUT = HERE / "cursors"        # dossiers de variantes
DOCS = HERE / "docs"          # aperçu HTML

# ═══════════════════════════════════════════════════════════════════════════
#  RASTÉRISEUR VECTORIEL (champs de distance signés, anti-aliasing analytique)
#  Unité de dessin : grille 32 x 32 ("px à 32 px"), mise à l'échelle par taille.
# ═══════════════════════════════════════════════════════════════════════════


class Grid:
    def __init__(self, size: int, ss: int):
        self.size, self.ss = size, ss
        self.px = size * ss
        self.s = self.px / 32.0

    def __hash__(self):
        return hash((self.size, self.ss))

    def __eq__(self, o):
        return (self.size, self.ss) == (o.size, o.ss)


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255.0


def _window(g: Grid, bbox, grow=0.0):
    x0, y0, x1, y1 = bbox
    i0 = max(0, int(math.floor((x0 - grow) * g.s)) - 2)
    i1 = min(g.px, int(math.ceil((x1 + grow) * g.s)) + 2)
    j0 = max(0, int(math.floor((y0 - grow) * g.s)) - 2)
    j1 = min(g.px, int(math.ceil((y1 + grow) * g.s)) + 2)
    if i1 <= i0 or j1 <= j0:
        return None
    U = ((np.arange(i0, i1, dtype=np.float32) + 0.5) / np.float32(g.s))[None, :]
    V = ((np.arange(j0, j1, dtype=np.float32) + 0.5) / np.float32(g.s))[:, None]
    return i0, i1, j0, j1, U, V


class Circle:
    def __init__(s, cx, cy, r):
        s.cx, s.cy, s.r = float(cx), float(cy), float(r)
        s.bbox = (cx - r, cy - r, cx + r, cy + r)

    def sdf(s, U, V):
        return np.hypot(U - s.cx, V - s.cy) - s.r


class Annulus:
    def __init__(s, cx, cy, R, w):
        s.cx, s.cy, s.R, s.w = float(cx), float(cy), float(R), float(w)
        e = R + w / 2
        s.bbox = (cx - e, cy - e, cx + e, cy + e)

    def sdf(s, U, V):
        return np.abs(np.hypot(U - s.cx, V - s.cy) - s.R) - s.w / 2


class RRect:
    def __init__(s, x, y, w, h, r):
        s.cx, s.cy, s.hw, s.hh, s.r = x + w / 2, y + h / 2, w / 2, h / 2, r
        s.bbox = (x, y, x + w, y + h)

    def sdf(s, U, V):
        qx = np.abs(U - s.cx) - (s.hw - s.r)
        qy = np.abs(V - s.cy) - (s.hh - s.r)
        return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - s.r


class Stroke:
    """Polyligne épaisse à bouts ronds (capsule si 2 points)."""

    def __init__(s, pts, w):
        s.pts = [(float(x), float(y)) for x, y in pts]
        s.w = float(w)
        xs, ys = zip(*s.pts)
        s.bbox = (min(xs) - w / 2, min(ys) - w / 2, max(xs) + w / 2, max(ys) + w / 2)

    def sdf(s, U, V):
        d2 = None
        for (ax, ay), (bx, by) in zip(s.pts[:-1], s.pts[1:]):
            ex, ey = bx - ax, by - ay
            l2 = ex * ex + ey * ey or 1e-9
            t = np.clip(((U - ax) * ex + (V - ay) * ey) / l2, 0, 1)
            dx, dy = U - ax - ex * t, V - ay - ey * t
            q = dx * dx + dy * dy
            d2 = q if d2 is None else np.minimum(d2, q)
        return np.sqrt(d2) - s.w / 2


def round_poly(pts, radii, n=7):
    """Polygone aux coins arrondis (Bézier quadratique par sommet) -> points denses."""
    P = np.array(pts, float)
    N = len(P)
    out = []
    for i in range(N):
        p0, p1, p2 = P[i - 1], P[i], P[(i + 1) % N]
        v1, v2 = p0 - p1, p2 - p1
        l1, l2 = np.linalg.norm(v1), np.linalg.norm(v2)
        r = min(radii[i], l1 * 0.45, l2 * 0.45)
        a, b = p1 + v1 / l1 * r, p1 + v2 / l2 * r
        for k in range(n + 1):
            u = k / n
            out.append((1 - u) ** 2 * a + 2 * (1 - u) * u * p1 + u * u * b)
    return np.array(out)


class Poly:
    def __init__(s, pts, radii=None, n=7):
        radii = radii if radii is not None else [0.0] * len(pts)
        s.P = round_poly(pts, radii, n) if any(radii) else np.array(pts, float)
        s.bbox = (s.P[:, 0].min(), s.P[:, 1].min(), s.P[:, 0].max(), s.P[:, 1].max())
        Q = np.roll(s.P, -1, axis=0)
        s.edges = [(float(a[0]), float(a[1]), float(b[0] - a[0]), float(b[1] - a[1]))
                   for a, b in zip(s.P, Q)]

    def sdf(s, U, V):
        h, w = V.shape[0], U.shape[1]
        d2 = np.full((h, w), 1e9, np.float32)
        inside = np.zeros((h, w), bool)
        for ax, ay, ex, ey in s.edges:
            l2 = ex * ex + ey * ey or 1e-9
            t = np.clip(((U - ax) * ex + (V - ay) * ey) / l2, 0, 1)
            dx, dy = U - ax - ex * t, V - ay - ey * t
            np.minimum(d2, dx * dx + dy * dy, out=d2)
            if ey != 0.0:
                by = ay + ey
                cond = (ay <= V) != (by <= V)
                xint = ax + (V - ay) * (ex / ey)
                inside ^= cond & (U < xint)
        d = np.sqrt(d2)
        return np.where(inside, -d, d)


def cover(g: Grid, shape, grow=0.0, out=None):
    """Couverture [0..1] (pleine grille supersamplée) de `shape` dilatée de `grow`."""
    if out is None:
        out = np.zeros((g.px, g.px), np.float32)
    w = _window(g, shape.bbox, grow)
    if w is None:
        return out
    i0, i1, j0, j1, U, V = w
    c = np.clip(0.5 - (shape.sdf(U, V) - grow) * g.s, 0, 1).astype(np.float32)
    view = out[j0:j1, i0:i1]
    np.maximum(view, c, out=view)
    return out


def union(g, shapes, grow=0.0):
    out = np.zeros((g.px, g.px), np.float32)
    for sh in shapes:
        cover(g, sh, grow, out)
    return out


def outlined(g, shapes, s_out, op=1.0):
    """Remplissage noir + contour d'accent EXTÉRIEUR de s_out px (couche accent dessous)."""
    return [(union(g, shapes, s_out), "a", op), (union(g, shapes, 0.0), "f", 1.0)]


def bez(p0, p1, p2, p3, n=22):
    out = []
    for k in range(n + 1):
        u = k / n
        a, b, c, d = (1 - u) ** 3, 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u, u ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def rot(pts, deg, tx=0.0, ty=0.0, sc=1.0):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(tx + sc * (x * c - y * s), ty + sc * (x * s + y * c)) for x, y in pts]


# ═══════════════════════════════════════════════════════════════════════════
#  DESSIN DES CURSEURS  (chaque fonction renvoie une liste de couches (masque, 'f'|'a', opacité))
#  'f' = noir de remplissage, 'a' = couleur d'accent.
# ═══════════════════════════════════════════════════════════════════════════
ARROW_BASE = [(0, 0), (0, 17.2), (4.1, 13.3), (6.9, 19.4), (9.7, 18.2), (6.9, 12.2), (10.8, 12.2)]
ARROW_R = [0.7, 1.0, 0.5, 1.0, 1.0, 0.5, 1.0]
AX, AY = 4.5, 4.0           # pointe de la flèche


def arrow_poly(sc=0.92, ox=AX, oy=AY):
    return Poly([(ox + x * sc, oy + y * sc) for x, y in ARROW_BASE], [r * sc for r in ARROW_R])


@lru_cache(maxsize=8)
def arrow_layers(g, sc, op):
    return tuple(outlined(g, [arrow_poly(sc)], STROKE, op))


def _p(t):
    """Respiration 0 -> 1 -> 0 sur le cycle. p = 1 (t = 0,5) correspond exactement au dessin statique d'origine."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * t)


def glow(g, shapes, t, lo=0.75, olo=0.6):
    """Contour d'accent qui « respire » (épaisseur + opacité) autour de formes noires."""
    p = _p(t)
    return outlined(g, shapes, STROKE * (lo + (1 - lo) * p), olo + (1 - olo) * p)


def d_arrow(g, t):
    return glow(g, [arrow_poly(0.92)], t)


def d_help(g, t):
    p = _p(t)
    d = 1 - p
    cx, cy, r = 22.6, 21.4, 5.7
    k = 0.9
    q = [(-1.7 * k, -1.4 * k)] + bez((-1.7 * k, -1.4 * k), (-1.7 * k, -4.0 * k), (1.7 * k, -4.0 * k), (1.7 * k, -1.4 * k))[1:] \
        + bez((1.7 * k, -1.4 * k), (1.7 * k, 0.3 * k), (0, 0.5 * k), (0, 1.5 * k))[1:]
    q = [(cx + x, cy + y - 0.3 - 0.8 * d) for x, y in q]          # le « ? » rebondit
    layers = list(arrow_layers(g, 0.92, 1.0))
    layers.append((cover(g, Circle(cx, cy, r)), "f", 1.0))
    layers.append((cover(g, Annulus(cx, cy, r, STROKE * (0.7 + 0.3 * p))), "a", 1.0))
    layers.append((union(g, [Stroke(q, STROKE * 0.9), Circle(cx, cy + 3.0 - 0.8 * d, 0.78)]), "a", 1.0))
    return layers


def _ease(t):
    return t - EASE * math.sin(2 * math.pi * t) / (2 * math.pi)


@lru_cache(maxsize=8)
def ring_static(g, cx, cy, R, tw, edges, dot):
    layers = [(cover(g, Annulus(cx, cy, R, tw)), "f", 1.0)]
    if edges:
        e = cover(g, Annulus(cx, cy, R - tw / 2, 0.9))
        cover(g, Annulus(cx, cy, R + tw / 2, 0.9), 0, e)
        layers.append((e, "a", 0.55))
    return tuple(layers), (tuple(outlined(g, [Circle(cx, cy, 1.3)], STROKE)) if dot else ())


def arc_mask(g, cx, cy, R, w, head):
    out = np.zeros((g.px, g.px), np.float32)
    e = R + w
    win = _window(g, (cx - e, cy - e, cx + e, cy + e))
    i0, i1, j0, j1, U, V = win
    dx, dy = U - cx, V - cy
    r = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dy, dx))
    a = np.mod(head - ang, 360.0)
    tail = np.clip(1.0 - a / ARC_SPAN, 0, 1) ** TAIL_POWER
    rad = np.clip(0.5 - (np.abs(r - R) - w / 2) * g.s, 0, 1)
    out[j0:j1, i0:i1] = rad * tail
    hx, hy = cx + R * math.cos(math.radians(head)), cy + R * math.sin(math.radians(head))
    cover(g, Circle(hx, hy, w / 2), 0, out)
    return out


def d_wait(g, t):
    cx = cy = 16.0
    static, dot = ring_static(g, cx, cy, 10.2, 3.8, True, True)
    head = -90.0 + 360.0 * _ease(t)
    return list(static) + [(arc_mask(g, cx, cy, 10.2, 1.7, head), "a", 1.0)] + list(dot)


def d_appstarting(g, t):
    cx, cy = 23.0, 22.6
    static, _ = ring_static(g, cx, cy, 4.3, 2.6, False, False)
    head = -90.0 + 360.0 * _ease(t)
    return list(arrow_layers(g, 0.92, 1.0)) + list(static) + [(arc_mask(g, cx, cy, 4.3, 1.3, head), "a", 1.0)]


def d_crosshair(g, t):
    p = _p(t)
    d = 1 - p
    c, g0, L, w = 16.0, 5.2 + 1.4 * d, 11.0 - 1.0 * d, 1.2      # les branches respirent autour du centre
    arms = [Stroke([(c, c - g0), (c, c - L)], w), Stroke([(c, c + g0), (c, c + L)], w),
            Stroke([(c - g0, c), (c - L, c)], w), Stroke([(c + g0, c), (c + L, c)], w)]
    return glow(g, arms, t) + [(cover(g, Circle(c, c, 1.5 * (0.7 + 0.3 * p))), "a", 1.0),
                               (cover(g, Circle(c, c, 0.55)), "f", 1.0)]


def d_ibeam(g, t):
    sh = [Stroke([(16, 7.8), (16, 24.2)], 1.4), Stroke([(12.7, 7.8), (19.3, 7.8)], 1.4),
          Stroke([(12.7, 24.2), (19.3, 24.2)], 1.4)]
    return glow(g, sh, t, lo=0.55, olo=0.25)                     # le contour clignote comme un curseur de texte


def d_nwpen(g, t):
    body = [(0, 0), (-2.3, -5.2), (-2.3, -18.5), (2.3, -18.5), (2.3, -5.2)]
    rad = [0.5, 0.7, 1.0, 1.0, 0.7]
    tx, ty = 5.6, 26.4
    poly = Poly(rot(body, 45, tx, ty), rad)
    lead = Poly(rot([(0, 0), (-1.15, -2.6), (1.15, -2.6)], 45, tx, ty), [0.3, 0.2, 0.2])
    band = Stroke(rot([(-2.3, -15.0), (2.3, -15.0)], 45, tx, ty), 1.0)
    ink = []
    q = min(1.0, t / 0.65)                                       # un trait d'encre s'écrit, puis s'efface
    fade = 1.0 if t < 0.65 else max(0.0, 1.0 - (t - 0.65) / 0.28)
    if q > 0.02 and fade > 0:
        xs = np.linspace(tx + 0.6, tx + 0.6 + 14.0 * q, 24)
        pts = [(float(x), 27.7 + 0.8 * math.sin((x - tx) * 0.85)) for x in xs]
        ink = [(m * fade, k, o) for m, k, o in outlined(g, [Stroke(pts, 1.0)], STROKE * 0.8)]
    return ink + outlined(g, [poly], STROKE) + [(cover(g, lead), "a", 1.0), (cover(g, band), "a", 1.0)]


def d_no(g, t):
    p = _p(t)
    d = 1 - p
    cx = cy = 21.6
    r = 6.4
    k = 4.0 - 0.9 * d
    sw = STROKE * (0.7 + 0.3 * p)                                # anneau et barre pulsent
    layers = outlined(g, [arrow_poly(0.85)], STROKE, 0.6)
    layers.append((cover(g, Circle(cx, cy, r)), "f", 1.0))
    layers.append((cover(g, Annulus(cx, cy, r, sw)), "a", 1.0))
    layers.append((cover(g, Stroke([(cx - k, cy - k), (cx + k, cy + k)], sw)), "a", 1.0))
    return layers


def dbl_arrow(L, hw, hl, sw, deg):
    pts = [(0, -L), (hw, -L + hl), (sw, -L + hl), (sw, L - hl), (hw, L - hl), (0, L),
           (-hw, L - hl), (-sw, L - hl), (-sw, -L + hl), (-hw, -L + hl)]
    return Poly(rot(pts, deg, 16, 16), [0.7, 0.5, 0.3, 0.3, 0.5, 0.7, 0.5, 0.3, 0.3, 0.5])


def _stretch(t):
    """Les pointes s'écartent du centre (0 -> 1,2 px) puis reviennent."""
    return 1.2 * (1 - _p(t))


def d_sizens(g, t):
    return glow(g, [dbl_arrow(11.5 - _stretch(t), 4.4, 5.8, 1.3, 0)], t)


def d_sizewe(g, t):
    return glow(g, [dbl_arrow(11.5 - _stretch(t), 4.4, 5.8, 1.3, 90)], t)


def d_sizenwse(g, t):
    return glow(g, [dbl_arrow(12.0 - _stretch(t), 4.4, 5.8, 1.3, -45)], t)


def d_sizenesw(g, t):
    return glow(g, [dbl_arrow(12.0 - _stretch(t), 4.4, 5.8, 1.3, 45)], t)


def d_sizeall(g, t):
    L = 11.8 - _stretch(t)
    return glow(g, [dbl_arrow(L, 4.2, 5.4, 1.3, 0), dbl_arrow(L, 4.2, 5.4, 1.3, 90)], t)


def d_uparrow(g, t):
    dy = 1.2 * (1 - _p(t))                                       # la flèche monte et descend doucement
    pts = [(16, 4.0 + dy), (20.9, 11.4 + dy), (17.6, 11.4 + dy), (17.6, 26.0 + dy), (14.4, 26.0 + dy),
           (14.4, 11.4 + dy), (11.1, 11.4 + dy)]
    return glow(g, [Poly(pts, [0.6, 0.9, 0.4, 0.8, 0.8, 0.4, 0.9])], t)


def _badge(g, cx, cy, r, p=1.0):
    return [(cover(g, Circle(cx, cy, r)), "f", 1.0), (cover(g, Annulus(cx, cy, r, STROKE * (0.7 + 0.3 * p))), "a", 1.0)]


def d_pin(g, t):
    """Location Select : flèche + épingle de carte dans un badge."""
    p = _p(t)
    cx, cy, r = 22.6, 21.4, 5.7
    o = -1.1 * (1 - p)                                           # l'épingle se soulève puis retombe
    pin = [Circle(cx, cy - 1.3 + o, 2.2),
           Poly([(cx - 1.95, cy - 0.2 + o), (cx + 1.95, cy - 0.2 + o), (cx, cy + 3.3 + o)], [0.3, 0.3, 0.3])]
    return (list(arrow_layers(g, 0.92, 1.0)) + _badge(g, cx, cy, r, p)
            + [(union(g, pin), "a", 1.0), (cover(g, Circle(cx, cy - 1.3 + o, 0.8)), "f", 1.0)])


def d_person(g, t):
    """Person Select : flèche + silhouette (tête + épaules) dans un badge."""
    p = _p(t)
    d = 1 - p
    cx, cy, r = 22.6, 21.4, 5.7
    body = cover(g, Circle(cx, cy + 4.0 + 0.5 * d, 3.3)) * cover(g, Circle(cx, cy, r - 0.8))
    return (list(arrow_layers(g, 0.92, 1.0)) + _badge(g, cx, cy, r, p)
            + [(cover(g, Circle(cx, cy - 1.9 - 0.7 * d, 1.55)), "a", 1.0), (body, "a", 1.0)])


HX = 1.8   # décalage horizontal de la main dans la grille


def hand_shapes():
    return [Stroke([(10.6 + HX, 5.8), (10.6 + HX, 17.5)], 3.6),     # index
            Stroke([(14.2 + HX, 11.6), (14.2 + HX, 18.5)], 3.6),    # majeur
            Stroke([(17.8 + HX, 12.6), (17.8 + HX, 18.5)], 3.6),    # annulaire
            Stroke([(21.3 + HX, 14.4), (21.3 + HX, 19.0)], 3.4),    # auriculaire
            RRect(8.8 + HX, 15.5, 14.2, 11.2, 4.2),                 # paume
            Stroke([(10.4 + HX, 23.0), (6.6 + HX, 18.6)], 3.4)]     # pouce


@lru_cache(maxsize=4)
def hand_static(g):
    fill = union(g, hand_shapes(), 0.0)
    seps = union(g, [Stroke([(12.4 + HX, 11.4), (12.4 + HX, 17.4)], 0.9),
                     Stroke([(16.0 + HX, 12.4), (16.0 + HX, 17.4)], 0.9),
                     Stroke([(19.6 + HX, 14.0), (19.6 + HX, 17.4)], 0.9)])
    return fill, seps


def d_hand(g, t):
    p = 0.5 - 0.5 * math.cos(2 * math.pi * t)       # 0 -> 1 -> 0 sur le cycle (1,2 s)
    s_t, op = STROKE * (0.88 + 0.24 * p), 0.72 + 0.28 * p
    fill, seps = hand_static(g)
    return [(union(g, hand_shapes(), s_t), "a", op), (fill, "f", 1.0), (seps, "a", op)]


# nom Windows, fichier, fonction, point actif (grille 32)
ROLES = [
    ("Arrow", "arrow", d_arrow, (4.0, 3.2)),
    ("Help", "help", d_help, (4.0, 3.2)),
    ("AppStarting", "appstarting", d_appstarting, (4.0, 3.2)),
    ("Wait", "wait", d_wait, (16.0, 16.0)),
    ("Crosshair", "crosshair", d_crosshair, (16.0, 16.0)),
    ("IBeam", "ibeam", d_ibeam, (16.0, 16.0)),
    ("NWPen", "nwpen", d_nwpen, (5.0, 27.0)),
    ("No", "no", d_no, (4.0, 3.2)),
    ("SizeNS", "sizens", d_sizens, (16.0, 16.0)),
    ("SizeWE", "sizewe", d_sizewe, (16.0, 16.0)),
    ("SizeNWSE", "sizenwse", d_sizenwse, (16.0, 16.0)),
    ("SizeNESW", "sizenesw", d_sizenesw, (16.0, 16.0)),
    ("SizeAll", "sizeall", d_sizeall, (16.0, 16.0)),
    ("UpArrow", "uparrow", d_uparrow, (16.0, 3.0)),
    ("Hand", "hand", d_hand, (12.4, 3.4)),
    ("Pin", "pin", d_pin, (4.0, 3.2)),          # Windows 10/11 : "Location Select"
    ("Person", "person", d_person, (4.0, 3.2)),  # Windows 10/11 : "Person Select"
]
ROLE = {r[0]: r for r in ROLES}
# ordre de la valeur de schéma Windows (HKCU\Control Panel\Cursors\Schemes)
SCHEME_ORDER = ["Arrow", "Help", "AppStarting", "Wait", "Crosshair", "IBeam", "NWPen", "No",
                "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand", "Pin", "Person"]
INF_TOKENS = dict(zip(SCHEME_ORDER, ["pointer", "help", "work", "busy", "cross", "text", "hand",
                                     "unavail", "vert", "horz", "dgn1", "dgn2", "move", "alternate", "link", "pin", "person"]))


def filename(role, static=False):
    if role in ANIMS:
        return ROLE[role][1] + ("_static.cur" if static else ".ani")
    return ROLE[role][1] + ".cur"


def is_animated(role, mode):
    """True si `role` est animé (.ani) dans ce mode d'installation."""
    animated = MODES[mode][1]
    return animated is None or role in animated


# ═══════════════════════════════════════════════════════════════════════════
#  COMPOSITION, OMBRE, RÉDUCTION
# ═══════════════════════════════════════════════════════════════════════════
def finish(g: Grid, layers, accents: dict):
    """Compose les couches, ajoute l'ombre, réduit (BOX) et colorie pour chaque accent."""
    Wf = np.zeros((g.px, g.px), np.float32)
    Wk = np.zeros_like(Wf)
    for mask, kind, op in layers:
        a = mask * op if op != 1.0 else mask
        if kind == "f":
            Wf = Wf * (1 - a) + a
            Wk = Wk * (1 - a)
        else:
            Wf = Wf * (1 - a)
            Wk = Wk * (1 - a) + a
    A = Wf + Wk
    ds = int(round(SHADOW_OFFSET * g.s))
    As = np.zeros_like(A)
    As[ds:, ds:] = A[:-ds, :-ds] * SHADOW_OPACITY
    Ao = A + As * (1 - A)

    def lo(x):
        return x.reshape(g.size, g.ss, g.size, g.ss).mean(axis=(1, 3))

    Wf_l, Wk_l, A_l = lo(Wf), lo(Wk), lo(Ao)
    F = hex_rgb(FILL)
    res = {}
    for name, hx in accents.items():
        C = F[None, None, :] * Wf_l[..., None] + hex_rgb(hx)[None, None, :] * Wk_l[..., None]
        rgb = C / np.maximum(A_l, 1e-6)[..., None]
        rgba = np.dstack([rgb, A_l[..., None]])
        rgba[A_l < 1 / 510.0] = 0
        res[name] = Image.fromarray(np.clip(rgba * 255 + 0.5, 0, 255).astype(np.uint8), "RGBA")
    return res


def render_role(role, accents):
    """-> {couleur: [ {taille: Image} pour chaque image de l'animation ]}"""
    n = ANIMS[role][0] if role in ANIMS else 1
    fn = ROLE[role][2]
    out = {c: [dict() for _ in range(n)] for c in accents}
    sizes = sorted(set(ANI_SIZES) | {32, 64}) if role in ANIMS else SIZES   # .ani : tailles ANI_SIZES (+ aperçu)
    for size in sizes:
        g = Grid(size, SUPERSAMPLE)
        for fi in range(n):
            imgs = finish(g, fn(g, fi / n), accents)
            for c, im in imgs.items():
                out[c][fi][size] = im
    return out


def render_static_fallback(role, accents):
    """Version fixe (.cur multi-tailles) d'un curseur animé -> {couleur: {taille: Image}}"""
    out = {c: {} for c in accents}
    for size in SIZES:
        g = Grid(size, SUPERSAMPLE)
        for c, im in finish(g, ROLE[role][2](g, STATIC_T[role]), accents).items():
            out[c][size] = im
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  ENCODEURS .CUR / .ANI (écrits à la main)
# ═══════════════════════════════════════════════════════════════════════════
def hotspot_px(hot, size):
    return (min(size - 1, max(0, int(round(hot[0] * size / 32.0)))),
            min(size - 1, max(0, int(round(hot[1] * size / 32.0)))))


def dib32(im: Image.Image) -> bytes:
    a = np.asarray(im.convert("RGBA"))
    h, w, _ = a.shape
    a = a[::-1]                                           # DIB = lignes de bas en haut
    bgra = a[:, :, [2, 1, 0, 3]].copy()
    bgra[a[:, :, 3] == 0] = 0
    row = ((w + 31) // 32) * 4
    mask = np.zeros((h, row), np.uint8)
    pk = np.packbits(a[:, :, 3] == 0, axis=1)
    mask[:, :pk.shape[1]] = pk
    hdr = struct.pack("<IiiHHIIiiII", 40, w, 2 * h, 1, 32, 0, 0, 0, 0, 0, 0)
    return hdr + bgra.tobytes() + mask.tobytes()


def encode_cur(imgs: dict, hot) -> bytes:
    sizes = sorted(imgs)
    off = 6 + 16 * len(sizes)
    entries, blobs = b"", b""
    for sz in sizes:
        blob = dib32(imgs[sz])
        hx, hy = hotspot_px(hot, sz)
        entries += struct.pack("<BBBBHHII", sz if sz < 256 else 0, sz if sz < 256 else 0, 0, 0, hx, hy, len(blob), off)
        off += len(blob)
        blobs += blob
    return struct.pack("<HHH", 0, 2, len(sizes)) + entries + blobs


def _chunk(tag: bytes, data: bytes) -> bytes:
    return tag + struct.pack("<I", len(data)) + data + (b"\0" if len(data) & 1 else b"")


def encode_ani(frames: list, jif: int, title: str, author: str) -> bytes:
    n = len(frames)
    anih = struct.pack("<9I", 36, n, n, 0, 0, 0, 1, jif, 0x3)        # AF_ICON | AF_SEQUENCE
    rate = struct.pack(f"<{n}I", *([jif] * n))
    seq = struct.pack(f"<{n}I", *range(n))
    info = b"INFO" + _chunk(b"INAM", title.encode("latin-1") + b"\0") + _chunk(b"IART", author.encode("latin-1") + b"\0")
    fram = b"fram" + b"".join(_chunk(b"icon", f) for f in frames)
    body = (b"ACON" + _chunk(b"LIST", info) + _chunk(b"anih", anih) + _chunk(b"rate", rate)
            + _chunk(b"seq ", seq) + _chunk(b"LIST", fram))
    return b"RIFF" + struct.pack("<I", len(body)) + body


def inf_text(folder: str, scheme: str, mode: str = "complet") -> str:
    suffix = "" if mode == "complet" else "-" + mode
    cur_dir = f"Cursors\\{PACK_NAME.replace(' ', '')}-{folder}{suffix}"
    fn = {r: filename(r, not is_animated(r, mode)) for r in SCHEME_ORDER}
    value = ",".join(f"%10%\\%CUR_DIR%\\%{INF_TOKENS[r]}%" for r in SCHEME_ORDER)
    L = ["; " + scheme + " - schema de pointeurs de souris (clic droit > Installer)",
         "[Version]", 'signature="$CHICAGO$"', "",
         "[DefaultInstall]", "CopyFiles = Scheme.Cur", "AddReg    = Scheme.Reg", "",
         "[DestinationDirs]", 'Scheme.Cur = 10,"%CUR_DIR%"', "",
         "[Scheme.Reg]", f'HKCU,"Control Panel\\Cursors\\Schemes","%SCHEME_NAME%",,"{value}"', "",
         "[Scheme.Cur]"] + [f'"{fn[r]}"' for r in SCHEME_ORDER] + ["", "[Strings]",
         f'CUR_DIR     = "{cur_dir}"', f'SCHEME_NAME = "{scheme}"']
    L += [f'{INF_TOKENS[r]:<11} = "{fn[r]}"' for r in SCHEME_ORDER]
    return "\r\n".join(L) + "\r\n"


# ═══════════════════════════════════════════════════════════════════════════
#  LECTURE / VÉRIFICATION DES FICHIERS
# ═══════════════════════════════════════════════════════════════════════════
def parse_cur(data: bytes):
    """-> liste de dicts {size, hx, hy, rgba(ndarray)} ; lève AssertionError si invalide."""
    rsv, typ, n = struct.unpack_from("<HHH", data, 0)
    assert rsv == 0 and typ == 2, "en-tête ICONDIR invalide (type != 2)"
    out = []
    for i in range(n):
        w, h, cc, r0, hx, hy, size, off = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        w, h = w or 256, h or 256
        assert off + size <= len(data), "image hors du fichier"
        bi = struct.unpack_from("<IiiHHIIiiII", data, off)
        assert bi[0] == 40 and bi[1] == w and bi[2] == 2 * h and bi[4] == 32 and bi[5] == 0, "BITMAPINFOHEADER inattendu"
        assert 0 <= hx < w and 0 <= hy < h, f"hotspot hors limites ({hx},{hy}) pour {w}px"
        px = np.frombuffer(data, np.uint8, w * h * 4, off + 40).reshape(h, w, 4)[::-1]
        mrow = ((w + 31) // 32) * 4
        assert 40 + w * h * 4 + mrow * h == size, "taille de bloc incohérente"
        out.append(dict(size=w, hx=hx, hy=hy, rgba=px[:, :, [2, 1, 0, 3]].copy()))
    return out


def parse_ani(data: bytes):
    assert data[:4] == b"RIFF" and data[8:12] == b"ACON", "pas un RIFF ACON"
    assert struct.unpack_from("<I", data, 4)[0] == len(data) - 8, "taille RIFF incohérente"
    pos, info = 12, {}
    frames = []
    while pos + 8 <= len(data):
        tag, sz = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        body = data[pos + 8:pos + 8 + sz]
        assert pos + 8 + sz <= len(data), "chunk hors du fichier"
        if tag == b"anih":
            info["anih"] = struct.unpack("<9I", body)
        elif tag == b"rate":
            info["rate"] = struct.unpack(f"<{sz // 4}I", body)
        elif tag == b"seq ":
            info["seq"] = struct.unpack(f"<{sz // 4}I", body)
        elif tag == b"LIST" and body[:4] == b"fram":
            p = 4
            while p + 8 <= len(body):
                assert body[p:p + 4] == b"icon", "chunk 'icon' attendu"
                s2 = struct.unpack_from("<I", body, p + 4)[0]
                frames.append(body[p + 8:p + 8 + s2])
                p += 8 + s2 + (s2 & 1)
        pos += 8 + sz + (sz & 1)
    a = info["anih"]
    assert a[0] == 36 and a[1] == len(frames), "anih : nombre d'images incohérent"
    assert len(info["rate"]) == a[2] == len(info["seq"]) and max(info["seq"]) < len(frames), "rate/seq incohérents"
    return info, [parse_cur(f) for f in frames]


def verify_folder(folder: Path, accent_name: str):
    ok = True
    for role, static in [(r, False) for r in SCHEME_ORDER] + [(r, True) for r in ANIMS]:
        p = folder / filename(role, static)
        try:
            data = p.read_bytes()
            if p.suffix == ".ani":
                info, fr = parse_ani(data)
                curs = [f for f in fr]
                jif = info["anih"][7]
                assert (len(fr), jif) == ANIMS[role], f"attendu {ANIMS[role]}, trouvé {(len(fr), jif)}"
            else:
                curs, fr = [parse_cur(data)], None
            for c in curs:
                want = sorted(ANI_SIZES if p.suffix == ".ani" else SIZES)
                assert [e["size"] for e in c] == want, "tailles " + str([e["size"] for e in c])
                for e in c:
                    a = e["rgba"][:, :, 3]
                    assert a.max() > 200 and a.min() == 0, "alpha dégénéré"
                    ys, xs = np.nonzero(a > 0)
                    s = e["size"]
                    assert xs.min() >= 1 and ys.min() >= 1 and xs.max() <= s - 2 and ys.max() <= s - 2, \
                        f"contenu collé au bord à {s}px"
                    hx, hy, k = e["hx"], e["hy"], max(2, s // 16)
                    assert a[max(0, hy - k):hy + k + 1, max(0, hx - k):hx + k + 1].max() > 128, \
                        f"hotspot ({hx},{hy}) loin du dessin à {s}px"
            seam = ""
            if fr:
                seq = [np.array(c[0]["rgba"], np.float32) for c in fr]      # 32 px
                d = [np.abs(seq[i + 1] - seq[i]).mean() for i in range(len(seq) - 1)]
                ds = np.abs(seq[0] - seq[-1]).mean()
                assert ds <= max(d) * 1.05, f"saut de boucle : {ds:.2f} > {max(d):.2f}"
                seam = f"  boucle OK (raccord {ds:.2f} ≤ pas max {max(d):.2f})"
            print(f"  ✓ {accent_name:7s} {p.name:16s} {len(data) / 1024:8.0f} Ko{seam}")
        except Exception as ex:                                       # noqa: BLE001
            ok = False
            print(f"  ✗ {accent_name:7s} {p.name:16s} {ex}")
    return ok


# ═══════════════════════════════════════════════════════════════════════════
#  APERÇU HTML
# ═══════════════════════════════════════════════════════════════════════════
def busy_background(w=640, h=360, seed=7):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.stack([128 + 100 * np.sin(xx / (17 + 9 * c) + yy / (23 - 3 * c)) for c in range(3)], -1)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    pal = [(0, 212, 255), (139, 92, 246), (242, 242, 242), (255, 59, 92), (11, 11, 15), (255, 200, 0), (30, 200, 90), (0, 0, 0)]
    for _ in range(260):
        c = pal[rng.integers(len(pal))]
        x, y = int(rng.integers(-20, w)), int(rng.integers(-20, h))
        s = int(rng.integers(6, 70))
        k = rng.integers(3)
        if k == 0:
            d.rectangle([x, y, x + s, y + s // 2], fill=c)
        elif k == 1:
            d.ellipse([x, y, x + s, y + s], outline=c, width=int(rng.integers(1, 5)))
        else:
            d.line([x, y, x + s * 2, y + int(rng.integers(-40, 40))], fill=c, width=int(rng.integers(1, 5)))
    return im


def _png_b64(im):
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True)
    return base64.b64encode(b.getvalue()).decode()


def write_preview(path: Path, results: dict, accents: dict, statics: dict | None = None):
    import json
    data = {}
    for color, per_role in results.items():
        data[color] = {}
        for role, frames in per_role.items():
            hot = ROLE[role][3]
            data[color][role] = dict(
                ms=(ANIMS[role][1] * 1000 / 60) if role in ANIMS else 0,
                hot={s: hotspot_px(hot, s) for s in (32, 64)},
                f={s: [_png_b64(fr[s]) for fr in frames] for s in (32, 64)})
            if statics and role in statics:      # image de repos utilisée dans les modes Sobre / Eco
                data[color][role]["s"] = {s: _png_b64(statics[role][color][s]) for s in (32, 64)}
    bg = io.BytesIO()
    busy_background().save(bg, "JPEG", quality=72)
    meta = [(r[0], filename(r[0]), r[0] in ANIMS) for r in ROLES]
    html = PREVIEW_TEMPLATE.replace("/*DATA*/", json.dumps(data, separators=(",", ":"))) \
        .replace("/*META*/", json.dumps(meta)) \
        .replace("/*COLORS*/", json.dumps(accents)) \
        .replace("/*BUSY*/", base64.b64encode(bg.getvalue()).decode())
    path.write_text(html, encoding="utf-8")


PREVIEW_TEMPLATE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Obsidian Duo — aperçu des curseurs</title>
<style>
:root{--bg:#15151b;--fg:#e9e9f0;--mut:#8b8b99;--acc:#00D4FF}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,"Segoe UI",sans-serif}
header{position:sticky;top:0;z-index:5;background:#15151bee;backdrop-filter:blur(6px);padding:16px 28px;border-bottom:1px solid #2a2a34;display:flex;flex-wrap:wrap;gap:18px;align-items:center}
h1{font-size:18px;margin:0 8px 0 0;font-weight:650}h1 span{color:var(--acc)}
.grp{display:flex;gap:6px;align-items:center;color:var(--mut)}
button{font:inherit;color:var(--fg);background:#22222c;border:1px solid #34343f;border-radius:8px;padding:6px 12px;cursor:pointer}
button.on{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc) inset}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:-1px}
main{padding:18px 28px 60px;max-width:1100px;margin:auto}
.row{display:grid;grid-template-columns:170px repeat(3,1fr);gap:10px;margin-bottom:10px;align-items:stretch}
.lab{display:flex;flex-direction:column;justify-content:center}.lab b{font-weight:600}.lab small{color:var(--mut)}
.badge{font-size:11px;color:var(--acc);border:1px solid var(--acc);border-radius:99px;padding:0 7px;margin-left:6px}
.tile{position:relative;height:104px;border-radius:12px;display:flex;align-items:center;justify-content:center;overflow:hidden;border:1px solid #2a2a34}
.light{background:#fff}.dark{background:#000}.busy{background-size:auto 360px}
.tile img{image-rendering:auto;position:relative}
.hs{position:absolute;width:5px;height:5px;margin:-2px 0 0 -2px;border-radius:50%;background:#f0f;box-shadow:0 0 0 1px #fff;display:none}
.showhs .hs{display:block}
.head{display:grid;grid-template-columns:170px repeat(3,1fr);gap:10px;color:var(--mut);margin:6px 0 8px}
p.n{color:var(--mut);margin:14px 0 0}
</style></head><body>
<header><h1>Obsidian <span>Duo</span></h1>
<div class="grp" id="colors">Couleur&nbsp;</div>
<div class="grp" id="modes">Mode&nbsp;<button data-m="complet" class="on" title="17 curseurs animés">Complet</button><button data-m="sobre" title="fixes, sauf Wait et AppStarting animés">Sobre</button><button data-m="eco" title="17 curseurs fixes">Eco</button></div>
<div class="grp" id="zoom">Taille&nbsp;<button data-z="32" class="on">32 px (100 %)</button><button data-z="64">64 px (200 %)</button></div>
<label class="grp"><input type="checkbox" id="hs"> points actifs</label></header>
<main><div class="head"><div></div><div>Fond clair</div><div>Fond sombre</div><div>Fond très chargé</div></div>
<div id="rows"></div>
<p class="n">Survolez une tuile pour essayer le curseur (image fixe, 32 px). Le bouton « Mode » choisit quels curseurs jouent leur animation : tous (Complet), seulement Wait et AppStarting (Sobre), aucun (Eco).
Les images ci-dessus sont les vraies images des fichiers .cur/.ani, rendues par le navigateur.</p></main>
<script>
const DATA=/*DATA*/,META=/*META*/,COLORS=/*COLORS*/,BUSY="data:image/jpeg;base64,/*BUSY*/";
const P="data:image/png;base64,";let color=Object.keys(COLORS)[0],zoom=32,mode="complet";
const MODES={complet:null,sobre:["Wait","AppStarting"],eco:[]};
const isAnim=(role,d)=>d.ms>0&&(MODES[mode]===null||MODES[mode].includes(role));
const still=(d,z)=>d.s?d.s[z]:d.f[z][0];
const rows=document.getElementById("rows"),badges={};
document.documentElement.style.setProperty("--busy","url("+BUSY+")");
META.forEach(([role,file,anim],i)=>{const r=document.createElement("div");r.className="row";
 r.innerHTML=`<div class="lab"><b>${role}${anim?'<span class="badge">animé</span>':''}</b><small>${file}</small></div>`;
 badges[role]=r.querySelector(".badge");
 ["light","dark","busy"].forEach(k=>{const t=document.createElement("div");t.className="tile "+k;
  if(k==="busy"){t.style.backgroundImage="var(--busy)";t.style.backgroundPosition=(i*53)%100+"% "+(i*37)%100+"%";}
  const img=document.createElement("img"),h=document.createElement("i");h.className="hs";img.alt=role;
  t.append(img,h);t._i=img;t._h=h;t._role=role;r.append(t);});
 rows.append(r);});
const tiles=[...document.querySelectorAll(".tile")];
function place(t,d){const hp=d.hot[zoom];t._h.style.left=(t._i.offsetLeft+hp[0])+"px";t._h.style.top=(t._i.offsetTop+hp[1])+"px";}
function paint(){tiles.forEach(t=>{const d=DATA[color][t._role];t._i.width=t._i.height=zoom;t._k=-1;
  t._i.src=P+(isAnim(t._role,d)?d.f[zoom][0]:still(d,zoom));place(t,d);
  t.style.cursor="url("+P+still(d,32)+") "+d.hot[32][0]+" "+d.hot[32][1]+", auto";});
 Object.entries(badges).forEach(([role,b])=>{if(b)b.style.display=isAnim(role,DATA[color][role])?"":"none";});
 requestAnimationFrame(()=>tiles.forEach(t=>place(t,DATA[color][t._role])));}
const cb=document.getElementById("colors");
Object.entries(COLORS).forEach(([k,v],i)=>{const b=document.createElement("button");b.innerHTML=`<span class="dot" style="background:${v}"></span>${k}`;
 if(!i)b.classList.add("on");b.onclick=()=>{color=k;document.documentElement.style.setProperty("--acc",v);[...cb.querySelectorAll("button")].forEach(x=>x.classList.toggle("on",x===b));paint();};cb.append(b);});
document.documentElement.style.setProperty("--acc",COLORS[color]);
document.querySelectorAll("#zoom button").forEach(b=>b.onclick=()=>{zoom=+b.dataset.z;document.querySelectorAll("#zoom button").forEach(x=>x.classList.toggle("on",x===b));paint();});
document.querySelectorAll("#modes button").forEach(b=>b.onclick=()=>{mode=b.dataset.m;document.querySelectorAll("#modes button").forEach(x=>x.classList.toggle("on",x===b));paint();});
document.getElementById("hs").onchange=e=>document.body.classList.toggle("showhs",e.target.checked);
function loop(ts){tiles.forEach(t=>{const d=DATA[color][t._role];if(!isAnim(t._role,d))return;const n=d.f[zoom].length,k=Math.floor(ts/d.ms)%n;
 if(t._k!==k){t._i.src=P+d.f[zoom][k];t._k=k;}});requestAnimationFrame(loop);}
paint();requestAnimationFrame(loop);
</script></body></html>
"""


# ═══════════════════════════════════════════════════════════════════════════
#  PROGRAMME PRINCIPAL
# ═══════════════════════════════════════════════════════════════════════════
def main():
    global STROKE
    ap = argparse.ArgumentParser(description="Génère le pack de curseurs Obsidian Duo.")
    ap.add_argument("--accent", help="couleur d'accent personnalisée, ex. #FF8800 (nécessite --name)")
    ap.add_argument("--name", help="nom du dossier / de la variante personnalisée")
    ap.add_argument("--only", help="ne générer que cette variante (rouge, cyan, violet, blanc)")
    ap.add_argument("--stroke", type=float, help=f"épaisseur du contour à 32 px (défaut {STROKE})")
    ap.add_argument("--ss", type=int, help=f"supersampling (défaut {SUPERSAMPLE})")
    ap.add_argument("--verify", action="store_true", help="vérifie les fichiers existants sans régénérer")
    ap.add_argument("--no-preview", action="store_true")
    a = ap.parse_args()
    if a.stroke:
        STROKE = a.stroke
    if a.ss:
        globals()["SUPERSAMPLE"] = a.ss
    if a.accent:
        if not a.name:
            ap.error("--accent demande --name")
        variants = {a.name: a.accent}
    else:
        variants = {k: v for k, v in VARIANTS.items() if not a.only or k == a.only}

    if a.verify:
        ok = all(verify_folder(OUT / k, k) for k in variants if (OUT / k).is_dir())
        sys.exit(0 if ok else 1)

    t0 = time.time()
    results = {c: {} for c in variants}
    statics = {}
    for role, *_ in ROLES:
        res = render_role(role, variants)
        if role in ANIMS:
            statics[role] = render_static_fallback(role, variants)
        for c in variants:
            results[c][role] = res[c]
        print(f"  {role:12s} rendu ({time.time() - t0:5.1f} s)", flush=True)
    for c in variants:
        d = OUT / c
        d.mkdir(parents=True, exist_ok=True)
        scheme = f"{PACK_NAME} {c.capitalize()}"
        for role, _, _, hot in ROLES:
            frames = results[c][role]
            if role in ANIMS:
                curs = [encode_cur({s: fr[s] for s in ANI_SIZES}, hot) for fr in frames]
                (d / filename(role)).write_bytes(encode_ani(curs, ANIMS[role][1], f"{scheme} - {role}", PACK_NAME))
                (d / filename(role, True)).write_bytes(encode_cur(statics[role][c], hot))
            else:
                (d / filename(role)).write_bytes(encode_cur(frames[0], hot))
        for mode, (label, _) in MODES.items():
            name = "install.inf" if mode == "complet" else f"install-{mode}.inf"
            (d / name).write_bytes(inf_text(c, scheme + label, mode).encode("ascii"))
    if not a.no_preview:
        DOCS.mkdir(exist_ok=True)
        write_preview(DOCS / "preview.html", results, variants, statics)
    print(f"Terminé en {time.time() - t0:.0f} s — dossiers : {', '.join(variants)}")
    print("Vérification des fichiers :")
    ok = all(verify_folder(OUT / c, c) for c in variants)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
