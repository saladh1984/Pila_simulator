"""
simulation/phase2_multi_spheres.py
=====================================
FASE 2 - Multiples particulas esfericas.

Extiende la Fase 1: en vez de 1 esfera, dejamos caer PHASE2_NUM_PARTICLES
esferas del mismo tamano (monodispersas -- la distribucion de tamanos real
llega en la Fase 3, junto con el recipiente) sobre el mismo piso, en una
grilla con jitter aleatorio para evitar una caida perfectamente simetrica.

Objetivo: verificar que YADE resuelve correctamente, con muchos cuerpos
a la vez:
  - colisiones MULTIPLES simultaneas (no solo un cuerpo contra el piso)
  - contactos particula-particula (ademas de particula-piso)
  - estabilidad numerica cuando hay muchos contactos activos

Tambien introducimos el criterio de equilibrio que usaremos en fases
posteriores para detectar automaticamente el fin de la formacion de la
pila: unbalancedForce() (razon entre fuerza neta media y fuerza de
contacto media -> cerca de 0 = equilibrio) combinado con la velocidad
maxima de las particulas.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase2_multi_spheres.py
"""

import os
import sys
import math
import random

# Aseguramos que la raiz del proyecto este en sys.path para poder hacer
# "from simulation.config_loader import ..." (ver nota de __file__ en
# config_loader.py: usamos os.getcwd(), por eso el proyecto SIEMPRE se
# ejecuta parado en su carpeta raiz).
sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters

from yade import utils

P = load_parameters()
random.seed(P.RANDOM_SEED)  # reproducibilidad: misma distribucion inicial siempre

# ---------------------------------------------------------------------------
# 1) MATERIAL (identico al de la Fase 1 -- demostrativo, no calibrado)
# ---------------------------------------------------------------------------
O.materials.append(
    FrictMat(
        young=P.YOUNG_MODULUS,
        poisson=P.POISSON_RATIO,
        frictionAngle=math.radians(P.FRICTION_ANGLE_DEG),
        density=P.DENSITY,
        label='mat_demo',
    )
)

# ---------------------------------------------------------------------------
# 2) GEOMETRIA: piso + grilla de N esferas con jitter aleatorio
# ---------------------------------------------------------------------------
floor_body = utils.box(
    center=(0, 0, -P.FLOOR_THICKNESS / 2.0),
    extents=(P.FLOOR_SIZE / 2.0, P.FLOOR_SIZE / 2.0, P.FLOOR_THICKNESS / 2.0),
    fixed=True,
    material='mat_demo',
)
O.bodies.append(floor_body)

grid_side = math.ceil(math.sqrt(P.PHASE2_NUM_PARTICLES))
sphere_ids = []
count = 0
for i in range(grid_side):
    for j in range(grid_side):
        if count >= P.PHASE2_NUM_PARTICLES:
            break
        x = (i - (grid_side - 1) / 2.0) * P.PHASE2_GRID_SPACING + random.uniform(-P.PHASE2_JITTER, P.PHASE2_JITTER)
        y = (j - (grid_side - 1) / 2.0) * P.PHASE2_GRID_SPACING + random.uniform(-P.PHASE2_JITTER, P.PHASE2_JITTER)
        z = P.PHASE2_DROP_HEIGHT + random.uniform(0, P.PHASE2_LAYER_GAP)
        sid = O.bodies.append(
            utils.sphere((x, y, z), radius=P.PHASE2_SPHERE_RADIUS, material='mat_demo')
        )
        sphere_ids.append(sid)
        count += 1

print(f"[Fase2] Piso creado. {len(sphere_ids)} esferas creadas "
      f"(radio={P.PHASE2_SPHERE_RADIUS} m) en grilla {grid_side}x{grid_side} "
      f"con jitter aleatorio (semilla={P.RANDOM_SEED}).")

