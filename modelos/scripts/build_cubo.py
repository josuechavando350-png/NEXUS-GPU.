"""Cubo de 'Experiencias 3D' construido con geometría exacta y la pose sacada de la imagen de referencia.

Uso: python3 build_cubo.py -- <salida.png> [muestras] [--glb salida.glb]
"""
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SPP = int(args[1]) if len(args) > 1 and args[1].isdigit() else 32
GLB = args[args.index('--glb') + 1] if '--glb' in args else None
TEX = '/home/claude/studio/tex2/'
P = json.load(open(os.path.join(HERE, 'pose.json')))
T_BEAM = float(os.environ.get('T_BEAM', '0.088'))   # grueso de las vigas del marco (arista exterior = 1)
T_ROD = 0.020                                         # varillas internas
SHOW_ENV = os.environ.get('ENV', '1') == '1'

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def conv(p):
    """Punto de cámara OpenCV (x der, y abajo, z al frente) a mundo de Blender con la cámara en el origen mirando a +Y."""
    return Vector((p[0], p[2], -p[1]))


def pose(name):
    d = P[name]
    R = Matrix(d['R'])
    t = Vector(d['t'])
    s = d.get('s', 1.0)
    flip = d['flip']
    w2 = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0)))  # conv como matriz
    F = Matrix(((1, 0, 0), (0, 1, 0), (0, 0, -1 if flip else 1)))
    lin = w2 @ R @ F * s
    m = lin.to_4x4()
    m.translation = conv(t * s)
    return m


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def mat_stone(name, color, normal, tint, scale, rough, proj='BOX', coords='Object', nstr=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    mp = node(t, 'ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scale,) * 3
    t.links.new(co.outputs[coords], mp.inputs['Vector'])
    ti = node(t, 'ShaderNodeTexImage', image=bpy.data.images.load(color, check_existing=True), projection=proj, projection_blend=0.2)
    t.links.new(mp.outputs['Vector'], ti.inputs['Vector'])
    mix = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    mix.inputs['Factor'].default_value = 1
    t.links.new(ti.outputs['Color'], mix.inputs['A'])
    mix.inputs['B'].default_value = tint
    t.links.new(mix.outputs['Result'], b.inputs['Base Color'])
    if normal:
        im = bpy.data.images.load(normal, check_existing=True)
        im.colorspace_settings.name = 'Non-Color'
        tn = node(t, 'ShaderNodeTexImage', image=im, projection=proj, projection_blend=0.2)
        t.links.new(mp.outputs['Vector'], tn.inputs['Vector'])
        nm = node(t, 'ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = nstr
        t.links.new(tn.outputs['Color'], nm.inputs['Color'])
        t.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = rough
    return m


def mat_metal(name, color, rough, metallic=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metallic
    b.inputs['Anisotropic'].default_value = 0.4
    return m


M_FRAME = mat_stone('marco', TEX + 'marble_char.jpg', TEX + 'marble_char_n.jpg', (0.6, 0.57, 0.55, 1), 2.2, 0.42)
M_STEEL = mat_metal('acero', (0.9, 0.88, 0.85), 0.3, 0.85)
M_DARK = mat_metal('hueco', (0.02, 0.02, 0.02), 0.6, 0.0)

meshes = {}


def emit(bm, mat):
    me = bpy.data.meshes.new(mat.name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(mat.name, me)
    sc.collection.objects.link(o)
    o.data.materials.append(mat)
    return o


def box_bm(bm, lo, hi, matrix):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r['verts']
    size = Vector(hi) - Vector(lo)
    ctr = (Vector(hi) + Vector(lo)) / 2
    for v in vs:
        v.co = matrix @ Vector((ctr.x + v.co.x * size.x, ctr.y + v.co.y * size.y, ctr.z + v.co.z * size.z))
    return vs


corners = [Vector((sx, sy, sz)) * 0.5 for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
edges = [(i, j) for i in range(8) for j in range(i + 1, 8) if abs((corners[i] - corners[j]).length - 1) < 1e-6]

# Marco exterior: vigas cuadradas alineadas a los ejes del cubo, con esquinas a inglete (cajas que se traslapan)
mo = pose('outer')
h = 0.5 - T_BEAM / 2
bmf = bmesh.new()
for i, j in edges:
    a, b = corners[i] * (h / 0.5), corners[j] * (h / 0.5)
    lo = [min(a[k], b[k]) - T_BEAM / 2 for k in range(3)]
    hi = [max(a[k], b[k]) + T_BEAM / 2 for k in range(3)]
    box_bm(bmf, lo, hi, mo)
bmesh.ops.remove_doubles(bmf, verts=bmf.verts, dist=1e-6)
frame = emit(bmf, M_FRAME)
bv = frame.modifiers.new('bisel', 'BEVEL')
bv.width = 0.006
bv.segments = 2
bv.limit_method = 'ANGLE'

# Estructura interior: cubo de varillas apoyado en un vértice, con nudos en cada vértice
mi = pose('inner')
iv = [mi @ c for c in corners]
bmr = bmesh.new()
for i, j in edges:
    a, b = iv[i], iv[j]
    d = b - a
    rot = d.normalized().to_track_quat('Z', 'Y').to_matrix().to_4x4()
    m = Matrix.Translation((a + b) / 2) @ rot
    box_bm(bmr, (-T_ROD / 2, -T_ROD / 2, -d.length / 2), (T_ROD / 2, T_ROD / 2, d.length / 2), m)
ctr_in = sum(iv, Vector()) / 8
bmn = bmesh.new()
bmh = bmesh.new()
for v in iv:
    out = (v - ctr_in).normalized()
    q = out.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    m = Matrix.Translation(v) @ q
    bmesh.ops.create_cone(bmn, cap_ends=True, segments=24, radius1=0.022, radius2=0.022, depth=0.04, matrix=m)
    bmesh.ops.create_cone(bmn, cap_ends=True, segments=6, radius1=0.027, radius2=0.027, depth=0.014, matrix=m @ Matrix.Translation((0, 0, -0.012)))
    bmesh.ops.create_cone(bmh, cap_ends=True, segments=16, radius1=0.009, radius2=0.009, depth=0.004, matrix=m @ Matrix.Translation((0, 0, 0.0195)))
# Tirantes: del vértice de arriba hacia arriba y del de abajo hacia abajo
top = max(iv, key=lambda v: v.z)
bot = min(iv, key=lambda v: v.z)
for v, sgn in ((top, 1), (bot, -1)):
    L = 0.16
    m = Matrix.Translation(v + Vector((0, 0, sgn * L / 2)))
    bmesh.ops.create_cone(bmr, cap_ends=True, segments=12, radius1=0.0045, radius2=0.0045, depth=L, matrix=m)
emit(bmr, M_STEEL)
emit(bmn, M_STEEL)
emit(bmh, M_DARK)

# Cubo central de piedra
ms = pose('small')
bmc = bmesh.new()
box_bm(bmc, (-0.5,) * 3, (0.5,) * 3, ms)
cube = emit(bmc, M_FRAME)
bv = cube.modifiers.new('bisel', 'BEVEL')
bv.width = 0.002
bv.segments = 2

objs = [o for o in sc.objects if o.type == 'MESH']
mn = Vector((1e9,) * 3)
mx = Vector((-1e9,) * 3)
for o in objs:
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        mn = Vector(map(min, mn, w))
        mx = Vector(map(max, mx, w))
c = (mn + mx) / 2
print('cubo', tuple(round(x, 3) for x in mn), tuple(round(x, 3) for x in mx))

if GLB:
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=GLB, use_selection=True, export_apply=True)

if SHOW_ENV:
    # Pared de concreto detrás y pedestal de piedra con la cara superior en la punta de abajo del cubo
    bpy.ops.mesh.primitive_plane_add(size=1)
    wall = bpy.context.object
    wall.scale = (12, 8, 1)
    wall.rotation_euler = (math.radians(90), 0, 0)
    wall.location = (c.x, mx.y + 0.9, c.z + 1)
    wall.data.materials.append(mat_stone('pared', TEX + 'concrete.jpg', TEX + 'concrete_n.jpg', (*[float(x) for x in os.environ.get('WALL', '0.12,0.108,0.1').split(',')], 1), 0.35, 0.85, 'FLAT', 'UV', 0.4))
    bpy.ops.mesh.primitive_cube_add(size=1)
    ped = bpy.context.object
    ped.scale = (3.4, 2.4, 0.6)
    ped.location = (c.x, c.y + 0.1, mn.z - 0.3 + 0.002)
    ped.data.materials.append(mat_stone('pedestal', TEX + 'stone.jpg', TEX + 'stone_n.jpg', (0.42, 0.39, 0.37, 1), 0.8, 0.35))
    bpy.ops.mesh.primitive_plane_add(size=40, location=(c.x, c.y, mn.z - 0.6))
    bpy.context.object.data.materials.append(mat_stone('piso', TEX + 'floor.jpg', TEX + 'floor_n.jpg', (0.22, 0.2, 0.19, 1), 0.5, 0.3))


def area(name, pos, target, energy, size, color=(1, 0.95, 0.9)):
    Lg = bpy.data.lights.new(name, 'AREA')
    Lg.energy = energy
    Lg.size = size
    Lg.color = color
    o = bpy.data.objects.new(name, Lg)
    sc.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (Vector(target) - o.location).to_track_quat('-Z', 'Y').to_euler()


# Luz principal arriba a la izquierda (caras que miran a la izquierda y arriba quedan claras), relleno suave y luz de pared
area('key', c + Vector([float(x) for x in os.environ.get('KEYPOS', '-2.5,-2.0,0.7').split(',')]), c, float(os.environ.get('KEY', '900')), float(os.environ.get('KEYS', '2.4')))
area('top', c + Vector((0.2, -0.4, 2.6)), c, float(os.environ.get('TOP', '160')), 1.4)
area('fill', c + Vector((2.4, -2.2, 0.2)), c, float(os.environ.get('FILL', '25')), 2.5, (0.9, 0.92, 1))
area('wall', c + Vector((-0.5, -0.3, 2.4)), c + Vector((0, 1.0, 0.6)), float(os.environ.get('WALLW', '60')), 3.0)

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.rotation_euler = (math.radians(90), 0, 0)
cam.data.sensor_fit = 'HORIZONTAL'
cam.data.sensor_width = 36
cam.data.lens = P['f'] * 36 / P['W']
sc.render.resolution_x = P['W']
sc.render.resolution_y = P['H']

w = bpy.data.worlds.new('w')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.015, 0.014, 0.013, 1)
sc.world = w
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SPP
sc.cycles.use_denoising = True
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Base Contrast'
sc.view_settings.exposure = float(os.environ.get('EXP', '-0.5'))
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print('listo', OUT)
