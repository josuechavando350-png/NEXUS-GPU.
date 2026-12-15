"""Texturas de la computadora sacadas de la imagen de referencia: pantalla limpia (sin las líneas de los cristales),
la interfaz del cristal grande y las tres miniaturas."""
import json
import cv2
import numpy as np

REF = "/home/claude/nexus-gpu._/jobs/inputs/computadora.png"
G = json.load(open("geo.json"))
Qimg = __import__("geo_q").Q
ref = cv2.imread(REF)


def size_of(name, long=1600):
    p = np.array(G["quads"][name])
    w = (np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[3])) / 2
    h = (np.linalg.norm(p[3] - p[0]) + np.linalg.norm(p[2] - p[1])) / 2
    return (long, int(round(long * h / w))) if w >= h else (int(round(long * w / h)), long)


def warp(img, name, size, interp=cv2.INTER_CUBIC):
    W, H = size
    src = np.array(Qimg[name], np.float32)
    dst = np.array([(0, 0), (W, 0), (W, H), (0, H)], np.float32)
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, M, (W, H), flags=interp, borderMode=cv2.BORDER_REPLICATE)


# Máscara de todo lo que no es la foto de la pantalla (bordes de cristales, interfaz y miniaturas)
mask = np.zeros(ref.shape[:2], np.uint8)
L = lambda a, b, t=7: cv2.line(mask, a, b, 255, t, cv2.LINE_AA)
L((268, 40), (268, 610)); L((262, 48), (885, 212), 8); L((300, 130), (865, 268), 6)
for c in ((316, 97), (338, 104), (360, 110)):
    cv2.circle(mask, c, 11, 255, -1)
L((682, 195), (707, 201), 8)
L((540, 258), (540, 675)); L((542, 265), (960, 347), 7)
L((580, 425), (580, 668)); L((580, 430), (1002, 477), 7)
cv2.fillConvexPoly(mask, np.array([(578, 460), (740, 474), (740, 640), (578, 640)], np.int32), 255)
mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
clean = cv2.inpaint(ref, mask, 9, cv2.INPAINT_TELEA)
size = size_of("contenido", 1800)
scr = warp(clean, "contenido", size)
cv2.imwrite("pantalla.png", scr)
cv2.imwrite("/tmp/cmp/pantalla_limpia.jpg", scr)

# Interfaz del cristal grande: puntos, rayas, botón y línea separadora (blanco con transparencia)
ui = np.zeros(ref.shape[:2], np.uint8)
for c in ((316, 97), (338, 104), (360, 110)):
    cv2.circle(ui, c, 6, 245, -1, cv2.LINE_AA)
cv2.line(ui, (300, 130), (865, 268), 120, 1, cv2.LINE_AA)
for a, b in (((682, 195), (707, 201)), ((725, 203), (755, 213)), ((774, 217), (800, 224))):
    cv2.line(ui, a, b, 235, 2, cv2.LINE_AA)
btn = np.array([(817, 216), (865, 229), (864, 248), (816, 236)], np.int32)
cv2.polylines(ui, [btn], True, 235, 2, cv2.LINE_AA)
sizeA = size_of("panelA", 2400)
uiw = warp(cv2.merge([ui, ui, ui]), "panelA", sizeA, cv2.INTER_LINEAR)[..., 0]
rgba = np.dstack([np.full_like(uiw, 245)] * 3 + [uiw])
cv2.imwrite("ui_panelA.png", rgba)

for i in (1, 2, 3):
    s = size_of(f"mini{i}", 600)
    cv2.imwrite(f"mini{i}.png", warp(ref, f"mini{i}", s))
print("listo", size, sizeA)
