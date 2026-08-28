"""
analysis/pile_analysis.py
===========================
Metricas geometricas y fisicas basicas de la pila de material formada
tras la descarga (Fase 5). Deja preparada la arquitectura para las
metricas mas finas de la Fase 9 (angulo de reposo, distribucion espacial
de tamanos/velocidades, numero de contactos, coordinacion media -- ver
seccion 11 del encargo original).

IMPORTANTE: estas funciones trabajan sobre una lista de Body ya
identificados como "parte de la pila" (tipicamente: particulas que
llegaron al piso principal, excluyendo las que quedaron atascadas en el
recipiente y las marcadas anomalas). La seleccion de que cuerpos son
"la pila" la hace el script que llama a este modulo (ver
simulation/phase5_pile_formation.py), no este modulo.
"""
import math

from yade import *


def compute_pile_metrics(pile_bodies, floor_z=0.0):
    """
    Calcula metricas basicas de la pila (seccion 11 del encargo original):
      - altura maxima (sobre la superficie del piso)
      - extension horizontal (ancho en X, largo en Y, radio equivalente)
      - centro de masa (ponderado por masa REAL de cada particula, no
        un simple promedio de posiciones -- las fases anteriores usaban
        promedio simple para chequeos rapidos, aqui usamos masa real
        porque las particulas tienen tamanos distintos, PSD, desde la Fase 3)
      - energia cinetica total del sistema
      - numero de particulas

    Retorna un diccionario con los resultados, o None si pile_bodies esta vacia.
    """
    if not pile_bodies:
        return None

    xs = [b.state.pos[0] for b in pile_bodies]
    ys = [b.state.pos[1] for b in pile_bodies]
    zs = [b.state.pos[2] for b in pile_bodies]
    masses = [b.state.mass for b in pile_bodies]

    total_mass = sum(masses)
    com_x = sum(x * m for x, m in zip(xs, masses)) / total_mass
    com_y = sum(y * m for y, m in zip(ys, masses)) / total_mass
    com_z = sum(z * m for z, m in zip(zs, masses)) / total_mass

    max_height = max(zs) - floor_z
    width_x = max(xs) - min(xs)
    length_y = max(ys) - min(ys)

    # Radio equivalente: aproxima la huella horizontal de la pila como un
    # circulo con la misma area que el bounding box en X-Y. Es una
    # aproximacion simple y razonable para una primera version (ver
    # docs/methodology.md para alternativas mas precisas: casco convexo,
    # radio de giro, etc.)
    footprint_area = width_x * length_y
    equivalent_radius = math.sqrt(footprint_area / math.pi) if footprint_area > 0 else 0.0

    return {
        'n_particles': len(pile_bodies),
        'total_mass_kg': total_mass,
        'max_height_m': max_height,
        'width_x_m': width_x,
        'length_y_m': length_y,
        'equivalent_radius_m': equivalent_radius,
        'center_of_mass': (com_x, com_y, com_z),
        'kinetic_energy_J': utils.kineticEnergy(),
    }


def print_pile_report(metrics, title="METRICAS DE LA PILA"):
    """Imprime un reporte legible de las metricas calculadas por compute_pile_metrics."""
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    if metrics is None:
        print("No hay particulas en la pila para analizar.")
        print("=" * 60)
        return
    print(f"Numero de particulas          : {metrics['n_particles']}")
    print(f"Masa total                    : {metrics['total_mass_kg']:.4f} kg")
    print(f"Altura maxima                 : {metrics['max_height_m']:.4f} m")
    print(f"Ancho en X                    : {metrics['width_x_m']:.4f} m")
    print(f"Largo en Y                    : {metrics['length_y_m']:.4f} m")
    print(f"Radio equivalente (huella)    : {metrics['equivalent_radius_m']:.4f} m")
    com = metrics['center_of_mass']
    print(f"Centro de masa (x,y,z)        : ({com[0]:.4f}, {com[1]:.4f}, {com[2]:.4f}) m")
    print(f"Energia cinetica del sistema  : {metrics['kinetic_energy_J']:.6e} J")
    print("=" * 60)


# ---------------------------------------------------------------------------
# FASE 9 -- metricas avanzadas
# ---------------------------------------------------------------------------
# Nota de diseño comun a todas estas funciones: NINGUNA depende de conocer
# la forma exacta de cada cuerpo (esfera pura o piedra/clump). Como todos
# los materiales del proyecto comparten la MISMA densidad (config/parameters.py
# DENSITY), volumen = masa/densidad para cualquier forma -- eso hace que
# estas funciones sirvan igual para el pipeline de esferas (Fase 5/6/7) y
# para el de piedras (Fase 8), sin cambios. La unica excepcion es
# compute_coordination_number, que necesita ids de cuerpos con geometria de
# colision real (esferas puras, o esferas MIEMBRO en el caso de clumps --
# el cuerpo del clump en si no tiene forma de colision propia) -- por eso
# recibe pile_ids en vez de pile_bodies, y es responsabilidad del script
# que llama entregar los ids correctos (ver simulation/phase9_pile_analysis.py).


