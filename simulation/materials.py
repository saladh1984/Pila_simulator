"""
simulation/materials.py
=========================
Creacion de materiales DEM del proyecto.

Los valores vienen de config/parameters.py y son DEMOSTRATIVOS: aproximan
un material rocoso granular pero NO estan calibrados con ensayos
experimentales (ver docs/methodology.md para la discusion completa).
"""
import math

from yade import *  # da acceso a O, FrictMat, etc. (ver nota en simulation/engines.py)


def create_demo_material(P, label='mat_demo'):
    """
    Crea y registra en O.materials el material FrictMat demostrativo.
    Retorna el label, para referenciarlo al crear cuerpos
    (utils.sphere(..., material=label), utils.box(..., material=label), etc.).
    """
    mat = FrictMat(
        young=P.YOUNG_MODULUS,
        poisson=P.POISSON_RATIO,
        frictionAngle=math.radians(P.FRICTION_ANGLE_DEG),
        density=P.DENSITY,
        label=label,
    )
    O.materials.append(mat)
    return label
