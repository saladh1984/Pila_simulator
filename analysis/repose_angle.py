"""
analysis/repose_angle.py
===========================
Estimacion del angulo de reposo de la pila (Fase 9), a partir del perfil
radial de altura h(r) medido desde un centro de referencia (tipicamente
el centro de masa horizontal de la pila, ver analysis/pile_analysis.py
compute_pile_metrics -> 'center_of_mass').

METODO (estandar en literatura DEM de pilas granulares formadas por
descarga puntual/lineal, ver docs/methodology.md para referencias cuando
se agregue en Fase 11): se agrupan las particulas en anillos concentricos
por distancia radial r al centro, se toma la altura de un PERCENTIL alto
(por defecto 90%, no el maximo estricto, para filtrar alguna particula
suelta anormalmente alta) de cada anillo como h(r), y se ajusta una recta
a la ZONA INTERMEDIA del perfil (excluyendo el apice, que suele estar
redondeado por el radio finito de las particulas, y el borde/pie de la
pila, que se aplana por particulas sueltas que rodaron mas lejos) -- la
pendiente de esa recta da el angulo de reposo: theta = atan(-pendiente).

No se usa la pendiente completa apice-a-borde porque un perfil real de
pila DEM no es un cono perfecto: incluir el apice o el borde en el ajuste
distorsiona (generalmente subestima) el angulo de reposo real de la
region de talud recto.

Sin dependencias externas (sin numpy/scipy) -- el ajuste lineal se hace
con la formula cerrada de minimos cuadrados, consistente con el resto del
proyecto (ver simulation/monitoring.py, tambien sin numpy).
"""
import math


def compute_height_profile(pile_bodies, center_xy, floor_z=0.0, n_bins=12, height_percentile=0.9):
    """
    Retorna una lista de (r_mid, h) -- un punto por anillo radial que
    tuvo al menos una particula, con r_mid = radio medio del anillo y
    h = altura representativa (percentil height_percentile, 0-1, de las
    alturas de las particulas de ese anillo, sobre floor_z). Ordenada de
    radio menor a mayor.
    """
    cx, cy = center_xy
    points = []
    for b in pile_bodies:
        x, y, z = b.state.pos
        r = math.hypot(x - cx, y - cy)
        points.append((r, z - floor_z))

    if not points:
        return []

    r_max = max(r for r, _ in points)
    if r_max <= 0:
        return []

    bins = [[] for _ in range(n_bins)]
    for r, h in points:
        idx = min(int(r / r_max * n_bins), n_bins - 1)
        bins[idx].append(h)

    profile = []
    for idx, heights in enumerate(bins):
        if not heights:
            continue
        heights_sorted = sorted(heights)
        k = int(round(height_percentile * (len(heights_sorted) - 1)))
        h_repr = heights_sorted[k]
        r_mid = r_max * (idx + 0.5) / n_bins
        profile.append((r_mid, h_repr))
    return profile


def _linear_fit(xs, ys):
    """
    Ajuste lineal simple por minimos cuadrados (formula cerrada, sin
    numpy): y = m*x + b. Retorna (m, b). Lanza ValueError si todos los
    puntos tienen el mismo x (pendiente indefinida).
    """
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den = sum((x - mean_x) ** 2 for x in xs)
    if den == 0:
        raise ValueError("No se puede ajustar una recta: todos los puntos tienen el mismo radio.")
    m = num / den
    b = mean_y - m * mean_x
    return m, b


def estimate_angle_of_repose(pile_bodies, center_xy, floor_z=0.0, n_bins=12,
                              height_percentile=0.9, r_fit_min_fraction=0.2,
                              r_fit_max_fraction=0.85):
    """
    Estima el angulo de reposo (en grados) ajustando una recta a la zona
    intermedia del perfil radial de altura h(r) (ver docstring del modulo
    y compute_height_profile).

    r_fit_min_fraction / r_fit_max_fraction: fraccion (0-1) del radio
    maximo del perfil que delimita la zona de ajuste (excluye apice y
    borde). Los valores por defecto (0.2 a 0.85) son un punto de partida
    razonable, NO una calibracion -- si el resultado se ve raro (ej. muy
    pocos puntos entran en el rango, o el angulo sale negativo/absurdo),
    conviene revisar 'profile_full' en el retorno e inspeccionar
    visualmente el perfil completo antes de confiar en el numero.

    Retorna un diccionario con el angulo estimado y datos de diagnostico,
    o None si no hay suficientes datos (menos de 2 puntos en la zona de
    ajuste, o menos de 3 anillos con datos en el perfil completo).
    """
    profile = compute_height_profile(pile_bodies, center_xy, floor_z, n_bins, height_percentile)
    if len(profile) < 3:
        return None

    r_max_profile = max(r for r, _ in profile)
    r_lo = r_fit_min_fraction * r_max_profile
    r_hi = r_fit_max_fraction * r_max_profile
    fit_points = [(r, h) for r, h in profile if r_lo <= r <= r_hi]

    if len(fit_points) < 2:
        return None

    xs = [r for r, _ in fit_points]
    ys = [h for _, h in fit_points]
    try:
        slope, intercept = _linear_fit(xs, ys)
    except ValueError:
        return None

    angle_rad = math.atan(-slope)
    angle_deg = math.degrees(angle_rad)

    return {
        'angle_of_repose_deg': angle_deg,
        'slope': slope,
        'intercept': intercept,
        'n_points_used_in_fit': len(fit_points),
        'r_fit_range_m': (r_lo, r_hi),
        'profile_full': profile,
    }


def print_repose_report(result, title="ANGULO DE REPOSO ESTIMADO"):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    if result is None:
        print("No hay suficientes datos en la pila para estimar el angulo de reposo "
              "(perfil radial con menos de 3 anillos con datos, o menos de 2 puntos "
              "en la zona de ajuste).")
        print("=" * 60)
        return
    print(f"Angulo de reposo estimado      : {result['angle_of_repose_deg']:.2f} grados")
    print(f"Pendiente del ajuste (dh/dr)   : {result['slope']:.4f}")
    print(f"Puntos usados en el ajuste     : {result['n_points_used_in_fit']} "
          f"(radios entre {result['r_fit_range_m'][0]:.4f}m y {result['r_fit_range_m'][1]:.4f}m)")
    print("Perfil radial completo (r_m, h_m) -- '<- ajuste' marca los puntos usados:")
    r_lo, r_hi = result['r_fit_range_m']
    for r, h in result['profile_full']:
        marker = " <- ajuste" if r_lo <= r <= r_hi else ""
        print(f"  r={r:.4f}  h={h:.4f}{marker}")
    print("=" * 60)