def compute_pile_volume(pile_bodies, density, equivalent_radius=None, max_height=None):
    """
    Volumen SOLIDO real de la pila (masa total / densidad -- exacto,
    no una aproximacion geometrica). Si ademas se entregan
    equivalent_radius y max_height (de compute_pile_metrics), se calcula
    tambien un volumen APARENTE/bulk estimando la pila como un cono
    (V = (1/3)*pi*r^2*h) y una porosidad aparente = 1 - solido/bulk.

    ADVERTENCIA sobre el volumen bulk/porosidad: una pila real no es un
    cono perfecto (apice redondeado, base irregular), asi que este numero
    es solo un orden de magnitud, no una medicion precisa -- util para
    detectar valores absurdos (ej. porosidad negativa o mayor a 1
    indicaria un error en otro lado), no para reportar como resultado
    cientifico final sin mas contexto.

    Retorna un diccionario, o None si pile_bodies esta vacia.
    """
    if not pile_bodies:
        return None
    solid_volume = sum(b.state.mass for b in pile_bodies) / density
    result = {'solid_volume_m3': solid_volume}
    if equivalent_radius is not None and max_height is not None and equivalent_radius > 0:
        bulk_volume = (1.0 / 3.0) * math.pi * equivalent_radius ** 2 * max_height
        result['bulk_volume_cone_estimate_m3'] = bulk_volume
        result['porosity_estimate'] = (1.0 - solid_volume / bulk_volume) if bulk_volume > 0 else float('nan')
    return result


def print_volume_report(result, title="VOLUMEN Y POROSIDAD DE LA PILA"):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    if result is None:
        print("No hay particulas en la pila para analizar.")
        print("=" * 60)
        return
    print(f"Volumen solido (masa/densidad) : {result['solid_volume_m3']:.6e} m3")
    if 'bulk_volume_cone_estimate_m3' in result:
        print(f"Volumen bulk (aprox. cono)      : {result['bulk_volume_cone_estimate_m3']:.6e} m3")
        print(f"Porosidad aparente (aprox.)     : {result['porosity_estimate']:.4f}  "
              f"(0=solido perfecto, ->1 = casi todo hueco; aproximacion, ver docstring)")
    print("=" * 60)


def _radial_bins(pile_bodies, center_xy, n_bins):
    """
    Helper interno: agrupa pile_bodies en n_bins anillos radiales
    concentricos alrededor de center_xy=(cx,cy), segun distancia
    horizontal r = sqrt((x-cx)^2+(y-cy)^2). Retorna (r_max, bins), donde
    bins es una lista de n_bins listas de Body (indice 0 = anillo mas
    cercano al centro).
    """
    cx, cy = center_xy
    radii = [math.hypot(b.state.pos[0] - cx, b.state.pos[1] - cy) for b in pile_bodies]
    r_max = max(radii) if radii else 0.0
    bins = [[] for _ in range(n_bins)]
    if r_max <= 0:
        if pile_bodies:
            bins[0] = list(pile_bodies)
        return r_max, bins
    for b, r in zip(pile_bodies, radii):
        idx = min(int(r / r_max * n_bins), n_bins - 1)
        bins[idx].append(b)
    return r_max, bins


def compute_spatial_size_distribution(pile_bodies, density, center_xy, n_bins=5):
    """
    PSD en funcion de la posicion radial: para cada anillo concentrico
    (ver _radial_bins), calcula el diametro EQUIVALENTE (diametro de una
    esfera del mismo volumen: d_eq = 2*(3*masa/(4*pi*densidad))^(1/3),
    valido para esferas y piedras/clumps por igual -- ver nota de modulo)
    promedio de las particulas de ese anillo. Revela segregacion por
    tamano (fenomeno comun en pilas granulares reales: particulas grandes
    tienden a rodar/rebotar mas lejos del centro que las chicas).

    Retorna una lista de diccionarios (uno por anillo CON particulas,
    los anillos vacios se omiten), ordenados de mas cercano a mas lejano
    del centro.
    """
    if not pile_bodies:
        return []
    r_max, bins = _radial_bins(pile_bodies, center_xy, n_bins)
    result = []
    for idx, bodies_in_bin in enumerate(bins):
        if not bodies_in_bin:
            continue
        d_eqs = [2.0 * (3.0 * b.state.mass / (4.0 * math.pi * density)) ** (1.0 / 3.0) for b in bodies_in_bin]
        r_inner = r_max * idx / n_bins
        r_outer = r_max * (idx + 1) / n_bins
        result.append({
            'r_inner_m': r_inner,
            'r_outer_m': r_outer,
            'n_particles': len(bodies_in_bin),
            'mean_diameter_eq_m': sum(d_eqs) / len(d_eqs),
        })
    return result


def print_spatial_size_distribution_report(result, title="PSD ESPACIAL (segregacion por tamano)"):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    if not result:
        print("No hay datos suficientes para el analisis.")
        print("=" * 60)
        return
    for row in result:
        print(f"  r=[{row['r_inner_m']:.4f}, {row['r_outer_m']:.4f}]m  "
              f"n={row['n_particles']:3d}  d_eq_prom={row['mean_diameter_eq_m']:.4f}m")
    print("=" * 60)


