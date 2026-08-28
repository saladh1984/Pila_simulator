"""
analysis/render_pile_animation.py
====================================
Genera un video (MP4) de la formacion de la pila a partir de los snapshots
VTK legacy ASCII exportados por simulation/vtk_export.py durante la corrida
oficial de Fase 9 (clumps, N=150) en output/vtk/pila-spheres-*.vtk.

No depende de la libreria 'vtk' ni de ParaView: los archivos VTK legacy
ASCII que exporta yade.export.VTKExporter son texto simple (POINTS +
SCALARS), asi que se parsean a mano con un parser minimo. Dependencias:
numpy, matplotlib (con ffmpeg del sistema disponible para el writer).

Salida: output/video/pila_simulacion.mp4
"""
import glob
import os
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VTK_DIR = os.path.join(PROJECT_ROOT, 'output', 'vtk')
OUT_DIR = os.path.join(PROJECT_ROOT, 'output', 'video')
OUT_PATH = os.path.join(OUT_DIR, 'pila_simulacion.mp4')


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
    files = sorted(
        glob.glob(os.path.join(VTK_DIR, '*.vtk')),
        key=lambda p: int(re.search(r'(\d+)\.vtk$', p).group(1)),
    )
    if not files:
        print(f"No se encontraron archivos .vtk en {VTK_DIR}. Nada que renderizar.")
        return

    print(f"Encontrados {len(files)} frames VTK. Parseando...")
    frames = [parse_vtk_legacy(f) for f in files]

    all_points = np.vstack([fr['points'] for fr in frames])
    pad = 0.05
    xlim = (all_points[:, 0].min() - pad, all_points[:, 0].max() + pad)
    ylim = (all_points[:, 1].min() - pad, all_points[:, 1].max() + pad)
    zlim = (0.0, all_points[:, 2].max() + pad)

    all_vel = np.concatenate([fr.get('velocity', np.zeros(len(fr['points']))) for fr in frames])
    vmax = max(all_vel.max(), 1e-6)

    all_radius = np.concatenate([fr.get('radius', np.full(len(fr['points']), 0.01)) for fr in frames])
    r_mean = all_radius.mean()

    os.makedirs(OUT_DIR, exist_ok=True)

    fig = plt.figure(figsize=(7, 6))
    ax = fig.add_subplot(111, projection='3d')

    HOLD_LAST_FRAMES = 12
    FPS = 8

    writer = FFMpegWriter(fps=FPS, metadata=dict(artist='Pila_simulator (YADE DEM)'), bitrate=2400)

    print(f"Renderizando video -> {OUT_PATH}")
    with writer.saving(fig, OUT_PATH, dpi=130):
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
                f"Formacion de la pila (clumps, N=150) -- frame {frame_label + 1}/{len(frames)}\n"
                f"color = velocidad (m/s), 0 a {vmax:.2f}"
            )
            writer.grab_frame()
            if idx % 5 == 0 or idx == total - 1:
                print(f"  frame {idx + 1}/{total}")

    plt.close(fig)
    size_kb = os.path.getsize(OUT_PATH) / 1024
    print(f"Listo: {OUT_PATH} ({size_kb:.0f} KB)")


if __name__ == '__main__':
    main()
