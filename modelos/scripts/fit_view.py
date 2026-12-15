"""Busca el ángulo de cámara (azimut y elevación) con el que la silueta de una malla coincide con la máscara de su imagen.

Uso: python3 fit_view.py -- <malla.glb> <imagen_rgba.png> [lente_mm]
Imprime los 5 mejores ángulos por IoU de silueta (cada silueta se recorta a su caja y se lleva al mismo tamaño).
"""
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
glb, ref = args[0], args[1]
LENS = float(args[2]) if len(args) > 2 else 50
N = 96


def norm_mask(m):
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return None, 1
    m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    asp = m.shape[1] / m.shape[0]
    yy = (np.arange(N) + 0.5) / N * m.shape[0]
    xx = (np.arange(N) + 0.5) / N * m.shape[1]
    return m[yy.astype(int)[:, None], xx.astype(int)[None, :]], asp


rimg = bpy.data.images.load(ref)
w, h = rimg.size
px = np.array(rimg.pixels[:]).reshape(h, w, 4)[::-1]
rmask, rasp = norm_mask(px[..., 3] > 0.5)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=glb)
obs = [o for o in sc.objects if o.type == 'MESH']
mn = Vector((1e9,) * 3)
mx = Vector((-1e9,) * 3)
for o in obs:
    for v in o.bound_box:
        p = o.matrix_world @ Vector(v)
        mn = Vector(map(min, mn, p))
        mx = Vector(map(max, mx, p))
c = (mn + mx) / 2
r = (mx - mn).length / 2
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'FLAT'
sc.display.shading.color_type = 'SINGLE'
sc.display.shading.single_color = (1, 1, 1)
sc.display.shading.background_type = 'VIEWPORT'
sc.display.shading.background_color = (0, 0, 0)
sc.render.resolution_x = 200
sc.render.resolution_y = 200
sc.render.film_transparent = True
sc.view_settings.view_transform = 'Standard'
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = LENS
dist = r / math.tan(math.atan(18 / LENS)) * 1.15
path = '/tmp/_fit.png'
res = []


def score(az, el):
    a, e = math.radians(az), math.radians(el)
    cam.location = c + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist
    cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path, check_existing=False)
    m = np.array(im.pixels[:]).reshape(200, 200, 4)[::-1][..., 3] > 0.5
    bpy.data.images.remove(im)
    nm, asp = norm_mask(m)
    if nm is None:
        return 0
    iou = (nm & rmask).sum() / max((nm | rmask).sum(), 1)
    return iou * math.exp(-abs(math.log(asp / rasp)))


for az in range(0, 360, 10):
    for el in (-10, 0, 10, 20):
        res.append((score(az, el), az, el))
res.sort(reverse=True)
best = res[:3]
fine = []
for _, az0, el0 in best:
    for az in range(az0 - 8, az0 + 9, 4):
        for el in range(el0 - 6, el0 + 7, 3):
            fine.append((score(az % 360, el), az % 360, el))
fine.sort(reverse=True)
for s, az, el in fine[:5]:
    print('ANG', round(s, 3), az, el)
