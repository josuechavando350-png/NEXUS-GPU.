"""Recorrido en circuito por el estudio: claves de cámara y su interpolación.

Cada clave es una toma: posición del ojo, punto al que mira y el campo visual de un cuadro de referencia (ancho, alto,
focal y centro óptico en pixeles). Las tomas "héroe" son exactamente las cámaras de las imágenes de referencia.
Para cualquier formato de salida se usa el campo visual que contiene completo ese cuadro de referencia.
"""
import math

from mathutils import Vector

REF169 = (1920, 1080)


def key(eye, target, hfov=None, ref=None, name=None, focus=None, stop=False):
    """hfov en grados para un cuadro de 16:9; ref = (f, W, H, cx, cy) para las tomas héroe."""
    if ref is None:
        W, H = REF169
        f = (W / 2) / math.tan(math.radians(hfov) / 2)
        ref = (f, W, H, W / 2, H / 2)
    return dict(eye=Vector(eye), target=Vector(target), ref=ref, name=name, focus=focus, stop=stop)


def hero_key(cam, name, dist, stop=True):
    fwd = cam["rot"] @ Vector((0, 0, -1))   # se conserva la inclinación; el giro sobre el eje de la vista se descarta
    k = key(cam["loc"], cam["loc"] + fwd.normalized() * dist, ref=(cam["f"], cam["W"], cam["H"], cam["cx"], cam["cy"]), name=name, focus=dist, stop=stop)
    k["hero"] = True
    return k


def claves(CAMS):
    """El circuito: inicio -> chatbots -> páginas web -> experiencias 3D -> campañas -> regreso al inicio."""
    K = []
    # entrada: la cámara llega desde arriba y desciende hasta el muro del logo
    K.append(key((0.0, -2.6, 3.75), (0.0, -15.6, 0.9), 74, name="entrada", focus=10.0, stop=True))
    K.append(key((0.0, -6.4, 2.9), (0.0, -15.6, 1.2), 64, focus=8.0))
    K.append(hero_key(CAMS["inicio"], "inicio", 6.0))
    K[-1].update(vth=0.36, hx=0.14, vy=0.17)
    K.append(key((0.0, -10.8, 1.76), (0.0, -15.6, 1.84), 62, name="inicio_cerca"))
    K.append(key((-0.6, -10.4, 1.72), (2.6, -14.0, 1.70), 70))
    K.append(key((-0.9, -10.0, 1.68), (4.2, -6.5, 1.66), 70))
    K.append(key((-0.4, -9.8, 1.64), (0.6, 0.0, 1.70), 64, name="chatbots"))
    K.append(key((-1.1, -6.4, 1.95), (0.25, -1.95, 2.05), 46, name="busto", focus=4.6, stop=True))
    K[-1].update(hx=0.05, vy=0.05)
    K.append(key((1.6, -5.6, 1.75), (6.0, 1.5, 1.45), 58))
    K.append(key((5.8, -1.2, 1.6), (5.6, 12.0, 1.10), 66, name="web_pasillo"))
    K.append(hero_key(CAMS["web"], "web", 1.9))
    K.append(key((6.7, 3.0, 1.5), (7.0, 12.0, 1.4), 64))
    K.append(key((7.2, 9.5, 1.6), (7.6, 18.0, 1.5), 64))
    K.append(key((7.6, 14.6, 1.62), (11.2, 21.0, 1.55), 68))
    K.append(key((10.0, 18.4, 1.62), (10.6, 27.0, 1.55), 66))
    K.append(key((10.4, 24.0, 1.62), (10.0, 31.0, 1.55), 66))
    K.append(key((10.6, 29.4, 1.62), (5.6, 30.8, 1.50), 70))
    K.append(key((7.25, 33.0, 1.64), (7.0, 26.0, 1.32), 60, name="experiencias_sala"))
    K.append(hero_key(CAMS["experiencias"], "experiencias", 4.5))
    K[-1].update(hx=0.18, vy=0.17, vth=0.36)
    K.append(key((3.0, 31.6, 1.62), (-2.0, 29.6, 1.45), 64))
    K.append(key((-4.0, 33.0, 1.6), (-6.2, 26.0, 1.30), 62, name="campanas_sala"))
    K.append(hero_key(CAMS["campanas"], "campanas", 4.6))
    K[-1].update(hx=0.26, vy=0.14)
    K.append(key((-9.6, 30.4, 1.62), (-10.4, 22.0, 1.55), 66))
    K.append(key((-10.4, 24.0, 1.62), (-10.2, 15.0, 1.55), 66))
    K.append(key((-10.0, 18.4, 1.62), (-7.0, 11.0, 1.55), 68))
    K.append(key((-7.4, 14.2, 1.62), (-6.6, 5.0, 1.55), 66))
    K.append(key((-6.8, 7.0, 1.62), (-6.0, -2.0, 1.55), 66))
    K.append(key((-6.0, 1.0, 1.64), (-3.4, -7.0, 1.62), 68))
    K.append(key((-2.6, -6.4, 1.70), (0.0, -15.6, 1.82), 64))
    K.append(key((0.0, -9.2, 1.78), (0.0, -15.6, 1.82), 72, name="final", stop=True))
    K[-1].update(vth=0.38, hx=0.15, vy=0.13)
    return K


