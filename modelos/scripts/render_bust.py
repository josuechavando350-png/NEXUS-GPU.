"""Render del busto generado con material de metal oscuro, pared de concreto y luz como en la imagen de referencia.

Uso: python3 render_bust.py -- <busto.glb> <salida.png> [angulo] [muestras]
"""
import math
import sys

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
glb, out = args[0], args[1]
ANG = float(args[2]) if len(args) > 2 else 335
SPP = int(args[3]) if len(args) > 3 else 64
TEX = '/home/claude/studio/tex2/'

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=glb)
obs = [o for o in sc.objects if o.type == 'MESH']
mn = Vector((1e9,) * 3)
mx = Vector((-1e9,) * 3)
for o in obs:
    for v in o.bound_box:
        w = o.matrix_world @ Vector(v)
        mn = Vector(map(min, mn, w))
        mx = Vector(map(max, mx, w))
c = (mn + mx) / 2
r = (mx - mn).length / 2
a = math.radians(ANG)
front = Vector((math.sin(a), -math.cos(a), 0))   # del busto hacia la camara
side = Vector((math.cos(a), math.sin(a), 0))     # derecha de la camara


def img(path, non_color=False):
    im = bpy.data.images.load(path)
    if non_color:
        im.colorspace_settings.name = 'Non-Color'
    return im


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


