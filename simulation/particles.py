"""
simulation/particles.py
=========================
Generacion de particulas con distribucion granulometrica (PSD) dentro de
un volumen rectangular (el interior del recipiente).

Metodologia de PSD (ver docs/methodology.md): se divide el rango
[D_MIN, D_MAX] en PSD_NUM_CLASSES clases con limites espaciados
GEOMETRICAMENTE (como una serie de tamices), y el diametro de cada
particula se sortea uniforme DENTRO de su clase. Es una aproximacion
razonable para una primera version; no reemplaza un ajuste calibrado
contra un tamizaje real.

Colocacion inicial: grilla 3D espaciada segun el diametro MAXIMO posible
(mas seguro/robusto para evitar solapes iniciales, a costa de dejar
espacio de sobra para las particulas mas chicas) con jitter aleatorio en
X, Y y en la altura de cada capa. No es un empaquetamiento denso
optimizado; es deliberadamente simple y robusto para esta primera
version.

Fase 7 (tolva): las particulas se generan por ENCIMA de la tolva
(dentro del tramo vertical/"barril", dejando margen sobre
geometry.compute_hopper_rise(P)) y no directamente sobre las paredes
inclinadas -- asi caen y se acomodan naturalmente dentro del embudo por
gravedad durante el asentamiento, en vez de generarse ya solapadas con
las paredes inclinadas (que ocupan una porcion angosta y variable del
ancho X segun la altura).
"""
import math

from yade import *

from simulation import geometry
from simulation import clump_shapes


def build_psd_classes(P):
    """
    Retorna una lista de PSD_NUM_CLASSES tuplas (d_low, d_high, fraccion),
    con limites de clase espaciados geometricamente entre D_MIN y D_MAX.
    """
    n = P.PSD_NUM_CLASSES
    if len(P.PSD_CLASS_FRACTIONS) != n:
        raise ValueError("PSD_CLASS_FRACTIONS debe tener PSD_NUM_CLASSES elementos")
    if abs(sum(P.PSD_CLASS_FRACTIONS) - 1.0) > 1e-6:
        raise ValueError("PSD_CLASS_FRACTIONS debe sumar 1.0")

    ratio = (P.D_MAX / P.D_MIN) ** (1.0 / n)
    edges = [P.D_MIN * (ratio ** k) for k in range(n + 1)]
    return [(edges[k], edges[k + 1], P.PSD_CLASS_FRACTIONS[k]) for k in range(n)]


def sample_diameter(classes, rng):
    """Sortea una clase segun sus fracciones y luego un diametro uniforme dentro de ella."""
    r = rng.random()
    cumulative = 0.0
    for (d_low, d_high, frac) in classes:
        cumulative += frac
        if r <= cumulative:
            return rng.uniform(d_low, d_high)
    d_low, d_high, _ = classes[-1]  # margen de redondeo de punto flotante
    return rng.uniform(d_low, d_high)


def fill_bucket_with_particles(P, material_label, rng):
    """
    Genera P.PHASE3_NUM_PARTICLES esferas con diametros segun la PSD,
    dentro del volumen interior del recipiente (ver simulation/geometry.py),
    en una grilla 3D con jitter aleatorio.

    Retorna (sphere_ids, diameters, psd_classes) para que el script
    principal pueda hacer seguimiento y reportar estadisticas.
    """
    classes = build_psd_classes(P)

    spacing = P.D_MAX * P.PHASE3_PACKING_SAFETY
    hw = P.BUCKET_WIDTH / 2.0 - spacing / 2.0
    hl = P.BUCKET_LENGTH / 2.0 - spacing / 2.0

    n_x = max(1, int((2 * hw) / spacing))
    n_y = max(1, int((2 * hl) / spacing))
    per_layer = n_x * n_y
    n_layers = math.ceil(P.PHASE3_NUM_PARTICLES / per_layer)

    # Empieza por encima de la tolva (ver docstring del modulo), no en
    # BUCKET_BASE_ELEVATION directamente -- esa cota ahora es la PUNTA de
    # la tolva, no un fondo plano.
    hopper_top_z = P.BUCKET_BASE_ELEVATION + geometry.compute_hopper_rise(P)
    base_z = hopper_top_z + spacing / 2.0
    jitter_xy = spacing * P.PHASE3_XY_JITTER_FRACTION

    sphere_ids = []
    diameters = []
    count = 0

    for layer in range(n_layers):
        z = base_z + layer * spacing + rng.uniform(0, P.PHASE3_LAYER_Z_JITTER)
        for i in range(n_x):
            for j in range(n_y):
                if count >= P.PHASE3_NUM_PARTICLES:
                    break
                x = -hw + (i + 0.5) * (2 * hw / n_x) + rng.uniform(-jitter_xy, jitter_xy)
                y = -hl + (j + 0.5) * (2 * hl / n_y) + rng.uniform(-jitter_xy, jitter_xy)
                d = sample_diameter(classes, rng)
                sid = O.bodies.append(
                    utils.sphere((x, y, z), radius=d / 2.0, material=material_label)
                )
                sphere_ids.append(sid)
                diameters.append(d)
                count += 1
            if count >= P.PHASE3_NUM_PARTICLES:
                break
        if count >= P.PHASE3_NUM_PARTICLES:
            break

    return sphere_ids, diameters, classes


