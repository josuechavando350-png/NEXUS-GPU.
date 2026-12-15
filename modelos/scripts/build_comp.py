"""Computadora con cristales flotantes ('Páginas web') con la cámara y las piezas sacadas de la imagen de referencia.

Uso: python3 build_comp.py -- <salida.png> [muestras] [--glb salida.glb]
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
G = json.load(open(os.path.join(HERE, 'geo.json')))
E = lambda k, d: float(os.environ.get(k, d))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def conv(p):
    return Vector((p[0], p[2], -p[1]))


def quad(name):
    return [conv(p) for p in G['quads'][name]]


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def img(path, non_color=False):
    im = bpy.data.images.load(path, check_existing=True)
    if non_color:
        im.colorspace_settings.name = 'Non-Color'
    return im


def principled(name, color, rough, metallic=0.0, **extra):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metallic
    for k, v in extra.items():
        b.inputs[k].default_value = v
    return m


def emissive_tex(name, path, strength, alpha=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0, 0, 0, 1)
    b.inputs['Roughness'].default_value = 0.1
    co = node(t, 'ShaderNodeTexCoord')
    ti = node(t, 'ShaderNodeTexImage', image=img(path), extension='EXTEND')
    t.links.new(co.outputs['UV'], ti.inputs['Vector'])
    t.links.new(ti.outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = strength
    return m


def stone(name, color, normal, tint, scale, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    mp = node(t, 'ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scale,) * 3
    t.links.new(co.outputs['Object'], mp.inputs['Vector'])
    ti = node(t, 'ShaderNodeTexImage', image=img(color), projection='BOX', projection_blend=0.2)
    t.links.new(mp.outputs['Vector'], ti.inputs['Vector'])
    mix = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    mix.inputs['Factor'].default_value = 1
    t.links.new(ti.outputs['Color'], mix.inputs['A'])
    mix.inputs['B'].default_value = tint
    t.links.new(mix.outputs['Result'], b.inputs['Base Color'])
    tn = node(t, 'ShaderNodeTexImage', image=img(normal, True), projection='BOX', projection_blend=0.2)
    t.links.new(mp.outputs['Vector'], tn.inputs['Vector'])
    nm = node(t, 'ShaderNodeNormalMap')
    nm.inputs['Strength'].default_value = 0.4
    t.links.new(tn.outputs['Color'], nm.inputs['Color'])
    t.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = rough
    return m


def glass(name, ui=None):
    """Cristal casi invisible (sin refracción) con interfaz blanca opcional encima."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    out = t.nodes['Material Output']
    b = t.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.92, 0.94, 0.95, 1)
    b.inputs['Roughness'].default_value = 0.0
    b.inputs['Transmission Weight'].default_value = 1.0
    b.inputs['IOR'].default_value = 1.02
    b.inputs['Specular IOR Level'].default_value = 0.35
    shader = b.outputs['BSDF']
    if ui:
        co = node(t, 'ShaderNodeTexCoord')
        ti = node(t, 'ShaderNodeTexImage', image=img(ui), extension='CLIP')
        t.links.new(co.outputs['UV'], ti.inputs['Vector'])
        em = node(t, 'ShaderNodeEmission')
        em.inputs['Strength'].default_value = E('UI', '2.2')
        t.links.new(ti.outputs['Color'], em.inputs['Color'])
        mx = node(t, 'ShaderNodeMixShader')
        t.links.new(ti.outputs['Alpha'], mx.inputs['Fac'])
        t.links.new(shader, mx.inputs[1])
        t.links.new(em.outputs['Emission'], mx.inputs[2])
        shader = mx.outputs['Shader']
    t.links.new(shader, out.inputs['Surface'])
    return m


M = {
    'alu': principled('aluminio', (0.72, 0.72, 0.72), 0.24, 1.0, **{'Anisotropic': 0.5}),
    'bisel': principled('bisel', (0.01, 0.01, 0.01), 0.08),
    'pantalla': emissive_tex('pantalla', os.path.join(HERE, 'pantalla.png'), E('SCR', '1.0')),
    'cristal': glass('cristal'),
    'cristalUI': glass('cristal_ui', os.path.join(HERE, 'ui_panelA.png')),
    'canto': principled('canto', (0.9, 0.9, 0.9), 0.15, 0.0, **{'Emission Color': (1, 1, 1, 1), 'Emission Strength': E('CANTO', '0.25')}),
}
for i in (1, 2, 3):
    M[f'mini{i}'] = emissive_tex(f'mini{i}', os.path.join(HERE, f'mini{i}.png'), E('MINI', '0.9'))


