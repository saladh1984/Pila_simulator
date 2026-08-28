"""
simulation/phase4_discharge.py
=================================
FASE 4 - Apertura automatica del recipiente (descarga).

Repite la construccion de la Fase 3 (piso + recipiente cerrado + PSD +
asentamiento dentro del recipiente) y, una vez que el material esta en
reposo, ABRE la compuerta (la elimina) para que las particulas empiecen
a caer por gravedad a traves de la abertura hacia el piso principal,
tal como en un hopper/tolva real.

Sigue las 4 etapas conceptuales del encargo original:
  1) Inicializacion       -> piso, recipiente, materiales, particulas
  2) Asentamiento inicial -> compuerta cerrada, particulas se acomodan
  3) Apertura              -> se elimina la compuerta
  4) Formacion de la pila  -> las particulas caen; aqui solo verificamos
                               que la descarga ocurre. El analisis fino de
                               la pila (altura, angulo de reposo, etc.) es
                               la Fase 5.

Como ejecutarlo (terminal Ubuntu/WSL2, parado en la raiz del proyecto):

    yade -n -x simulation/phase4_discharge.py

Notas:
- Si ves que muchas particulas quedan "atascadas" en la boca del
  recipiente y pocas llegan al piso, no es necesariamente un error --
  puede ser arqueo (arching), un fenomeno real de descarga de silos
  cuando la abertura es angosta respecto al tamano de particula. Revisa
  OUTLET_WIDTH en config/parameters.py si eso ocurre.
- Si ves avisos "cuerpo id=... marcado ANOMALO", es normal en descargas
  violentas: un cuerpo aislado desarrollo una velocidad o superposicion
  numericamente invalida y se excluyo del seguimiento (ver
  simulation/monitoring.py). La simulacion sigue; solo es un problema
  real si son MUCHOS cuerpos (el propio codigo aborta en ese caso).
"""

import os
import sys
import random

sys.path.insert(0, os.getcwd())
from simulation.config_loader import load_parameters
from simulation import materials, geometry, engines, particles, discharge, monitoring

from yade import utils

P = load_parameters()
rng = random.Random(P.RANDOM_SEED)

# ---------------------------------------------------------------------------
# ETAPA 1: Inicializacion (identico a la Fase 3)
# ---------------------------------------------------------------------------
mat_label = materials.create_demo_material(P)
floor_id = geometry.create_floor(P, mat_label)
bucket_ids = geometry.create_bucket(P, mat_label)
sphere_ids, diameters, psd_classes = particles.fill_bucket_with_particles(P, mat_label, rng)
sphere_bodies = [O.bodies[sid] for sid in sphere_ids]

print(f"[Fase4] Etapa 1/4 -- escena inicial: piso + recipiente + "
      f"{len(sphere_ids)} particulas (PSD de {len(psd_classes)} clases).")

O.engines = engines.build_dem_engines(P)

# ---------------------------------------------------------------------------
# ETAPA 2: Asentamiento inicial (compuerta todavia cerrada)
# ---------------------------------------------------------------------------
print("[Fase4] Etapa 2/4 -- asentamiento inicial dentro del recipiente (compuerta cerrada)...")
_, anomalous_settling, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=P.BUCKET_BASE_ELEVATION - 0.05,
    label='[Fase4-asentamiento]',
)

# Reconstruimos sphere_bodies con lookups FRESCOS a O.bodies (nunca reusando
# los wrappers de Python de antes de la etapa 2): si algun cuerpo se elimino
# por anomalo durante el asentamiento, su wrapper viejo queda invalido y
# usarlo de nuevo puede causar un segfault en el binding C++ de YADE (bug
# real que se encontro y corrigio durante el desarrollo de esta fase).
sphere_bodies = [O.bodies[sid] for sid in sphere_ids if sid not in anomalous_settling]

n_before = sum(1 for b in sphere_bodies if b.state.pos[2] > P.BUCKET_BASE_ELEVATION - 0.1)
print(f"[Fase4] Asentamiento inicial completo: {n_before}/{len(sphere_bodies)} particulas dentro del recipiente "
      f"({len(anomalous_settling)} anomalas).")

# ---------------------------------------------------------------------------
# ETAPA 3: Apertura del recipiente
# ---------------------------------------------------------------------------
print("[Fase4] Etapa 3/4 -- abriendo la compuerta...")
discharge.open_gate(bucket_ids)
print("[Fase4] Compuerta eliminada. Las particulas deberian empezar a caer por la abertura.")

