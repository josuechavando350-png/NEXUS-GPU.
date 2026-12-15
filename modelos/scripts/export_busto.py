"""Exporta el busto final (cuerpo de Hunyuan3D 2.1 + cubos con filo) como un solo GLB."""
import json
import sys

import bpy
import bmesh

args = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=args[0])
me = bpy.data.meshes.new('cubo')
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
bm.to_mesh(me)
bm.free()
for i, q in enumerate(json.load(open(args[1]))):
    o = bpy.data.objects.new(f'cubo{i}', me)
    sc.collection.objects.link(o)
    o.location = q['c']
    o.scale = (q['e'],) * 3
    o.rotation_euler = q['rot']
    bv = o.modifiers.new('bv', 'BEVEL')
    bv.width = 0.035
    bv.segments = 2
for o in sc.objects:
    o.select_set(o.type == 'MESH')
bpy.ops.export_scene.gltf(filepath=args[2], use_selection=True, export_apply=True)
print('listo')
