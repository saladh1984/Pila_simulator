"""
simulation/phase1_hello_world.py
==================================
FASE 1 - Hello World DEM.

Objetivo de este script: la prueba mas simple posible de que YADE resuelve
fisica DEM real (no una animacion) para este proyecto.

Una unica esfera cae por gravedad desde una altura conocida, choca contra
un piso (una caja fija que actua como plano rigido) y el motor de contacto
de YADE debe resolver:
  - deteccion de colision (fase amplia + fase estrecha)
  - fuerza normal de repulsion (ley de contacto elastica)
  - friccion tangencial (Coulomb)
  - disipacion de energia (damping numerico de Cundall)
  - integracion de Newton (traslacion + rotacion) para que la esfera
    termine en reposo apoyada sobre el piso, sin atravesarlo y sin
    rebotar indefinidamente.

Como ejecutarlo (terminal de Ubuntu / WSL2, dentro de la carpeta del proyecto):

    cd "/mnt/c/Users/Lenovo Legion/OneDrive - Universidad Central de Chile/Documentos/Pila_simulator"
    yade -n -x simulation/phase1_hello_world.py

'-n' = sin interfaz grafica (headless, no necesitamos GUI para esto).
'-x' = salir del programa cuando el script termine.
"""

import sys
import os
import math
import importlib.util

# NOTA IMPORTANTE #1: no usamos "from config import parameters" como paquete
# normal de Python porque YADE define internamente un modulo propio llamado
# "config" (metadatos de compilacion, yade/config.py) que queda registrado
# en sys.modules durante el arranque de YADE, ANTES de correr este script.
# Un import por nombre ("import config") encuentra ese modulo interno de
# YADE en vez del nuestro, sin importar el orden de sys.path. Para evitarlo,
# cargamos config/parameters.py directamente por RUTA DE ARCHIVO.
#
# NOTA IMPORTANTE #2: dentro de un script corrido por "yade", la variable
# __file__ NO apunta de forma confiable a la ruta real de este archivo (es
# una particularidad del cargador de scripts de YADE). Por eso NO la usamos
# para ubicar el proyecto. En su lugar usamos el directorio de trabajo
# actual (os.getcwd()): este proyecto SIEMPRE se ejecuta parado en su
# carpeta raiz (ver README.md), asi que os.getcwd() es la raiz del proyecto.
_project_root = os.getcwd()
_params_path = os.path.join(_project_root, 'config', 'parameters.py')

if not os.path.isfile(_params_path):
    raise FileNotFoundError(
        f"No se encontro {_params_path}.\n"
        f"Este script debe ejecutarse parado en la RAIZ del proyecto, por ejemplo:\n"
        f"  cd \"/mnt/c/Users/Lenovo Legion/OneDrive - Universidad Central de Chile/Documentos/Pila_simulator\"\n"
        f"  yade -n -x simulation/phase1_hello_world.py\n"
        f"Directorio actual detectado: {_project_root}"
    )

_spec = importlib.util.spec_from_file_location('pila_simulator_parameters', _params_path)
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

from yade import utils

# ---------------------------------------------------------------------------
# 1) MATERIAL
# ---------------------------------------------------------------------------
# FrictMat es el material "elastico friccional" estandar de YADE: define
# rigidez (young), relacion de Poisson, angulo de friccion y densidad.
# Es un material DEMOSTRATIVO, no calibrado experimentalmente (ver
# config/parameters.py y docs/methodology.md).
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
# 2) GEOMETRIA: piso + una esfera
# ---------------------------------------------------------------------------
# El piso es una caja (Box) fija (fixed=True -> no se mueve, se comporta
# como si tuviera masa infinita). Suficientemente grande para que la
# esfera no se salga por los bordes al caer.
floor_body = utils.box(
    center=(0, 0, -P.FLOOR_THICKNESS / 2.0),
    extents=(P.FLOOR_SIZE / 2.0, P.FLOOR_SIZE / 2.0, P.FLOOR_THICKNESS / 2.0),
    fixed=True,
    material='mat_demo',
)
O.bodies.append(floor_body)

sphere_body = utils.sphere(
    center=(0, 0, P.TEST_SPHERE_HEIGHT),
    radius=P.TEST_SPHERE_RADIUS,
    material='mat_demo',
)
sphere_id = O.bodies.append(sphere_body)

print(f"[Fase1] Piso creado (lado {P.FLOOR_SIZE} m). Esfera id={sphere_id}, "
      f"radio={P.TEST_SPHERE_RADIUS} m, altura inicial={P.TEST_SPHERE_HEIGHT} m")