# ---------------------------------------------------------------------------
# ETAPA 4: Descarga -- corremos hasta que el sistema vuelva a estabilizarse.
# El analisis fino de la pila (altura, ancho, angulo de reposo) es la Fase 5;
# aqui solo verificamos que la descarga ocurrio correctamente.
# ---------------------------------------------------------------------------
print("[Fase4] Etapa 4/4 -- descarga en curso...")


def count_progress(step):
    # IMPORTANTE: consultamos O.bodies[sid] EN FRESCO por id en cada llamada,
    # nunca una lista de wrappers de Python guardada de antes -- si un cuerpo
    # se elimino por anomalo en un chequeo anterior DENTRO de esta misma
    # etapa, su wrapper viejo queda invalido (ver nota tecnica en
    # simulation/monitoring.py). O.bodies[sid] devuelve None para un id
    # eliminado, que simplemente ignoramos aqui.
    n_in_bucket = 0
    n_on_main_floor = 0
    for sid in sphere_ids:
        try:
            b = O.bodies[sid]
        except (IndexError, RuntimeError):
            continue  # cuerpo eliminado por anomalo -- lo ignoramos
        if b is None:
            continue
        z = b.state.pos[2]
        if z > P.BUCKET_BASE_ELEVATION - 0.05:
            n_in_bucket += 1
        elif z < P.BUCKET_BASE_ELEVATION / 2.0:  # punto medio piso<->recipiente, no un numero fijo
            n_on_main_floor += 1
    print(f"[Fase4-descarga]   -> aun en el recipiente: {n_in_bucket}  |  "
          f"ya en el piso principal (aprox): {n_on_main_floor}")


# Umbral simple: cualquier cuerpo por debajo de esto se marca ANOMALO y se
# excluye (ver simulation/monitoring.py) -- ya NO aborta toda la corrida
# por un solo cuerpo, asi que podemos usar un umbral temprano/estricto
# para detectar y descartar el problema apenas aparece, en vez de dejarlo
# seguir cayendo en caida libre por mas pasos.
_, anomalous_discharge, _ = monitoring.run_until_settled(
    P, sphere_bodies,
    min_z_limit=-0.05,
    label='[Fase4-descarga]',
    extra_check=count_progress,
)

# ---------------------------------------------------------------------------
# VERIFICACION FISICA DEL RESULTADO
# ---------------------------------------------------------------------------
all_anomalous = anomalous_settling | anomalous_discharge
valid_ids = [sid for sid in sphere_ids if sid not in all_anomalous]
zs = [O.bodies[sid].state.pos[2] for sid in valid_ids]
n_on_main_floor = sum(1 for z in zs if z < P.BUCKET_BASE_ELEVATION / 2.0)
n_still_in_bucket = sum(1 for z in zs if z > P.BUCKET_BASE_ELEVATION - 0.05)
n_contacts = sum(1 for i in O.interactions if i.isReal)

print("\n" + "=" * 60)
print("RESULTADO FASE 4")
print("=" * 60)
print(f"Particulas totales                : {len(sphere_ids)}")
print(f"Particulas anomalas (excluidas)    : {len(all_anomalous)} ({100*len(all_anomalous)/len(sphere_ids):.1f}%)")
print(f"Particulas validas consideradas    : {len(valid_ids)}")
print(f"  -> en el piso principal          : {n_on_main_floor} ({100*n_on_main_floor/len(valid_ids):.1f}%)")
print(f"  -> aun en el recipiente          : {n_still_in_bucket} ({100*n_still_in_bucket/len(valid_ids):.1f}%)")
print(f"Altura minima final (validas)      : {min(zs):.5f} m")
print(f"Altura maxima final (validas)      : {max(zs):.5f} m")
print(f"Contactos reales activos           : {n_contacts}")
print(f"Energia cinetica final             : {utils.kineticEnergy():.6e} J")

if n_on_main_floor > len(valid_ids) * 0.5:
    print("EXITO: la mayoria de las particulas salio del recipiente y cayo al piso principal.")
else:
    print("ADVERTENCIA: pocas particulas salieron del recipiente -- posible arqueo (arching) "
          "en la abertura. Revisar OUTLET_WIDTH en config/parameters.py.")

if all_anomalous:
    print(f"NOTA: {len(all_anomalous)} particula(s) se excluyeron por comportamiento numerico "
          f"anomalo durante la descarga (ver avisos '[...] marcado ANOMALO' mas arriba). "
          f"Es un artefacto conocido de eventos de impacto violento en DEM explicito, no "
          f"invalida el resto del resultado (ver docs/methodology.md).")

print("=" * 60)
