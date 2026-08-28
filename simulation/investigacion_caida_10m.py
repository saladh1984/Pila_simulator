"""
simulation/investigacion_caida_10m.py
=========================================
SCRIPT DE INVESTIGACION (a pedido explicito) -- NO reemplaza ni modifica
phase9_pile_analysis.py. NOTA: el nombre del archivo quedo de la primera
version de este experimento (10m); la altura REAL usada es la que este
en config/parameters.py (P.BUCKET_BASE_ELEVATION) en el momento de
correrlo -- ver el print de la Etapa 1 para el valor exacto de cada
corrida. Bajado a 5m tras la primera prueba a 10m (ver mas abajo).

Motivo: se pidio que la caida entre "etapa 2" (se abre la compuerta) y
"etapa 3" (la particula llega al piso) sea de 10 metros. Esto se
implemento subiendo BUCKET_BASE_ELEVATION (0.70 -> 10.0m) y FLOOR_SIZE
(1.5 -> 8.0m) en config/parameters.py.

Al probar esto con el pipeline oficial de PIEDRAS/CLUMPS
(phase9_pile_analysis.py), la corrida ABORTO durante el ASENTAMIENTO
(etapa 1, compuerta AUN CERRADA) -- 17/150 (11.3%) cuerpos marcados
anomalos "fuera de dominio", por encima del umbral de aborto (10%). Esto
NO es un efecto de la caida de 10m (esa etapa ni se alcanzo a probar):
es el mismo problema YA DOCUMENTADO en Fase 9/docs/methodology.md, la
columna interna de apilamiento (150 piedras / 4 por capa = 38 capas,
~6.4m de caida libre INTERNA dentro del propio recipiente, independiente
de BUCKET_BASE_ELEVATION). v_max observado en esta corrida (~7.58 m/s)
coincide casi exactamente con el de esa investigacion previa (~7.59 m/s),
confirmando que es el MISMO fenomeno, no uno nuevo -- esta vez cruzo el
umbral de aborto por el azar de la dinamica caotica de ese colapso
interno (la semilla es fija, pero el colapso es sensible a diferencias
numericas minimas).

Para poder validar en aislamiento el efecto de la caida de 10m (sin la
interferencia de ese problema ya conocido y no relacionado), este script
corre el pipeline con ESFERAS PURAS en vez de piedras/clumps (igual que
simulation/investigacion_reposo_esferas.py) -- ya se demostro antes que
las esferas pasan el asentamiento sin problemas sistemicos (148/150
validas, 1.3% anomalas) con este mismo tipo de recipiente y N.

A diferencia de esas investigaciones anteriores, aqui SI se deja activa
la exportacion VTK (para poder generar un video de la caida larga despues),
pero en una carpeta separada para no pisar los frames oficiales de
Fase 9 (output/vtk/, ya usados para el video de la corrida oficial).

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/investigacion_caida_10m.py
"""

import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring, vtk_export
from analysis import pile_analysis, repose_angle

from yade import utils

P = load_parameters()
P.VTK_OUTPUT_DIR = "output/vtk_caida10m"   # carpeta separada, no pisa output/vtk/ (Fase 9 oficial)
P.VTK_OUTPUT_PREFIX = "caida10m"
rng = random.Random(P.RANDOM_SEED)

history_csv_path = os.path.join('output', 'data', 'investigacion_caida_10m_history.csv')
results_csv_path = os.path.join('output', 'data', 'investigacion_caida_10m_final_results.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

print(f"[Inv-caida10m] BUCKET_BASE_ELEVATION={P.BUCKET_BASE_ELEVATION}m, "
      f"FLOOR_SIZE={P.FLOOR_SIZE}m, esferas puras (no clumps) para aislar "
      f"el efecto de la caida larga sin el problema ya conocido de la "
      f"columna interna de apilamiento con piedras.")

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

print(f"[Inv-caida10m] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(sphere_ids)} esferas (PSD de {len(psd_classes)} clases).")

vtk_exporter = vtk_export.create_exporter(P)

O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Inv-caida10m] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, vtk_exporter = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Inv-caida10m-asentamiento]',
    csv_path=history_csv_path,
    csv_stage='asentamiento',
    vtk_exporter=vtk_exporter,
)

