"""
simulation/phase10_scaling.py
================================
FASE 10 - Escalamiento del numero de particulas.

Repite el pipeline principal de esferas + tolva en V (el mismo de
phase6_vtk_export.py / phase7, ya validado con 0% de arqueo a N=150) con
un N configurable, para confirmar que el diseño de la tolva se sostiene
al volver al N originalmente deseado (PHASE3_NUM_PARTICLES se habia
bajado TEMPORALMENTE a 150 en la Fase 3 solo para iterar mas rapido, ver
config/parameters.py y docs/methodology.md).

N se controla con la variable de entorno PILA_N (no se toca
config/parameters.py, asi que el resto del proyecto sigue con su valor
oficial salvo que se corra explicitamente este script):

    PILA_N=500  yade -n -x simulation/phase10_scaling.py
    PILA_N=1000 yade -n -x simulation/phase10_scaling.py

Si PILA_N no se define, usa el valor de config/parameters.py.

Se desactiva la exportacion VTK (no aporta a la pregunta de escalamiento
y ahorra tiempo/disco con N grande) y se guardan resultados en archivos
separados por N (output/data/fase10_scaling_N<N>_*.csv), para poder
comparar varias corridas sin que se pisen entre si.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    PILA_N=500 yade -n -x simulation/phase10_scaling.py
"""

import csv
import os
import sys
import random
import time

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring
from analysis import pile_analysis, repose_angle

from yade import utils

P = load_parameters()
P.VTK_EXPORT_ENABLED = False

N = int(os.environ.get('PILA_N', P.PHASE3_NUM_PARTICLES))
P.PHASE3_NUM_PARTICLES = N

rng = random.Random(P.RANDOM_SEED)

history_csv_path = os.path.join('output', 'data', f'fase10_scaling_N{N}_history.csv')
final_csv_path = os.path.join('output', 'data', f'fase10_scaling_N{N}_final_results.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

wall_clock_start = time.time()

print(f"[Fase10] N={N} particulas (PILA_N override, config/parameters.py sin modificar).")

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

print(f"[Fase10] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(sphere_ids)} esferas (PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Fase10] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Fase10-asentamiento]',
    csv_path=history_csv_path,
    csv_stage='asentamiento',
)

sphere_bodies = [O.bodies[sid] for sid in sphere_ids if sid not in anomalous_settling]
n_before = sum(1 for b in sphere_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Fase10] Asentamiento inicial completo: {n_before}/{len(sphere_bodies)} esferas "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Fase10] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Fase10] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Fase10] Etapa 4/4 -- descarga y formacion de la pila...")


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
    print(f"[Fase10-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=-0.05,
    label='[Fase10-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA (Fase 9 completo, mismo criterio que phase9)
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [sid for sid in sphere_ids if sid not in all_anomalous]
pile_bodies = [O.bodies[sid] for sid in valid_ids if O.bodies[sid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)
wall_clock_s = time.time() - wall_clock_start

print(f"\n[Fase10] N={N} | validas: {len(valid_ids)} | anomalas: {len(all_anomalous)} "
      f"({100.0*len(all_anomalous)/N:.1f}%) | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente (arqueo): {stuck_in_bucket} ({100.0*stuck_in_bucket/N:.1f}%)")
print(f"[Fase10] Tiempo real de corrida (wall-clock): {wall_clock_s:.1f}s")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title=f"RESULTADO FASE 10 -- ESCALAMIENTO N={N}")

repose_result = None
coordination_result = None
if metrics is not None:
    center_xy = (metrics['center_of_mass'][0], metrics['center_of_mass'][1])
    repose_result = repose_angle.estimate_angle_of_repose(pile_bodies, center_xy=center_xy, floor_z=0.0)
    repose_angle.print_repose_report(repose_result, title=f"FASE 10 -- ANGULO DE REPOSO (N={N})")
    coordination_result = pile_analysis.compute_coordination_number(set(b.id for b in pile_bodies))
    pile_analysis.print_coordination_report(coordination_result, title=f"FASE 10 -- NUMERO DE COORDINACION (N={N})")

if stuck_in_bucket > 0:
    print(f"NOTA: {stuck_in_bucket} particula(s) siguen atascadas en el recipiente (arqueo).")
else:
    print("NOTA: 0 particulas atascadas -- la tolva sigue sin arqueo con este N.")

# ---------------------------------------------------------------------------
# RESUMEN FINAL EN CSV (uno por N, no se pisan entre corridas)
# ---------------------------------------------------------------------------
with open(final_csv_path, 'w', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['metric', 'value'])
    writer.writerow(['N', N])
    writer.writerow(['num_particles_total', len(sphere_ids)])
    writer.writerow(['num_particles_valid', len(valid_ids)])
    writer.writerow(['num_particles_anomalous', len(all_anomalous)])
    writer.writerow(['num_particles_in_pile', len(pile_bodies)])
    writer.writerow(['num_particles_stuck_in_bucket', stuck_in_bucket])
    writer.writerow(['wall_clock_seconds', wall_clock_s])
    if metrics is not None:
        writer.writerow(['pile_max_height_m', metrics['max_height_m']])
        writer.writerow(['pile_width_x_m', metrics['width_x_m']])
        writer.writerow(['pile_length_y_m', metrics['length_y_m']])
        writer.writerow(['pile_equivalent_radius_m', metrics['equivalent_radius_m']])
        writer.writerow(['pile_total_mass_kg', metrics['total_mass_kg']])
    if repose_result is not None:
        writer.writerow(['pile_angle_of_repose_deg', repose_result['angle_of_repose_deg']])
    if coordination_result is not None:
        writer.writerow(['pile_mean_coordination_number', coordination_result['mean_coordination_number']])

print(f"\n[Fase10] Historial guardado en: {history_csv_path}")
print(f"[Fase10] Resumen final guardado en: {final_csv_path}")
