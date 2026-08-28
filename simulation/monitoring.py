"""
simulation/monitoring.py
==========================
Utilidades de monitoreo y criterio de termino "cuasi-estatico", usadas
desde la Fase 4 en adelante (las fases 1-3 usan su propio bucle inline,
mas simple, y ya quedaron validadas asi -- no se tocan).

Combina dos senales estandar en DEM para detectar equilibrio mecanico
(ver seccion 10 del encargo original -- deteccion automatica del final):
  - unbalancedForce(): razon entre la fuerza neta media sobre los cuerpos
    y la fuerza media de contacto (cerca de 0 = equilibrio).
  - velocidad maxima de las particulas monitoreadas.

MANEJO DE ANOMALIAS INDIVIDUALES: en eventos de descarga violenta, es un
fenomeno CONOCIDO en DEM explicito que, muy ocasionalmente, un cuerpo
individual puede desarrollar una velocidad o superposicion de contacto
numericamente invalida (un "artefacto" aislado). En vez de abortar TODA
la simulacion por un solo cuerpo, ese cuerpo se ELIMINA de la simulacion
(O.bodies.erase) y se reporta; el resto sigue. Solo abortamos de verdad
si el problema se vuelve SISTEMICO (una fraccion grande de cuerpos
afectados).

NOTA TECNICA IMPORTANTE (bug real que se encontro y corrigio aqui): una
vez que un cuerpo se elimina con O.bodies.erase(id), su wrapper de Python
(el objeto Body que ya teniamos en una lista/variable) queda "stale": su
propio atributo .id puede devolver un valor invalido (-1), y volver a
acceder a su estado (.state.pos, etc.) puede incluso causar un segfault
en el binding C++ de YADE. Por eso este modulo SIEMPRE trabaja con los
ids ORIGINALES, capturados una sola vez ANTES de eliminar ningun cuerpo
(diccionario id_to_body), y nunca vuelve a leer el .id de un cuerpo
despues de haberlo eliminado.
"""
import csv
import math
import os

from yade import *

from simulation import vtk_export


