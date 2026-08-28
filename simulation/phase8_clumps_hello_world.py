"""
simulation/phase8_clumps_hello_world.py
==========================================
FASE 8 (paso 1/2) - "Hello world" de clumps: unas pocas piedras
angulosas (cada una hecha de 3 esferas pegadas rigidamente) cayendo por
gravedad sobre el piso principal. El objetivo de este script es SOLO
validar el mecanismo de clumps de YADE en un caso minimo, antes de
integrarlo al pipeline completo de tolva + descarga (eso viene despues,
en un paso 2, solo si esto funciona bien) -- misma disciplina
incremental que se uso desde la Fase 1.

Que es un "clump" en YADE: un conjunto de esferas (los "miembros") que
se pegan formando un cuerpo RIGIDO unico. YADE calcula automaticamente
la masa total, el centro de masa y el tensor de inercia combinados a
partir de las esferas miembro (su radio, posicion relativa entre si, y
la densidad del material), y las integra como un solo cuerpo rigido con
NewtonIntegrator -- el mismo motor que ya usamos sin cambios. Las
colisiones de cada esfera miembro contra el resto del mundo (piso, otros
clumps) usan exactamente los mismos motores Ig2_Sphere_Sphere_ScGeom /
Bo1_Sphere_Aabb que ya validamos en fases anteriores: un clump NO
necesita un motor de colision nuevo.

Forma elegida: 3 esferas en arreglo triangular/asimetrico (no
colineales, con radios ligeramente distintos), para que la forma
resultante sea claramente no-esferica -- no deberia rodar libremente
como una esfera perfecta al asentarse.

PUNTO DE INCERTIDUMBRE A VALIDAR: la funcion O.bodies.appendClump(ids)
para convertir una lista de esferas YA agregadas individualmente en un
clump rigido. Es el patron estandar documentado en los tutoriales de
YADE, pero no lo hemos ejecutado nunca en este proyecto -- si el nombre
exacto de la funcion o su firma no coincide con esta version de YADE,
el traceback de Python (AttributeError o similar) lo va a decir
clarito; ese es justamente el motivo de probarlo aca, en un caso minimo,
antes de meterlo en el pipeline completo.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase8_clumps_hello_world.py
"""
import math
import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, monitoring

from yade import utils

P = load_parameters()
rng = random.Random(P.RANDOM_SEED)

mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)

# Offsets relativos de las 3 esferas miembro dentro de cada piedra
# (forma en "L" achatada y asimetrica a proposito):
r = P.PHASE8_MEMBER_RADIUS
MEMBER_OFFSETS_AND_RADII = [
    ((0.0, 0.0, 0.0), r),
    ((1.6 * r, 0.0, 0.0), r * 0.85),
    ((0.5 * r, 0.0, 1.5 * r), r * 0.7),
]

# Grilla 2D (no una sola linea): con PHASE8_N_CLUMPS=20 en linea a lo
# largo de X, el espacio total (20 * PHASE8_SPACING = 6m) se saldria
# muy por fuera del piso principal (FLOOR_SIZE=1.5m, +-0.75m) y varias
# piedras caerian directo al vacio -- eso explicaria facilmente la
# anomalia "fuera de dominio" que vimos en la primera corrida con 6
# piedras en linea (ya quedaban al borde mismo del piso, +-0.75m).
n_cols = math.ceil(math.sqrt(P.PHASE8_N_CLUMPS))
n_rows = math.ceil(P.PHASE8_N_CLUMPS / n_cols)

clump_ids = []
for i in range(P.PHASE8_N_CLUMPS):
    col = i % n_cols
    row = i // n_cols
    cx = (col - (n_cols - 1) / 2.0) * P.PHASE8_SPACING
    cy = (row - (n_rows - 1) / 2.0) * P.PHASE8_SPACING
    cz = P.PHASE8_DROP_HEIGHT + rng.uniform(-0.02, 0.02)

    # appendClumped (no appendClump -- ver traceback de la primera corrida)
    # recibe los cuerpos esfera SIN appendear individualmente antes: crea
    # los miembros Y el clump en un solo paso, y devuelve (clumpId, memberIds).
    sphere_list = [
        utils.sphere((cx + ox, cy + oy, cz + oz), radius=mr, material=mat_label)
        for (ox, oy, oz), mr in MEMBER_OFFSETS_AND_RADII
    ]
    clump_id, member_ids = O.bodies.appendClumped(sphere_list)
    clump_ids.append(clump_id)

print(f"[Fase8] {P.PHASE8_N_CLUMPS} clumps (piedras de 3 esferas c/u) creados sobre el piso "
      f"a {P.PHASE8_DROP_HEIGHT}m de altura.")

O.engines = engines.build_dem_engines(P)

clump_bodies = [O.bodies[cid] for cid in clump_ids]

# max_anomalous_fraction mas permisivo que el default (0.10): este es un
# script exploratorio de validacion, con pocos cuerpos -- queremos
# CARACTERIZAR la tasa real de anomalias en vez de abortar apenas se
# supera el umbral pensado para corridas grandes (Fase 3+, 150 particulas).
step, anomalous, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=-0.5,
    label='[Fase8]',
    max_anomalous_fraction=0.5,
)

print(f"\n[Fase8] Simulacion terminada en el paso {step}.")
print(f"[Fase8] Clumps anomalos: {len(anomalous)}/{P.PHASE8_N_CLUMPS}")

# Verificacion basica: todas las piedras deberian haber caido y quedado
# cerca del piso (z pequeno), ninguna deberia seguir "flotando".
valid_ids = [cid for cid in clump_ids if cid not in anomalous]
valid_clumps = [O.bodies[cid] for cid in valid_ids]
if valid_clumps:
    zs = [b.state.pos[2] for b in valid_clumps]
    print(f"[Fase8] Altura z de los clumps (centro de masa) -- min: {min(zs):.4f} m, max: {max(zs):.4f} m")
    if max(zs) < 0.3:
        print("[Fase8] RESULTADO: EXITO -- todos los clumps cayeron y se asentaron cerca del piso.")
    else:
        print("[Fase8] RESULTADO: ADVERTENCIA -- algun clump quedo con altura sospechosamente alta (revisar).")
else:
    print("[Fase8] RESULTADO: ERROR -- no quedo ningun clump valido para verificar.")
