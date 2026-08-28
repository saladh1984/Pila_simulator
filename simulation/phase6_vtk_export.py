"""
simulation/phase6_vtk_export.py
==================================
FASE 6 - Exportacion de una serie temporal VTK/VTU para ParaView.

Repite el flujo completo de la Fase 5 (init -> asentamiento -> apertura
-> descarga -> metricas de la pila) y agrega la exportacion periodica de
snapshots .vtu de las particulas (ver simulation/vtk_export.py), con la
MISMA cadencia que ya se usa para imprimir progreso y para el CSV de
historial (P.PRINT_INTERVAL) -- asi el video/animacion en ParaView queda
sincronizado 1:1 con las filas de output/data/simulation_history.csv.

Se exporta un snapshot extra en t=0 (justo despues de crear las
particulas, antes de correr ni un paso), para que la animacion arranque
mostrando el recipiente recien lleno.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase6_vtk_export.py

Los archivos quedan en output/vtk/ (pila.spheres.<N>.vtu, uno por
snapshot). La guia para abrirlos en ParaView es paraview/README_PARAVIEW.md
(Fase 7 -- se agrega en el siguiente paso).
"""

import csv
import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring, vtk_export
from analysis import pile_analysis

from yade import utils

P = load_parameters()
rng = random.Random(P.RANDOM_SEED)

# Historial CSV limpio en cada corrida (igual que Fase 5).
history_csv_path = os.path.join('output', 'data', 'simulation_history.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

# Limpiamos tambien los .vtu de una corrida anterior, para no mezclar
# series de ejecuciones con parametros distintos (mismo criterio que el CSV).
os.makedirs(P.VTK_OUTPUT_DIR, exist_ok=True)
for fname in os.listdir(P.VTK_OUTPUT_DIR):
    # YADE en esta version escribe .vtk legacy (pila-spheres-00000000.vtk), no
    # .vtu -- igual valido para ParaView, pero hay que limpiar el nombre real.
    if fname.startswith(P.VTK_OUTPUT_PREFIX) and fname.endswith('.vtk'):
        os.remove(os.path.join(P.VTK_OUTPUT_DIR, fname))

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

print(f"[Fase6] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(sphere_ids)} particulas (PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

vtk_exporter = vtk_export.create_exporter(P)
if vtk_exporter is not None:
    print(f"[Fase6] Exportacion VTK activa -> {P.VTK_OUTPUT_DIR}/{P.VTK_OUTPUT_PREFIX}.spheres.<N>.vtu")
    vtk_exporter = vtk_export.export_snapshot(vtk_exporter, sphere_ids, label='[Fase6-vtk]')
else:
    print("[Fase6] Exportacion VTK deshabilitada (VTK_EXPORT_ENABLED=False en config/parameters.py).")

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Fase6] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, vtk_exporter = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Fase6-asentamiento]',
    csv_path=history_csv_path,
    csv_stage='asentamiento',
    vtk_exporter=vtk_exporter,
)

sphere_bodies = [O.bodies[sid] for sid in sphere_ids if sid not in anomalous_settling]
n_before = sum(1 for b in sphere_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Fase6] Asentamiento inicial completo: {n_before}/{len(sphere_bodies)} particulas "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Fase6] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Fase6] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Fase6] Etapa 4/4 -- descarga y formacion de la pila...")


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
    print(f"[Fase6-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


_, anomalous_discharge, vtk_exporter = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=-0.05,
    label='[Fase6-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
    vtk_exporter=vtk_exporter,
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA (igual que Fase 5)
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [sid for sid in sphere_ids if sid not in all_anomalous]

pile_bodies = [O.bodies[sid] for sid in valid_ids if O.bodies[sid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)

print(f"\n[Fase6] Particulas totales: {len(sphere_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title="RESULTADO FASE 6 -- METRICAS DE LA PILA (post-VTK)")

if stuck_in_bucket > 0:
    print(f"NOTA: {stuck_in_bucket} particula(s) siguen atascadas en el recipiente "
          f"(arqueo parcial esperado con PHASE3_NUM_PARTICLES reducido -- ver Fase 10).")

# ---------------------------------------------------------------------------
# RESUMEN FINAL EN CSV (igual que Fase 5)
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

print(f"\n[Fase6] Historial temporal guardado en: {history_csv_path}")
print(f"[Fase6] Resumen final guardado en: {final_csv_path}")

n_vtk = len([f for f in os.listdir(P.VTK_OUTPUT_DIR)
             if f.startswith(P.VTK_OUTPUT_PREFIX) and f.endswith('.vtk')]) if os.path.isdir(P.VTK_OUTPUT_DIR) else 0
print(f"[Fase6] Archivos .vtk escritos en {P.VTK_OUTPUT_DIR}/: {n_vtk}")
if vtk_exporter is None and (getattr(P, 'VTK_EXPORT_ENABLED', True)):
    print("[Fase6] ADVERTENCIA: la exportacion VTK se deshabilito sola durante la corrida "
          "(ver mensajes [vtk] arriba) -- probablemente por una diferencia de API en "
          "yade.export.VTKExporter en esta version de YADE. Copia el traceback/mensaje "
          "exacto para ajustar simulation/vtk_export.py.")