def make_obj(name, verts, faces, mats, mat_idx=None, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs:
        uv = me.uv_layers.new()
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                uv.data[li].uv = uvs.get(vi, (0, 0))
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    for m in mats:
        o.data.materials.append(m)
    if mat_idx:
        for poly, k in zip(me.polygons, mat_idx):
            poly.material_index = k
    return o


def slab(name, q, thick, front_mat, edge_mat, uv_front=False, toward_cam=True):
    """Placa a partir de un cuadrilátero (TL, TR, BR, BL): cara frontal en el cuadrilátero, grosor hacia atrás."""
    n = (q[1] - q[0]).cross(q[3] - q[0]).normalized()
    ctr = sum(q, Vector()) / 4
    if n.dot(-ctr) < 0:      # la normal debe mirar a la cámara (que está en el origen)
        n = -n
    back = [p - n * thick for p in q]
    verts = q + back
    # orden de la cara frontal para que su normal mire a la cámara
    front = (0, 3, 2, 1) if (q[1] - q[0]).cross(q[3] - q[0]).dot(n) < 0 else (0, 1, 2, 3)
    backf = tuple(i + 4 for i in reversed(front))
    sides = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    faces = [front, backf] + sides
    uvs = {0: (0, 1), 1: (1, 1), 2: (1, 0), 3: (0, 0)} if uv_front else None
    o = make_obj(name, verts, faces, [front_mat, edge_mat], [0, 0, 1, 1, 1, 1], uvs)
    me = o.data
    me.update()
    for poly in me.polygons:   # caras laterales que miran hacia adentro se corrigen
        if poly.material_index == 1 and poly.normal.dot(poly.center - (sum(verts, Vector()) / 8)) < 0:
            poly.flip()
    return o, n


# Monitor: placa de aluminio con bisel redondo, marco negro y la imagen de la pantalla
mq = quad('monitor')
mon, nmon = slab('monitor', mq, E('MONT', '0.014'), M['alu'], M['alu'])
bv = mon.modifiers.new('bisel', 'BEVEL')
bv.width = 0.0045
bv.segments = 5
ins = 0.0075
mc = sum(mq, Vector()) / 4
uax = (mq[1] - mq[0]).normalized()
vax = (mq[3] - mq[0]).normalized()
bz = [mq[0] + uax * ins + vax * ins, mq[1] - uax * ins + vax * ins, mq[2] - uax * ins - vax * ins, mq[3] + uax * ins - vax * ins]
bz = [p + nmon * 0.0006 for p in bz]
make_obj('bisel_negro', bz, [(0, 3, 2, 1)], [M['bisel']])
cq = [p + nmon * 0.0012 for p in quad('contenido')]
make_obj('pantalla', cq, [(0, 3, 2, 1)], [M['pantalla']], uvs={0: (0, 1), 1: (1, 1), 2: (1, 0), 3: (0, 0)})

# Base y brazo: la base se apoya en la mesa, el brazo sube por detrás hasta el monitor
up = Vector((0, 0, 1))
bottom_c = (mq[2] + mq[3]) / 2
table_z = min(mq[2].z, mq[3].z) - E('GAP', '0.06')
cam_K = (G['f'], G['cx'], G['cy'])


def on_table(u, v):
    f, cx, cy = cam_K
    d = conv(((u - cx) / f, (v - cy) / f, 1.0))
    s = table_z / d.z
    return d * s


base_q = [on_table(150, 676), on_table(560, 672), on_table(565, 706), on_table(140, 712)]
bm = bmesh.new()
for p in base_q:
    bm.verts.new(p)
bm.faces.new(bm.verts)
geom = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
for v in [e for e in geom['geom'] if isinstance(e, bmesh.types.BMVert)]:
    v.co.z += 0.006
me = bpy.data.meshes.new('base')
bm.normal_update()
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bm.to_mesh(me)
bm.free()
base = bpy.data.objects.new('base', me)
sc.collection.objects.link(base)
base.data.materials.append(M['alu'])
bv = base.modifiers.new('bisel', 'BEVEL')
bv.width = 0.004
bv.segments = 4
# Brazo: cuadrilátero de la imagen proyectado en un plano paralelo al monitor, unos cm detrás
f_, cx_, cy_ = cam_K
arm_plane_p = mc - nmon * E('ARMD', '0.05')


def on_plane(u, v, n, p0):
    d = conv(((u - cx_) / f_, (v - cy_) / f_, 1.0))
    return d * (n.dot(p0) / n.dot(d))


n_arm = Vector((-arm_plane_p.x, -arm_plane_p.y, 0)).normalized()   # de frente a la cámara, vertical
arm_q = [on_plane(u, v, n_arm, arm_plane_p) for u, v in ((246, 598), (372, 598), (302, 690), (230, 690))]
# el pie del cuello cae en la base, en el punto de la imagen donde se ve (más cerca de la cámara que el monitor)
arm_q[2] = on_table(302, 690) + Vector((0, 0, 0.006))
arm_q[3] = on_table(230, 690) + Vector((0, 0, 0.006))
# Cuello curvo: secciones a lo largo de una curva que baja del monitor y se adelanta un poco antes de tocar la base
top_c, bot_c = (arm_q[0] + arm_q[1]) / 2, (arm_q[2] + arm_q[3]) / 2
top_w, bot_w = (arm_q[1] - arm_q[0]).length, (arm_q[2] - arm_q[3]).length
fw = n_arm.copy()
uax_m = uax
uax = (arm_q[1] - arm_q[0]).normalized()
N, TH = 16, 0.016
bmn = bmesh.new()
rings = []
for i in range(N + 1):
    t = i / N
    c = top_c.lerp(bot_c, t) + fw * 0.012 * t * t
    w = top_w + (bot_w - top_w) * (t ** 0.8)
    if t > 0.82:
        w *= 1 + 0.9 * ((t - 0.82) / 0.18) ** 2
    ring = [bmn.verts.new(c + uax * sx * w / 2 + fw * sy * TH / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    rings.append(ring)
for a_, b_ in zip(rings, rings[1:]):
    for k in range(4):
        bmn.faces.new((a_[k], a_[(k + 1) % 4], b_[(k + 1) % 4], b_[k]))
bmn.faces.new(rings[0])
bmn.faces.new(list(reversed(rings[-1])))
bmesh.ops.recalc_face_normals(bmn, faces=bmn.faces[:])
me = bpy.data.meshes.new('brazo')
bmn.to_mesh(me)
bmn.free()
arm = bpy.data.objects.new('brazo', me)
sc.collection.objects.link(arm)
arm.data.materials.append(M['alu'])
for p in arm.data.polygons:
    p.use_smooth = True
uax = uax_m
bv = arm.modifiers.new('bisel', 'BEVEL')
bv.width = 0.005
bv.segments = 4

# Cristales flotantes y miniaturas
for k, mat in (('panelA', M['cristalUI']), ('panelB', M['cristal']), ('panelC', M['cristal'])):
    o, _ = slab(k, quad(k), 0.003, mat, M['canto'], uv_front=True)
    bv = o.modifiers.new('bisel', 'BEVEL')
    bv.width = 0.0015
    bv.segments = 3
for i in (1, 2, 3):
    make_obj(f'mini{i}', quad(f'mini{i}'), [(0, 3, 2, 1)], [M[f'mini{i}']], uvs={0: (0, 1), 1: (1, 1), 2: (1, 0), 3: (0, 0)})

objs = [o for o in sc.objects if o.type == 'MESH']
if GLB:
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=GLB, use_selection=True, export_apply=True)

# Mesa de piedra oscura y pared del fondo
front_y = on_table(512, 724).y
bpy.ops.mesh.primitive_cube_add(size=1)
tb = bpy.context.object
tb.scale = (4.0, 2.0, 0.8)
tb.location = (mc.x, front_y + 1.0, table_z - 0.4)
tb.data.materials.append(stone('mesa', TEX + 'marble_char.jpg', TEX + 'marble_char_n.jpg', (0.32, 0.3, 0.29, 1), 1.0, 0.22))
bpy.ops.mesh.primitive_plane_add(size=1)
wall = bpy.context.object
wall.scale = (8, 6, 1)
wall.rotation_euler = (math.radians(90), 0, 0)
wall.location = (mc.x, mc.y + E('WALLD', '1.6'), mc.z + 1)
wall.data.materials.append(stone('pared', TEX + 'marble_char.jpg', TEX + 'marble_char_n.jpg', (0.16, 0.15, 0.14, 1), 0.6, 0.35))
bpy.ops.mesh.primitive_plane_add(size=30, location=(mc.x, mc.y, table_z - 0.8))
bpy.context.object.data.materials.append(principled('piso', (0.03, 0.03, 0.03), 0.4))


def area(name, pos, target, energy, size, color=(1, 0.96, 0.92)):
    Lg = bpy.data.lights.new(name, 'AREA')
    Lg.energy = energy
    Lg.size = size
    Lg.color = color
    o = bpy.data.objects.new(name, Lg)
    sc.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (Vector(target) - o.location).to_track_quat('-Z', 'Y').to_euler()


area('arriba', mc + Vector((-0.3, -0.3, 1.4)), mc, E('TOP', '60'), 1.2)
area('izq', mc + Vector((-1.4, -0.6, 0.4)), mc, E('LEFT', '30'), 1.0)
area('pared', mc + Vector((0.6, 0.6, 1.2)), mc + Vector((0.6, 1.6, 0.2)), E('WALLW', '25'), 1.5)
# Luz suave baja desde el frente-izquierda para que el aluminio del pie y la base brillen como en la referencia
area('pie', Vector((-0.5, 0.25, table_z + 0.25)), Vector((mc.x - 0.1, mc.y - 0.05, table_z + 0.03)), E('PIE', '18'), 0.5)

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.rotation_euler = (math.radians(90), 0, 0)
cd = cam.data
cd.sensor_fit = 'HORIZONTAL'
cd.sensor_width = 36
cd.lens = G['f'] * 36 / G['W']
cd.shift_x = (G['W'] / 2 - G['cx']) / G['W']
cd.shift_y = (G['cy'] - G['H'] / 2) / G['W']
sc.render.resolution_x = G['W']
sc.render.resolution_y = G['H']
w = bpy.data.worlds.new('w')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.01, 0.01, 0.01, 1)
sc.world = w
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SPP
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 10
sc.cycles.transmission_bounces = 10
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Base Contrast'
sc.view_settings.exposure = E('EXP', '-0.3')
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print('listo', OUT, 'mesa', round(table_z, 3))