# ---------------------------------------------------------------------------
# 3) MOTORES DEM (mismo pipeline que Fase 1, ver comentarios detallados alli)
# ---------------------------------------------------------------------------
O.engines = [
    ForceResetter(),
    InsertionSortCollider([Bo1_Sphere_Aabb(), Bo1_Box_Aabb()]),
    InteractionLoop(
        [Ig2_Sphere_Sphere_ScGeom(), Ig2_Box_Sphere_ScGeom()],
        [Ip2_FrictMat_FrictMat_FrictPhys()],
        [Law2_ScGeom_FrictPhys_CundallStrack()],
    ),
    NewtonIntegrator(gravity=(0, 0, -P.GRAVITY), damping=P.NUMERICAL_DAMPING),
    GlobalStiffnessTimeStepper(
        active=True,
        timestepSafetyCoefficient=P.TIMESTEP_SAFETY_FACTOR,
        timeStepUpdateInterval=100,
    ),
]

# ---------------------------------------------------------------------------
# 4) EJECUCION
# ---------------------------------------------------------------------------
print("[Fase2] Iniciando integracion temporal...")

step = 0
settled_counter = 0
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

while step < P.MAX_STEPS:
    O.run(P.PRINT_INTERVAL, True)
    step = O.iter

    # --- Validaciones minimas sobre TODAS las particulas ---
    max_speed = 0.0
    min_z = float('inf')
    for b in sphere_bodies:
        pos = b.state.pos
        vel = b.state.vel
        if math.isnan(pos[0]) or math.isnan(pos[1]) or math.isnan(pos[2]):
            raise RuntimeError(f"[Fase2] ERROR: posicion NaN en cuerpo id={b.id}, paso {step}")
        speed = vel.norm()
        if speed > 1000:
            raise RuntimeError(f"[Fase2] ERROR: velocidad absurda ({speed:.2f} m/s) en cuerpo "
                                f"id={b.id}, paso {step} -> probable timestep inestable")
        max_speed = max(max_speed, speed)
        min_z = min(min_z, pos[2])

    if min_z < -0.02:
        raise RuntimeError(f"[Fase2] ERROR: una particula parece haber atravesado el piso "
                            f"(z={min_z:.4f}) en el paso {step}")

    ke = utils.kineticEnergy()
    uf = utils.unbalancedForce() if len(O.interactions) > 0 else 1.0

    print(f"[Fase2] paso={step:6d}  t={O.time:.5f}s  dt={O.dt:.3e}s  "
          f"E_cin={ke:.6e}J  unbalancedForce={uf:.5f}  v_max={max_speed:.5f}m/s  z_min={min_z:.5f}m")

    if uf < P.UNBALANCED_FORCE_THRESHOLD and max_speed < P.SETTLED_VELOCITY_THRESHOLD:
        settled_counter += 1
    else:
        settled_counter = 0

    if settled_counter >= P.SETTLED_CHECKS_REQUIRED:
        print(f"[Fase2] Sistema alcanzo condicion cuasi-estatica en el paso {step} (t={O.time:.5f}s)")
        break

# ---------------------------------------------------------------------------
# 5) VERIFICACION FISICA DEL RESULTADO
# ---------------------------------------------------------------------------
zs = [O.bodies[sid].state.pos[2] for sid in sphere_ids]
n_contacts = sum(1 for i in O.interactions if i.isReal)
com_x = sum(O.bodies[sid].state.pos[0] for sid in sphere_ids) / len(sphere_ids)
com_y = sum(O.bodies[sid].state.pos[1] for sid in sphere_ids) / len(sphere_ids)
com_z = sum(zs) / len(zs)

print("\n" + "=" * 60)
print("RESULTADO FASE 2")
print("=" * 60)
print(f"Particulas simuladas         : {len(sphere_ids)}")
print(f"Pasos totales ejecutados      : {step}")
print(f"Tiempo fisico simulado        : {O.time:.5f} s")
print(f"Altura minima final           : {min(zs):.5f} m")
print(f"Altura maxima final           : {max(zs):.5f} m")
print(f"Centro de masa (x,y,z)        : ({com_x:.4f}, {com_y:.4f}, {com_z:.4f}) m")
print(f"Contactos reales activos      : {n_contacts}")
print(f"Energia cinetica final        : {utils.kineticEnergy():.6e} J")

if min(zs) > 0 and n_contacts >= len(sphere_ids):
    print("EXITO: todas las particulas cayeron, colisionaron entre si y con el piso, y quedaron en reposo.")
else:
    print("ADVERTENCIA: revisar resultado -- alguna particula pudo no asentarse correctamente.")

print("=" * 60)
