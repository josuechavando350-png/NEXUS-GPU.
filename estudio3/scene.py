"""Estudio Nexus: recorrido en circuito con las cinco piezas (logo NX, chatbots, páginas web, experiencias 3D, campañas).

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

H = 4.2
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
    col = mix(nt, base, (0.96, 0.92, 0.88, 1.0))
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
    hsv.inputs["Value"].default_value = E("MAD_VAL", "0.62")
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
    nt.links.new(mix(nt, c, (*tint, 1.0)), b.inputs["Base Color"])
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
    col.inputs["B"].default_value = srgb(98, 94, 90)
    nt.links.new(col.outputs["Result"], b.inputs["Base Color"])
    r = tex(nt, vd, tx("concrete_floor_worn_001_rough_2k.jpg"), False).outputs["Color"]
    nt.links.new(remap(nt, r, E("PISO_R0", "0.10"), E("PISO_R1", "0.34")), b.inputs["Roughness"])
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
    ramp.color_ramp.elements[0].color = (0.05, 0.043, 0.037, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.15, 0.135, 0.12, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(remap(nt, nz.outputs["Fac"], 0.48, 0.72), b.inputs["Roughness"])
    b.inputs["Metallic"].default_value = 0.45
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
    b.inputs["Emission Strength"].default_value = E("LETEM", "0.18")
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
    "marble_wall": m_marble("muro_marmol", 5.2, (0.55, 0.55, 0.55)),
    "marble": m_marble("pedestal_marmol", 2.4, (0.48, 0.47, 0.46), "obj", 0.04),
    "stone": m_marble("piedra", 1.6, (E("PIEDRA", "1.25"), E("PIEDRA", "1.25") * 0.98, E("PIEDRA", "1.25") * 0.96), "obj", 0.12),
    "concrete": m_concrete(),
    "wood": m_wood(),
    "floor": m_floor(),
    "ceiling": m_ceiling(),
    "gap": m_plain("junta", (8, 8, 8), 0.9),
    "orange": m_orange(0.12),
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


# ---------------------------------------------------------------- architecture
X0, X1 = -HEAD_OUT, HEAD_OUT
quad((X0, NICHE[2], 0), (X1, NICHE[2], 0), (X1, NORTH, 0), (X0, NORTH, 0), "floor",
     uv=((X0, NICHE[2]), (X1, NICHE[2]), (X1, NORTH), (X0, NORTH)))
quad((X0, NICHE[2], H), (X0, NORTH, H), (X1, NORTH, H), (X1, NICHE[2], H), "ceiling")

nx0, nx1, ny = NICHE
sx0, sx1, sy0, sy1 = STEM
hx0, hx1, hy0, hy1 = HEAD
OUTER = [  # counter-clockwise; each face looks into the building
    ((-LOBBY_X, LOBBY_Y0), (nx0, LOBBY_Y0), "wood"),
    ((nx0, LOBBY_Y0), (nx0, ny), "wood"),
    ((nx0, ny), (nx1, ny), "marble_wall"),
    ((nx1, ny), (nx1, LOBBY_Y0), "wood"),
    ((nx1, LOBBY_Y0), (LOBBY_X, LOBBY_Y0), "wood"),
    ((LOBBY_X, LOBBY_Y0), (LOBBY_X, PASS_Y), "wood"),
    ((LOBBY_X, PASS_Y), (HEAD_OUT, PASS_Y), "marble_wall"),      # end of the head corridor, seen from the north hall
    ((HEAD_OUT, PASS_Y), (HEAD_OUT, NORTH), "wood"),
    ((HEAD_OUT, NORTH), (-HEAD_OUT, NORTH), "marble_wall"),
    ((-HEAD_OUT, NORTH), (-HEAD_OUT, PASS_Y), "wood"),
    ((-HEAD_OUT, PASS_Y), (-LOBBY_X, PASS_Y), "marble_wall"),
    ((-LOBBY_X, PASS_Y), (-LOBBY_X, LOBBY_Y0), "wood"),
]
CORE = [  # clockwise; faces look out
    ((sx1, sy0), (sx0, sy0), "concrete"),     # stem south face: the chatbots panel
    ((sx0, sy0), (sx0, sy1), "concrete"),
    ((sx0, sy1), (hx0, hy0), "marble_wall"),       # end of the west stem corridor
    ((hx0, hy0), (hx0, hy1), "concrete"),
    ((hx0, hy1), (hx1, hy1), "concrete"),     # head north face: experiencias and campañas
    ((hx1, hy1), (hx1, hy0), "concrete"),
    ((hx1, hy0), (sx1, sy1), "marble_wall"),       # end of the east stem corridor
    ((sx1, sy1), (sx1, sy0), "concrete"),
]
for a, b, key in OUTER + CORE:
    wall(a, b, key)


def foot(a, b):
    """Shadow gap at the foot of a wall: a thin dark band 2.5 cm high, just proud of the face."""
    a, b = Vector((*a, 0)), Vector((*b, 0))
    d = (b - a).normalized()
    n = Vector((-d.y, d.x, 0)) * 0.004
    quad((b.x + n.x, b.y + n.y, 0.0), (a.x + n.x, a.y + n.y, 0.0), (a.x + n.x, a.y + n.y, 0.025), (b.x + n.x, b.y + n.y, 0.025), "gap")


for a, b, key in OUTER + CORE:
    foot(a, b)

# ---------------------------------------------------------------- lights
SPOTS = []
AREAS = []


def area(pos, aim, size, energy, colour=None, camera=False):
    """Soft rectangular fill, hidden from the camera."""
    AREAS.append((pos, aim, size, energy, colour, camera))


LIGHT_COLOUR = (1.0, 0.93, 0.86)


def downlight(x, y, aim=None, energy=150.0, cone=70, blend=0.6, radius=0.04, visible=True):
    if visible:
        cyl(x, y, H - 0.004, H, 0.055, "gap", seg=24)
        cyl(x, y, H - 0.006, H - 0.004, 0.035, "downlight", seg=24)
    SPOTS.append(((x, y, H - 0.03), aim or (x, y, 0.0), energy, cone, blend, radius))


def row(p0, p1, spacing, **kw):
    p0, p1 = Vector(p0), Vector(p1)
    n = max(1, round((p1 - p0).length / spacing))
    for i in range(n):
        p = p0 + (p1 - p0) * ((i + 0.5) / n)
        downlight(p.x, p.y, **kw)


def wash(p0, p1, normal, spacing=2.4, offset=0.5, energy=95.0, cone=100, aim_z=0.4, reach=0.9, blend=1.0):
    """Hidden wall washers in a ceiling slot along the wall: soft light down the wall, no visible fixtures."""
    p0, p1, nrm = Vector(p0), Vector(p1), Vector(normal)
    n = max(1, round((p1 - p0).length / spacing))
    for i in range(n):
        p = p0 + (p1 - p0) * ((i + 0.5) / n) + nrm * offset
        downlight(p.x, p.y, aim=(p.x - nrm.x * reach, p.y - nrm.y * reach, aim_z), energy=energy, cone=cone, blend=blend, visible=False)


def wall_fill(p0, p1, normal, offset=1.4, energy=22.0, length=3.6, z=None):
    """Long soft area lights near the ceiling aimed at a wall: an even wash without scallops."""
    p0, p1, nrm = Vector((*p0, 0)), Vector((*p1, 0)), Vector((*normal, 0))
    n = max(1, round((p1 - p0).length / length))
    for i in range(n):
        p = p0 + (p1 - p0) * ((i + 0.5) / n) + nrm * offset
        p.z = H - 0.15 if z is None else z
        target = p0 + (p1 - p0) * ((i + 0.5) / n)
        target.z = 1.4
        area((p.x, p.y, p.z), (target.x, target.y, target.z), (length * 0.9, 0.25), energy)


# corridors: a centre row for the floor pools, soft washes on both walls
for sgn in (1, -1):
    cx = sgn * (sx1 + LOBBY_X) / 2
    row((cx, 1.5), (cx, sy1 - 0.5), 4.6, energy=200.0, cone=52, blend=0.45)
    wash((sgn * LOBBY_X, 0.3), (sgn * LOBBY_X, PASS_Y), (-sgn, 0))
    wash((sgn * sx1, 0.3), (sgn * sx1, sy1), (sgn, 0))
    wash((sgn * sx1, sy1), (sgn * hx1, hy0), (0, -1), spacing=1.2, energy=260.0)
    hcx = sgn * (hx1 + HEAD_OUT) / 2
    row((hcx, PASS_Y + 1.2), (hcx, hy1), 4.6, energy=200.0, cone=52, blend=0.45)
    wash((sgn * HEAD_OUT, PASS_Y), (sgn * HEAD_OUT, hy1), (-sgn, 0))
    wash((sgn * hx1, hy0), (sgn * hx1, hy1), (sgn, 0))
    wash((sgn * LOBBY_X, PASS_Y), (sgn * HEAD_OUT, PASS_Y), (0, 1), spacing=1.2, energy=260.0)
# north hall
wash((-HEAD_OUT, NORTH), (HEAD_OUT, NORTH), (0, -1), spacing=2.8, energy=60.0)
wash((hx0, hy1), (hx1, hy1), (0, 1), spacing=2.0, offset=1.0, energy=70.0, cone=110, blend=1.0, aim_z=0.6, reach=0.8)
for y in (29.2, 32.4):
    row((-HEAD_OUT + 1.6, y), (HEAD_OUT - 1.6, y), 4.6, energy=150.0, cone=52, blend=0.45)
# lobby
wash((-LOBBY_X, -0.4), (-LOBBY_X, LOBBY_Y0), (1, 0))
wash((LOBBY_X, -0.4), (LOBBY_X, LOBBY_Y0), (-1, 0))
wash((sx0, sy0), (sx1, sy0), (0, -1), spacing=1.9, offset=1.0, energy=110.0, cone=110, blend=1.0, aim_z=0.6, reach=0.8)
for y, e in ((-4.2, 150.0), (-7.6, 120.0), (-11.0, 70.0)):
    row((-LOBBY_X + 1.6, y), (LOBBY_X - 1.6, y), 4.4, energy=e, cone=52, blend=0.45)
# bounce on the ceiling: hidden up-facing panels, so the ceiling reads dark grey like in the references instead of black


def ceil_fill(x0, x1, y0, y1, per_m2=1.6):
    w, d = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    area((cx, cy, 0.35), (cx, cy, H), (w, d), per_m2 * w * d)


# the NX niche: three downlights close to the marble, grazing it
for x in (-2.6, 0.0, 2.6):
    downlight(x, ny + 0.55, aim=(x, ny + 0.05, 1.5), energy=200.0, cone=58, blend=0.8)
    downlight(x, ny + 0.9, aim=(x, ny + 1.2, 0.0), energy=220.0, cone=44, blend=0.5, visible=False)


# ---------------------------------------------------------------- piezas nuevas
STATION_OBJS = []
CAMS = {}   # tomas "héroe": la misma cámara que la imagen de referencia de cada pieza


def import_glb(path, matrix, remat):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    roots = [o for o in new if o.parent is None]
    for o in roots:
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


def spot(pos, aim, energy, cone=40, blend=0.8, radius=0.15):
    SPOTS.append((pos, aim, energy, cone, blend, radius))


# Cámaras héroe: posición, matriz de rotación (mundo <- cámara de Blender), focal en px y tamaño de la imagen de referencia
def hero(name, loc, rot3, f, W, Hh, cx=None, cy=None):
    CAMS[name] = dict(loc=Vector(loc), rot=rot3, f=f, W=W, H=Hh, cx=W / 2 if cx is None else cx, cy=Hh / 2 if cy is None else cy)


def level_rot(yaw):
    """Cámara a nivel que mira hacia +y girada 'yaw' alrededor de z (Blender: -z de la cámara es la vista)."""
    return Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(math.pi / 2, 3, "X")


# --- Inicio: letras NX y pieza naranja en el muro del nicho (el GLB tiene el muro en y = 6, cámara en el origen a 1.78 m)
nx0, nx1, ny = NICHE
import_glb(os.path.join(OBJ, "logo_nx_inicio.glb"), Matrix.Translation((0, ny + 6.0, 0)) @ Matrix.Rotation(math.pi, 4, "Z"),
           {"marmol_blanco": "marble_white", "naranja": "orange"})
hero("inicio", (0, ny + 6.0, 1.78), level_rot(math.pi), 157.0 * 6.0, 1672, 941)

# --- Chatbots: busto sobre el pedestal frente a la cara sur del núcleo
BX, BY, BH = 0.0, -1.95, 0.98
pedestal(frame_at(BX, BY, 180), 3.9, 1.3, BH)
SB = E("BUSTO", "2.25")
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
# el busto se gira 25° para que su vista de referencia quede de frente al vestíbulo, y se apoya en el pedestal
Mb = Matrix.Translation((BX + E("BUSTO_DX", "0.15"), BY, BH)) @ Matrix.Rotation(math.radians(25), 4, "Z") @ Matrix.Scale(SB, 4) @ Matrix.Translation(-c0)
for o in body + cubes:
    o.matrix_world = Mb @ o.matrix_world
    o.data.materials.clear() if o.data.users == 1 else None
for o in body:
    o.data.materials.append(M["metal_bust"])
    for p in o.data.polygons:
        p.use_smooth = True
cube_me.materials.append(M["metal_bust"])
STATION_OBJS.extend(cubes)
spot((-2.4, -4.6, H - 0.05), (-0.3, BY, BH + 1.6), 1100.0, 34, 0.9, 0.15)
spot((-3.2, -2.6, H - 0.05), (-0.6, BY, BH + 0.5), 380.0, 34, 0.9, 0.15)
spot((1.4, -4.4, H - 0.05), (0.3, BY, BH + 1.2), 260.0, 44, 0.9, 0.3)
spot((2.2, -0.6, H - 0.05), (0.4, BY, BH + 2.0), 320.0, 46, 0.9, 0.2)

# --- Páginas web: computadora y cristales; cámara de la referencia a nivel, el pie se apoya en el pedestal
G = json.load(open(os.path.join(OBJ, "comp_geo.json")))
PX, PY, PH = 4.95, 5.4, 0.9
pedestal(frame_at(PX, PY, 180), 1.85, 1.05, PH)
SC_ = E("COMP", "1.8")
yaw_c = math.radians(E("COMP_YAW", "0"))
tmp = import_glb(os.path.join(OBJ, "computadora_paginas_web.glb"), Matrix(),
                 {"aluminio": "alu", "bisel": "bezel", "pantalla": "pantalla", "cristal_ui": "glass_ui", "cristal": "glass", "canto": "canto",
                  "mini1": "mini1", "mini2": "mini2", "mini3": "mini3"})
bpy.context.view_layer.update()
base = [o for o in tmp if o.name.startswith("base")]
bmn, bmx = bbox(base)
bc = Vector(((bmn.x + bmx.x) / 2, (bmn.y + bmx.y) / 2, bmn.z))
Rz = Matrix.Rotation(yaw_c, 4, "Z")
P = Vector((PX, PY, PH)) - (Rz @ (bc * SC_).to_4d()).to_3d()
Mc = Matrix.Translation(P) @ Rz @ Matrix.Scale(SC_, 4)
for o in tmp:
    if o.parent is None:
        o.matrix_world = Mc @ o.matrix_world
hero("web", P, level_rot(yaw_c), G["f"], G["W"], G["H"], G["cx"], G["cy"])
spot((PX - 1.2, PY - 2.4, H - 0.05), (PX, PY, PH + 0.6), 420.0, 40, 0.9, 0.2)
spot((PX + 1.4, PY - 1.0, H - 0.05), (PX, PY, PH + 0.4), 160.0, 50, 0.9, 0.3)

# --- Experiencias 3D: cubo de piedra; cámara de la referencia mirando al sur desde el salón norte
PZ = json.load(open(os.path.join(OBJ, "cubo_pose.json")))
CX_, CY_, CH = 6.6, 27.6, 0.72
SK = E("CUBO", "1.35")
tmp = import_glb(os.path.join(OBJ, "cubo_experiencias.glb"), Matrix(), {"marco": "stone", "acero": "steel", "hueco": "hole"})
bpy.context.view_layer.update()
kmn, kmx = bbox(tmp)
low = min((o.matrix_world @ v.co for o in tmp for v in o.data.vertices), key=lambda p: p.z)
Rz = Matrix.Rotation(math.pi, 4, "Z")
P = Vector((CX_, CY_, CH)) - (Rz @ (low * SK).to_4d()).to_3d()
Mk = Matrix.Translation(P) @ Rz @ Matrix.Scale(SK, 4)
for o in tmp:
    if o.parent is None:
        o.matrix_world = Mk @ o.matrix_world
pedestal(frame_at(CX_, CY_, 0), 1.95, 1.7, CH)
w2 = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0)))
cv2bl = Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))
hero("experiencias", P, (Rz.to_3x3() @ w2 @ cv2bl), PZ["f"], PZ["W"], PZ["H"])
spot((CX_ - 2.0, CY_ + 3.0, H - 0.05), (CX_, CY_, CH + 1.0), 650.0, 38, 0.9, 0.15)
spot((CX_ + 1.6, CY_ + 2.0, H - 0.05), (CX_, CY_, CH + 1.2), 220.0, 44, 0.9, 0.25)

# --- Campañas: barras de piedra sobre su pedestal (local: x a lo ancho, y hacia atrás, z arriba con la cara superior en 0)
CC = json.load(open(os.path.join(OBJ, "campanas_cam.json")))
S_P = 1.9
W0 = Vector((E("CAMP_X", "-6.05"), E("CAMP_Y", "28.4"), 0.72))
Mp = Matrix.Translation(W0) @ Matrix.Rotation(math.pi, 4, "Z")
import_glb(os.path.join(OBJ, "grafica_que_sube_campanas.glb"), Mp, {"barras": "stone", "pedestal": "marble", "naranja": "orange"})
Rc = Matrix(CC["R"])
tc = Vector(CC["t"])
cam_local = -(Rc.transposed() @ tc) * S_P
hero("campanas", (Mp @ cam_local.to_4d()).to_3d() if False else Mp @ cam_local, Mp.to_3x3() @ Rc.transposed() @ cv2bl, CC["f"], CC["W"], CC["H"])
cc = Mp @ Vector((0.95, 0.8, 0.8))
spot((cc.x + 2.0, cc.y + 2.6, H - 0.05), (cc.x, cc.y, 1.4), 900.0, 40, 0.9, 0.2)
spot((cc.x - 1.8, cc.y + 3.0, H - 0.05), (cc.x, cc.y, 1.2), 200.0, 46, 0.9, 0.3)

for o in STATION_OBJS:
    for p in o.data.polygons:
        p.use_smooth = p.use_smooth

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
SC.view_settings.exposure = E("EXPOSURE", "1.2")
SC.cycles.samples = int(E("SPP", "64"))
FMT = os.environ.get("FORMATO", "h")
RX = int(E("RX", "1920" if FMT == "h" else "1080"))
RY = int(E("RY", "1080" if FMT == "h" else "1920"))
SC.render.resolution_x, SC.render.resolution_y = RX, RY
SC.render.image_settings.file_format = "JPEG"
SC.render.image_settings.quality = 94
A = RX / RY

import camino  # noqa: E402

KEYS = camino.claves(CAMS)
cam_data = bpy.data.cameras.new("cam")
CAM = bpy.data.objects.new("cam", cam_data)
COL.objects.link(CAM)
SC.camera = CAM
cam_data.dof.use_dof = os.environ.get("DOF", "1") == "1"
cam_data.dof.aperture_fstop = E("FSTOP", "5.6")
cam_data.clip_start = 0.05
cam_data.clip_end = 200


def set_cam(fr):
    CAM.location = fr["eye"]
    CAM.rotation_euler = fr["dir"].to_track_quat("-Z", "Y").to_euler()
    tv = fr["tv"]
    th = tv * A
    if A >= 1:
        cam_data.sensor_fit = "HORIZONTAL"
        cam_data.sensor_width = 36
        cam_data.lens = 18 / th
    else:
        cam_data.sensor_fit = "VERTICAL"
        cam_data.sensor_height = 36
        cam_data.lens = 18 / tv
    cam_data.shift_y = fr["dy"] / (2 * max(th, tv))
    cam_data.shift_x = fr.get("dx", 0.0) / (2 * max(th, tv))
    focus = fr.get("focus")
    if focus is None:
        dg = bpy.context.evaluated_depsgraph_get()
        hit, loc, *_ = SC.ray_cast(dg, fr["eye"], fr["dir"], distance=60.0)
        focus = (loc - fr["eye"]).length if hit else 10.0
    cam_data.dof.focus_distance = focus


def key_frame(k):
    tv, dy, dx = camino.tangents([k], A)[0]
    return dict(eye=k["eye"], dir=(k["target"] - k["eye"]).normalized(), tv=tv, dy=dy, dx=dx, focus=k["focus"])


def render_to(path):
    SC.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("cuadro", os.path.basename(path), round(time.time() - t, 1), "s", flush=True)


os.makedirs(OUT, exist_ok=True) if MODE != "blend" else None
if MODE == "tomas":
    names = os.environ.get("TOMAS")
    sel = [k for k in KEYS if k["name"] and (not names or k["name"] in names.split(","))]
    for k in sel:
        set_cam(key_frame(k))
        render_to(os.path.join(OUT, f"{k['name']}_{FMT}.jpg"))
elif MODE == "cuadros":
    n = int(E("NFRAMES", "900"))
    frames, marks = camino.muestrear(KEYS, A, n)
    a, b = int(ARGS[2]), int(ARGS[3])
    step = int(ARGS[4]) if len(ARGS) > 4 else 1
    json.dump(dict(n=n, marcas=marks, formato=FMT, rx=RX, ry=RY), open(os.path.join(OUT, f"camino_{FMT}.json"), "w"), indent=1)
    for j in range(a, min(b, n), step):
        set_cam(frames[j])
        render_to(os.path.join(OUT, f"{FMT}_{j:04d}.jpg"))
elif MODE == "plan":
    segs = camino.segmentos(KEYS, A)
    json.dump([dict(desde=s_["desde"], hasta=s_["hasta"], n=len(s_["frames"])) for s_ in segs], open(os.path.join(OUT, f"tramos_{FMT}.json"), "w"), indent=1)
    print("plan", [len(s_["frames"]) for s_ in segs])
elif MODE == "tramo":
    # fotogramas [ini, fin) del tramo k; si ini/fin no se dan, el tramo completo. Guarda también el índice del recorrido.
    segs = camino.segmentos(KEYS, A)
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
    set_cam(key_frame(KEYS[0]))
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("guardado", OUT)
