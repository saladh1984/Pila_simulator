"""
simulation/investigacion_reposo_esferas.py
==============================================
SCRIPT DE INVESTIGACION (Fase 9, no es una fase nueva del roadmap) -- NO
reemplaza ni modifica phase6_vtk_export.py/phase9_pile_analysis.py.

Motivo: la primera corrida de Fase 9 (piedras/clumps) dio un angulo de
reposo sorprendentemente bajo (5.43 grados, contra ~25-35 esperables para
FRICTION_ANGLE_DEG=30). Hipotesis de trabajo: es un efecto de pocas
particulas (135) cayendo con bastante energia desde una elevacion alta
(BUCKET_BASE_ELEVATION=0.70m), NO un efecto de la forma de piedra en si.

Este script aisla la variable "forma de particula": corre EXACTAMENTE el
mismo pipeline (misma tolva, mismo N=150, MISMA elevacion de caida) pero
con ESFERAS PURAS en vez de piedras/clumps, y aplica el mismo analisis de
Fase 9 (ver analysis/pile_analysis.py y analysis/repose_angle.py). Si el
angulo de reposo con esferas puras TAMBIEN sale muy bajo, la forma de
piedra queda descartada como causa principal (apunta a N chico / energia
de caida). Si sale sustancialmente mas alto, la forma de piedra si es un
factor relevante.

Para aislar la otra variable (energia de caida), ver el script hermano
simulation/investigacion_reposo_menor_caida.py.

Se desactiva la exportacion VTK y se usan archivos CSV separados
(output/data/investigacion_reposo_esferas_*.csv) para no pisar los
resultados oficiales de Fase 6/7/9 ya guardados.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/investigacion_reposo_esferas.py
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
rng = random.Random(P.RANDOM_SEED)

history_csv_path = os.path.join('output', 'data', 'investigacion_reposo_esferas_history.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

print(f"[Inv-esferas] BUCKET_BASE_ELEVATION={P.BUCKET_BASE_ELEVATION}m (sin modificar, "
      f"para comparar SOLO el efecto de la forma de particula).")

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

print(f"[Inv-esferas] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(sphere_ids)} esferas (PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Inv-esferas] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Inv-esferas-asentamiento]',
    csv_path=history_csv_path,
    csv_stage='asentamiento',
)

sphere_bodies = [O.bodies[sid] for sid in sphere_ids if sid not in anomalous_settling]
n_before = sum(1 for b in sphere_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Inv-esferas] Asentamiento inicial completo: {n_before}/{len(sphere_bodies)} esferas "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Inv-esferas] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Inv-esferas] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Inv-esferas] Etapa 4/4 -- descarga y formacion de la pila...")


def count_progress(step):
    n_in_bucket = 0
    n_on_main_floor = 0
    for sid in sphere_ids:
        try:
            b = O.bodies[sid]
        except (IndexError, RuntimeError):
            continue
        if b is None:
            continue
        z = b.state.pos[2]
        if z > P.BUCKET_BASE_ELEVATION - 0.05:
            n_in_bucket += 1
        elif z < P.BUCKET_BASE_ELEVATION / 2.0:
            n_on_main_floor += 1
    print(f"[Inv-esferas-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=-0.05,
    label='[Inv-esferas-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA (Fase 9 completo)
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [sid for sid in sphere_ids if sid not in all_anomalous]
pile_bodies = [O.bodies[sid] for sid in valid_ids if O.bodies[sid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)

print(f"\n[Inv-esferas] Esferas totales: {len(sphere_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title="INVESTIGACION -- ESFERAS PURAS, MISMA ALTURA DE CAIDA")

if metrics is not None:
    center_xy = (metrics['center_of_mass'][0], metrics['center_of_mass'][1])
    repose_result = repose_angle.estimate_angle_of_repose(pile_bodies, center_xy=center_xy, floor_z=0.0)
    repose_angle.print_repose_report(repose_result, title="INVESTIGACION -- ANGULO DE REPOSO (ESFERAS PURAS)")

    # Para esferas puras cada id YA es una particula real (sin indireccion
    # de clump), asi que id_to_particle_map se deja en su default (identidad).
    coordination_result = pile_analysis.compute_coordination_number(set(b.id for b in pile_bodies))
    pile_analysis.print_coordination_report(coordination_result, title="INVESTIGACION -- NUMERO DE COORDINACION (ESFERAS PURAS)")

print(f"\n[Inv-esferas] Historial guardado en: {history_csv_path}")