def run_until_settled(P, tracked_bodies, min_z_limit, label='[monitor]',
                       extra_check=None, max_anomalous_fraction=0.10,
                       csv_path=None, csv_stage='monitor', vtk_exporter=None,
                       extra_erase_map=None):
    """
    Corre la simulacion en bloques de P.PRINT_INTERVAL pasos, imprimiendo
    el estado y validando (NaN, velocidades absurdas, cuerpos fuera de
    dominio), hasta que:
      - se cumple el criterio de cuasi-estatico (unbalancedForce y
        velocidad maxima de los cuerpos AUN VALIDOS bajo umbral) durante
        SETTLED_CHECKS_REQUIRED chequeos seguidos, o
      - se ejecutan P.MAX_STEPS pasos DESDE QUE EMPEZO ESTA LLAMADA
        especifica (limite de seguridad, evita loop infinito).

    BUG REAL encontrado y corregido en la Fase 10 (escalamiento): antes,
    el limite se comparaba contra O.iter (el contador GLOBAL de pasos de
    toda la corrida, que nunca se resetea entre llamadas/etapas). Eso
    significaba que P.MAX_STEPS era en realidad un presupuesto ACUMULADO
    de TODA la simulacion, no por etapa -- si el asentamiento tardaba en
    converger (como paso al escalar a N=500: nunca convergio y agoto los
    200000 pasos), la descarga se quedaba sin presupuesto y cortaba casi
    de inmediato (se vio en la practica: 0/451 particulas llegaron a la
    pila con N=500, todas seguian en el recipiente). Arreglo: ahora se
    guarda el valor de O.iter al INICIO de esta llamada (step_start) y el
    limite se aplica sobre pasos-desde-que-empezo-esta-llamada
    (O.iter - step_start), asi que cada llamada (cada etapa: asentamiento,
    descarga) tiene su propio presupuesto completo de P.MAX_STEPS pasos.

    tracked_bodies       : lista de Body a monitorear (tipicamente las esferas).
    min_z_limit          : cuerpos por debajo de esta cota se marcan ANOMALOS
                            y se ELIMINAN de la simulacion (ver nota del modulo).
    extra_check           : funcion opcional callback(step) para chequeos/prints
                             adicionales especificos de cada fase.
    max_anomalous_fraction: si la fraccion de cuerpos anomalos supera este
                             valor, SI se aborta (problema sistemico real).

    csv_path  : si se entrega, cada chequeo se agrega como una fila a este
                archivo CSV (iteration, simulation_time, kinetic_energy,
                unbalanced_force, number_of_contacts, max_height,
                center_of_mass_z, n_anomalous) -- ver seccion 21 del
                encargo original (seguimiento de variables). Si el archivo
                no existe, se crea con encabezado; si existe, se agrega.
    csv_stage : etiqueta de texto (ej. 'asentamiento', 'descarga') que se
                guarda en la primera columna, para distinguir etapas en
                el mismo archivo.
    vtk_exporter : si se entrega (ver simulation/vtk_export.py), en cada
                   chequeo se exporta un snapshot .vtu de las particulas AUN
                   activas (mismo ritmo que el CSV, cada PRINT_INTERVAL pasos).
                   Si la exportacion falla, se deshabilita sola sin abortar la
                   simulacion fisica (ver vtk_export.export_snapshot).
    extra_erase_map : diccionario opcional {id_principal: [id_extra1, id_extra2, ...]}.
                   CASO DE USO (Fase 8, clumps): cuando tracked_bodies son
                   clumps (piedras compuestas), O.bodies.erase(clump_id) NO
                   elimina las esferas miembro del clump -- quedan huerfanas
                   en la escena, cayendo libremente para siempre y sumando
                   energia cinetica sin limite (bug real detectado en Fase 8).
                   Si un id en newly_anomalous tiene entrada en este mapa,
                   TODOS los ids listados ahi tambien se eliminan en el mismo
                   momento (con manejo de errores individual, para que un id
                   ya invalido no interrumpa el resto).

    Retorna (step, anomalous_ids, vtk_exporter): pasos totales ejecutados, el
    conjunto de ids (originales) de cuerpos eliminados por anomalos, y el
    vtk_exporter recibido (puede volver None si la exportacion se autodeshabilito
    por un error -- el llamador debe reasignar su variable con este valor de
    retorno antes de pasarlo a la siguiente llamada, ver Fase 6).
    """
    step = 0
    step_start = O.iter  # ver nota del bug de MAX_STEPS acumulado, arriba
    settled_counter = 0

    # Ids ORIGINALES, capturados una unica vez (ver nota tecnica arriba).
    id_to_body = {b.id: b for b in tracked_bodies}
    active_ids = set(id_to_body.keys())
    anomalous_ids = set()
    n_total = len(id_to_body)

    csv_file = None
    csv_writer = None
    if csv_path is not None:
        file_is_new = not os.path.exists(csv_path)
        csv_file = open(csv_path, 'a', newline='')
        csv_writer = csv.writer(csv_file)
        if file_is_new:
            csv_writer.writerow([
                'stage', 'iteration', 'simulation_time', 'kinetic_energy',
                'unbalanced_force', 'number_of_contacts', 'max_height',
                'center_of_mass_z', 'n_anomalous',
            ])

    while (step - step_start) < P.MAX_STEPS:
        O.run(P.PRINT_INTERVAL, True)
        step = O.iter

        max_speed = 0.0
        min_z = float('inf')
        max_z = float('-inf')
        z_sum = 0.0
        n_active_now = 0
        newly_anomalous = []

        for bid in list(active_ids):
            b = id_to_body[bid]
            pos = b.state.pos
            vel = b.state.vel
            is_nan = math.isnan(pos[0]) or math.isnan(pos[1]) or math.isnan(pos[2])
            speed = 0.0 if is_nan else vel.norm()
            too_fast = (not is_nan) and speed > 1000
            escaped = (not is_nan) and pos[2] < min_z_limit

            if is_nan or too_fast or escaped:
                reason = "NaN" if is_nan else ("velocidad absurda" if too_fast else "fuera de dominio")
                print(f"{label} AVISO: cuerpo id={bid} marcado ANOMALO ({reason}) en el paso {step} "
                      f"-- se elimina de la simulacion.")
                newly_anomalous.append(bid)
                continue

            max_speed = max(max_speed, speed)
            min_z = min(min_z, pos[2])
            max_z = max(max_z, pos[2])
            z_sum += pos[2]
            n_active_now += 1

        # Eliminamos DESPUES de terminar de recorrer la lista (nunca durante),
        # y siempre usando el id original guardado en id_to_body -- nunca uno
        # releido desde el propio cuerpo despues de haberlo eliminado.
        for bid in newly_anomalous:
            O.bodies.erase(bid)
            active_ids.discard(bid)
            anomalous_ids.add(bid)
            if extra_erase_map is not None:
                for extra_id in extra_erase_map.get(bid, []):
                    try:
                        O.bodies.erase(extra_id)
                    except Exception as e:
                        print(f"{label} AVISO: no se pudo eliminar id extra={extra_id} "
                              f"asociado a bid={bid} ({type(e).__name__}: {e}) -- "
                              f"probablemente ya no existia, se continua.")

        anomalous_fraction = len(anomalous_ids) / n_total if n_total > 0 else 0.0
        if anomalous_fraction > max_anomalous_fraction:
            raise RuntimeError(
                f"{label} ERROR: {len(anomalous_ids)}/{n_total} cuerpos ({anomalous_fraction*100:.1f}%) "
                f"eliminados por anomalos en el paso {step} -- esto ya no es un artefacto aislado, "
                f"parece un problema sistemico (revisar parametros de material/timestep)."
            )

        ke = utils.kineticEnergy()
        uf = utils.unbalancedForce() if len(O.interactions) > 0 else 1.0
        # Guarda contra NaN: al arrancar una etapa (muy pocos contactos aun
        # establecidos) unbalancedForce() puede devolver NaN (caso borde 0/0),
        # visto en la Fase 7 al agregar la tolva. Un NaN nunca cumple '< umbral'
        # (no rompe la logica de asentamiento), pero lo tratamos como 'todavia
        # no en equilibrio' explicitamente en vez de dejar el NaN correr suelto
        # por el print y el CSV.
        if math.isnan(uf):
            uf = 1.0
        n_contacts = sum(1 for i in O.interactions if i.isReal)

        if vtk_exporter is not None:
            vtk_exporter = vtk_export.export_snapshot(vtk_exporter, list(active_ids), label=label)

        print(f"{label} paso={step:6d}  t={O.time:.5f}s  dt={O.dt:.3e}s  "
              f"E_cin={ke:.6e}J  unbalancedForce={uf:.5f}  v_max={max_speed:.5f}m/s  "
              f"z_min={min_z:.5f}m  anomalos={len(anomalous_ids)}")

        if csv_writer is not None:
            com_z = (z_sum / n_active_now) if n_active_now > 0 else float('nan')
            csv_writer.writerow([
                csv_stage, step, O.time, ke, uf, n_contacts,
                max_z if n_active_now > 0 else float('nan'), com_z, len(anomalous_ids),
            ])
            csv_file.flush()

        if extra_check is not None:
            extra_check(step)

        if uf < P.UNBALANCED_FORCE_THRESHOLD and max_speed < P.SETTLED_VELOCITY_THRESHOLD:
            settled_counter += 1
        else:
            settled_counter = 0

        if settled_counter >= P.SETTLED_CHECKS_REQUIRED:
            print(f"{label} Sistema alcanzo condicion cuasi-estatica en el paso {step} (t={O.time:.5f}s)")
            break

    else:
        print(f"{label} AVISO: esta etapa ejecuto P.MAX_STEPS ({P.MAX_STEPS}) pasos "
              f"propios (paso global actual={step}) sin llegar a la condicion "
              f"cuasi-estatica (settled_counter={settled_counter}/{P.SETTLED_CHECKS_REQUIRED}). "
              f"La etapa se corta aqui de todas formas -- esto ya indica que la etapa en "
              f"si no convergio en su propio presupuesto (P.MAX_STEPS ya NO es acumulado "
              f"entre etapas, ver nota de la Fase 10 en el docstring de esta funcion).")

    if csv_file is not None:
        csv_file.close()

    return step, anomalous_ids, vtk_exporter
