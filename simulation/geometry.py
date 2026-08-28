"""
simulation/geometry.py
========================
Construccion de la geometria fija de la escena: piso principal y
recipiente/tolva (paredes + tolva inclinada + compuerta central).

Todas las funciones retornan los IDs de los cuerpos creados, para que
otros modulos (por ejemplo discharge.py en la Fase 4) puedan referenciar
la compuerta y quitarla/desplazarla.

Convencion geometrica del recipiente: el "nivel de piso" del recipiente
(donde la punta de la tolva / la compuerta toca, z = esa cota) es
P.BUCKET_BASE_ELEVATION. Desde ahi, las DOS PAREDES INCLINADAS de la
tolva (agregadas en la Fase 7, reemplazando el fondo plano con repisas
de las Fases 3-6) suben en diagonal hasta encontrarse con las paredes
verticales del recipiente ("el barril"), que a su vez suben desde ahi
hasta P.BUCKET_BASE_ELEVATION + compute_hopper_rise(P) + P.BUCKET_HEIGHT.

Por que tolva y no fondo plano: un fondo plano con una abertura angosta
es el diseno clasico que genera arqueo (arching) -- las particulas
forman un arco mecanico estable sobre la abertura y dejan de fluir. Una
tolva con paredes inclinadas (si el angulo es lo bastante empinado
respecto al angulo de friccion del material) hace que el material
resbale hacia la abertura por gravedad en vez de apoyarse en un fondo
horizontal -- es la solucion real que usan los silos industriales.

Por que facets (utils.facet) y no una caja rotada (utils.box con
orientation=Quaternion(...)): utils.facet() recibe los 3 vertices EXACTOS
de cada triangulo en coordenadas absolutas, sin ninguna ambiguedad sobre
convenciones de rotacion. Como no podemos ejecutar YADE nosotros mismos
para verificar el signo/sentido exacto de una rotacion con
utils.box(orientation=...), usamos facets: es la opcion que no depende
de adivinar esa convencion.

IMPORTANTE: usar facets para la tolva requiere que
simulation/engines.py incluya Bo1_Facet_Aabb() e Ig2_Facet_Sphere_ScGeom()
en el pipeline de colision -- sin eso, YADE nunca detecta el contacto
esfera-faceta y las particulas atraviesan la tolva sin chocar. Ya esta
agregado ahi, pero si en el futuro se reescribe engines.py desde cero,
no hay que olvidarlo.
"""
import math

from yade import *


def create_floor(P, material_label):
    """Piso principal: una caja fija y grande en z=0 (superficie superior)."""
    floor_body = utils.box(
        center=(0, 0, -P.FLOOR_THICKNESS / 2.0),
        extents=(P.FLOOR_SIZE / 2.0, P.FLOOR_SIZE / 2.0, P.FLOOR_THICKNESS / 2.0),
        fixed=True,
        material=material_label,
    )
    return O.bodies.append(floor_body)


def compute_hopper_rise(P):
    """
    Altura vertical (en Z) que suben las paredes inclinadas de la tolva,
    desde la punta de la abertura (en P.BUCKET_BASE_ELEVATION) hasta
    encontrarse con la pared vertical del recipiente (en
    P.BUCKET_WIDTH/2), dado el angulo configurado en
    P.HOPPER_WALL_ANGLE_DEG (medido desde la horizontal).

    Se calcula UNA sola vez aca para que create_bucket() (que construye
    la tolva) y particles.py (que necesita saber donde empieza el tramo
    vertical/"barril" para no generar particulas dentro del volumen
    inclinado) usen exactamente el mismo valor -- evita el tipo de bug
    de "umbral duplicado" que ya se dio en la Fase 5 con
    BUCKET_BASE_ELEVATION.
    """
    hw = P.BUCKET_WIDTH / 2.0
    dx = hw - P.OUTLET_WIDTH / 2.0
    if dx <= 0:
        raise ValueError("OUTLET_WIDTH debe ser menor que BUCKET_WIDTH para poder formar la tolva")
    if not (0.0 < P.HOPPER_WALL_ANGLE_DEG < 90.0):
        raise ValueError("HOPPER_WALL_ANGLE_DEG debe estar estrictamente entre 0 y 90 grados")
    return dx * math.tan(math.radians(P.HOPPER_WALL_ANGLE_DEG))


