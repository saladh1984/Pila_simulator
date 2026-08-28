"""
simulation/phase5_pile_formation.py
======================================
FASE 5 - Formacion de la pila + metricas basicas.

Repite el flujo completo de la Fase 4 (inicializacion, asentamiento,
apertura, descarga) y agrega:
  1) Registro en CSV de la evolucion temporal (output/data/simulation_history.csv),
     seccion 21 del encargo original.
  2) Calculo de metricas basicas de la pila ya formada (altura, ancho,
     centro de masa, energia cinetica, numero de particulas), seccion 11,
     usando analysis/pile_analysis.py -- que deja la arquitectura lista
     para las metricas mas finas de la Fase 9 (angulo de reposo, etc.)
  3) Un resumen final en output/data/final_results.csv.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase5_pile_formation.py
"""

import csv
import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring
from analysis import pile_analysis

from yade import utils

P = load_parameters()
rng = random.Random(P.RANDOM_SEED)

# Empezamos con un historial CSV limpio en cada corrida (evita mezclar
# filas de ejecuciones anteriores, que pueden tener parametros distintos).
history_csv_path = os.path.join('output', 'data', 'simulation_history.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

print(f"[Fase5] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(sphere_ids)} particulas (PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Fase5] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Fase5-asentamiento]',
    csv_path=history_csv_path,
    csv_stage='asentamiento',
)

sphere_bodies = [O.bodies[sid] for sid in sphere_ids if sid not in anomalous_settling]
n_before = sum(1 for b in sphere_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Fase5] Asentamiento inicial completo: {n_before}/{len(sphere_bodies)} particulas "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Fase5] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Fase5] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Fase5] Etapa 4/4 -- descarga y formacion de la pila...")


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
        elif z < P.BUCKET_BASE_ELEVATION / 2.0:  # punto medio piso<->recipiente, no un numero fijo
            n_on_main_floor += 1
    print(f"[Fase5-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=-0.05,
    label='[Fase5-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [sid for sid in sphere_ids if sid not in all_anomalous]

# La "pila" son las particulas validas que efectivamente llegaron al piso
# principal (mismo criterio de conteo usado en la Fase 4).
pile_bodies = [O.bodies[sid] for sid in valid_ids if O.bodies[sid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)

print(f"\n[Fase5] Particulas totales: {len(sphere_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title="RESULTADO FASE 5 -- METRICAS DE LA PILA")

if stuck_in_bucket > 0:
    print(f"NOTA: {stuck_in_bucket} particula(s) siguen atascadas en el recipiente "
          f"(posible arqueo parcial). Las metricas de la pila de arriba solo "
          f"consideran las particulas que SI llegaron al piso principal.")

# ---------------------------------------------------------------------------
# RESUMEN FINAL EN CSV (output/data/final_results.csv)
# ---------------------------------------------------------------------------
final_csv_path = os.path.join('output', 'data', 'final_results.csv')
with open(final_csv_path, 'w', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['metric', 'value'])
    writer.writerow(['num_particles_total', len(sphere_ids)])
    writer.writerow(['num_particles_valid', len(valid_ids)])
    writer.writerow(['num_particles_anomalous', len(all_anomalous)])
    writer.writerow(['num_particles_in_pile', len(pile_bodies)])
    writer.writerow(['num_particles_stuck_in_bucket', stuck_in_bucket])
    if metrics is not None:
        writer.writerow(['pile_max_height_m', metrics['max_height_m']])
        writer.writerow(['pile_width_x_m', metrics['width_x_m']])
        writer.writerow(['pile_length_y_m', metrics['length_y_m']])
        writer.writerow(['pile_equivalent_radius_m', metrics['equivalent_radius_m']])
        com = metrics['center_of_mass']
        writer.writerow(['pile_center_of_mass_x_m', com[0]])
        writer.writerow(['pile_center_of_mass_y_m', com[1]])
        writer.writerow(['pile_center_of_mass_z_m', com[2]])
        writer.writerow(['pile_total_mass_kg', metrics['total_mass_kg']])
        writer.writerow(['final_kinetic_energy_J', metrics['kinetic_energy_J']])

print(f"\n[Fase5] Historial temporal guardado en: {history_csv_path}")
print(f"[Fase5] Resumen final guardado en: {final_csv_path}")
