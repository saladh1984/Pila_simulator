"""
simulation/engines.py
=======================
Construccion del pipeline de motores DEM (O.engines), reutilizado por
todas las fases desde la Fase 3 en adelante.

NOTA sobre "from yade import *": dentro del script PRINCIPAL que corre
"yade -n -x script.py", YADE inyecta automaticamente en su namespace
global simbolos como O, FrictMat, ForceResetter, etc. (por eso
phase1/phase2 los usaron sin importar nada). Pero un modulo IMPORTADO
(como este) no recibe esa inyeccion automatica: necesita su propio
"from yade import *" para tener acceso a esos mismos simbolos. Este es
el patron estandar de YADE para scripts multi-archivo.

Ver simulation/phase1_hello_world.py para la explicacion linea por linea
de que hace cada motor.
"""
from yade import *


def build_dem_engines(P):
    """
    Retorna la lista de motores DEM estandar del proyecto: deteccion de
    colision (fase amplia + fase estrecha), ley de contacto elastica con
    friccion y damping de Cundall-Strack, integracion de Newton con
    gravedad, y timestep adaptativo (GlobalStiffnessTimeStepper).
    """
    return [
        ForceResetter(),
        # Bo1_Facet_Aabb agregado en la Fase 7 (tolva/embudo): las paredes
        # inclinadas de la tolva se construyen con utils.facet(), no con
        # utils.box() -- sin este functor de fase amplia, YADE nunca detecta
        # siquiera la posibilidad de contacto esfera-faceta y las particulas
        # atraviesan la tolva sin chocar (no es opcional, es indispensable).
        InsertionSortCollider([Bo1_Sphere_Aabb(), Bo1_Box_Aabb(), Bo1_Facet_Aabb()]),
        InteractionLoop(
            # Ig2_Facet_Sphere_ScGeom: mismo motivo que arriba, pero para la
            # fase angosta (geometria exacta del contacto esfera-faceta).
            [Ig2_Sphere_Sphere_ScGeom(), Ig2_Box_Sphere_ScGeom(), Ig2_Facet_Sphere_ScGeom()],
            [Ip2_FrictMat_FrictMat_FrictPhys()],
            [Law2_ScGeom_FrictPhys_CundallStrack()],
        ),
        NewtonIntegrator(gravity=(0, 0, -P.GRAVITY), damping=P.NUMERICAL_DAMPING),
        GlobalStiffnessTimeStepper(
            active=True,
            timestepSafetyCoefficient=P.TIMESTEP_SAFETY_FACTOR,
            timeStepUpdateInterval=P.TIMESTEP_UPDATE_INTERVAL,
        ),
    ]