def tangents(K, out_aspect):
    """Media tangente vertical y desplazamiento del centro de la vista (dx, dy, en tangentes) de cada clave.

    En las paradas, "hx" (escritorio) y "vy" (celular) recorren la pieza hacia la derecha o hacia arriba, en fracción
    del cuadro, para dejar libre el lugar del texto. Es un descentrado de lente: la pieza se ve con la misma perspectiva.
    """
    res = []
    for k in K:
        f, W, H, cx, cy = k["ref"]
        th, tv = (W / 2) / f, (H / 2) / f
        tv_out = max(tv, th / out_aspect)       # contiene completo el cuadro de referencia
        if out_aspect < 1 and k.get("vth"):
            tv_out = k["vth"] / out_aspect         # encuadre propio para celular (media tangente horizontal)
        elif out_aspect < 1 and not (k.get("hero") or k["name"]):
            tv_out = math.sqrt(tv_out * tv)      # en vertical, a medio camino entre contener y llenar: sin gran angular exagerado
        dy = (cy - H / 2) / f if out_aspect >= 1 else 0.0   # centro óptico bajo -> desplazar hacia arriba (en vertical, centrado)
        dx = 0.0
        if out_aspect >= 1:
            dx = -k.get("hx", 0.0) * 2 * tv_out * out_aspect
        else:
            dy -= k.get("vy", 0.0) * 2 * tv_out
        res.append((tv_out, dy, dx))
    return res


def _cr(p0, p1, p2, p3, t, t0, t1, t2, t3):
    """Catmull-Rom con parámetros no uniformes (Barry-Goldman)."""
    def lerp(a, b, ta, tb):
        return a if tb == ta else a * ((tb - t) / (tb - ta)) + b * ((t - ta) / (tb - ta))
    a1, a2, a3 = lerp(p0, p1, t0, t1), lerp(p1, p2, t1, t2), lerp(p2, p3, t2, t3)
    b1, b2 = lerp(a1, a2, t0, t2), lerp(a2, a3, t1, t3)
    return lerp(b1, b2, t1, t2)


