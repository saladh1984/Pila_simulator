"""
simulation/investigacion_reposo_menor_caida.py
==================================================
SCRIPT DE INVESTIGACION (Fase 9, no es una fase nueva del roadmap) -- NO
reemplaza ni modifica phase8_pile_with_clumps.py/phase9_pile_analysis.py.

Motivo: ver simulation/investigacion_reposo_esferas.py (script hermano).
Este aisla la OTRA variable candidata: la energia de impacto por la
elevacion de caida. Corre el MISMO pipeline de piedras/clumps de la Fase
8/9 (misma tolva, mismo N=150, misma forma de piedra) pero con
BUCKET_BASE_ELEVATION reducido a 0.35m (el valor original antes de
duplicarse a 0.70m en una fase anterior del proyecto -- ver README.md),
manteniendo todo lo demas identico. Si el angulo de reposo sube
sustancialmente respecto al 5.43 grados de la corrida oficial de Fase 9
(BUCKET_BASE_ELEVATION=0.70m), la energia de caida queda confirmada como
factor relevante.

Se desactiva la exportacion VTK y se usan archivos CSV separados
(output/data/investigacion_reposo_menor_caida_*.csv) para no pisar los
resultados oficiales de Fase 8/9 ya guardados.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/investigacion_reposo_menor_caida.py
"""

import csv
import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring
from analysis import pile_analysis, repose_angle

from yade import utils

P = load_parameters()
P.VTK_EXPORT_ENABLED = False  # investigacion rapida, no necesitamos VTK aqui

ELEVACION_ORIGINAL = P.BUCKET_BASE_ELEVATION
P.BUCKET_BASE_ELEVATION = 0.35  # override solo para esta corrida (no toca config/parameters.py)

rng = random.Random(P.RANDOM_SEED)

history_csv_path = os.path.join('output', 'data', 'investigacion_reposo_menor_caida_history.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

print(f"[Inv-menor-caida] BUCKET_BASE_ELEVATION override: {ELEVACION_ORIGINAL}m -> "
      f"{P.BUCKET_BASE_ELEVATION}m (para comparar SOLO el efecto de la energia de caida, "
      f"con la misma forma de piedra que la corrida oficial de Fase 9).")

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
clump_ids, clump_to_members, diameters, psd_classes = particles.fill_bucket_with_clumps(P, mat_label, rng)
clump_bodies = [O.bodies[cid] for cid in clump_ids]

print(f"[Inv-menor-caida] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(clump_ids)} piedras/clumps (PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Inv-menor-caida] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Inv-menor-caida-asentamiento]',
    csv_path=history_csv_path,
    csv_stage='asentamiento',
    extra_erase_map=clump_to_members,
)

clump_bodies = [O.bodies[cid] for cid in clump_ids if cid not in anomalous_settling]
n_before = sum(1 for b in clump_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Inv-menor-caida] Asentamiento inicial completo: {n_before}/{len(clump_bodies)} piedras "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Inv-menor-caida] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Inv-menor-caida] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Inv-menor-caida] Etapa 4/4 -- descarga y formacion de la pila...")


def count_progress(step):
    n_in_bucket = 0
    n_on_main_floor = 0
    for cid in clump_ids:
        try:
            b = O.bodies[cid]
        except (IndexError, RuntimeError):
            continue
        if b is None:
            continue
        z = b.state.pos[2]
        if z > P.BUCKET_BASE_ELEVATION - 0.05:
            n_in_bucket += 1
        elif z < P.BUCKET_BASE_ELEVATION / 2.0:
            n_on_main_floor += 1
    print(f"[Inv-menor-caida-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=-0.05,
    label='[Inv-menor-caida-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
    extra_erase_map=clump_to_members,
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA (Fase 9 completo)
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [cid for cid in clump_ids if cid not in all_anomalous]
pile_bodies = [O.bodies[cid] for cid in valid_ids if O.bodies[cid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)

print(f"\n[Inv-menor-caida] Piedras totales: {len(clump_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title="INVESTIGACION -- PIEDRAS, MENOR ALTURA DE CAIDA (0.35m)")

if metrics is not None:
    center_xy = (metrics['center_of_mass'][0], metrics['center_of_mass'][1])
    repose_result = repose_angle.estimate_angle_of_repose(pile_bodies, center_xy=center_xy, floor_z=0.0)
    repose_angle.print_repose_report(repose_result, title="INVESTIGACION -- ANGULO DE REPOSO (MENOR ALTURA DE CAIDA)")

    pile_clump_ids = set(b.id for b in pile_bodies)
    pile_member_ids = set()
    member_to_clump = {}
    for cid in pile_clump_ids:
        members = clump_to_members.get(cid, [])
        pile_member_ids.update(members)
        for mid in members:
            member_to_clump[mid] = cid
    coordination_result = pile_analysis.compute_coordination_number(pile_member_ids, id_to_particle_map=member_to_clump)
    pile_analysis.print_coordination_report(coordination_result, title="INVESTIGACION -- NUMERO DE COORDINACION (MENOR ALTURA DE CAIDA)")

print(f"\n[Inv-menor-caida] Historial guardado en: {history_csv_path}")
