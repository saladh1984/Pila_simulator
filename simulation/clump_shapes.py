"""
simulation/clump_shapes.py
=============================
Definicion de la forma de "piedra" (clump) usada en el pipeline completo
de la Fase 8 (paso 2) -- misma forma validada en el "hello world" de
clumps (Fase 8, paso 1: simulation/phase8_clumps_hello_world.py), pero
centralizada aca para que el pipeline completo (particles.py) la use sin
duplicar la definicion.

Forma: 3 esferas en arreglo triangular/asimetrico (no colineales, radios
distintos entre si), para que el resultado sea claramente no-esferico --
no deberia rodar libremente como una esfera perfecta. Los offsets y
radios estan expresados como RATIOS de un radio nominal r (no valores
absolutos), para poder escalar el tamano de cada piedra segun la PSD
(igual que antes se sorteaba un diametro de esfera por PSD, ahora ese
diametro se usa como tamano nominal de la piedra).
"""

MEMBER_OFFSETS_AND_RADIUS_RATIOS = [
    ((0.0, 0.0, 0.0), 1.0),
    ((1.6, 0.0, 0.0), 0.85),
    ((0.5, 0.0, 1.5), 0.7),
]

# Radio aproximado del "bounding" del clump medido desde el primer
# miembro, en unidades del radio nominal r -- usado SOLO para calcular
# un espaciado inicial seguro entre piedras distintas (evitar solapes
# violentos al generarlas), no es una medida geometrica exacta del
# volumen real de la piedra.
FOOTPRINT_RADIUS_RATIO = 2.5


def build_member_spheres(utils_module, center, nominal_radius, material_label):
    """
    Retorna la lista de objetos esfera (SIN appendear a O.bodies todavia)
    para una piedra centrada en 'center' con radio nominal
    'nominal_radius', lista para pasar directo a
    O.bodies.appendClumped(...) (que crea y agrupa los miembros en un
    solo paso -- ver nota en phase8_clumps_hello_world.py sobre por que
    NO es O.bodies.appendClump).
    """
    cx, cy, cz = center
    r = nominal_radius
    return [
        utils_module.sphere(
            (cx + ox * r, cy + oy * r, cz + oz * r),
            radius=rr * r,
            material=material_label,
        )
        for (ox, oy, oz), rr in MEMBER_OFFSETS_AND_RADIUS_RATIOS
    ]