sphere_bodies = [O.bodies[sid] for sid in sphere_ids if sid not in anomalous_settling]
n_before = sum(1 for b in sphere_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Inv-caida10m] Asentamiento inicial completo: {n_before}/{len(sphere_bodies)} esferas "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente ("etapa 2" del pedido: se abre la compuerta)
# ---------------------------------------------------------------------------
print(f"[Inv-caida10m] Etapa 3/4 -- abriendo la compuerta (inicio de la caida de {P.BUCKET_BASE_ELEVATION}m)...")
discharge.open_gate(bucket_ids)
print("[Inv-caida10m] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila ("etapa 3" del pedido: llegada al piso)
# ---------------------------------------------------------------------------
print(f"[Inv-caida10m] Etapa 4/4 -- descarga (caida de {P.BUCKET_BASE_ELEVATION}m) y formacion de la pila...")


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
    print(f"[Inv-caida10m-descarga]   -> aun en el recipiente/cayendo alto: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


_, anomalous_discharge, vtk_exporter = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=-0.05,
    label='[Inv-caida10m-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
    vtk_exporter=vtk_exporter,
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [sid for sid in sphere_ids if sid not in all_anomalous]
pile_bodies = [O.bodies[sid] for sid in valid_ids if O.bodies[sid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)

print(f"\n[Inv-caida10m] Esferas totales: {len(sphere_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title=f"INVESTIGACION -- CAIDA DE {P.BUCKET_BASE_ELEVATION}m (ESFERAS PURAS)")

results_rows = [
    ('num_particles_total', len(sphere_ids)),
    ('num_particles_valid', len(valid_ids)),
    ('num_particles_anomalous', len(all_anomalous)),
    ('num_particles_in_pile', len(pile_bodies)),
    ('num_particles_stuck_in_bucket', stuck_in_bucket),
    ('bucket_base_elevation_m', P.BUCKET_BASE_ELEVATION),
    ('floor_size_m', P.FLOOR_SIZE),
]

if metrics is not None:
    results_rows.extend([
        ('pile_max_height_m', metrics['max_height_m']),
        ('pile_width_x_m', metrics['width_x_m']),
        ('pile_length_y_m', metrics['length_y_m']),
        ('pile_equivalent_radius_m', metrics['equivalent_radius_m']),
        ('pile_center_of_mass_x_m', metrics['center_of_mass'][0]),
        ('pile_center_of_mass_y_m', metrics['center_of_mass'][1]),
        ('pile_total_mass_kg', metrics['total_mass_kg']),
    ])
    center_xy = (metrics['center_of_mass'][0], metrics['center_of_mass'][1])
    repose_result = repose_angle.estimate_angle_of_repose(pile_bodies, center_xy=center_xy, floor_z=0.0)
    repose_angle.print_repose_report(repose_result, title=f"INVESTIGACION -- ANGULO DE REPOSO (CAIDA DE {P.BUCKET_BASE_ELEVATION}m)")
    if repose_result is not None:
        results_rows.append(('pile_angle_of_repose_deg', repose_result['angle_of_repose_deg']))

    coordination_result = pile_analysis.compute_coordination_number(set(b.id for b in pile_bodies))
    pile_analysis.print_coordination_report(coordination_result, title=f"INVESTIGACION -- NUMERO DE COORDINACION (CAIDA DE {P.BUCKET_BASE_ELEVATION}m)")
    results_rows.append(('pile_mean_coordination_number', coordination_result['mean_coordination_number']))

with open(results_csv_path, 'w', newline='') as f:
    import csv as csv_module
    writer = csv_module.writer(f)
    writer.writerow(['metric', 'value'])
    writer.writerows(results_rows)

print(f"\n[Inv-caida10m] Historial guardado en: {history_csv_path}")
print(f"[Inv-caida10m] Resultados finales guardados en: {results_csv_path}")
print(f"[Inv-caida10m] Frames VTK (si se exportaron) en: {P.VTK_OUTPUT_DIR}/")
