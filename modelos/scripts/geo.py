"""Geometría exacta de la computadora y los cristales a partir de las esquinas marcadas en la imagen de referencia.

Cada pieza plana se ajusta como rectángulo (para sacar la orientación del plano) y luego sus 4 esquinas se
proyectan de regreso sobre ese plano, así el render con la misma cámara cae exactamente sobre la imagen.
"""
import json
import cv2
import numpy as np

W, H = 1024, 730
CY = 518.0   # horizonte (punto de fuga de los bordes horizontales del monitor)
CX = W / 2
Q = {  # TL, TR, BR, BL en pixeles de la imagen
    "monitor": [(22, 18), (700, 228), (703, 566), (25, 602)],
    "contenido": [(70, 50), (695, 236), (697, 555), (72, 575)],
    "panelA": [(268, 48), (885, 212), (885, 500), (268, 598)],
    "panelB": [(542, 265), (960, 347), (960, 600), (542, 667)],
    "panelC": [(580, 430), (1002, 477), (1002, 637), (580, 662)],
    "mini1": [(584, 467), (735, 480), (735, 625), (585, 632)],
    "mini2": [(757, 482), (887, 495), (887, 620), (758, 624)],
    "mini3": [(905, 496), (990, 504), (990, 614), (906, 617)],
}
MON_W = 0.70   # ancho real del monitor (m)
# Profundidad de cada cristal frente al monitor, medida en su centro (m)
DEPTH = {"panelA": 0.18, "panelB": 0.34, "panelC": 0.46}


def rect_pose(img, f, aspect):
    obj = np.array([(0, 0, 0), (aspect, 0, 0), (aspect, 1, 0), (0, 1, 0)], float)
    K = np.array([[f, 0, CX], [0, f, CY], [0, 0, 1]])
    ok, rv, tv = cv2.solvePnP(obj, np.array(img, float), K, None, flags=cv2.SOLVEPNP_IPPE)
    pr, _ = cv2.projectPoints(obj, rv, tv, K, None)
    return np.abs(pr.reshape(-1, 2) - np.array(img)).mean(), cv2.Rodrigues(rv)[0], tv.ravel()


def best_rect(img, f):
    best = None
    for a in np.arange(0.4, 4.0, 0.02):
        e, R, t = rect_pose(img, f, a)
        if t[2] > 0 and (best is None or e < best[0]):
            best = (e, a, R, t)
    return best


# Focal: la que mejor explica el monitor y los tres cristales como rectángulos
scores = []
for f in range(500, 3001, 50):
    s = sum(best_rect(Q[k], f)[0] for k in ("monitor", "panelA", "panelB", "panelC"))
    scores.append((s, f))
s, F = min(scores)
print("focal", F, "error medio px", round(s / 4, 2))
K = np.array([[F, 0, CX], [0, F, CY], [0, 0, 1]])
Ki = np.linalg.inv(K)


def plane_of(name, scale_to=None):
    e, a, R, t = best_rect(Q[name], F)
    n = R[:, 2]
    return n, t, a, e


def backproject(img, n, p0):
    out = []
    for u, v in img:
        d = Ki @ np.array([u, v, 1.0])
        out.append(d * (n @ p0) / (n @ d))
    return np.array(out)


res = {"f": F, "W": W, "H": H, "cx": CX, "cy": CY, "quads": {}}
# Monitor: escala real por su ancho
n, t, a, e = plane_of("monitor")
pts = backproject(Q["monitor"], n, t)
s = MON_W / np.linalg.norm(pts[1] - pts[0])
mon = pts * s
res["quads"]["monitor"] = mon.tolist()
mon_c = mon.mean(0)
print("monitor", "aspecto", round(a, 2), "error", round(e, 1), "centro", mon_c.round(3), "alto", round(np.linalg.norm(mon[3] - mon[0]), 3))
p0 = mon[0]
res["quads"]["contenido"] = (backproject(Q["contenido"], n, p0) - n * 0.0015 * np.sign(n @ np.array([0, 0, 1])) ).tolist()
for k in ("panelA", "panelB", "panelC"):
    n2, t2, a2, e2 = plane_of(k)
    pts = backproject(Q[k], n2, t2)
    c = pts.mean(0)
    target = mon_c[2] - DEPTH[k]          # profundidad deseada del centro
    pts = pts * (target / c[2])
    res["quads"][k] = pts.tolist()
    print(k, "aspecto", round(a2, 2), "error", round(e2, 1), "centro", pts.mean(0).round(3))
    if k == "panelC":
        nC, pC = n2, pts[0]
for i in (1, 2, 3):
    pts = backproject(Q[f"mini{i}"], nC, pC)
    toward = -np.sign(nC @ pts.mean(0)) * nC
    res["quads"][f"mini{i}"] = (pts + toward * 0.004).tolist()
json.dump(res, open("geo.json", "w"), indent=1)