# Metal oscuro gastado: base cafe grisaceo, variacion de tono y micro relieve
metal = bpy.data.materials.new('metal')
metal.use_nodes = True
nt = metal.node_tree
bs = nt.nodes['Principled BSDF']
tc = node(nt, 'ShaderNodeTexCoord')
nz = node(nt, 'ShaderNodeTexNoise')
nz.inputs['Scale'].default_value = 9
nz.inputs['Detail'].default_value = 8
nz.inputs['Roughness'].default_value = 0.6
nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
ramp = node(nt, 'ShaderNodeValToRGB')
ramp.color_ramp.elements[0].position = 0.35
ramp.color_ramp.elements[0].color = (0.05, 0.043, 0.037, 1)
ramp.color_ramp.elements[1].position = 0.72
ramp.color_ramp.elements[1].color = (0.15, 0.135, 0.12, 1)
nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac'])
nt.links.new(ramp.outputs['Color'], bs.inputs['Base Color'])
rr = node(nt, 'ShaderNodeMapRange')
rr.inputs['To Min'].default_value = 0.30
rr.inputs['To Max'].default_value = 0.55
nt.links.new(nz.outputs['Fac'], rr.inputs['Value'])
nt.links.new(rr.outputs['Result'], bs.inputs['Roughness'])
bs.inputs['Metallic'].default_value = 0.65
nz2 = node(nt, 'ShaderNodeTexNoise')
nz2.inputs['Scale'].default_value = 140
nz2.inputs['Detail'].default_value = 4
nt.links.new(tc.outputs['Object'], nz2.inputs['Vector'])
bump = node(nt, 'ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.12
bump.inputs['Distance'].default_value = 0.004
nt.links.new(nz2.outputs['Fac'], bump.inputs['Height'])
nt.links.new(bump.outputs['Normal'], bs.inputs['Normal'])
import json, os
CUBES = os.environ.get('CUBES')
if CUBES:
    import bmesh
    me = bpy.data.meshes.new('cubo')
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
    for i, q in enumerate(json.load(open(CUBES))):
        o = bpy.data.objects.new(f'cubo{i}', me)
        sc.collection.objects.link(o)
        o.location = q['c']; o.scale = (q['e'],) * 3; o.rotation_euler = q['rot']
        bv = o.modifiers.new('bv', 'BEVEL'); bv.width = 0.035; bv.segments = 2
        obs.append(o)
for o in obs:
    o.data.materials.clear()
    o.data.materials.append(metal)
    for p in o.data.polygons:
        if o.type == 'MESH' and not o.name.startswith('cubo'):
            p.use_smooth = True


def textured(name, color, normal, tint, scale, rough=0.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    co = node(t, 'ShaderNodeTexCoord')
    mp = node(t, 'ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scale, scale, scale)
    t.links.new(co.outputs['UV'], mp.inputs['Vector'])
    ti = node(t, 'ShaderNodeTexImage', image=img(color))
    t.links.new(mp.outputs['Vector'], ti.inputs['Vector'])
    mix = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    mix.inputs['Factor'].default_value = 1
    t.links.new(ti.outputs['Color'], mix.inputs['A'])
    mix.inputs['B'].default_value = tint
    t.links.new(mix.outputs['Result'], b.inputs['Base Color'])
    tn = node(t, 'ShaderNodeTexImage', image=img(normal, True))
    t.links.new(mp.outputs['Vector'], tn.inputs['Vector'])
    nm = node(t, 'ShaderNodeNormalMap')
    nm.inputs['Strength'].default_value = 0.6
    t.links.new(tn.outputs['Color'], nm.inputs['Color'])
    t.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = rough
    return m


# Pared de concreto detras del busto, de frente a la camara
wall_d = r * 1.15
bpy.ops.mesh.primitive_plane_add(size=1)
wall = bpy.context.object
wall.scale = (r * 9, r * 5, 1)
wall.rotation_euler = (math.radians(90), 0, a)
wall.location = c - front * wall_d + Vector((0, 0, r * 0.8))
wall.data.materials.append(textured('pared', TEX + 'concrete.jpg', TEX + 'concrete_n.jpg', (0.30, 0.27, 0.25, 1), 1.6))

# Pedestal oscuro bajo el busto
ped_top = mn.z + 0.01
bpy.ops.mesh.primitive_cube_add(size=1)
ped = bpy.context.object
ped.scale = (r * 2.3, r * 0.9, r * 0.6)
ped.rotation_euler = (0, 0, a)
ped.location = Vector((c.x, c.y, ped_top - r * 0.3)) - front * (r * 0.05)
ped.data.materials.append(textured('pedestal', TEX + 'stone.jpg', TEX + 'stone_n.jpg', (0.55, 0.5, 0.46, 1), 2.0, 0.55))

# Piso para que el pedestal no flote
bpy.ops.mesh.primitive_plane_add(size=r * 20, location=(c.x, c.y, ped_top - r * 0.6))
bpy.context.object.data.materials.append(textured('piso', TEX + 'floor.jpg', TEX + 'floor_n.jpg', (0.3, 0.28, 0.26, 1), 2.0, 0.3))


def area(name, pos, target, energy, size, color=(1, 0.95, 0.9)):
    L = bpy.data.lights.new(name, 'AREA')
    L.energy = energy
    L.size = size
    L.color = color
    o = bpy.data.objects.new(name, L)
    sc.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (target - o.location).to_track_quat('-Z', 'Y').to_euler()
    return o


s = r  # escala de la escena
# Luz principal: arriba, a la izquierda y al frente, suave y calida (rostro iluminado de frente-izquierda)
area('key', c + front * 1.3 * s - side * 2.2 * s + Vector((0, 0, 1.5 * s)), c - side * 0.4 * s + Vector((0, 0, 0.3 * s)), 420 * s * s, 1.2 * s)
# Relleno muy tenue desde la derecha
area('fill', c + front * 2.2 * s + side * 2.0 * s + Vector((0, 0, 0.3 * s)), c, 14 * s * s, 2.5 * s, (0.9, 0.92, 1))
# Contraluz para separar el contorno de la pared
area('rim', c - front * 0.8 * s + side * 1.2 * s + Vector((0, 0, 1.6 * s)), c, 90 * s * s, 0.8 * s)
# Bañador de pared: centro claro y orillas oscuras como en la referencia
area('wash', c + front * 0.6 * s + Vector((0, 0, 2.6 * s)), c - front * wall_d + Vector((0, 0, 0.6 * s)), 70 * s * s, 2.2 * s)

w = bpy.data.worlds.new('w')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.019, 0.018, 1)
sc.world = w

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = 55
cam.data.sensor_fit = 'HORIZONTAL'
# Encuadre como la referencia: el busto ocupa ~88% del alto y deja aire a la derecha para la estela de cubos
hgt = mx.z - mn.z
FR = float(os.environ.get('FR', '0.86'))
dist = hgt / FR / (22.0 / cam.data.lens)
tz = Vector((c.x, c.y, mn.z + hgt * 0.47)) + side * hgt * float(os.environ.get('SHIFT', '0.32'))
cam.location = tz + front * dist + Vector((0, 0, -0.06 * hgt))
print('encuadre', round(hgt, 3), round(dist, 3), round(r, 3))
cam.rotation_euler = (tz - cam.location).to_track_quat('-Z', 'Y').to_euler()

sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SPP
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.render.resolution_x = 1280
sc.render.resolution_y = 783
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Base Contrast'
except TypeError:
    pass
sc.view_settings.exposure = float(args[4]) if len(args) > 4 else -0.4
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print('listo', out)
