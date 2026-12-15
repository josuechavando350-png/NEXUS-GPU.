"""Muro del logo NX ('Inicio'): letras de mármol blanco y pieza naranja sacadas de la imagen de referencia, en la misma cámara.

Uso: python3 build_logo.py -- <salida.png> [muestras] [--glb salida.glb]
"""
import math
import os
import sys

import bpy
import cv2
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SPP = int(args[1]) if len(args) > 1 and args[1].isdigit() else 32
GLB = args[args.index('--glb') + 1] if '--glb' in args else None
TEX = '/home/claude/studio/tex2/'
E = lambda k, d: float(os.environ.get(k, d))

W, H = 1672, 941
CX, CY = W / 2, H / 2
PX_M = 157.0          # pixeles por metro sobre el muro (logo de 2.9 m = 456 px)
D = 6.0               # distancia de la cámara al muro (m)
F = PX_M * D          # focal en pixeles
CAM_Z = 1.78
DEPTH = 0.05

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def to_wall(u, v):
    return ((u - CX) / PX_M, CAM_Z - (v - CY) / PX_M)


def marble_white():
    """Mármol blanco con red de vetas grises finas (bordes de Voronoi deformados con ruido), como el de las letras."""
    m = bpy.data.materials.new('marmol_blanco')
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    nz = node(t, 'ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 2.5
    nz.inputs['Detail'].default_value = 6
    t.links.new(co.outputs['Object'], nz.inputs['Vector'])
    mixv = node(t, 'ShaderNodeMix', data_type='VECTOR')
    mixv.inputs['Factor'].default_value = 0.18
    t.links.new(co.outputs['Object'], mixv.inputs['A'])
    t.links.new(nz.outputs['Color'], mixv.inputs['B'])
    ramps = []
    for scale, width, strength in ((E('V1', '7'), 0.018, 0.75), (E('V2', '16'), 0.010, 0.5)):
        vo = node(t, 'ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE')
        vo.inputs['Scale'].default_value = scale
        t.links.new(mixv.outputs['Result'], vo.inputs['Vector'])
        r = node(t, 'ShaderNodeMapRange')
        r.inputs['From Min'].default_value = 0.0
        r.inputs['From Max'].default_value = width
        r.inputs['To Min'].default_value = strength
        r.inputs['To Max'].default_value = 0.0
        t.links.new(vo.outputs['Distance'], r.inputs['Value'])
        ramps.append(r)
    add = node(t, 'ShaderNodeMath', operation='ADD', use_clamp=True)
    t.links.new(ramps[0].outputs['Result'], add.inputs[0])
    t.links.new(ramps[1].outputs['Result'], add.inputs[1])
    col = node(t, 'ShaderNodeMix', data_type='RGBA')
    t.links.new(add.outputs['Value'], col.inputs['Factor'])
    col.inputs['A'].default_value = (0.80, 0.79, 0.77, 1)
    col.inputs['B'].default_value = (0.2, 0.2, 0.2, 1)
    cloud = node(t, 'ShaderNodeTexNoise')
    cloud.inputs['Scale'].default_value = 1.2
    t.links.new(co.outputs['Object'], cloud.inputs['Vector'])
    tone = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    tone.inputs['Factor'].default_value = 0.25
    t.links.new(col.outputs['Result'], tone.inputs['A'])
    t.links.new(cloud.outputs['Color'], tone.inputs['B'])
    t.links.new(tone.outputs['Result'], b.inputs['Base Color'])
    t.links.new(tone.outputs['Result'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = E('LETEM', '0.25')
    b.inputs['Roughness'].default_value = 0.32
    return m


def orange():
    m = bpy.data.materials.new('naranja')
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    nz = node(t, 'ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 30
    t.links.new(co.outputs['Object'], nz.inputs['Vector'])
    col = node(t, 'ShaderNodeMix', data_type='RGBA')
    t.links.new(nz.outputs['Fac'], col.inputs['Factor'])
    col.inputs['A'].default_value = (0.62, 0.05, 0.008, 1)
    col.inputs['B'].default_value = (0.85, 0.12, 0.02, 1)
    t.links.new(col.outputs['Result'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.35
    b.inputs['Emission Color'].default_value = (0.9, 0.12, 0.02, 1)
    b.inputs['Emission Strength'].default_value = E('NAR', '0.08')
    return m


def textured(name, path, normal, tint, scale, rough, rot=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    mp = node(t, 'ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scale,) * 3
    mp.inputs['Rotation'].default_value = (0, 0, rot)
    t.links.new(co.outputs['UV'], mp.inputs['Vector'])
    ti = node(t, 'ShaderNodeTexImage', image=bpy.data.images.load(path, check_existing=True))
    t.links.new(mp.outputs['Vector'], ti.inputs['Vector'])
    mx = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    mx.inputs['Factor'].default_value = 1
    t.links.new(ti.outputs['Color'], mx.inputs['A'])
    mx.inputs['B'].default_value = tint
    t.links.new(mx.outputs['Result'], b.inputs['Base Color'])
    if normal:
        im = bpy.data.images.load(normal, check_existing=True)
        im.colorspace_settings.name = 'Non-Color'
        tn = node(t, 'ShaderNodeTexImage', image=im)
        t.links.new(mp.outputs['Vector'], tn.inputs['Vector'])
        nm = node(t, 'ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = 0.3
        t.links.new(tn.outputs['Color'], nm.inputs['Color'])
        t.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = rough
    return m


def extrude_mask(name, mask, depth, front_y, mat):
    contours, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '2D'
    curve.fill_mode = 'BOTH'
    curve.extrude = depth / 2
    curve.bevel_depth = 0.0
    for c in contours:
        pts = cv2.approxPolyDP(c, 0.6, True)[:, 0, :]
        if len(pts) < 3:
            continue
        sp = curve.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        for i, (u, v) in enumerate(pts):
            x, z = to_wall(float(u), float(v))
            sp.points[i].co = (x, z, 0, 1)
        sp.use_cyclic_u = True
    ob = bpy.data.objects.new(name, curve)
    sc.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.convert(target='MESH')
    ob = bpy.context.view_layer.objects.active
    ob.select_set(False)
    ob.rotation_euler = (math.radians(90), 0, 0)   # el plano XY de la curva pasa a ser el muro XZ, de frente a la cámara
    ob.location = (0, front_y + depth / 2, 0)
    ob.data.materials.append(mat)
    bv = ob.modifiers.new('bisel', 'BEVEL')
    bv.width = 0.003
    bv.segments = 2
    return ob


white = cv2.imread(os.path.join(HERE, 'blanco.png'), cv2.IMREAD_GRAYSCALE)
org = cv2.imread(os.path.join(HERE, 'naranja.png'), cv2.IMREAD_GRAYSCALE)
org = cv2.dilate(org, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
white = cv2.bitwise_and(white, cv2.bitwise_not(org))
white = cv2.morphologyEx(white, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
letters = extrude_mask('letras', white, DEPTH, D - DEPTH, marble_white())
piece = extrude_mask('naranja', org, DEPTH + 0.004, D - DEPTH - 0.004, orange())
objs = [letters, piece]
if GLB:
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=GLB, use_selection=True, export_apply=True)

# Sala: muro de mármol oscuro, piso de losas, techo con tres empotrados que dibujan conos de luz en el muro
WALL_W, CEIL = 10.2, 4.0


def plane(name, loc, rot, sx, sy, mat):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    o.scale = (sx, sy, 1)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    return o


wall_m = textured('muro', TEX + 'marble_char.jpg', TEX + 'marble_char_n.jpg', (E('MURO', '0.55'), E('MURO', '0.55') * 0.96, E('MURO', '0.55') * 0.93, 1), E('MUROESC', '0.55'), 0.4, 0.35)
plane('muro', (0, D, CEIL / 2), (math.radians(90), 0, 0), WALL_W, CEIL, wall_m)
floor_m = textured('piso', TEX + 'floor.jpg', TEX + 'floor_n.jpg', (E('PISO', '0.45'), E('PISO', '0.45') * 0.97, E('PISO', '0.45') * 0.94, 1), 0.8, 0.14)
plane('piso', (0, D / 2, 0), (0, 0, 0), WALL_W, D + 4, floor_m)
ceil_m = bpy.data.materials.new('techo')
ceil_m.use_nodes = True
ceil_m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.03, 0.03, 0.03, 1)
plane('techo', (0, D / 2, CEIL), (math.radians(180), 0, 0), WALL_W, D + 4, ceil_m)
side_m = textured('lado', TEX + 'wood.jpg', TEX + 'wood_n.jpg', (0.35, 0.33, 0.31, 1), 0.5, 0.5)
plane('lado_izq', (-WALL_W / 2, D / 2, CEIL / 2), (math.radians(90), 0, math.radians(90)), D + 4, CEIL, side_m)
plane('lado_der', (WALL_W / 2, D / 2, CEIL / 2), (math.radians(90), 0, math.radians(-90)), D + 4, CEIL, side_m)

disc_m = bpy.data.materials.new('foco')
disc_m.use_nodes = True
bb = disc_m.node_tree.nodes['Principled BSDF']
bb.inputs['Emission Color'].default_value = (1, 0.95, 0.88, 1)
bb.inputs['Emission Strength'].default_value = 25
for u in (445, 836, 1224):
    x = (u - CX) / PX_M
    sp = bpy.data.lights.new(f'empotrado{u}', 'SPOT')
    sp.energy = E('SPOT', '420')
    sp.spot_size = math.radians(E('CONO', '62'))
    sp.spot_blend = 0.85
    sp.shadow_soft_size = 0.05
    sp.color = (1, 0.88, 0.74)
    o = bpy.data.objects.new(f'empotrado{u}', sp)
    sc.collection.objects.link(o)
    o.location = (x, D - E('SEP', '0.3'), CEIL - 0.02)
    o.rotation_euler = (math.radians(E('INCL', '14')), 0, 0)
    bpy.ops.mesh.primitive_circle_add(vertices=24, radius=0.045, fill_type='NGON', location=(x, D - E('SEP', '0.3'), CEIL - 0.001))
    bpy.context.object.data.materials.append(disc_m)
# Luz de techo amplia y tenue: relleno general de la sala (piso y muro visibles como en la referencia)
Lc = bpy.data.lights.new('techo_suave', 'AREA')
Lc.energy = E('AMB', '300')
Lc.shape = 'RECTANGLE'
Lc.size, Lc.size_y = 8.0, 4.0
Lc.color = (1, 0.88, 0.76)
lc = bpy.data.objects.new('techo_suave', Lc)
sc.collection.objects.link(lc)
lc.location = (0, D - 3.0, CEIL - 0.05)
# Luz suave frontal para las letras (como el bañado frontal de la referencia)
Lg = bpy.data.lights.new('frente', 'AREA')
Lg.energy = E('FRENTE', '260')
Lg.size = 3.0
lo = bpy.data.objects.new('frente', Lg)
sc.collection.objects.link(lo)
lo.location = (0, D - 3.2, 3.6)
lo.rotation_euler = (Vector((0, D, 1.9)) - lo.location).to_track_quat('-Z', 'Y').to_euler()

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = (0, 0, CAM_Z)
cam.rotation_euler = (math.radians(90), 0, 0)
cam.data.sensor_fit = 'HORIZONTAL'
cam.data.sensor_width = 36
cam.data.lens = F * 36 / W
sc.render.resolution_x = W
sc.render.resolution_y = H
w = bpy.data.worlds.new('w')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.005, 0.005, 0.005, 1)
sc.world = w
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SPP
sc.cycles.use_denoising = True
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Base Contrast'
sc.view_settings.exposure = E('EXP', '-0.2')
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print('listo', OUT)
