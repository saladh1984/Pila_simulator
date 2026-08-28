"""
simulation/vtk_export.py
==========================
Exportacion de snapshots VTK/VTU de las particulas para visualizar la
simulacion en ParaView (Fase 6/7).

Usa yade.export.VTKExporter, la herramienta estandar de YADE para este
proposito. Por ahora exportamos SOLO las esferas (el material granular
en si, que es lo que realmente se mueve y forma la pila): las paredes y
el piso son cajas fijas (utils.box) y no se exportan en esta primera
version -- VTKExporter esta pensado sobre todo para esferas/facetas, y
no vale la pena arriesgar una API de "cajas" que no estamos seguros
exista en esta version. Si en Fase 7 hace falta ver el recipiente en
ParaView, se puede recrear con un "Box Source" directamente en ParaView
usando las dimensiones de config/parameters.py (BUCKET_*), sin
depender de exportar geometria fija en cada frame.

Cada llamada a exportSpheres() escribe un archivo nuevo numerado. En esta
version de YADE el formato real resulto ser VTK legacy ASCII, con nombres
tipo pila-spheres-00000000.vtk, pila-spheres-00000001.vtk, etc. (no .vtu/XML
como se esperaba originalmente -- igual de valido, ParaView lo abre sin
problema). ParaView reconoce la serie automaticamente si se abre el primer
archivo con "Group Files" activado (ver paraview/README_PARAVIEW.md, Fase 7).

Diseno defensivo: si la variante con campos extra (what=...) falla por
algun motivo de compatibilidad de API, se reintenta con una exportacion
minima (solo posicion + radio, que YADE siempre incluye). Si incluso eso
falla, se deshabilita el export para el resto de la corrida en vez de
abortar la simulacion -- la fisica es lo prioritario, el VTK es un
extra.
"""
import os

from yade import export


def create_exporter(P):
    """Crea el VTKExporter de esferas para esta corrida. Retorna None si
    VTK_EXPORT_ENABLED es False en la configuracion."""
    if not getattr(P, 'VTK_EXPORT_ENABLED', True):
        return None
    os.makedirs(P.VTK_OUTPUT_DIR, exist_ok=True)
    base_path = os.path.join(P.VTK_OUTPUT_DIR, P.VTK_OUTPUT_PREFIX)
    return export.VTKExporter(base_path)


def export_snapshot(vtk_exporter, sphere_ids, label='[vtk]'):
    """
    Exporta un snapshot de las particulas con ids en sphere_ids.

    Retorna el vtk_exporter (posiblemente None si se tuvo que deshabilitar
    por un error de API) para que el llamador actualice su referencia:

        vtk_exporter = vtk_export.export_snapshot(vtk_exporter, ids)
    """
    if vtk_exporter is None or not sphere_ids:
        return vtk_exporter

    try:
        vtk_exporter.exportSpheres(
            ids=sphere_ids,
            what=dict(
                velocity='b.state.vel.norm()',
                particle_id='b.id',
            ),
        )
        return vtk_exporter
    except TypeError as e:
        print(f"{label} AVISO: exportSpheres(ids=..., what=...) fallo por "
              f"incompatibilidad de firma ({e}). Reintentando con exportacion "
              f"minima (sin 'what').")
    except Exception as e:
        print(f"{label} AVISO: exportSpheres(ids=..., what=...) fallo "
              f"inesperadamente ({type(e).__name__}: {e}). Reintentando con "
              f"exportacion minima.")

    try:
        vtk_exporter.exportSpheres(ids=sphere_ids)
        return vtk_exporter
    except Exception as e:
        print(f"{label} ERROR: exportSpheres minimo tambien fallo "
              f"({type(e).__name__}: {e}). Se deshabilita la exportacion VTK "
              f"para el resto de esta corrida (la simulacion fisica continua "
              f"sin verse afectada).")
        return None


def export_all_snapshot(vtk_exporter, label='[vtk]'):
    """
    Como export_snapshot(), pero SIN pasar una lista de ids -- exporta
    todas las esferas que existen actualmente en la escena.

    Pensado para el pipeline de clumps (Fase 8, paso 2): cuando un clump
    se elimina por anomalia (O.bodies.erase(clump_id) en monitoring.py),
    no es trivial saber desde afuera si sus esferas miembro quedaron
    "huerfanas" (eliminadas junto con el clump o todavia presentes) sin
    ejecutar YADE para comprobarlo -- en vez de pasar una lista de ids
    que podria incluir cuerpos ya eliminados (y hacer fallar el export),
    dejamos que YADE exporte directamente lo que efectivamente sigue
    existiendo en la escena en este momento.
    """
    if vtk_exporter is None:
        return None

    try:
        vtk_exporter.exportSpheres(what=dict(velocity='b.state.vel.norm()'))
        return vtk_exporter
    except TypeError as e:
        print(f"{label} AVISO: exportSpheres(what=...) fallo por incompatibilidad "
              f"de firma ({e}). Reintentando sin 'what'.")
    except Exception as e:
        print(f"{label} AVISO: exportSpheres(what=...) fallo inesperadamente "
              f"({type(e).__name__}: {e}). Reintentando sin 'what'.")

    try:
        vtk_exporter.exportSpheres()
        return vtk_exporter
    except Exception as e:
        print(f"{label} ERROR: exportSpheres() basico tambien fallo "
              f"({type(e).__name__}: {e}). Se deshabilita la exportacion VTK "
              f"para el resto de esta corrida.")
        return None