# ---------------------------------------------------------------------------
# 3) MOTORES DEM (O.engines)
# ---------------------------------------------------------------------------
# Pipeline estandar de YADE para esferas + cajas con ley de contacto lineal:
#
#   ForceResetter          -> pone a cero fuerzas/torques acumulados del paso anterior
#   InsertionSortCollider  -> deteccion de colision de fase amplia (cajas AABB)
#   InteractionLoop        -> para cada par en contacto potencial:
#       Ig2_*_*_ScGeom                       -> geometria exacta de contacto (fase estrecha)
#       Ip2_FrictMat_FrictMat_FrictPhys       -> combina propiedades de los 2 materiales
#                                                en propiedades fisicas del contacto
#                                                (rigidez normal/tangencial, friccion)
#       Law2_ScGeom_FrictPhys_CundallStrack   -> LEY DE CONTACTO: calcula la fuerza normal
#                                                (elastica, proporcional a la superposicion),
#                                                la fuerza tangencial (elastica + limitada por
#                                                friccion de Coulomb) y aplica el damping
#                                                numerico local de Cundall para disipar energia.
#   NewtonIntegrator        -> integra F=m*a y torque=I*alpha (traslacion + rotacion), aplica gravedad
#   GlobalStiffnessTimeStepper -> calcula automaticamente un timestep ESTABLE en cada
#                                  intervalo, a partir de la rigidez de los contactos y la
#                                  masa de los cuerpos (criterio tipo Rayleigh). Evitamos
#                                  fijar un dt arbitrario a mano.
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
# 4) EJECUCION Y VALIDACION EN LINEA
# ---------------------------------------------------------------------------
print("[Fase1] Iniciando integracion temporal...")

step = 0
settled_counter = 0

while step < P.MAX_STEPS:
    O.run(P.PRINT_INTERVAL, True)   # avanza PRINT_INTERVAL pasos y espera a que terminen
    step = O.iter

    pos = sphere_body.state.pos
    vel = sphere_body.state.vel
    speed = vel.norm()

    # --- Validaciones minimas (deteccion temprana de problemas numericos) ---
    if math.isnan(pos[0]) or math.isnan(pos[1]) or math.isnan(pos[2]):
        raise RuntimeError(f"[Fase1] ERROR: posicion NaN detectada en el paso {step}")
    if speed > 1000:
        raise RuntimeError(f"[Fase1] ERROR: velocidad absurda ({speed:.2f} m/s) en el paso "
                            f"{step} -> probable timestep inestable")

    print(f"[Fase1] paso={step:6d}  t={O.time:.5f}s  dt={O.dt:.3e}s  "
          f"z={pos[2]:.5f}m  |v|={speed:.5f}m/s")

    # Criterio de reposo: velocidad muy baja durante varios chequeos consecutivos
    if speed < P.SETTLED_VELOCITY_THRESHOLD:
        settled_counter += 1
    else:
        settled_counter = 0

    if settled_counter >= P.SETTLED_CHECKS_REQUIRED:
        print(f"[Fase1] La esfera alcanzo reposo en el paso {step} (t={O.time:.5f}s)")
        break

# ---------------------------------------------------------------------------
# 5) VERIFICACION FISICA DEL RESULTADO
# ---------------------------------------------------------------------------
final_z = sphere_body.state.pos[2]
expected_z = P.TEST_SPHERE_RADIUS  # deberia quedar apoyada justo sobre el piso (z=0 es la superficie)
tolerance = 0.01  # 1 cm de tolerancia

n_contacts = sum(1 for i in O.interactions if i.isReal)

print("\n" + "=" * 60)
print("RESULTADO FASE 1")
print("=" * 60)
print(f"Pasos totales ejecutados   : {step}")
print(f"Tiempo fisico simulado     : {O.time:.5f} s")
print(f"Altura final de la esfera  : {final_z:.5f} m")
print(f"Altura esperada (= radio)  : {expected_z:.5f} m")
print(f"Diferencia                 : {abs(final_z - expected_z):.5f} m")
print(f"Contactos reales activos   : {n_contacts}")

if abs(final_z - expected_z) < tolerance and n_contacts >= 1:
    print("EXITO: la esfera cayo, choco con el piso y quedo apoyada correctamente.")
else:
    print("ADVERTENCIA: el resultado no coincide con lo esperado. Revisar parametros.")

print("=" * 60)