def muestrear(K, out_aspect, n_frames, ang_weight=1.6):
    """Divide el recorrido en n_frames con avance parejo: metros caminados + giro de la vista (rad * ang_weight)."""
    tg = tangents(K, out_aspect)
    dirs = [(k["target"] - k["eye"]).normalized() for k in K]
    cost = [0.0]
    for i in range(1, len(K)):
        d = (K[i]["eye"] - K[i - 1]["eye"]).length
        a = math.acos(max(-1.0, min(1.0, dirs[i].dot(dirs[i - 1]))))
        z = abs(math.log(tg[i][0] / tg[i - 1][0]))
        cost.append(cost[-1] + d + a * ang_weight + z * 1.2 + 1e-3)
    total = cost[-1]
    frames = []
    for j in range(n_frames):
        s = total * j / (n_frames - 1)
        i = max(1, min(len(K) - 1, next((i for i in range(1, len(K)) if cost[i] >= s), len(K) - 1)))
        i0, i1 = i - 1, i
        im, ip = max(0, i0 - 1), min(len(K) - 1, i1 + 1)
        t0 = cost[im] - (1.0 if im == i0 else 0.0)
        t3 = cost[ip] + (1.0 if ip == i1 else 0.0)

        def C(get):
            return _cr(get(im), get(i0), get(i1), get(ip), s, t0, cost[i0], cost[i1], t3)
        eye = C(lambda q: K[q]["eye"])
        tgt_dir = C(lambda q: dirs[q]).normalized()
        u = (s - cost[i0]) / max(1e-6, cost[i1] - cost[i0])
        u = u * u * (3 - 2 * u)
        tv = math.exp(math.log(tg[i0][0]) * (1 - u) + math.log(tg[i1][0]) * u)
        dy = tg[i0][1] * (1 - u) + tg[i1][1] * u
        dx = tg[i0][2] * (1 - u) + tg[i1][2] * u
        fk = [K[q]["focus"] for q in (i0, i1)]
        focus = None if fk[0] is None and fk[1] is None else ((fk[0] or fk[1]) * (1 - u) + (fk[1] or fk[0]) * u)
        frames.append(dict(eye=eye, dir=tgt_dir, tv=tv, dy=dy, dx=dx, focus=focus, s=s / total))
    marks = {k["name"]: cost[i] / total for i, k in enumerate(K) if k["name"]}
    return frames, marks


def _costs(K, out_aspect, ang_weight):
    tg = tangents(K, out_aspect)
    dirs = [(k["target"] - k["eye"]).normalized() for k in K]
    cost = [0.0]
    for i in range(1, len(K)):
        d = (K[i]["eye"] - K[i - 1]["eye"]).length
        a = math.acos(max(-1.0, min(1.0, dirs[i].dot(dirs[i - 1]))))
        z = abs(math.log(tg[i][0] / tg[i - 1][0]))
        cost.append(cost[-1] + d + a * ang_weight + z * 1.2 + 1e-3)
    return tg, dirs, cost


def _frame_at(K, tg, dirs, cost, s):
    i = max(1, min(len(K) - 1, next((i for i in range(1, len(K)) if cost[i] >= s - 1e-9), len(K) - 1)))
    i0, i1 = i - 1, i
    im, ip = max(0, i0 - 1), min(len(K) - 1, i1 + 1)
    t0 = cost[im] - (1.0 if im == i0 else 0.0)
    t3 = cost[ip] + (1.0 if ip == i1 else 0.0)

    def C(get):
        return _cr(get(im), get(i0), get(i1), get(ip), s, t0, cost[i0], cost[i1], t3)
    eye = C(lambda q: K[q]["eye"])
    d = C(lambda q: dirs[q]).normalized()
    u = (s - cost[i0]) / max(1e-6, cost[i1] - cost[i0])
    u = u * u * (3 - 2 * u)
    tv = math.exp(math.log(tg[i0][0]) * (1 - u) + math.log(tg[i1][0]) * u)
    dy = tg[i0][1] * (1 - u) + tg[i1][1] * u
    dx = tg[i0][2] * (1 - u) + tg[i1][2] * u
    fk = [K[q]["focus"] for q in (i0, i1)]
    focus = None if fk[0] is None and fk[1] is None else ((fk[0] or fk[1]) * (1 - u) + (fk[1] or fk[0]) * u)
    return dict(eye=eye, dir=d, tv=tv, dy=dy, dx=dx, focus=focus)


def segmentos(K, out_aspect, step=0.11, ang_weight=3.4, min_frames=70, max_frames=240):
    """Tramos entre paradas: cada tramo arranca y termina quieto (aceleración suave) en una toma héroe."""
    tg, dirs, cost = _costs(K, out_aspect, ang_weight)
    stops = [i for i, k in enumerate(K) if k["stop"]]
    segs = []
    for a, b in zip(stops, stops[1:]):
        c0, c1 = cost[a], cost[b]
        n = min(max_frames, max(min_frames, round((c1 - c0) / step)))
        frames = []
        for j in range(n + 1):
            t = j / n
            e = t * t * t * (t * (6 * t - 15) + 10)   # arranque y llegada suaves
            frames.append(_frame_at(K, tg, dirs, cost, c0 + (c1 - c0) * e))
        segs.append(dict(desde=K[a]["name"], hasta=K[b]["name"], frames=frames))
    return segs