def fill_bucket_with_clumps(P, material_label, rng):
    """
    Version en "piedras" (clumps, ver simulation/clump_shapes.py) de
    fill_bucket_with_particles: genera P.PHASE3_NUM_PARTICLES clumps con
    diametro NOMINAL segun la misma PSD (el diametro sorteado se usa
    como tamano de referencia de la piedra, no de una esfera pura), en
    la misma grilla 3D con jitter -- reemplaza esferas puras por piedras
    angulosas manteniendo la distribucion de tamanos.

    Diferencia clave con fill_bucket_with_particles: el espaciado de la
    grilla usa clump_shapes.FOOTPRINT_RADIUS_RATIO (~2.5x el radio
    nominal) en vez del radio de una esfera simple -- una piedra en L
    ocupa bastante mas espacio que una esfera del mismo diametro
    nominal, y sin este margen extra las piedras se solaparian entre si
    violentamente al generarse.

    Retorna (clump_ids, clump_to_members, diameters, psd_classes):
      - clump_ids      : un id por piedra (150 valores) -- USAR ESTOS
        para conteo, metricas de la pila y seguimiento de asentamiento
        (el cuerpo del clump ya trae la masa/posicion/velocidad agregada
        de sus miembros, calculada automaticamente por YADE).
      - clump_to_members: dict {clump_id: [3 ids de esferas miembro]}.
        IMPORTANTE (bug real encontrado en la Fase 8): al eliminar un
        clump anomalo con O.bodies.erase(clump_id), sus esferas miembro
        NO se eliminan solas -- quedan huerfanas en la escena, sin el
        clump que las mantenia rigidas, cayendo libremente para siempre
        y acumulando energia cinetica sin limite (nunca se detectan como
        anomalas porque no se trackean). Por eso este dict existe: el
        llamador debe pasarlo como extra_erase_map a
        monitoring.run_until_settled() para que, al eliminar un clump,
        se eliminen tambien sus miembros.
    """
    classes = build_psd_classes(P)

    spacing = P.D_MAX * clump_shapes.FOOTPRINT_RADIUS_RATIO * P.PHASE3_PACKING_SAFETY
    hw = P.BUCKET_WIDTH / 2.0 - spacing / 2.0
    hl = P.BUCKET_LENGTH / 2.0 - spacing / 2.0

    n_x = max(1, int((2 * hw) / spacing))
    n_y = max(1, int((2 * hl) / spacing))
    per_layer = n_x * n_y
    n_layers = math.ceil(P.PHASE3_NUM_PARTICLES / per_layer)

    hopper_top_z = P.BUCKET_BASE_ELEVATION + geometry.compute_hopper_rise(P)
    base_z = hopper_top_z + spacing / 2.0
    jitter_xy = spacing * P.PHASE3_XY_JITTER_FRACTION

    clump_ids = []
    clump_to_members = {}
    diameters = []
    count = 0

    for layer in range(n_layers):
        z = base_z + layer * spacing + rng.uniform(0, P.PHASE3_LAYER_Z_JITTER)
        for i in range(n_x):
            for j in range(n_y):
                if count >= P.PHASE3_NUM_PARTICLES:
                    break
                x = -hw + (i + 0.5) * (2 * hw / n_x) + rng.uniform(-jitter_xy, jitter_xy)
                y = -hl + (j + 0.5) * (2 * hl / n_y) + rng.uniform(-jitter_xy, jitter_xy)
                d = sample_diameter(classes, rng)
                r = d / 2.0

                sphere_list = clump_shapes.build_member_spheres(utils, (x, y, z), r, material_label)
                clump_id, this_member_ids = O.bodies.appendClumped(sphere_list)

                clump_ids.append(clump_id)
                clump_to_members[clump_id] = list(this_member_ids)
                diameters.append(d)
                count += 1
            if count >= P.PHASE3_NUM_PARTICLES:
                break
        if count >= P.PHASE3_NUM_PARTICLES:
            break

    return clump_ids, clump_to_members, diameters, classes
