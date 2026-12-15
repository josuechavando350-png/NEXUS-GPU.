"""Estudio Nexus (versión circuito lateral): la cámara camina de lado alrededor de un cuadro viendo de frente a cada pieza.

Arquitectura del estudio anterior (núcleo en T con pasillos alrededor) + piezas nuevas sacadas de las imágenes de
referencia + materiales con detalle escaneado. La cámara sigue un recorrido por todo el circuito (camino.py).

Uso:  python3 scene.py -- tomas <carpeta>                 (fotogramas clave; env TOMAS=a,b,...)
      python3 scene.py -- cuadros <carpeta> <ini> <fin>   (fotogramas del recorrido [ini, fin))
      python3 scene.py -- blend <archivo.blend>
Env:  RX RY SPP  FORMATO=h|v  GPU=1  EXPOSURE
"""
import json
import math
import os
import random
import sys
import time

import bpy  # noqa: I001
import bmesh
import cv2
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1:]
MODE, OUT = ARGS[0], ARGS[1]
HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "tex")
OBJ = os.path.join(HERE, "objs")
sys.path.insert(0, HERE)
random.seed(7)
E = lambda k, d: float(os.environ.get(k, d))

bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
COL = bpy.context.collection

H = 4.8          # techo del pasillo por donde camina la cámara
STEM = (-3.8, 3.8, 0.0, 18.0)
HEAD = (-8.2, 8.2, 18.0, 26.0)
LOBBY_X, LOBBY_Y0 = 8.2, -14.0
NICHE = (-5.4, 5.4, -15.6)
PASS_Y = 14.0
HEAD_OUT, NORTH = 12.6, 34.5


def srgb(r, g, b):
    f = lambda c: (c / 255 / 12.92) if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4
    return (f(r), f(g), f(b), 1.0)


# ---------------------------------------------------------------- materiales
def image(path, colour=True):
    img = bpy.data.images.load(path, check_existing=True)
    if not colour:
        img.colorspace_settings.name = "Non-Color"
    return img


def tx(name):
    return os.path.join(TEX, name)


