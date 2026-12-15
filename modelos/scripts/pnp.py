"""Pose de los tres cubos de la referencia (marco, varillas, cubo central) a partir de puntos marcados a mano."""
import json
import cv2
import numpy as np

W, H = 969, 1024
# Marco exterior: puntas de la silueta y la punta frontal (cubo de arista 1 en coordenadas propias)
outer = {"F": ((1, 1, 1), (645, 508)), "Top": ((-1, 1, 1), (505, 18)), "LL": ((1, -1, 1), (62, 828)), "LR": ((1, 1, -1), (952, 768)),
         "Left": ((-1, -1, 1), (30, 350)), "Right": ((-1, 1, -1), (852, 380)), "Bottom": ((1, -1, -1), (440, 1003))}
inner = {"T": ((1, 1, 1), (392, 248)), "L": ((-1, 1, 1), (203, 545)), "R": ((1, -1, 1), (723, 425)), "F": ((-1, -1, 1), (558, 727)),
         "LL": ((-1, 1, -1), (197, 695)), "B": ((-1, -1, -1), (487, 860))}
small = {"N": ((1, 1, 1), (440, 500)), "A": ((-1, 1, 1), (350, 500)), "Bc": ((1, 1, -1), (500, 410)), "AB": ((-1, 1, -1), (412, 402)),
         "C": ((1, -1, -1), (565, 505))}


def solve(pts, f, flip):
    obj = np.array([p for p, _ in pts.values()], float) * 0.5
    if flip:
        obj[:, 2] *= -1
    img = np.array([q for _, q in pts.values()], float)
    K = np.array([[f, 0, CX], [0, f, CY], [0, 0, 1]])
    ok, rv, tv = cv2.solvePnP(obj, img, K, None, flags=cv2.SOLVEPNP_SQPNP)
    if not ok or tv[2] <= 0:
        return 1e9, None, None
    ok, rv, tv = cv2.solvePnP(obj, img, K, None, rv, tv, True, cv2.SOLVEPNP_ITERATIVE)
    proj, _ = cv2.projectPoints(obj, rv, tv, K, None)
    err = np.sqrt(((proj.reshape(-1, 2) - img) ** 2).sum(1)).mean()
    return err, rv, tv


best = None
CX, CY = W / 2, H / 2
for f in range(500, 6001, 50):
    for flip in (0, 1):
        e, rv, tv = solve(outer, f, flip)
        if tv is not None and (best is None or e < best[0]):
            best = (e, f, flip, rv, tv)
print('sin desplazar centro', round(best[0], 1), best[1])
f0 = best[1]
best = None
for cx in range(int(W / 2) - 150, int(W / 2) + 151, 25):
    for cy in range(int(H / 2) - 150, int(H / 2) + 151, 25):
        CX, CY = cx, cy
        for f in range(max(500, f0 - 600), f0 + 601, 50):
            for flip in (0, 1):
                e, rv, tv = solve(outer, f, flip)
                if tv is not None and (best is None or e < best[0]):
                    best = (e, f, flip, rv, tv, cx, cy)
e, f, flip, rv, tv, CX, CY = best
print('centro optico', CX, CY)
print("marco: error px", round(e, 1), "f", f, "espejo", flip, "t", tv.ravel().round(3))
res = {"f": f, "W": W, "H": H, "cx": CX, "cy": CY, "outer": {"flip": flip, "R": cv2.Rodrigues(rv)[0].tolist(), "t": tv.ravel().tolist()}}
for name, pts in (("inner", inner), ("small", small)):
    cands = [(solve(pts, f, fl), fl) for fl in (0, 1)]
    cands = [x for x in cands if x[0][1] is not None]
    (e2, rv2, tv2), fl = min(cands, key=lambda x: x[0][0])
    print(name, "error px", round(e2, 1), "espejo", fl, "t", tv2.ravel().round(3))
    res[name] = {"flip": fl, "R": cv2.Rodrigues(rv2)[0].tolist(), "t": tv2.ravel().tolist()}
json.dump(res, open("pose.json", "w"), indent=1)