def create_bucket(P, material_label):
    """
    Construye un recipiente rectangular elevado sobre el piso principal:
      - 4 paredes laterales fijas ("el barril"), por ENCIMA de la tolva
      - 2 paredes inclinadas fijas (la tolva), convergiendo desde el
        ancho completo del recipiente hasta la abertura central de
        ancho OUTLET_WIDTH (a lo largo de X) -- constante a lo largo de
        Y, como una tolva de linea/canaleta (no piramidal)
      - 1 compuerta central fija que TAPA esa abertura (la Fase 4 la
        quita/desplaza para iniciar la descarga)

    Retorna un dict con los ids de los cuerpos; ids['gate'] es el que
    usara simulation/discharge.py.
    """
    hw = P.BUCKET_WIDTH / 2.0
    hl = P.BUCKET_LENGTH / 2.0
    t = P.BUCKET_WALL_THICKNESS
    base_z = P.BUCKET_BASE_ELEVATION
    hopper_rise = compute_hopper_rise(P)
    hopper_top_z = base_z + hopper_rise
    top_z = hopper_top_z + P.BUCKET_HEIGHT
    wall_center_z = (hopper_top_z + top_z) / 2.0
    wall_half_height = P.BUCKET_HEIGHT / 2.0

    ids = {}

    # Paredes verticales perpendiculares a Y (el barril), SOLO por encima
    # de la tolva -- cubren todo el ancho X
    for sign, name in [(-1, 'wall_y_neg'), (1, 'wall_y_pos')]:
        wall = utils.box(
            center=(0, sign * (hl + t / 2.0), wall_center_z),
            extents=(hw + t, t / 2.0, wall_half_height),
            fixed=True,
            material=material_label,
        )
        ids[name] = O.bodies.append(wall)

    # Paredes verticales perpendiculares a X (el barril), SOLO por encima
    # de la tolva
    for sign, name in [(-1, 'wall_x_neg'), (1, 'wall_x_pos')]:
        wall = utils.box(
            center=(sign * (hw + t / 2.0), 0, wall_center_z),
            extents=(t / 2.0, hl + t, wall_half_height),
            fixed=True,
            material=material_label,
        )
        ids[name] = O.bodies.append(wall)

    # Paredes inclinadas de la tolva: 2 paredes (una por lado en X), cada
    # una construida con 2 facets (un rectangulo partido en 2 triangulos),
    # desde la punta de la abertura (base_z) hasta el borde superior del
    # barril (hopper_top_z), a todo lo largo de Y (-hl a +hl).
    for sign, name in [(-1, 'hopper_neg'), (1, 'hopper_pos')]:
        tip_a = (sign * P.OUTLET_WIDTH / 2.0, -hl, base_z)
        tip_b = (sign * P.OUTLET_WIDTH / 2.0, hl, base_z)
        top_a = (sign * hw, -hl, hopper_top_z)
        top_b = (sign * hw, hl, hopper_top_z)
        facet_1 = utils.facet((tip_a, tip_b, top_b), fixed=True, material=material_label)
        facet_2 = utils.facet((tip_a, top_b, top_a), fixed=True, material=material_label)
        ids[name + '_a'] = O.bodies.append(facet_1)
        ids[name + '_b'] = O.bodies.append(facet_2)

    # Compuerta central: tapa la abertura mientras el recipiente esta
    # cerrado (sigue siendo una caja fina, igual que en fases anteriores
    # -- solo tapa el hueco entre las dos puntas de las paredes inclinadas)
    gate = utils.box(
        center=(0, 0, base_z - t / 2.0),
        extents=(P.OUTLET_WIDTH / 2.0, hl, t / 2.0),
        fixed=True,
        material=material_label,
    )
    ids['gate'] = O.bodies.append(gate)

    return ids
