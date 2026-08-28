"""
simulation/phase9_pile_analysis.py
========================================
FASE 9 - Repite el pipeline de piedras/clumps ya validado en la Fase 8
(simulation/phase8_pile_with_clumps.py: init -> asentamiento -> apertura
-> descarga -> VTK), y AGREGA el analisis avanzado de la pila (ver
analysis/pile_analysis.py y analysis/repose_angle.py):

  - Volumen solido y porosidad aparente de la pila.
  - PSD espacial (segregacion de tamanos por distancia radial al centro).
  - Mapa espacial de velocidades (chequeo de que la pila esta realmente
    en reposo en toda su extension, no solo "en promedio").
  - Numero de coordinacion medio (contactos por particula).
  - Angulo de reposo estimado (ajuste lineal de la zona de talud recto
    del perfil radial de altura).

Se eligio el pipeline de PIEDRAS (no el de esferas puras) para este
analisis porque las piedras no esfericas son el resultado mas reciente y
especifico del proyecto (Fase 8); ver README.md para la nota sobre la
tasa de anomalias de piedras (10.0%, vs 2.7% con esferas) si se quiere
comparar resultados entre ambos pipelines mas adelante.

NOTA IMPORTANTE sobre numero de coordinacion con clumps: el cuerpo de un
clump no tiene geometria de colision propia (los contactos reales ocurren
entre sus esferas MIEMBRO) -- por eso este script arma el conjunto de ids
para compute_coordination_number() a partir de clump_to_members
(filtrado a los clumps que terminaron efectivamente en la pila), no de
clump_ids directamente. Ver pile_analysis.compute_coordination_number
para el detalle.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase9_pile_analysis.py
"""

import csv
import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring, vtk_export
from analysis import pile_analysis, repose_angle

from yade import utils

P = load_parameters()
rng = random.Random(P.RANDOM_SEED)

history_csv_path = os.path.join('output', 'data', 'simulation_history.csv')
if os.path.exists(history_csv_path):
    os.remove(history_csv_path)

os.makedirs(P.VTK_OUTPUT_DIR, exist_ok=True)
for fname in os.listdir(P.VTK_OUTPUT_DIR):
    if fname.startswith(P.VTK_OUTPUT_PREFIX) and fname.endswith('.vtk'):
        os.remove(os.path.join(P.VTK_OUTPUT_DIR, fname))

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
clump_ids, clump_to_members, diameters, psd_classes = particles.fill_bucket_with_clumps(P, mat_label, rng)
clump_bodies = [O.bodies[cid] for cid in clump_ids]

n_member_spheres_total = sum(len(v) for v in clump_to_members.values())
print(f"[Fase9] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(clump_ids)} piedras/clumps ({n_member_spheres_total} esferas miembro en total, "
      f"PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# vtk_state es una lista de 1 elemento (en vez de una variable suelta)
# para poder reasignarla desde dentro de las funciones anidadas de mas
# abajo sin depender de 'global' (ver nota 2 arriba).
vtk_state = [vtk_export.create_exporter(P)]
if vtk_state[0] is not None:
    print(f"[Fase9] Exportacion VTK activa -> {P.VTK_OUTPUT_DIR}/{P.VTK_OUTPUT_PREFIX}.spheres.<N>.vtk")
    vtk_state[0] = vtk_export.export_all_snapshot(vtk_state[0], label='[Fase9-vtk]')
else:
    print("[Fase9] Exportacion VTK deshabilitada (VTK_EXPORT_ENABLED=False en config/parameters.py).")


def export_vtk_checkpoint(step):
    vtk_state[0] = vtk_export.export_all_snapshot(vtk_state[0], label='[Fase9-vtk]')


# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Fase9] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Fase9-asentamiento]',
    extra_check=export_vtk_checkpoint,
    csv_path=history_csv_path,
    csv_stage='asentamiento',
    extra_erase_map=clump_to_members,
)

clump_bodies = [O.bodies[cid] for cid in clump_ids if cid not in anomalous_settling]
n_before = sum(1 for b in clump_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Fase9] Asentamiento inicial completo: {n_before}/{len(clump_bodies)} piedras "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Fase9] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Fase9] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Fase9] Etapa 4/4 -- descarga y formacion de la pila...")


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
    print(f"[Fase9-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")
    export_vtk_checkpoint(step)


_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=-0.05,
    label='[Fase9-descarga]',
    extra_check=count_progress,
    csv_path=history_csv_path,
    csv_stage='descarga',
    extra_erase_map=clump_to_members,
)

# ---------------------------------------------------------------------------
# ANALISIS DE LA PILA
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [cid for cid in clump_ids if cid not in all_anomalous]

pile_bodies = [O.bodies[cid] for cid in valid_ids if O.bodies[cid].state.pos[2] < P.BUCKET_BASE_ELEVATION / 2.0]
stuck_in_bucket = len(valid_ids) - len(pile_bodies)

