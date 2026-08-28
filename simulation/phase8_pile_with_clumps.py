"""
simulation/phase8_pile_with_clumps.py
========================================
FASE 8 (paso 2/2) - Repite el pipeline completo de la Fase 6/7 (init ->
asentamiento -> apertura -> descarga -> metricas de la pila -> VTK), pero
con las 150 "particulas" siendo PIEDRAS (clumps de 3 esferas cada una,
ver simulation/clump_shapes.py) en vez de esferas puras -- reemplaza
particles.fill_bucket_with_particles() por
particles.fill_bucket_with_clumps().

Diferencias clave respecto a phase6_vtk_export.py (documentadas aca
porque un clump se comporta distinto de una esfera en varios puntos del
pipeline):

1. Seguimiento/anomalias: se trackea el cuerpo del CLUMP (clump_ids), no
   sus esferas miembro -- YADE calcula automaticamente la masa, centro
   de masa y velocidad agregada del clump, asi que
   monitoring.run_until_settled() funciona igual que con esferas, sin
   cambios, pasandole los clump_ids.

2. Exportacion VTK: el cuerpo del clump en si NO tiene una forma
   esferica exportable (solo sus miembros la tienen). Por eso NO se le
   pasa vtk_exporter a run_until_settled() (que exportaria los ids de
   clump, incorrectos para VTKExporter.exportSpheres) -- en cambio se
   hace la exportacion a mano desde extra_check(), usando
   vtk_export.export_all_snapshot() (exporta TODAS las esferas
   existentes en la escena en ese momento, sin depender de una lista de
   ids que podria incluir miembros de clumps ya eliminados por anomalia
   -- ver vtk_export.py para el detalle).

3. BUG REAL encontrado y corregido: O.bodies.erase(clump_id) NO elimina
   las esferas miembro del clump -- quedan huerfanas, cayendo libremente
   para siempre y sumando energia cinetica sin limite a
   utils.kineticEnergy() (se vio en una corrida anterior: v_max=0 en los
   cuerpos trackeados pero E_cin creciendo de 1.07J a 2528J, lo que
   impedia llegar a condicion cuasi-estatica y agotaba el presupuesto
   ACUMULADO de P.MAX_STEPS solo en el asentamiento). Arreglo: este
   script guarda clump_to_members = {clump_id: [id_esfera1, id_esfera2,
   id_esfera3]} (retornado por particles.fill_bucket_with_clumps) y se lo
   pasa a monitoring.run_until_settled() como extra_erase_map, para que
   al eliminar un clump anomalo tambien se eliminen sus esferas miembro
   en el mismo momento.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase8_pile_with_clumps.py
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
print(f"[Fase8] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(clump_ids)} piedras/clumps ({n_member_spheres_total} esferas miembro en total, "
      f"PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# vtk_state es una lista de 1 elemento (en vez de una variable suelta)
# para poder reasignarla desde dentro de las funciones anidadas de mas
# abajo sin depender de 'global' (ver nota 2 arriba).
vtk_state = [vtk_export.create_exporter(P)]
if vtk_state[0] is not None:
    print(f"[Fase8] Exportacion VTK activa -> {P.VTK_OUTPUT_DIR}/{P.VTK_OUTPUT_PREFIX}.spheres.<N>.vtk")
    vtk_state[0] = vtk_export.export_all_snapshot(vtk_state[0], label='[Fase8-vtk]')
else:
    print("[Fase8] Exportacion VTK deshabilitada (VTK_EXPORT_ENABLED=False en config/parameters.py).")


def export_vtk_checkpoint(step):
    vtk_state[0] = vtk_export.export_all_snapshot(vtk_state[0], label='[Fase8-vtk]')


# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Fase8] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Fase8-asentamiento]',
    extra_check=export_vtk_checkpoint,
    csv_path=history_csv_path,
    csv_stage='asentamiento',
    extra_erase_map=clump_to_members,
)

clump_bodies = [O.bodies[cid] for cid in clump_ids if cid not in anomalous_settling]
n_before = sum(1 for b in clump_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Fase8] Asentamiento inicial completo: {n_before}/{len(clump_bodies)} piedras "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Fase8] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Fase8] Compuerta eliminada.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga y formacion de la pila
# ---------------------------------------------------------------------------
print("[Fase8] Etapa 4/4 -- descarga y formacion de la pila...")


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
    print(f"[Fase8-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")
    export_vtk_checkpoint(step)


_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, clump_bodies,
    min_z_limit=-0.05,
    label='[Fase8-descarga]',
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

print(f"\n[Fase8] Piedras totales: {len(clump_ids)} | validas: {len(valid_ids)} | "
      f"anomalas: {len(all_anomalous)} | en la pila: {len(pile_bodies)} | "
      f"aun en el recipiente: {stuck_in_bucket}")

metrics = pile_analysis.compute_pile_metrics(pile_bodies, floor_z=0.0)
pile_analysis.print_pile_report(metrics, title="RESULTADO FASE 8 -- METRICAS DE LA PILA (piedras/clumps)")

if stuck_in_bucket > 0:
    print(f"NOTA: {stuck_in_bucket} piedra(s) siguen atascadas en el recipiente.")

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

print(f"\n[Fase8] Historial temporal guardado en: {history_csv_path}")
print(f"[Fase8] Resumen final guardado en: {final_csv_path}")

n_vtk = len([f for f in os.listdir(P.VTK_OUTPUT_DIR)
             if f.startswith(P.VTK_OUTPUT_PREFIX) and f.endswith('.vtk')]) if os.path.isdir(P.VTK_OUTPUT_DIR) else 0
print(f"[Fase8] Archivos .vtk escritos en {P.VTK_OUTPUT_DIR}/: {n_vtk}")
if vtk_state[0] is None and getattr(P, 'VTK_EXPORT_ENABLED', True):
    print("[Fase8] ADVERTENCIA: la exportacion VTK se deshabilito sola durante la corrida "
          "(ver mensajes [Fase8-vtk] arriba).")
