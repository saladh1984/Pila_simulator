"""
simulation/phase3_bucket_settling.py
======================================
FASE 3 - Recipiente (tolva) + PSD + asentamiento.

Construye el piso principal y un recipiente rectangular elevado (con su
abertura inferior TAPADA por una compuerta fija -- la Fase 4 la abrira),
lo llena con PHASE3_NUM_PARTICLES esferas de tamanos variables segun una
distribucion granulometrica (PSD) de varias clases, y deja que el sistema
se asiente DENTRO del recipiente (la compuerta sigue cerrada: nada cae
todavia al piso principal).

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase3_bucket_settling.py

Puede tardar bastante mas que las fases anteriores: son cientos de
particulas de tamanos distintos y una geometria de contacto mas compleja
(paredes + repisas + compuerta + particulas entre si).
"""

import os
import sys
import math
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles

from yade import utils

P = load_parameters()
rng = random.Random(P.RANDOM_SEED)  # generador propio, no global, para no interferir con otros modulos

# ---------------------------------------------------------------------------
# 1) MATERIAL
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)

# ---------------------------------------------------------------------------
# 2) GEOMETRIA: piso principal + recipiente (compuerta cerrada)
# ---------------------------------------------------------------------------
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)

print(f"[Fase3] Piso principal creado (id={floor_id}).")
print(f"[Fase3] Recipiente creado: paredes + repisas + compuerta (id compuerta={bucket_ids['gate']}).")

# ---------------------------------------------------------------------------
# 3) PARTICULAS con PSD dentro del recipiente
# ---------------------------------------------------------------------------
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)

print(f"[Fase3] {len(sphere_ids)} particulas generadas dentro del recipiente.")
print("[Fase3] Clases granulometricas (diametro min - diametro max, fraccion objetivo):")
for (d_low, d_high, frac) in psd_classes:
    print(f"         {d_low*1000:.1f}-{d_high*1000:.1f} mm  ({frac*100:.0f}%)")

sorted_d = sorted(diameters)
d50_real = sorted_d[len(sorted_d) // 2]
print(f"[Fase3] D50 real obtenido: {d50_real*1000:.2f} mm (objetivo referencial: {P.D50_TARGET*1000:.2f} mm)")
print(f"[Fase3] Diametro min/max reales: {min(diameters)*1000:.2f} / {max(diameters)*1000:.2f} mm")

# ---------------------------------------------------------------------------
# 4) MOTORES DEM
# ---------------------------------------------------------------------------
O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# 5) EJECUCION: asentamiento dentro del recipiente (compuerta cerrada)
# ---------------------------------------------------------------------------
print("[Fase3] Iniciando integracion temporal (asentamiento dentro del recipiente)...")

step = 0
settled_counter = 0
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

while step < P.MAX_STEPS:
    O.run(P.PRINT_INTERVAL, True)
    step = O.iter

    max_speed = 0.0
    min_z = float('inf')
    for b in sphere_bodies:
        pos = b.state.pos
        vel = b.state.vel
        if math.isnan(pos[0]) or math.isnan(pos[1]) or math.isnan(pos[2]):
            raise RuntimeError(f"[Fase3] ERROR: posicion NaN en cuerpo id={b.id}, paso {step}")
        speed = vel.norm()
        if speed > 1000:
            raise RuntimeError(f"[Fase3] ERROR: velocidad absurda ({speed:.2f} m/s) en cuerpo "
                                f"id={b.id}, paso {step}")
        max_speed = max(max_speed, speed)
        min_z = min(min_z, pos[2])

    if min_z < P.BUCKET_BASE_ELEVATION - 0.05:
        raise RuntimeError(f"[Fase3] ERROR: una particula parece haber escapado del recipiente "
                            f"(z={min_z:.4f}) en el paso {step} -- la compuerta deberia seguir cerrada")

    ke = utils.kineticEnergy()
    uf = utils.unbalancedForce() if len(O.interactions) > 0 else 1.0

    print(f"[Fase3] paso={step:6d}  t={O.time:.5f}s  dt={O.dt:.3e}s  "
          f"E_cin={ke:.6e}J  unbalancedForce={uf:.5f}  v_max={max_speed:.5f}m/s  z_min={min_z:.5f}m")

    if uf < P.UNBALANCED_FORCE_THRESHOLD and max_speed < P.SETTLED_VELOCITY_THRESHOLD:
        settled_counter += 1
    else:
        settled_counter = 0

    if settled_counter >= P.SETTLED_CHECKS_REQUIRED:
        print(f"[Fase3] Sistema alcanzo condicion cuasi-estatica en el paso {step} (t={O.time:.5f}s)")
        break

# ---------------------------------------------------------------------------
# 6) VERIFICACION FISICA DEL RESULTADO
# ---------------------------------------------------------------------------
zs = [O.bodies[sid].state.pos[2] for sid in sphere_ids]
n_contacts = sum(1 for i in O.interactions if i.isReal)

print("\n" + "=" * 60)
print("RESULTADO FASE 3")
print("=" * 60)
print(f"Particulas simuladas           : {len(sphere_ids)}")
print(f"Pasos totales ejecutados        : {step}")
print(f"Tiempo fisico simulado          : {O.time:.5f} s")
print(f"Altura minima final (z)         : {min(zs):.5f} m (base del recipiente: {P.BUCKET_BASE_ELEVATION:.3f} m)")
print(f"Altura maxima final (z)         : {max(zs):.5f} m")
print(f"Contactos reales activos        : {n_contacts}")
print(f"Energia cinetica final          : {utils.kineticEnergy():.6e} J")

all_inside = min(zs) > P.BUCKET_BASE_ELEVATION - 0.02
if all_inside and n_contacts > 0:
    print("EXITO: las particulas se generaron con PSD variable, se asentaron dentro del "
          "recipiente y la compuerta las contuvo correctamente.")
else:
    print("ADVERTENCIA: revisar resultado -- alguna particula pudo salir del recipiente "
          "o no asentarse correctamente.")

print("=" * 60)
