"""
simulation/config_loader.py
=============================
Utilidad compartida para cargar config/parameters.py, usada por todos
los scripts de simulacion a partir de la Fase 2 (evita repetir el
workaround en cada archivo).
"""
import os
import importlib.util


def load_parameters():
    """
    Carga config/parameters.py como modulo Python y lo retorna.

    IMPORTANTE: no usamos "from config import parameters" porque YADE
    define internamente un modulo propio llamado "config" (metadatos de
    compilacion, yade/config.py) que Python encuentra primero por estar
    cacheado en sys.modules desde el arranque de YADE -- sin importar el
    orden de sys.path. Por eso cargamos el archivo directamente por ruta.

    Asume que el script que llama a esta funcion se ejecuta con el
    directorio de trabajo actual (os.getcwd()) parado en la raiz del
    proyecto (ver README.md). __file__ no es confiable dentro de un
    script corrido por "yade".
    """
    project_root = os.getcwd()
    params_path = os.path.join(project_root, 'config', 'parameters.py')

    if not os.path.isfile(params_path):
        raise FileNotFoundError(
            f"No se encontro {params_path}.\n"
            f"Este proyecto debe ejecutarse parado en su carpeta raiz "
            f"(donde esta README.md). Directorio actual: {project_root}"
        )

    spec = importlib.util.spec_from_file_location('pila_simulator_parameters', params_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