print(f"\n[Fase9] Piedras totales: {len(clump_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title="RESULTADO FASE 9 -- METRICAS BASICAS DE LA PILA (piedras/clumps)")

if stuck_in_bucket > 0:
    print(f"NOTA: {stuck_in_bucket} piedra(s) siguen atascadas en el recipiente.")

# ---------------------------------------------------------------------------
# FASE 9: ANALISIS AVANZADO (volumen, PSD espacial, velocidades, Z, angulo)
# ---------------------------------------------------------------------------
volume_result = None
size_dist_result = []
vel_map_result = []
coordination_result = None
repose_result = None

if metrics is not None:
    volume_result = pile_analysis.compute_pile_volume(
        pile_bodies, density=P.DENSITY,
        equivalent_radius=metrics['equivalent_radius_m'],
        max_height=metrics['max_height_m'],
    )
    pile_analysis.print_volume_report(volume_result)

    center_xy = (metrics['center_of_mass'][0], metrics['center_of_mass'][1])

    size_dist_result = pile_analysis.compute_spatial_size_distribution(
        pile_bodies, density=P.DENSITY, center_xy=center_xy, n_bins=5,
    )
    pile_analysis.print_spatial_size_distribution_report(size_dist_result)

    vel_map_result = pile_analysis.compute_spatial_velocity_map(
        pile_bodies, center_xy=center_xy, n_bins=5,
    )
    pile_analysis.print_spatial_velocity_map_report(vel_map_result)

    # Numero de coordinacion: se necesitan los ids de ESFERA MIEMBRO de los
    # clumps que terminaron en la pila (el cuerpo del clump no tiene
    # geometria de colision propia -- ver docstring del modulo arriba y
    # pile_analysis.compute_coordination_number).
    pile_clump_ids = set(b.id for b in pile_bodies)
    pile_member_ids = set()
    member_to_clump = {}
    for cid in pile_clump_ids:
        members = clump_to_members.get(cid, [])
        pile_member_ids.update(members)
        for mid in members:
            member_to_clump[mid] = cid
    coordination_result = pile_analysis.compute_coordination_number(
        pile_member_ids, id_to_particle_map=member_to_clump,
    )
    pile_analysis.print_coordination_report(coordination_result)

    repose_result = repose_angle.estimate_angle_of_repose(pile_bodies, center_xy=center_xy, floor_z=0.0)
    repose_angle.print_repose_report(repose_result)

# ---------------------------------------------------------------------------
# RESUMEN FINAL EN CSV
# ---------------------------------------------------------------------------
final_csv_path = os.path.join('output', 'data', 'final_results.csv')
with open(final_csv_path, 'w', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['metric', 'value'])
    writer.writerow(['num_clumps_total', len(clump_ids)])
    writer.writerow(['num_clumps_valid', len(valid_ids)])
    writer.writerow(['num_clumps_anomalous', len(all_anomalous)])
    writer.writerow(['num_clumps_in_pile', len(pile_bodies)])
    writer.writerow(['num_clumps_stuck_in_bucket', stuck_in_bucket])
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
    if volume_result is not None:
        writer.writerow(['pile_solid_volume_m3', volume_result['solid_volume_m3']])
        if 'bulk_volume_cone_estimate_m3' in volume_result:
            writer.writerow(['pile_bulk_volume_cone_estimate_m3', volume_result['bulk_volume_cone_estimate_m3']])
            writer.writerow(['pile_porosity_estimate', volume_result['porosity_estimate']])
    if coordination_result is not None:
        writer.writerow(['pile_particle_particle_contacts', coordination_result['n_particle_particle_contacts']])
        writer.writerow(['pile_mean_coordination_number', coordination_result['mean_coordination_number']])
    if repose_result is not None:
        writer.writerow(['pile_angle_of_repose_deg', repose_result['angle_of_repose_deg']])
        writer.writerow(['pile_angle_of_repose_fit_slope', repose_result['slope']])
        writer.writerow(['pile_angle_of_repose_n_points_fit', repose_result['n_points_used_in_fit']])
    else:
        writer.writerow(['pile_angle_of_repose_deg', ''])

print(f"\n[Fase9] Historial temporal guardado en: {history_csv_path}")
print(f"[Fase9] Resumen final guardado en: {final_csv_path}")

n_vtk = len([f for f in os.listdir(P.VTK_OUTPUT_DIR)
             if f.startswith(P.VTK_OUTPUT_PREFIX) and f.endswith('.vtk')]) if os.path.isdir(P.VTK_OUTPUT_DIR) else 0
print(f"[Fase9] Archivos .vtk escritos en {P.VTK_OUTPUT_DIR}/: {n_vtk}")
if vtk_state[0] is None and getattr(P, 'VTK_EXPORT_ENABLED', True):
    print("[Fase9] ADVERTENCIA: la exportacion VTK se deshabilito sola durante la corrida "
          "(ver mensajes [Fase9-vtk] arriba).")