def compute_spatial_velocity_map(pile_bodies, center_xy, n_bins=5):
    """
    Rapidez promedio por anillo radial (ver _radial_bins) -- deberia ser
    cercana a 0 en TODOS los anillos si la pila realmente esta en reposo;
    valores altos y localizados en algun anillo especifico sugieren que
    esa zona todavia no convergio o que el criterio de asentamiento
    (P.SETTLED_VELOCITY_THRESHOLD) se cumplio "en promedio" sin que cada
    particula individual este realmente quieta.

    Retorna una lista de diccionarios (mismo formato de anillos que
    compute_spatial_size_distribution).
    """
    if not pile_bodies:
        return []
    r_max, bins = _radial_bins(pile_bodies, center_xy, n_bins)
    result = []
    for idx, bodies_in_bin in enumerate(bins):
        if not bodies_in_bin:
            continue
        speeds = [b.state.vel.norm() for b in bodies_in_bin]
        r_inner = r_max * idx / n_bins
        r_outer = r_max * (idx + 1) / n_bins
        result.append({
            'r_inner_m': r_inner,
            'r_outer_m': r_outer,
            'n_particles': len(bodies_in_bin),
            'mean_speed_m_s': sum(speeds) / len(speeds),
            'max_speed_m_s': max(speeds),
        })
    return result


def print_spatial_velocity_map_report(result, title="MAPA ESPACIAL DE VELOCIDADES"):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    if not result:
        print("No hay datos suficientes para el analisis.")
        print("=" * 60)
        return
    for row in result:
        print(f"  r=[{row['r_inner_m']:.4f}, {row['r_outer_m']:.4f}]m  "
              f"n={row['n_particles']:3d}  v_prom={row['mean_speed_m_s']:.6f}m/s  "
              f"v_max={row['max_speed_m_s']:.6f}m/s")
    print("=" * 60)


def compute_coordination_number(pile_ids, id_to_particle_map=None):
    """
    Numero de coordinacion medio: pares UNICOS de PARTICULAS REALES en
    contacto (cada contacto toca 2 particulas), normalizado por el
    numero de particulas -- formula estandar Z = 2*n_pares / n_particulas.

    IMPORTANTE (piedras/clumps, ver nota de modulo): el cuerpo del clump
    en si NO tiene geometria de colision propia -- los contactos reales
    (O.interactions) ocurren entre sus esferas MIEMBRO, y DOS piedras
    vecinas pueden tocarse por MAS DE UNA esfera miembro a la vez (serian
    2+ interacciones "reales" en YADE, pero representan UN solo contacto
    fisico piedra-piedra). Contar interacciones de esfera directamente y
    dividir por numero de esferas SUBESTIMA Z artificialmente (bug real
    detectado en la primera corrida de Fase 9: salio Z=0.72, imposible
    para una pila ya convergida y en reposo).

    id_to_particle_map: opcional, dict {id_esfera_miembro: id_clump}.
    Si se entrega, los contactos se agregan al nivel de PARTICULA REAL
    (par unico piedra_A-piedra_B, sin duplicar aunque haya varios
    contactos de esfera entre las mismas dos piedras) antes de calcular
    Z. Si no se entrega (pipeline de esferas puras, donde cada id YA es
    una particula real), se usa mapeo identidad (cada id mapea a si
    mismo) -- pile_ids debe ser entonces directamente los ids de esfera.

    pile_ids: conjunto de ids con geometria de colision real a
    considerar (ids de esfera para esferas puras, o la UNION de ids de
    esferas miembro de los clumps validos de la pila para piedras -- ver
    simulation/phase9_pile_analysis.py para como se arma ese conjunto).

    Retorna un diccionario con el resultado.
    """
    pile_ids = set(pile_ids)
    if id_to_particle_map is None:
        id_to_particle_map = {i: i for i in pile_ids}

    contact_pairs = set()
    for i in O.interactions:
        if not i.isReal or i.id1 not in pile_ids or i.id2 not in pile_ids:
            continue
        p1 = id_to_particle_map.get(i.id1, i.id1)
        p2 = id_to_particle_map.get(i.id2, i.id2)
        if p1 == p2:
            # Contacto interno a la misma particula real (no deberia darse
            # entre miembros del mismo clump -- YADE ya los excluye de la
            # colision -- pero se descarta por seguridad si aparece).
            continue
        contact_pairs.add(frozenset((p1, p2)))

    n_particles = len(set(id_to_particle_map.get(i, i) for i in pile_ids))
    mean_z = (2.0 * len(contact_pairs) / n_particles) if n_particles > 0 else 0.0
    return {
        'n_particle_particle_contacts': len(contact_pairs),
        'n_particles_considered': n_particles,
        'mean_coordination_number': mean_z,
    }


def print_coordination_report(result, title="NUMERO DE COORDINACION"):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    print(f"Contactos particula-particula   : {result['n_particle_particle_contacts']}")
    print(f"Particulas consideradas          : {result['n_particles_considered']}")
    print(f"Numero de coordinacion medio (Z) : {result['mean_coordination_number']:.4f}")
    print("=" * 60)
