"""Circuito del estudio Nexus: la cámara camina de lado alrededor de un cuadro, siempre viendo hacia afuera (de frente
a los muros), y gira en las esquinas. Ida = a la derecha. Cada parada tiene su propia ventana de imagen (centro óptico
y campo visual) sacada de su imagen de referencia; entre paradas todo se interpola suave.

Coordenadas de un lado k: la cámara recorre la línea y = 0 (x a su derecha), mira hacia +y (afuera).
"""
import math

from mathutils import Matrix, Vector

YAW = [180.0, 90.0, 0.0, -90.0]


def lado_T(k, S):
    return Matrix.Rotation(math.radians(YAW[k]), 4, "Z") @ Matrix.Translation((0.0, S, 0.0))


class Circuito:
    """Cuadro de medio lado S con esquinas redondeadas de radio r. Parámetro: metros recorridos desde el centro del lado 0."""

    def __init__(self, S, r, ang_weight=3.4):
        self.S, self.r, self.w = S, r, ang_weight
        self.recto = 2 * (S - r)
        self.arco = math.pi * r / 2
        self.lado = self.recto + self.arco                # un lado completo con su esquina
        self.total = 4 * self.lado
        # "costo" (para repartir el tiempo): los giros pesan más que los metros
        self.c_arco = self.arco + (math.pi / 2) * ang_weight
        self.c_lado = self.recto + self.c_arco
        self.c_total = 4 * self.c_lado

    def s_de(self, k, x):
        """Metros desde el inicio del circuito hasta el punto x del lado k (sobre su tramo recto)."""
        return k * self.lado + (x if x >= 0 else x)  # el lado k empieza en su centro... ver cost_de

    def c_de(self, k, x):
        """Costo acumulado hasta el punto x (recto) del lado k, contando desde el centro del lado 0."""
        # cada lado empieza (en costo) en su centro; la mitad derecha del recto, el giro, y la mitad izquierda del siguiente
        return k * self.c_lado + x

    def pose(self, c):
        """Posición (Vector, z = 0) y rumbo (yaw del lado, en grados, interpolado en los giros) para el costo c."""
        S, r = self.S, self.r
        c = c % self.c_total
        k = int(c // self.c_lado)
        q = c - k * self.c_lado            # costo dentro del lado k, medido desde su centro
        half = self.recto / 2
        if q <= half:
            x, yaw, local = q, YAW[k], None
        elif q <= half + self.c_arco:
            a = (q - half) / self.c_arco * (math.pi / 2)   # 0..90° de giro a la derecha
            # centro del arco (en coordenadas del lado k): (S - r, -r); la cámara a radio r, mirando hacia afuera
            cx, cy = S - r, -r
            local = Vector((cx + r * math.sin(a), cy + r * math.cos(a), 0.0))
            yaw = YAW[k] - math.degrees(a)
        else:
            k2 = (k + 1) % 4
            x = -half + (q - half - self.c_arco)
            return (lado_T(k2, S) @ Vector((x, 0.0, 0.0))), YAW[k2]
        if local is None:
            local = Vector((x, 0.0, 0.0))
        return (lado_T(k, S) @ local), yaw


def ease(t):
    return t * t * t * (t * (6 * t - 15) + 10)


def ventana_ref(f_n, vx, vy, aspect=16 / 9):
    """Ventana (u0, u1, v0, v1) en tangentes de la imagen de referencia: f_n = focal / ancho, centro óptico en fracción del ancho
    (vx) y del alto (vy, desde arriba)."""
    hh = 1 / aspect
    VX, VY = vx, vy * hh
    return ((0 - VX) / f_n, (1 - VX) / f_n, (VY - hh) / f_n, VY / f_n)


def ventana_cel(f_n, vx, vy, caja, yc, arriba=0.34, margen=1.10, aspect=9 / 16):
    """Ventana vertical para celular: cubre a lo ancho la caja [x0, x1] (fracciones del ancho de la referencia) y deja el
    centro de la pieza (yc, fracción del alto) a 'arriba' del alto del cuadro."""
    hh = 9 / 16
    VX, VY = vx, vy * hh
    x0, x1 = caja
    w = (x1 - x0) / f_n * margen
    uc = ((x0 + x1) / 2 - VX) / f_n
    h = w / aspect
    vp = (VY - yc * hh) / f_n
    top = vp + arriba * h
    return (uc - w / 2, uc + w / 2, top - h, top)


def lerp_ventana(a, b, e):
    """Interpola dos ventanas: centro lineal y tamaño logarítmico."""
    ca, cb = ((a[0] + a[1]) / 2, (a[2] + a[3]) / 2), ((b[0] + b[1]) / 2, (b[2] + b[3]) / 2)
    wa, wb = a[1] - a[0], b[1] - b[0]
    ha, hb = a[3] - a[2], b[3] - b[2]
    cx = ca[0] + (cb[0] - ca[0]) * e
    cy = ca[1] + (cb[1] - ca[1]) * e
    w = math.exp(math.log(wa) + (math.log(wb) - math.log(wa)) * e)
    h = math.exp(math.log(ha) + (math.log(hb) - math.log(ha)) * e)
    return (cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2)
