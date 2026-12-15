"""Cámara de la imagen de 'Campañas' a partir del pedestal (caja) y sus dos puntos de fuga."""
import json
import cv2
import numpy as np

W, H = 1670, 941
img = np.array([(227, 627), (720, 628), (720, 853), (227, 828), (853, 613), (853, 783)], float)
best = None
for f in range(1000, 2201, 20):
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]])
    for d in np.arange(0.3, 1.21, 0.02):
        for h in np.arange(0.3, 0.8, 0.01):
            obj = np.array([(0, 0, 0), (1, 0, 0), (1, 0, -h), (0, 0, -h), (1, d, 0), (1, d, -h)], float)
            ok, rv, tv = cv2.solvePnP(obj, img, K, None, flags=cv2.SOLVEPNP_SQPNP)
            if not ok or tv[2] <= 0:
                continue
            pr, _ = cv2.projectPoints(obj, rv, tv, K, None)
            e = np.abs(pr.reshape(-1, 2) - img).mean()
            if best is None or e < best[0]:
                best = (e, f, d, h, rv, tv)
e, f, d, h, rv, tv = best
print("error px", round(e, 2), "f", f, "fondo", round(d, 2), "alto", round(h, 2), "t", tv.ravel().round(3))
json.dump({"f": f, "W": W, "H": H, "fondo": d, "alto": h, "R": cv2.Rodrigues(rv)[0].tolist(), "t": tv.ravel().tolist()}, open("cam.json", "w"), indent=1)