def N(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes["Principled BSDF"]


def coords(nt, tile, kind="uv", rot=0.0):
    """Coordenadas en metros: UV de los muros o del objeto (proyección en caja), escaladas a un mosaico de 'tile' m."""
    if kind == "uv":
        src = N(nt, "ShaderNodeUVMap", uv_map="uv").outputs["UV"]
    else:
        src = N(nt, "ShaderNodeTexCoord").outputs["Object"]
    mp = N(nt, "ShaderNodeMapping")
    sx, sy = tile if isinstance(tile, tuple) else (tile, tile)
    mp.inputs["Scale"].default_value = (1 / sx, 1 / sy, 1 / sx)
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    nt.links.new(src, mp.inputs["Vector"])
    return mp.outputs["Vector"]


def tex(nt, vec, path, colour=True, box=False):
    t = N(nt, "ShaderNodeTexImage", image=image(path, colour))
    if box:
        t.projection = "BOX"
        t.projection_blend = 0.25
    nt.links.new(vec, t.inputs["Vector"])
    return t


def mix(nt, a, b, fac=1.0, blend="MULTIPLY"):
    m = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    m.inputs["Factor"].default_value = fac
    for sock, val in (("A", a), ("B", b)):
        if isinstance(val, tuple):
            m.inputs[sock].default_value = val
        else:
            nt.links.new(val, m.inputs[sock])
    return m.outputs["Result"]


def math_node(nt, op, a, b=None):
    m = N(nt, "ShaderNodeMath", operation=op)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            nt.links.new(v, m.inputs[i])
    return m.outputs["Value"]


def remap(nt, val, lo, hi):
    r = N(nt, "ShaderNodeMapRange")
    r.inputs["To Min"].default_value = lo
    r.inputs["To Max"].default_value = hi
    nt.links.new(val, r.inputs["Value"])
    return r.outputs["Result"]


def normal_map(nt, col, strength):
    nm = N(nt, "ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = strength
    nt.links.new(col, nm.inputs["Color"])
    return nm.outputs["Normal"]


def bump(nt, height, strength, dist, normal=None):
    b = N(nt, "ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = dist
    nt.links.new(height, b.inputs["Height"])
    if normal is not None:
        nt.links.new(normal, b.inputs["Normal"])
    return b.outputs["Normal"]


def detail(nt, vec, path, amount):
    """Detalle escaneado centrado en 0.5 -> factor multiplicativo alrededor de 1."""
    t = tex(nt, vec, path, False)
    return remap(nt, t.outputs["Color"], 1 - amount, 1 + amount)


def m_concrete():
    m, nt, b = new_mat("concreto")
    v = coords(nt, (3.0, 4.0))
    base = tex(nt, v, tx("concrete.jpg")).outputs["Color"]
    vd = coords(nt, 1.9)
    d = detail(nt, vd, tx("wall_detail.jpg"), 0.55)
    col = mix(nt, base, (E("CONC", "0.70"), E("CONC", "0.70") * 0.96, E("CONC", "0.70") * 0.93, 1.0))
    dcol = N(nt, "ShaderNodeCombineColor")
    for s in ("Red", "Green", "Blue"):
        nt.links.new(d, dcol.inputs[s])
    nt.links.new(mix(nt, col, dcol.outputs["Color"]), b.inputs["Base Color"])
    r = tex(nt, vd, tx("plastered_wall_04_rough_2k.jpg"), False).outputs["Color"]
    nt.links.new(remap(nt, r, 0.72, 0.95), b.inputs["Roughness"])
    n_scan = normal_map(nt, tex(nt, vd, tx("plastered_wall_04_nor_gl_2k.jpg"), False).outputs["Color"], 0.7)
    n_proc = normal_map(nt, tex(nt, v, tx("concrete_n.jpg"), False).outputs["Color"], 0.8)
    # las juntas y los orificios (del mapa propio) sobre el relieve escaneado
    nt.links.new(bump(nt, tex(nt, v, tx("concrete.jpg")).outputs["Color"], 0.25, 0.004, n_scan), b.inputs["Normal"])
    b.inputs["Specular IOR Level"].default_value = 0.35
    return m


def m_wood():
    m, nt, b = new_mat("madera")
    v = coords(nt, (1.2, 1.2), rot=math.pi / 2)
    c = tex(nt, v, tx("wood028_color.jpg")).outputs["Color"]
    hsv = N(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = E("MAD_SAT", "0.55")
    hsv.inputs["Value"].default_value = E("MAD_VAL", "0.80")
    nt.links.new(c, hsv.inputs["Color"])
    vr = coords(nt, (2.4, 4.0))
    rev = tex(nt, vr, tx("wood_reveal.jpg"), False).outputs["Color"]
    col = mix(nt, hsv.outputs["Color"], srgb(58, 57, 56), 1.0, "MIX")
    mm = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    nt.links.new(rev, mm.inputs["Factor"])
    nt.links.new(hsv.outputs["Color"], mm.inputs["A"])
    mm.inputs["B"].default_value = srgb(58, 57, 56)
    nt.links.new(mm.outputs["Result"], b.inputs["Base Color"])
    r = tex(nt, v, tx("wood028_rough.jpg"), False).outputs["Color"]
    nt.links.new(remap(nt, r, 0.38, 0.62), b.inputs["Roughness"])
    n = normal_map(nt, tex(nt, v, tx("wood028_normal.jpg"), False).outputs["Color"], 0.6)
    nt.links.new(bump(nt, math_node(nt, "SUBTRACT", 1.0, rev), 0.6, 0.004, n), b.inputs["Normal"])
    return m


def m_marble(name, tile, tint, kind="uv", rough_add=0.0):
    m, nt, b = new_mat(name)
    v = coords(nt, tile, kind)
    box = kind != "uv"
    c = tex(nt, v, tx("marble_char.jpg"), True, box).outputs["Color"]
    soft = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    soft.inputs["Factor"].default_value = E("VETA_SUAVE", "0.35")
    nt.links.new(c, soft.inputs["A"])
    soft.inputs["B"].default_value = (0.06, 0.058, 0.055, 1.0)
    nt.links.new(mix(nt, soft.outputs["Result"], (*tint, 1.0)), b.inputs["Base Color"])
    r = tex(nt, v, tx("marble_char_rough.jpg"), False, box).outputs["Color"]
    nt.links.new(math_node(nt, "ADD", r, rough_add), b.inputs["Roughness"])
    nt.links.new(normal_map(nt, tex(nt, v, tx("marble_char_n.jpg"), False, box).outputs["Color"], 0.35), b.inputs["Normal"])
    return m


def m_floor():
    m, nt, b = new_mat("piso")
    v = coords(nt, 2.4)
    joints = tex(nt, v, tx("floor_joints.jpg"), False).outputs["Color"]
    vd = coords(nt, 1.7, rot=0.4)
    d = detail(nt, vd, tx("floor_detail.jpg"), 0.7)
    base = math_node(nt, "MULTIPLY", joints, d)
    col = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    col.inputs["Factor"].default_value = 1
    nt.links.new(base, col.inputs["A"])
    col.inputs["B"].default_value = srgb(int(E("PISO_C", "50")), int(E("PISO_C", "50")) - 3, int(E("PISO_C", "50")) - 6)
    nt.links.new(col.outputs["Result"], b.inputs["Base Color"])
    r = tex(nt, vd, tx("concrete_floor_worn_001_rough_2k.jpg"), False).outputs["Color"]
    nt.links.new(remap(nt, r, E("PISO_R0", "0.06"), E("PISO_R1", "0.24")), b.inputs["Roughness"])
    n_scan = normal_map(nt, tex(nt, vd, tx("concrete_floor_worn_001_nor_gl_2k.jpg"), False).outputs["Color"], 0.25)
    nt.links.new(bump(nt, joints, 0.5, 0.002, n_scan), b.inputs["Normal"])
    return m


def m_ceiling():
    m, nt, b = new_mat("techo")
    v = coords(nt, 2.0)
    d = detail(nt, v, tx("wall_detail.jpg"), 0.4)
    c = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    c.inputs["Factor"].default_value = 1
    nt.links.new(d, c.inputs["A"])
    c.inputs["B"].default_value = srgb(40, 39, 38)
    nt.links.new(c.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.92
    b.inputs["Emission Color"].default_value = srgb(255, 245, 232)
    b.inputs["Emission Strength"].default_value = 0.012
    return m


def m_plain(name, rgb, rough=0.5, metallic=0.0, emission=None, strength=0.0, aniso=0.0):
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = srgb(*rgb)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Anisotropic"].default_value = aniso
    if emission:
        b.inputs["Emission Color"].default_value = srgb(*emission)
        b.inputs["Emission Strength"].default_value = strength
    return m


def m_metal_bust():
    """Metal oscuro gastado del busto (el mismo del render de la pieza)."""
    m, nt, b = new_mat("metal_busto")
    co = N(nt, "ShaderNodeTexCoord").outputs["Object"]
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 5
    nz.inputs["Detail"].default_value = 8
    nz.inputs["Roughness"].default_value = 0.6
    nt.links.new(co, nz.inputs["Vector"])
    ramp = N(nt, "ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0.035, 0.031, 0.027, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.11, 0.10, 0.09, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(remap(nt, nz.outputs["Fac"], 0.30, 0.52), b.inputs["Roughness"])
    b.inputs["Metallic"].default_value = 0.8
    nz2 = N(nt, "ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 80
    nz2.inputs["Detail"].default_value = 4
    nt.links.new(co, nz2.inputs["Vector"])
    nt.links.new(bump(nt, nz2.outputs["Fac"], 0.12, 0.004), b.inputs["Normal"])
    return m


def m_marble_white():
    """Mármol blanco de las letras: red de vetas grises finas (bordes de Voronoi deformados)."""
    m, nt, b = new_mat("marmol_blanco")
    co = N(nt, "ShaderNodeTexCoord").outputs["Object"]
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.5
    nz.inputs["Detail"].default_value = 6
    nt.links.new(co, nz.inputs["Vector"])
    mv = N(nt, "ShaderNodeMix", data_type="VECTOR")
    mv.inputs["Factor"].default_value = 0.18
    nt.links.new(co, mv.inputs["A"])
    nt.links.new(nz.outputs["Color"], mv.inputs["B"])
    rs = []
    for scale, width, strength in ((8.0, 0.014, 0.45), (18.0, 0.008, 0.28)):
        vo = N(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
        vo.inputs["Scale"].default_value = scale
        nt.links.new(mv.outputs["Result"], vo.inputs["Vector"])
        r = N(nt, "ShaderNodeMapRange")
        r.inputs["From Max"].default_value = width
        r.inputs["To Min"].default_value = strength
        r.inputs["To Max"].default_value = 0.0
        nt.links.new(vo.outputs["Distance"], r.inputs["Value"])
        rs.append(r.outputs["Result"])
    add = math_node(nt, "ADD", rs[0], rs[1])
    col = N(nt, "ShaderNodeMix", data_type="RGBA")
    nt.links.new(add, col.inputs["Factor"])
    col.inputs["A"].default_value = (0.80, 0.79, 0.77, 1)
    col.inputs["B"].default_value = (0.2, 0.2, 0.2, 1)
    nt.links.new(col.outputs["Result"], b.inputs["Base Color"])
    nt.links.new(col.outputs["Result"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = E("LETEM", "0.06")
    b.inputs["Roughness"].default_value = 0.3
    return m


def m_orange(strength=0.12):
    m, nt, b = new_mat("naranja")
    co = N(nt, "ShaderNodeTexCoord").outputs["Object"]
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 30
    nt.links.new(co, nz.inputs["Vector"])
    c = N(nt, "ShaderNodeMix", data_type="RGBA")
    nt.links.new(nz.outputs["Fac"], c.inputs["Factor"])
    c.inputs["A"].default_value = (0.62, 0.05, 0.008, 1)
    c.inputs["B"].default_value = (0.85, 0.12, 0.02, 1)
    nt.links.new(c.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.35
    b.inputs["Emission Color"].default_value = (0.9, 0.12, 0.02, 1)
    b.inputs["Emission Strength"].default_value = strength
    return m


def m_emit_tex(name, path, strength):
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    b.inputs["Roughness"].default_value = 0.1
    t = N(nt, "ShaderNodeTexImage", image=image(path), extension="EXTEND")
    nt.links.new(N(nt, "ShaderNodeTexCoord").outputs["UV"], t.inputs["Vector"])
    nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = strength
    return m


def m_glass(name, ui=None):
    m, nt, b = new_mat(name)
    out = nt.nodes["Material Output"]
    b.inputs["Base Color"].default_value = (0.92, 0.94, 0.95, 1)
    b.inputs["Roughness"].default_value = 0.0
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = 1.02
    b.inputs["Specular IOR Level"].default_value = 0.35
    sh = b.outputs["BSDF"]
    if ui:
        t = N(nt, "ShaderNodeTexImage", image=image(ui), extension="CLIP")
        nt.links.new(N(nt, "ShaderNodeTexCoord").outputs["UV"], t.inputs["Vector"])
        em = N(nt, "ShaderNodeEmission")
        em.inputs["Strength"].default_value = E("UI", "1.5")
        nt.links.new(t.outputs["Color"], em.inputs["Color"])
        mx = N(nt, "ShaderNodeMixShader")
        nt.links.new(t.outputs["Alpha"], mx.inputs["Fac"])
        nt.links.new(sh, mx.inputs[1])
        nt.links.new(em.outputs["Emission"], mx.inputs[2])
        sh = mx.outputs["Shader"]
    nt.links.new(sh, out.inputs["Surface"])
    return m


M = {
    "marble_wall": m_marble("muro_marmol", E("MURO_TILE", "5.2"), (0.62, 0.61, 0.60)),
    "marble": m_marble("pedestal_marmol", E("PED_TILE", "1.7"), (0.56, 0.55, 0.54), "obj", 0.04),
    "stone": m_marble("piedra", 1.6, (E("PIEDRA", "1.25"), E("PIEDRA", "1.25") * 0.98, E("PIEDRA", "1.25") * 0.96), "obj", 0.12),
    "concrete": m_concrete(),
    "wood": m_wood(),
    "floor": m_floor(),
    "ceiling": m_ceiling(),
    "gap": m_plain("junta", (8, 8, 8), 0.9),
    "orange": m_orange(E("NARANJA_EM", "0.04")),
    "downlight": m_plain("foco", (255, 244, 228), emission=(255, 240, 222), strength=60.0),
    "alu": m_plain("aluminio", (184, 184, 184), 0.24, 1.0, aniso=0.5),
    "bezel": m_plain("bisel", (3, 3, 3), 0.08),
    "steel": m_plain("acero", (236, 232, 225), 0.3, 0.85, aniso=0.4),
    "hole": m_plain("hueco", (5, 5, 5), 0.6),
    "metal_bust": m_metal_bust(),
    "marble_white": m_marble_white(),
    "canto": m_plain("canto", (230, 230, 230), 0.15, emission=(255, 255, 255), strength=0.14),
    "glass": m_glass("cristal"),
    "glass_ui": m_glass("cristal_ui", os.path.join(OBJ, "ui_panelA.png")),
    "pantalla": m_emit_tex("pantalla", os.path.join(OBJ, "pantalla.png"), 1.0),
}
for i in (1, 2, 3):
    M[f"mini{i}"] = m_emit_tex(f"mini{i}", os.path.join(OBJ, f"mini{i}.png"), 0.9)

# ---------------------------------------------------------------- geometry helpers
PARTS = []  # (object, material key)
AXES = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}
WALL_UV = {}  # material key -> list of (object) whose UVs were set by hand


def emit(bm, key, name="part", sharp=40, smooth=True):
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(sharp):
            e.smooth = False
    for f in bm.faces:
        f.smooth = smooth
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    COL.objects.link(ob)
    me.materials.append(M[key])
    PARTS.append((ob, key))
    return ob


def quad(p0, p1, p2, p3, key, uv=None):
    """One quad; uv: four (u, v) pairs in metres (texture tiling comes from the material)."""
    bm = bmesh.new()
    layer = bm.loops.layers.uv.new("uv")
    f = bm.faces.new([bm.verts.new(p) for p in (p0, p1, p2, p3)])
    if uv:
        for loop, u in zip(f.loops, uv):
            loop[layer].uv = u
    ob = emit(bm, key, smooth=False)
    if uv:
        WALL_UV.setdefault(key, []).append(ob)
    return ob


def wall(a, b, key, z0=0.0, z1=H, u0=0.0):
    """Vertical wall from 2D point a to b; its face looks to the left of a->b (so walk a->b with the room on your left)."""
    a, b = Vector((*a, 0)), Vector((*b, 0))
    length = (b - a).length
    return quad((b.x, b.y, z0), (a.x, a.y, z0), (a.x, a.y, z1), (b.x, b.y, z1), key,
                uv=((u0 + length, z0), (u0, z0), (u0, z1), (u0 + length, z1)))


def box(x0, y0, z0, x1, y1, z1, key, bevel=0.0, seg=2, only=None, matrix=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=bm.verts)
    if only:
        keep = [Vector(AXES[a]) for a in only.split(",")]
        bm.normal_update()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not any(f.normal.dot(k) > 0.9 for k in keep)], context="FACES")
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg, profile=0.5, affect="EDGES")
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=bm.verts)
    if matrix is not None:
        bm.transform(matrix)
    return emit(bm, key)


def cyl(x, y, z0, z1, r, key, seg=32, r_top=None, matrix=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r_top is None else r_top, depth=z1 - z0)
    bmesh.ops.translate(bm, vec=(x, y, (z0 + z1) / 2), verts=bm.verts)
    if matrix is not None:
        bm.transform(matrix)
    return emit(bm, key)


def frame_at(x, y, yaw_deg, z=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")


def pedestal(m, w, d, h, mat=True):
    """Charcoal marble block, local +y is the front; a short orange line near the top right of the front face."""
    box(-w / 2, -d / 2, 0.018, w / 2, d / 2, h, "marble", bevel=0.006, seg=2, matrix=m)
    # orange line near the top of the front face, on the viewer's right (local -x when facing the front)
    box(-w / 2 + 0.1, d / 2, h - 0.16, -w / 2 + 0.36, d / 2 + 0.002, h - 0.146, "orange", matrix=m)
    # a shadow gap where the block meets the floor
    box(-w / 2 + 0.025, -d / 2 + 0.025, 0.0, w / 2 - 0.025, d / 2 - 0.025, 0.02, "gap", matrix=m)


# ================================================================ circuito: arquitectura por lados
import camino4  # noqa: E402

STATION_OBJS = []


def import_glb(path, matrix, remat):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.parent is None:
            o.matrix_world = matrix @ o.matrix_world
    meshes = [o for o in new if o.type == "MESH"]
    for o in meshes:
        for i, slot in enumerate(o.material_slots):
            key = remat.get(slot.material.name.split(".")[0] if slot.material else "", None)
            if key:
                o.material_slots[i].material = M[key]
    STATION_OBJS.extend(meshes)
    return meshes


def bbox(objs):
    mn = Vector((1e9,) * 3)
    mx = Vector((-1e9,) * 3)
    for o in objs:
        for v in o.bound_box:
            w = o.matrix_world @ Vector(v)
            mn = Vector(map(min, mn, w))
            mx = Vector(map(max, mx, w))
    return mn, mx


S = E("LADO", "10.0")                 # medio lado del cuadro que recorre la cámara
R_ESQ = 2.5                           # radio del giro en las esquinas
F = [3.0, 3.0, 4.0, 4.0]              # distancia de la cámara a la fachada de cada lado
H_ALTO = 6.5                          # techo de las salas altas (cubo y campañas)
CIRC = camino4.Circuito(S, R_ESQ)

# Recorrido (a la derecha): entrada con el logo, lado 1 páginas web, lado 2 experiencias 3D, lado 3 campañas, lado 4 chatbots.
# Paradas: lado, posición x sobre su recta, altura de cámara, focal/ancho y centro óptico de su imagen de referencia,
# y la caja (fracciones del ancho de la referencia) que se ve completa en el celular con el centro de la pieza (yc).
STOPS = [
    dict(id="inicio", k=0, x=-6.0, h=1.96, f=0.5635, vx=0.500, vy=0.470, caja=(0.25, 0.75), yc=0.50, arriba=0.50, margen=1.0),
    dict(id="web", k=0, x=5.0, h=1.20, f=0.636, vx=0.612, vy=0.506, caja=(0.10, 0.66), yc=0.50, arriba=0.34, margen=1.08),
    dict(id="experiencias", k=1, x=0.0, h=1.20, f=0.711, vx=0.195, vy=0.640, caja=(0.42, 0.89), yc=0.40, arriba=0.34, margen=1.08),
    dict(id="campanas", k=2, x=0.0, h=1.20, f=0.700, vx=0.800, vy=0.620, caja=(0.09, 0.62), yc=0.48, arriba=0.34, margen=1.08),
    dict(id="busto", k=3, x=0.0, h=1.20, f=0.5635, vx=0.500, vy=0.600, caja=(0.25, 0.79), yc=0.50, arriba=0.34, margen=1.08),
]
for st in STOPS:
    for kk, v in list(st.items()):
        if isinstance(v, float):
            st[kk] = E(f"{st['id'].upper()}_{kk.upper()}", str(v))


class Lado:
    def __init__(self, k):
        self.k = k
        self.T = camino4.lado_T(k, S)

    def p(self, x, y, z=0.0):
        return self.T @ Vector((x, y, z))

    def _w(self, a, b, key, z0=0.0, z1=None):
        pa, pb = self.p(*a), self.p(*b)
        z1 = H if z1 is None else z1
        wall((pa.x, pa.y), (pb.x, pb.y), key, z0, z1)
        foot((pa.x, pa.y), (pb.x, pb.y))

    # muros vistos desde la cámara (cara hacia -y), o laterales con cara hacia +x / -x
    def frente(self, x0, x1, y, key, z1=None):
        self._w((x1, y), (x0, y), key, z1=z1)
        if key == "wood" and x1 - x0 > 1.5:
            FACHADAS.append((self, x0, x1, y))

    def mira_px(self, x, y0, y1, key, z1=None):
        self._w((x, y1), (x, y0), key, z1=z1)

    def mira_nx(self, x, y0, y1, key, z1=None):
        self._w((x, y0), (x, y1), key, z1=z1)

    def caja(self, x0, y0, z0, x1, y1, z1, key, **kw):
        return box(x0, y0, z0, x1, y1, z1, key, matrix=self.T, **kw)

    def techo(self, x0, y0, x1, y1, z):
        """Plafón más bajo que el general (caja de techo de z a H_ALTO)."""
        return self.caja(x0, y0, z, x1, y1, H_ALTO, "ceiling")

    def M(self, x, y, z=0.0, yaw=0.0):
        return self.T @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")


def foot(a, b):
    a, b = Vector((*a, 0)), Vector((*b, 0))
    d = (b - a).normalized()
    n = Vector((-d.y, d.x, 0)) * 0.004
    quad((b.x + n.x, b.y + n.y, 0.0), (a.x + n.x, a.y + n.y, 0.0), (a.x + n.x, a.y + n.y, 0.025), (b.x + n.x, b.y + n.y, 0.025), "gap")


FACHADAS = []                          # muros de madera de frente al pasillo: llevan bañadores
LADOS = [Lado(k) for k in range(4)]
L0, L1, L2, L3 = LADOS
EXT = [(-(S + F[(k - 1) % 4]), S + F[(k + 1) % 4]) for k in range(4)]   # extremos de cada fachada (esquinas)

# piso y techo generales
BIG = S + 40
quad((-BIG, -BIG, 0), (BIG, -BIG, 0), (BIG, BIG, 0), (-BIG, BIG, 0), "floor", uv=((-BIG, -BIG), (BIG, -BIG), (BIG, BIG), (-BIG, BIG)))
quad((-BIG, -BIG, H_ALTO), (-BIG, BIG, H_ALTO), (BIG, BIG, H_ALTO), (BIG, -BIG, H_ALTO), "ceiling")
# plafón del pasillo (4.8 m) sobre todo el cuadro interior hasta las fachadas
box(-(S + F[1]), -(S + F[0]), H, S + F[3], S + F[2], H_ALTO, "ceiling")


FACHADAS = []                          # muros de madera de frente al pasillo: llevan bañadores
LADOS = [Lado(k) for k in range(4)]
L0, L1, L2, L3 = LADOS
EXT = [(-(S + F[(k - 1) % 4]), S + F[(k + 1) % 4]) for k in range(4)]   # extremos de cada fachada (esquinas)
SL, SW, SK, SCP, SB = STOPS

# piso y techo generales
BIG = S + 40
quad((-BIG, -BIG, 0), (BIG, -BIG, 0), (BIG, BIG, 0), (-BIG, BIG, 0), "floor", uv=((-BIG, -BIG), (BIG, -BIG), (BIG, BIG), (-BIG, BIG)))
quad((-BIG, -BIG, H_ALTO), (-BIG, BIG, H_ALTO), (BIG, BIG, H_ALTO), (BIG, -BIG, H_ALTO), "ceiling")
box(-(S + F[1]), -(S + F[0]), H, S + F[3], S + F[2], H_ALTO, "ceiling")

# ---------------------------------------------------------------- lado 1 (entrada): muro del logo (referencia 1) y computadora (referencia 3)
xl, xw = SL["x"], SW["x"]
NX, NY, NF, HS = 5.1, 6.0, F[0], 4.0
L0.frente(xl - NX, xl + NX, NY, "marble_wall", z1=HS)
L0.mira_px(xl - NX, NF, NY, "wood", z1=HS)
L0.mira_nx(xl + NX, NF, NY, "wood", z1=HS)
L0.techo(xl - NX, NF, xl + NX, NY, HS)
L0.frente(EXT[0][0], xl - NX, NF, "wood")
import_glb(os.path.join(OBJ, "logo_nx_inicio.glb"), L0.T @ Matrix.Translation((xl, 0, SL["h"] - 1.78)),
           {"marmol_blanco": "marble_white", "naranja": "orange"})
WL, WR, WE = xw - 3.7, xw + 2.4, E("WEB_FONDO", "21.8")
L0.frente(xl + NX, WL, F[0], "wood")
L0.mira_px(WL, F[0], WE, "concrete")
L0.mira_nx(WR, F[0], WE, "wood")
L0.frente(WL, WR, WE, "marble_wall")
L0.techo(WL, F[0], WR, WE, H)
L0.frente(WR, EXT[0][1], F[0], "wood")


def coloca_en_camara(lado, st, glb, remat, punto, destino, escala=1.0, giro=0.0, inclina=0.0, ladeo=0.0):
    """Pieza modelada en el marco de la cámara de su recorte (cámara en el origen mirando a +y, z arriba): se gira alrededor
    de la cámara de la parada y se escala para que 'punto' (del modelo) caiga en 'destino' (u, d, z de la parada).
    giro/inclina/ladeo (grados) corrigen la pose alrededor de ese punto."""
    objs = import_glb(os.path.join(OBJ, glb), Matrix(), remat)
    bpy.context.view_layer.update()
    P = Vector(punto(objs))
    tgt = Vector((destino[0], destino[1], destino[2] - st["h"]))
    k = tgt.length / P.length
    yaw = math.atan2(-tgt.x, tgt.y) - math.atan2(-P.x, P.y)
    pitch = math.atan2(tgt.z, tgt.xy.length) - math.atan2(P.z, P.xy.length)
    R = Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(pitch, 4, "X")
    Mw = lado.T @ Matrix.Translation((st["x"], 0, st["h"])) @ R @ Matrix.Scale(k, 4)
    tw = lado.p(st["x"] + destino[0], destino[1], destino[2])
    rot = lado.T.to_3x3() @ Matrix.Rotation(math.radians(giro), 3, "Z") @ Matrix.Rotation(math.radians(inclina), 3, "X") @ Matrix.Rotation(math.radians(ladeo), 3, "Y") @ lado.T.to_3x3().transposed()
    Mw = Matrix.Translation(tw) @ rot.to_4x4() @ Matrix.Scale(escala, 4) @ Matrix.Translation(-tw) @ Mw
    for o in objs:
        if o.parent is None:
            o.matrix_world = Mw @ o.matrix_world
    print("pieza", glb, "escala", round(k * escala, 3), "giro", round(math.degrees(yaw), 1), "inclinación", round(math.degrees(pitch), 1))
    return objs


P_W = dict(u=E("PW_U", "-1.365"), y0=E("PW_Y", "3.18"), w=E("PW_W", "1.91"), d=E("PW_D", "1.84"), h=E("PW_H", "0.90"))
pedestal(L0.M(xw + P_W["u"], P_W["y0"] + P_W["d"] / 2, 0, 180), P_W["w"], P_W["d"], P_W["h"])
coloca_en_camara(L0, SW, "computadora_paginas_web.glb",
                 {"aluminio": "alu", "bisel": "bezel", "pantalla": "pantalla", "cristal_ui": "glass_ui", "cristal": "glass", "canto": "canto",
                  "mini1": "mini1", "mini2": "mini2", "mini3": "mini3"},
                 lambda objs: (lambda b: Vector(((b[0].x + b[1].x) / 2, (b[0].y + b[1].y) / 2, b[0].z)))(bbox([o for o in objs if o.name.startswith("base")])),
                 (E("WEB_TU", "-1.72"), E("WEB_TD", "3.9"), P_W["h"]), E("COMP_S", "0.93"), E("COMP_GIRO", "0"))

# ---------------------------------------------------------------- lado 2: cubo (referencia 4)
xk = SK["x"]
KL, KR, KE, KB, KC = xk - 2.43, xk + 2.33, E("CUBO_FONDO", "24.7"), 10.7, xk + 12.6
L1.frente(EXT[1][0], KL, F[1], "wood")
L1.mira_px(KL, F[1], KE, "wood", z1=H_ALTO)
L1.mira_nx(KR, KB, KE, "concrete", z1=H_ALTO)
L1.frente(KL, KR, KE, "marble_wall", z1=H_ALTO)
L1.frente(KR, KC, KB, "concrete", z1=H_ALTO)
L1.mira_nx(KC, F[1], KB, "concrete", z1=H_ALTO)
if KC < EXT[1][1]:
    L1.frente(KC, EXT[1][1], F[1], "wood")
P_K = dict(u=E("PK_U", "3.22"), y0=E("PK_Y", "5.02"), w=E("PK_W", "2.77"), d=E("PK_D", "2.08"), h=E("PK_H", "1.0"))
pedestal(L1.M(xk + P_K["u"], P_K["y0"] + P_K["d"] / 2, 0, 180 + E("PK_YAW", "0")), P_K["w"], P_K["d"], P_K["h"])
coloca_en_camara(L1, SK, "cubo_experiencias.glb", {"marco": "stone", "acero": "steel", "hueco": "hole"},
                 lambda objs: min((o.matrix_world @ v.co for o in objs for v in o.data.vertices), key=lambda p: p.z),
                 (E("CUBO_TU", "3.5"), E("CUBO_TD", "6.0"), P_K["h"]), E("CUBO_S", "0.82"), E("CUBO_GIRO", "-20"), E("CUBO_INCL", "-15"), E("CUBO_LADEO", "8"))

# ---------------------------------------------------------------- lado 3: gráfica que sube (en lugar de la referencia 5)
xc = SCP["x"]
FIN, CR3, BACK3, FIN0, CL3 = xc - 1.37, xc + 1.14, 12.0, 6.0, EXT[2][0]
L2.frente(CR3, EXT[2][1], F[2], "wood")
L2.mira_nx(CR3, F[2], BACK3, "wood", z1=H_ALTO)
L2.frente(FIN, CR3, BACK3, "marble_wall", z1=H_ALTO)
L2.caja(FIN - 0.3, FIN0, 0, FIN, BACK3, H_ALTO, "concrete")
L2.frente(CL3, FIN - 0.3, BACK3, "concrete", z1=H_ALTO)
L2.mira_px(CL3, F[2], BACK3, "concrete", z1=H_ALTO)
SB3 = E("BARRAS", "1.45")
Mp = (L2.M(xc + E("PC_U", "-3.6"), E("PC_Y", "5.09") + 0.8 * SB3, 0, E("PC_YAW", "0")) @ Matrix.Scale(SB3, 4)
      @ Matrix.Translation((-0.95, -0.8, 0.722)))
_gr = import_glb(os.path.join(OBJ, "grafica_que_sube_campanas.glb"), Mp, {"barras": "stone", "pedestal": "marble", "naranja": "orange"})
bpy.context.view_layer.update()
for o in _gr:
    if o.name.startswith("barra"):
        # las barras van más al frente y un poco a la izquierda del pedestal, como la escultura de la referencia
        o.matrix_world = Mp @ Matrix.Translation((E("BARRAS_DX", "-0.25"), E("BARRAS_DY", "-0.45"), 0)) @ Mp.inverted() @ o.matrix_world

# ---------------------------------------------------------------- lado 4: busto (referencia 2)
xb = SB["x"]
BW, BLK, BY, BE, BH = 9.7, 4.76, 7.77, 14.0, 5.1
L3.frente(EXT[3][0], -BW, F[3], "wood")
L3.frente(BW, EXT[3][1], F[3], "wood")
L3.mira_px(-BW, F[3], BE, "wood", z1=BH)
L3.mira_nx(BW, F[3], BE, "wood", z1=BH)
L3.frente(-BLK, BLK, BY, "concrete", z1=BH)
L3.mira_nx(-BLK, BY, BE, "concrete", z1=BH)
L3.mira_px(BLK, BY, BE, "concrete", z1=BH)
L3.frente(-BW, -BLK, BE, "marble_wall", z1=BH)
L3.frente(BLK, BW, BE, "marble_wall", z1=BH)
L3.techo(-BW, F[3], BW, BE, BH)
P_B = dict(x=E("PB_X", "0.0"), y0=E("PB_Y", "4.17"), w=E("PB_W", "3.33"), d=E("PB_D", "1.13"), h=E("PB_H", "1.04"))
pedestal(L3.M(P_B["x"], P_B["y0"] + P_B["d"] / 2, 0, 180), P_B["w"], P_B["d"], P_B["h"])
body = import_glb(os.path.join(OBJ, "busto21_cuerpo.glb"), Matrix(), {})
cube_me = bpy.data.meshes.new("cubo_busto")
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.035, segments=2, affect="EDGES")
bm.to_mesh(cube_me)
bm.free()
cubes = []
for i, q in enumerate(json.load(open(os.path.join(OBJ, "busto21_cubos.json")))):
    o = bpy.data.objects.new(f"cubo_busto{i}", cube_me)
    COL.objects.link(o)
    o.location = q["c"]
    o.scale = (q["e"],) * 3
    o.rotation_euler = q["rot"]
    cubes.append(o)
bpy.context.view_layer.update()
mn, mx = bbox(body)
c0 = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
Mb = (L3.M(P_B["x"] + E("BUSTO_DX", "0.15"), P_B["y0"] + P_B["d"] / 2 + E("BUSTO_DY", "0.0"), P_B["h"], E("BUSTO_YAW", "55"))
      @ Matrix.Scale(E("BUSTO", "2.32"), 4) @ Matrix.Translation(-c0))
for o in body + cubes:
    o.matrix_world = Mb @ o.matrix_world
for o in body:
    o.data.materials.clear()
    o.data.materials.append(M["metal_bust"])
    for p in o.data.polygons:
        p.use_smooth = True
cube_me.materials.append(M["metal_bust"])
STATION_OBJS.extend(cubes)

# ---------------------------------------------------------------- luces
SPOTS = []
AREAS = []
LIGHT_COLOUR = (1.0, 0.93, 0.86)


def spot(pos, aim, energy, cone=40, blend=0.8, radius=0.15):
    SPOTS.append((tuple(pos), tuple(aim), energy, cone, blend, radius))


def area(pos, aim, size, energy, colour=None, camera=False):
    AREAS.append((tuple(pos), tuple(aim), size, energy, colour, camera))


def foco(lado, x, y, z, aim=None, energy=150.0, cone=60, blend=0.6, visible=True, radius=0.04):
    """Foco empotrado en el plafón (z) en coordenadas del lado; aim en coordenadas del lado."""
    p = lado.p(x, y, z)
    if visible:
        cyl(p.x, p.y, z - 0.004, z, 0.055, "gap", seg=24)
        cyl(p.x, p.y, z - 0.006, z - 0.004, 0.035, "downlight", seg=24)
    a = lado.p(*(aim or (x, y, 0.0)))
    spot((p.x, p.y, z - 0.03), (a.x, a.y, a.z), energy, cone, blend, radius)


def fila(lado, x0, x1, y, z, paso, **kw):
    n = max(1, round((x1 - x0) / paso))
    for i in range(n):
        foco(lado, x0 + (x1 - x0) * (i + 0.5) / n, y, z, **kw)


def bano(lado, x0, x1, y, z, normal_y=-1, paso=2.4, energy=90.0, cone=100):
    """Bañadores ocultos en una ranura del plafón junto a un muro de frente (cara hacia -y)."""
    n = max(1, round((x1 - x0) / paso))
    for i in range(n):
        x = x0 + (x1 - x0) * (i + 0.5) / n
        foco(lado, x, y - 0.5, z, aim=(x, y + 0.9, 0.5), energy=energy, cone=cone, blend=1.0, visible=False)


for k, L in enumerate(LADOS):
    a, b = EXT[k]
    fila(L, a + 2.0, b - 2.0, 2.0, H, 4.0, energy=170.0, cone=55, blend=0.5)
# muros de madera entre pieza y pieza: focos junto al muro que lo bañan de arriba abajo (ritmo de luz al caminar)
for L, x0, x1, y in FACHADAS:
    n = max(1, round((x1 - x0) / 2.2))
    for i in range(n):
        x = x0 + (x1 - x0) * (i + 0.5) / n
        foco(L, x, y - 0.45, H, aim=(x, y + 0.6, 0.4), energy=E("BANO_MADERA", "230"), cone=80, blend=0.95)

# logo: tres focos en el plafón del nicho rozando el mármol, y dos más para los charcos del piso junto al muro
for x in (xl - 2.2, xl, xl + 2.2):
    foco(L0, x, NY - 0.65, HS, aim=(x, NY - 0.05, 1.6), energy=E("LOGO_E", "260"), cone=62, blend=0.85)
    foco(L0, x, NY - 1.0, HS, aim=(x, NY - 0.9, 0.0), energy=420.0, cone=50, blend=0.7, visible=False)
for x in (xl - 4.4, xl + 4.4):
    foco(L0, x, NF + 0.6, HS, aim=(x, NY - 0.6, 0.0), energy=380.0, cone=46, blend=0.7, visible=False)
pa, pb = L0.p(xl, NF - 1.5, 3.2), L0.p(xl, NY, 1.8)
area(pa, pb, (9.0, 1.0), E("LOGO_FILL", "120"))

# busto: tres focos rozando el muro de concreto, luz principal sobre la pieza, pasillos laterales
for x in (-2.65, 0.0, 2.65):
    foco(L3, x, BY - 0.6, BH, aim=(x, BY - 0.02, 1.8), energy=E("BUSTO_MURO", "150"), cone=70, blend=1.0)
for sgn in (-1, 1):
    for y in (9.0, 11.2, 13.2):
        foco(L3, sgn * 7.2, y, BH, energy=160.0, cone=56, blend=0.5)
    bano(L3, sgn * BLK if sgn > 0 else -BW, BW if sgn > 0 else -BLK, BE, BH, energy=60.0)
spot(L3.p(-2.6, 2.2, H - 0.05), L3.p(0.0, 4.8, 2.4), E("BUSTO_KEY", "1100"), 32, 0.9, 0.6)
spot(L3.p(2.8, 2.6, H - 0.05), L3.p(0.3, 4.8, 2.2), 420.0, 36, 0.9, 0.3)
spot(L3.p(0.0, 6.6, BH - 0.05), L3.p(0.0, 4.8, 2.6), 380.0, 40, 0.9, 0.3)

# computadora: pasillo con focos al centro, bañadores en los muros, luz sobre la pieza
for y in (5.0, 8.8, 12.6, 16.4, 20.0):
    if y < WE - 0.5:
        foco(L0, xw - 0.65, y, H, energy=230.0, cone=55, blend=0.5)
foco(L0, xw - 0.65, WE - 0.7, H, aim=(xw - 0.65, WE, 1.8), energy=520.0, cone=80, blend=1.0, visible=False)
spot(L0.p(xw - 3.0, 2.0, H - 0.05), L0.p(xw + P_W["u"], 4.0, 1.6), 700.0, 34, 0.9, 0.2)
spot(L0.p(xw + 1.2, 2.4, H - 0.05), L0.p(xw + P_W["u"], 4.0, 1.4), 260.0, 40, 0.9, 0.3)
# cubo: sala alta, focos rozando el muro del fondo, pasillo a la izquierda, luz sobre el cubo
for x in (KR + 2.2, KR + 5.6, KR + 9.0):
    foco(L1, x, KB - 0.6, H_ALTO, aim=(x, KB - 0.02, 2.2), energy=E("SALA_MURO", "140"), cone=72, blend=1.0)
for y in (12.0, 16.0, 20.0, 23.6):
    if y < KE - 0.5:
        foco(L1, (KL + KR) / 2, y, H_ALTO, energy=420.0, cone=46, blend=0.5)
foco(L1, (KL + KR) / 2, KE - 0.7, H_ALTO, aim=((KL + KR) / 2, KE, 1.8), energy=520.0, cone=80, blend=1.0, visible=False)
cub = L1.p(xk + P_K["u"], P_K["y0"] + P_K["d"] / 2, 2.2)
spot(L1.p(xk + 0.5, 2.6, H - 0.05), cub, 1500.0, 30, 0.9, 0.2)
spot(L1.p(xk + 6.0, 3.6, H - 0.05), cub, 500.0, 36, 0.9, 0.3)
# gráfica: sala alta, focos rozando el muro, pasillo a la derecha
for x in (FIN - 2.4, FIN - 5.6, FIN - 8.8, FIN - 12.0):
    foco(L2, x, BACK3 - 0.6, H_ALTO, aim=(x, BACK3 - 0.02, 2.2), energy=E("SALA_MURO", "140"), cone=72, blend=1.0)
for y in (7.0, 9.6):
    foco(L2, (FIN + CR3) / 2, y, H_ALTO, energy=420.0, cone=46, blend=0.5)
foco(L2, (FIN + CR3) / 2, BACK3 - 0.7, H_ALTO, aim=((FIN + CR3) / 2, BACK3, 1.8), energy=520.0, cone=80, blend=1.0, visible=False)
gr = L2.p(xc - 3.46, 6.2, 2.0)
spot(L2.p(xc - 0.8, 2.4, H - 0.05), gr, 1500.0, 30, 0.9, 0.2)
spot(L2.p(xc - 6.5, 3.2, H - 0.05), gr, 420.0, 36, 0.9, 0.3)


def relleno(lado, pos, aim, size, energy):
    """Luz suave de frente (atrás y arriba de la cámara): ni la cámara ni los reflejos la ven."""
    area(lado.p(*pos), lado.p(*aim), size, energy)


relleno(L3, (0.0, 0.3, 3.8), (0.0, 4.7, 1.5), (5.0, 2.0), E("FILL_BUSTO", "240"))
relleno(L0, (xw - 1.2, 0.3, 3.8), (xw + P_W["u"], 4.1, 1.3), (4.0, 2.0), E("FILL_WEB", "200"))
relleno(L1, (xk + 2.4, 0.6, 4.4), (xk + P_K["u"], 6.0, 2.0), (4.0, 2.0), E("FILL_CUBO", "300"))
relleno(L2, (xc - 2.6, 0.6, 4.4), (xc - 3.46, 6.2, 1.8), (4.0, 2.0), E("FILL_CAMP", "300"))
# ---------------------------------------------------------------- merge by material; planar UVs in metres where none were set
merged = {}
for ob, key in PARTS:
    merged.setdefault(key, []).append(ob)
FINAL = {}
KEEP_UV = {"screen", "glass", "glass_ui", "thumb0", "thumb1", "thumb2", "gunmetal", "gunhead"}
for key, obs in merged.items():
    hand = set(id(o) for o in WALL_UV.get(key, []))
    bm = bmesh.new()
    for ob in obs:
        me = ob.data
        if not me.uv_layers:
            uvl = me.uv_layers.new(name="uv")
            if key not in KEEP_UV:
                for poly in me.polygons:
                    n = poly.normal
                    axis = max(range(3), key=lambda i: abs(n[i]))
                    for li in poly.loop_indices:
                        co = me.vertices[me.loops[li].vertex_index].co
                        uvl.data[li].uv = (co.x, co.y) if axis == 2 else ((co.y, co.z) if axis == 0 else (co.x, co.z))
        else:
            me.uv_layers[0].name = "uv"
        bm.from_mesh(me)
    me = bpy.data.meshes.new(key)
    bm.to_mesh(me)
    bm.free()
    final = bpy.data.objects.new(key, me)
    COL.objects.link(final)
    me.materials.append(M[key])
    for ob in obs:
        bpy.data.objects.remove(ob, do_unlink=True)
    FINAL[key] = final
print("objects", len(FINAL), "triangles", sum(sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in FINAL.values()))

for (pos, aim, energy, cone, blend, radius) in SPOTS:
    data = bpy.data.lights.new("spot", "SPOT")
    data.energy = energy
    data.color = LIGHT_COLOUR
    data.spot_size = math.radians(cone)
    data.spot_blend = blend
    data.shadow_soft_size = radius
    ob = bpy.data.objects.new("spot", data)
    COL.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
for (pos, aim, size, energy, colour, camera) in AREAS:
    data = bpy.data.lights.new("fill", "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size
    data.energy = energy
    data.color = colour or LIGHT_COLOUR
    ob = bpy.data.objects.new("fill", data)
    ob.visible_camera = camera
    ob.visible_glossy = False
    ob.visible_transmission = False
    COL.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
print("lights", len(SPOTS), "fills", len(AREAS))
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.006, 0.006, 0.006, 1)
SC.world = world

SC.render.engine = "CYCLES"
if os.environ.get("MOTOR") == "WORKBENCH":
    SC.render.engine = "BLENDER_WORKBENCH"
    SC.display.shading.light = "STUDIO"
    SC.display.shading.color_type = os.environ.get("COLOR_WB", "MATERIAL")
if os.environ.get("GPU") == "1":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == kind]
            if devs:
                for d in prefs.devices:
                    d.use = d.type == kind
                print("GPU", kind, [d.name for d in devs], flush=True)
                break
        except TypeError:
            continue
    SC.cycles.device = "GPU"
else:
    SC.cycles.device = "CPU"
    SC.render.threads_mode = "FIXED"
    SC.render.threads = 2
SC.cycles.max_bounces = 8
SC.cycles.diffuse_bounces = 4
SC.cycles.glossy_bounces = 4
SC.cycles.transmission_bounces = 8
SC.cycles.transparent_max_bounces = 16
SC.cycles.sample_clamp_indirect = 8.0
SC.cycles.use_adaptive_sampling = True
SC.cycles.adaptive_threshold = E("UMBRAL", "0.012")
SC.cycles.use_denoising = True
SC.cycles.denoiser = "OPENIMAGEDENOISE"
SC.cycles.denoising_use_gpu = os.environ.get("GPU") == "1"
SC.view_settings.view_transform = "AgX"
SC.view_settings.look = "AgX - Base Contrast"
SC.view_settings.exposure = E("EXPOSURE", "1.35")
SC.cycles.samples = int(E("SPP", "64"))
FMT = os.environ.get("FORMATO", "h")
RX = int(E("RX", "1920" if FMT == "h" else "1080"))
RY = int(E("RY", "1080" if FMT == "h" else "1920"))
SC.render.resolution_x, SC.render.resolution_y = RX, RY
SC.render.image_settings.file_format = "JPEG"
SC.render.image_settings.quality = 94
A = RX / RY

# ================================================================ cámara y modos
cam_data = bpy.data.cameras.new("cam")
CAM = bpy.data.objects.new("cam", cam_data)
COL.objects.link(CAM)
SC.camera = CAM
cam_data.dof.use_dof = os.environ.get("DOF", "1") == "1"
cam_data.dof.aperture_fstop = E("FSTOP", "5.6")
cam_data.clip_start = 0.05
cam_data.clip_end = 200
FOCO = {"inicio": 6.0, "busto": 4.9, "web": 4.0, "experiencias": 6.9, "campanas": 7.1}


def ventana(st):
    if A >= 1:
        return camino4.ventana_ref(st["f"], st["vx"], st["vy"], A)
    return camino4.ventana_cel(st["f"], st["vx"], st["vy"], st["caja"], st["yc"], arriba=st["arriba"], margen=st["margen"], aspect=A)


def c_stop(i):
    st = STOPS[i % len(STOPS)]
    return CIRC.c_de(st["k"], st["x"]) + (i // len(STOPS)) * CIRC.c_total


def cuadro(c, e, a, b):
    pos, yaw = CIRC.pose(c)
    d = Matrix.Rotation(math.radians(yaw), 3, "Z") @ Vector((0.0, 1.0, 0.0))
    fa, fb = 1 / FOCO[a["id"]], 1 / FOCO[b["id"]]
    return dict(eye=Vector((pos.x, pos.y, a["h"] + (b["h"] - a["h"]) * e)), dir=d,
                win=camino4.lerp_ventana(ventana(a), ventana(b), e), focus=1 / (fa + (fb - fa) * e))


def set_cam(fr):
    CAM.location = fr["eye"]
    CAM.rotation_euler = fr["dir"].to_track_quat("-Z", "Y").to_euler()
    u0, u1, v0, v1 = fr["win"]
    w, h = u1 - u0, v1 - v0
    if A >= 1:
        cam_data.sensor_fit = "HORIZONTAL"
        cam_data.sensor_width = 36
        cam_data.lens = 36 / w
        big = w
    else:
        cam_data.sensor_fit = "VERTICAL"
        cam_data.sensor_height = 36
        cam_data.lens = 36 / h
        big = h
    cam_data.shift_x = (u0 + u1) / 2 / big
    cam_data.shift_y = (v0 + v1) / 2 / big
    cam_data.dof.focus_distance = fr["focus"]


def segmentos():
    segs = []
    n_st = len(STOPS)
    for i in range(n_st):
        a, b = STOPS[i], STOPS[(i + 1) % n_st]
        c0, c1 = c_stop(i), c_stop(i + 1)
        n = int(min(E("MAXF", "200"), max(E("MINF", "100"), round((c1 - c0) / E("PASO", "0.12")))))
        frames = []
        for j in range(n + 1):
            e = camino4.ease(j / n)
            frames.append(cuadro(c0 + (c1 - c0) * e, e, a, b))
        segs.append(dict(desde=a["id"], hasta=b["id"], frames=frames))
    return segs


def render_to(path):
    SC.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("cuadro", os.path.basename(path), round(time.time() - t, 1), "s", flush=True)


FMT = os.environ.get("FORMATO", "h")
if MODE != "blend":
    os.makedirs(OUT, exist_ok=True)
if MODE == "tomas":
    names = os.environ.get("TOMAS")
    for i, st in enumerate(STOPS):
        if names and st["id"] not in names.split(","):
            continue
        set_cam(cuadro(c_stop(i), 0.0, st, st))
        render_to(os.path.join(OUT, f"{st['id']}_{FMT}.jpg"))
elif MODE == "plan":
    segs = segmentos()
    json.dump([dict(desde=s_["desde"], hasta=s_["hasta"], n=len(s_["frames"])) for s_ in segs], open(os.path.join(OUT, f"tramos_{FMT}.json"), "w"), indent=1)
    print("plan", [len(s_["frames"]) for s_ in segs])
elif MODE == "tramo":
    segs = segmentos()
    k = int(ARGS[2])
    fr = segs[k]["frames"]
    a = int(ARGS[3]) if len(ARGS) > 3 else 0
    b = int(ARGS[4]) if len(ARGS) > 4 else len(fr)
    step = int(ARGS[5]) if len(ARGS) > 5 else 1
    json.dump([dict(desde=s_["desde"], hasta=s_["hasta"], n=len(s_["frames"])) for s_ in segs], open(os.path.join(OUT, f"tramos_{FMT}.json"), "w"), indent=1)
    for j in range(a, min(b, len(fr)), step):
        set_cam(fr[j])
        render_to(os.path.join(OUT, f"{FMT}_t{k}_{j:04d}.jpg"))
elif MODE == "blend":
    set_cam(cuadro(c_stop(0), 0.0, STOPS[0], STOPS[0]))
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
