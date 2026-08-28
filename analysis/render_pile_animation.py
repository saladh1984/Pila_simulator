"""
analysis/render_pile_animation.py
====================================
Genera un video (MP4) a partir de una serie de snapshots VTK legacy ASCII
exportados por simulation/vtk_export.py (cualquier corrida que haya
dejado VTK_EXPORT_ENABLED=True: la oficial de Fase 9 en output/vtk/, o
un experimento como output/vtk_caida10m/).

No depende de la libreria 'vtk' ni de ParaView: los archivos VTK legacy
ASCII que exporta yade.export.VTKExporter son texto simple (POINTS +
SCALARS), asi que se parsean a mano con un parser minimo. Dependencias:
numpy, matplotlib (con ffmpeg del sistema disponible para el writer).

Uso (por defecto, corrida oficial de Fase 9):
    python3 analysis/render_pile_animation.py

Uso (otra corrida, ej. el experimento de caida de 5m):
    python3 analysis/render_pile_animation.py \
        --vtk-dir output/vtk_caida10m --out output/video/caida_5m.mp4 \
        --label "caida de 5m, esferas puras, N=150"
"""
import argparse
import glob
import os
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vtk-dir', default=os.path.join(PROJECT_ROOT, 'output', 'vtk'),
                         help='Carpeta con los snapshots *.vtk (default: output/vtk)')
    parser.add_argument('--out', default=os.path.join(PROJECT_ROOT, 'output', 'video', 'pila_simulacion.mp4'),
                         help='Ruta del MP4 de salida (default: output/video/pila_simulacion.mp4)')
    parser.add_argument('--label', default='N=150',
                         help='Texto descriptivo para el titulo del video (default: "N=150")')
    parser.add_argument('--history-csv', default=None,
                         help='CSV de historial (columna "stage") con el MISMO orden y cantidad '
                              'de filas que los frames VTK -- si se entrega, se COMPRIME toda '
                              'etapa que no sea la ULTIMA (ej. "asentamiento"), dejando 1 de cada '
                              '--settle-stride frames, y se deja COMPLETA la ultima etapa (ej. '
                              '"descarga", la accion real). Sin esto, se usan todos los frames tal cual.')
    parser.add_argument('--settle-stride', type=int, default=8,
                         help='Cada cuantos frames de las etapas tempranas se conserva uno, si se '
                              'entrega --history-csv (default: 8)')
    return parser.parse_args()


def parse_vtk_legacy(path):
    """
    Parser minimo de VTK legacy ASCII (DATASET POLYDATA) como el que
    escribe yade.export.VTKExporter: POINTS x y z por linea, luego
    bloques POINT_DATA / SCALARS <nombre> ... / LOOKUP_TABLE default /
    un valor por linea. Retorna dict con 'points' (Nx3 array) y un
    array por cada SCALARS encontrado (por nombre).
    """
    with open(path) as f:
        lines = [l.rstrip('\n') for l in f]

    points = None
    scalars = {}
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].strip()
        if line.startswith('POINTS'):
            count = int(line.split()[1])
            pts = np.empty((count, 3), dtype=float)
            for k in range(count):
                i += 1
                pts[k] = [float(v) for v in lines[i].split()]
            points = pts
        elif line.startswith('SCALARS'):
            name = line.split()[1]
            i += 2
            count = points.shape[0] if points is not None else 0
            vals = np.empty(count, dtype=float)
            for k in range(count):
                vals[k] = float(lines[i])
                if k < count - 1:
                    i += 1
            scalars[name] = vals
        i += 1

    return {'points': points, **scalars}


def main():
    args = parse_args()
    vtk_dir = args.vtk_dir
    out_path = args.out
    label = args.label

    files = sorted(
        glob.glob(os.path.join(vtk_dir, '*.vtk')),
        key=lambda p: int(re.search(r'(\d+)\.vtk$', p).group(1)),
    )
    if not files:
        print(f"No se encontraron archivos .vtk en {vtk_dir}. Nada que renderizar.")
        return

    print(f"Encontrados {len(files)} frames VTK. Parseando...")
    frames = [parse_vtk_legacy(f) for f in files]

    if args.history_csv:
        import csv as csv_module
        with open(args.history_csv) as f:
            stages = [row['stage'] for row in csv_module.DictReader(f)]
        if len(stages) != len(frames):
            print(f"AVISO: {args.history_csv} tiene {len(stages)} filas pero hay {len(frames)} "
                  f"frames VTK -- no coinciden 1 a 1, se ignora --history-csv y se usan todos los frames.")
        else:
            last_stage = stages[-1]
            keep_idx = [
                i for i, st in enumerate(stages)
                if st == last_stage or i % args.settle_stride == 0
            ]
            n_before = len(frames)
            frames = [frames[i] for i in keep_idx]
            print(f"--history-csv: comprimidas las etapas previas a '{last_stage}' "
                  f"(1 de cada {args.settle_stride} frames) -- {n_before} -> {len(frames)} frames.")

    all_points = np.vstack([fr['points'] for fr in frames])
    pad = 0.05
    xlim = (all_points[:, 0].min() - pad, all_points[:, 0].max() + pad)
    ylim = (all_points[:, 1].min() - pad, all_points[:, 1].max() + pad)
    zlim = (0.0, all_points[:, 2].max() + pad)

    all_vel = np.concatenate([fr.get('velocity', np.zeros(len(fr['points']))) for fr in frames])
    vmax = max(all_vel.max(), 1e-6)

    all_radius = np.concatenate([fr.get('radius', np.full(len(fr['points']), 0.01)) for fr in frames])
    r_mean = all_radius.mean()

    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    fig = plt.figure(figsize=(7, 6))
    ax = fig.add_subplot(111, projection='3d')

    HOLD_LAST_FRAMES = 12
    FPS = 8

    writer = FFMpegWriter(fps=FPS, metadata=dict(artist='Pila_simulator (YADE DEM)'), bitrate=2400)

    print(f"Renderizando video -> {out_path}")
    with writer.saving(fig, out_path, dpi=130):
        total = len(frames) + HOLD_LAST_FRAMES
        for idx in range(total):
            fr = frames[min(idx, len(frames) - 1)]
            ax.clear()
            pts = fr['points']
            vel = fr.get('velocity', np.zeros(len(pts)))
            rad = fr.get('radius', np.full(len(pts), r_mean))
            sizes = (rad / r_mean) ** 2 * 25

            ax.scatter(
                pts[:, 0], pts[:, 1], pts[:, 2],
                c=vel, cmap='plasma', vmin=0, vmax=vmax,
                s=sizes, depthshade=True, edgecolors='none',
            )
            ax.set_xlim(*xlim)
            ax.set_ylim(*ylim)
            ax.set_zlim(*zlim)
            ax.set_xlabel('x (m)')
            ax.set_ylabel('y (m)')
            ax.set_zlabel('z (m)')
            ax.view_init(elev=22, azim=-60)
            frame_label = min(idx, len(frames) - 1)
            ax.set_title(
                f"{label} -- frame {frame_label + 1}/{len(frames)}\n"
                f"color = velocidad (m/s), 0 a {vmax:.2f}"
            )
            writer.grab_frame()
            if idx % 5 == 0 or idx == total - 1:
                print(f"  frame {idx + 1}/{total}")

    plt.close(fig)
    size_kb = os.path.getsize(out_path) / 1024
    print(f"Listo: {out_path} ({size_kb:.0f} KB)")


if __name__ == '__main__':
    main()
