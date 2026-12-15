"""'Campañas': gráfica de barras de piedra que sube, sobre el mismo pedestal y con la misma cámara de la imagen de referencia.

Uso: python3 build_barras.py -- <salida.png> [muestras] [--glb salida.glb]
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
C = json.load(open(os.path.join(HERE, 'cam.json')))
E = lambda k, d: float(os.environ.get(k, d))
S = 1.9                                # ancho real del pedestal (m)
PW, PD, PH = S, C['fondo'] * S, C['alto'] * S

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def stone(name, color, normal, tint, scale, rough, coords='Object', proj='BOX', nstr=0.4, rot=(0, 0, 0)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    mp = node(t, 'ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scale,) * 3
    mp.inputs['Rotation'].default_value = rot
    t.links.new(co.outputs[coords], mp.inputs['Vector'])
    ti = node(t, 'ShaderNodeTexImage', image=bpy.data.images.load(color, check_existing=True), projection=proj, projection_blend=0.2)
    t.links.new(mp.outputs['Vector'], ti.inputs['Vector'])
    mx = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    mx.inputs['Factor'].default_value = 1
    t.links.new(ti.outputs['Color'], mx.inputs['A'])
    mx.inputs['B'].default_value = tint
    t.links.new(mx.outputs['Result'], b.inputs['Base Color'])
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


M_BAR = stone('barras', TEX + 'marble_char.jpg', TEX + 'marble_char_n.jpg', (E('BAR', '0.62'),) * 3 + (1,), 1.1, 0.38, rot=(0.3, 0.5, 0.2))
M_PED = stone('pedestal', TEX + 'marble_char.jpg', TEX + 'marble_char_n.jpg', (E('PED', '0.42'),) * 3 + (1,), 0.9, 0.42, rot=(0, 0, 0.6))
M_WALL = stone('muro', TEX + 'concrete.jpg', TEX + 'concrete_n.jpg', (E('MURO', '0.5'), E('MURO', '0.5') * 0.96, E('MURO', '0.5') * 0.92, 1), 0.33, 0.85)
M_FLOOR = stone('piso', TEX + 'floor.jpg', TEX + 'floor_n.jpg', (E('PISO', '0.5'), E('PISO', '0.5') * 0.96, E('PISO', '0.5') * 0.92, 1), 0.42, 0.2)


def obj_from_bm(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    o.data.materials.append(mat)
    return o


# Pedestal: x a lo ancho del frente, y hacia atrás, z hacia arriba con la cara superior en z = 0
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
for v in bm.verts:
    v.co = Vector(((v.co.x + 0.5) * PW, (v.co.y + 0.5) * PD, (v.co.z - 0.5) * PH))
ped = obj_from_bm('pedestal', bm, M_PED)
bv = ped.modifiers.new('bisel', 'BEVEL')
bv.width = 0.006
bv.segments = 2

# Barras: cuatro piezas con remate redondo que suben de izquierda a derecha
N_BARS = int(E('NB', '4'))
heights = [float(x) for x in os.environ.get('ALTOS', '0.62,0.95,1.30,1.72').split(',')]
bw = E('ANCHO', '0.34')
gap = E('HUECO', '0.1')
depth = E('FONDO', '0.42')
total = N_BARS * bw + (N_BARS - 1) * gap
x0 = (PW - total) / 2
yc = PD * 0.5
bars = []
for i, hgt in enumerate(heights[:N_BARS]):
    r = bw / 2
    bm = bmesh.new()
    prof = []
    straight = hgt - r
    prof.append((-r, 0.0))
    prof.append((r, 0.0))
    for k in range(25):
        a = math.pi * k / 24
        prof.append((r * math.cos(a), straight + r * math.sin(a)))
    vs_f = [bm.verts.new((x0 + r + i * (bw + gap) + px, yc - depth / 2, pz)) for px, pz in prof]
    vs_b = [bm.verts.new((x0 + r + i * (bw + gap) + px, yc + depth / 2, pz)) for px, pz in prof]
    bm.faces.new(vs_f)
    bm.faces.new(list(reversed(vs_b)))
    n = len(prof)
    for k in range(n):
        bm.faces.new((vs_f[k], vs_b[k], vs_b[(k + 1) % n], vs_f[(k + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = obj_from_bm(f'barra{i}', bm, M_BAR)
    bv = o.modifiers.new('bisel', 'BEVEL')
    bv.width = E('BISEL', '0.018')
    bv.segments = 4
    bv.limit_method = 'ANGLE'
    bv.angle_limit = math.radians(50)
    for p in o.data.polygons:
        p.use_smooth = True
    o.data.shade_smooth()
    bars.append(o)

# Línea naranja de la marca en la esquina superior derecha del frente del pedestal, como en todos los pedestales
M_OR = bpy.data.materials.new('naranja')
M_OR.use_nodes = True
bo = M_OR.node_tree.nodes['Principled BSDF']
bo.inputs['Base Color'].default_value = (0.9, 0.12, 0.02, 1)
bo.inputs['Emission Color'].default_value = (0.9, 0.12, 0.02, 1)
bo.inputs['Emission Strength'].default_value = 1.5
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
for v in bm.verts:
    v.co = Vector((PW * (0.894 + 0.09 * (v.co.x + 0.5)), -0.002 + 0.002 * (v.co.y + 0.5) - 0.001, -0.057 + 0.006 * v.co.z))
line = obj_from_bm('linea_naranja', bm, M_OR)

if GLB:
    for o in bars + [ped, line]:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=GLB, use_selection=True, export_apply=True)

# Sala: muro de concreto detrás, piso pulido
floor_z = -PH
bpy.ops.mesh.primitive_plane_add(size=1, location=(PW / 2, PD + E('MUROD', '1.6'), floor_z + 3), rotation=(math.radians(90), 0, 0))
wall = bpy.context.object
wall.scale = (14, 6, 1)
bpy.ops.object.transform_apply(scale=True)
wall.data.materials.append(M_WALL)
bpy.ops.mesh.primitive_plane_add(size=1, location=(PW / 2, PD / 2, floor_z))
fl = bpy.context.object
fl.scale = (16, 16, 1)
bpy.ops.object.transform_apply(scale=True)
fl.data.materials.append(M_FLOOR)

bpy.ops.mesh.primitive_plane_add(size=1, location=(PW / 2, PD / 2, floor_z + E('TECHO', '3.4')), rotation=(math.radians(180), 0, 0))
ce = bpy.context.object
ce.scale = (16, 16, 1)
mc_ = bpy.data.materials.new('techo')
mc_.use_nodes = True
mc_.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.03, 0.03, 0.03, 1)
ce.data.materials.append(mc_)

# Cámara: pose del pedestal resuelta en la imagen (OpenCV) pasada a Blender
R = Matrix(C['R'])
t = Vector(C['t'])
Rwc = R.transposed()                       # cámara -> pedestal (unidades de ancho)
cam_pos = -(Rwc @ t)
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cv2bl = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))
rot = (Rwc @ cv2bl)
cam.matrix_world = Matrix.Translation(cam_pos * S) @ rot.to_4x4()
cam.data.sensor_fit = 'HORIZONTAL'
cam.data.sensor_width = 36
cam.data.lens = C['f'] * 36 / C['W']
sc.render.resolution_x = C['W']
sc.render.resolution_y = C['H']


def area(name, pos, target, energy, size, color=(1, 0.95, 0.9)):
    Lg = bpy.data.lights.new(name, 'AREA')
    Lg.energy = energy
    Lg.size = size
    Lg.color = color
    o = bpy.data.objects.new(name, Lg)
    sc.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()


ctr = Vector((PW / 2, PD / 2, 0.8))
# Luz principal desde arriba a la izquierda y un poco al frente (como en la referencia), relleno tenue y luz de muro
area('key', ctr + Vector((-2.6, -1.8, 2.6)), ctr, E('KEY', '1400'), E('KEYS', '1.4'))
area('fill', ctr + Vector((2.5, -3.0, 0.8)), ctr, E('FILL', '120'), 3.0, (0.92, 0.94, 1))
area('muro', ctr + Vector((-1.0, 0.2, 3.2)), Vector((PW / 2, PD + 1.6, 1.0)), E('WALLW', '500'), 4.0)
w = bpy.data.worlds.new('w')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.01, 0.01, 0.01, 1)
sc.world = w
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SPP
sc.cycles.use_denoising = True
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Base Contrast'
sc.view_settings.exposure = E('EXP', '-0.4')
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print('listo', OUT, 'pedestal', round(PW, 2), round(PD, 2), round(PH, 2), 'camara', tuple(round(x, 2) for x in cam.location))
