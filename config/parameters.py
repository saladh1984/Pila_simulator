"""
config/parameters.py
=====================
Archivo central de parametros del proyecto. Modifica valores aqui en vez
de tocar el codigo de simulacion.

IMPORTANTE: los valores fisicos (Young, Poisson, friccion, densidad, etc.)
son DEMOSTRATIVOS. Representan de forma aproximada un material rocoso
granular, pero NO estan calibrados con datos experimentales (ensayos de
angulo de reposo, granulometria real, compresion, etc.). Para prediccion
real de un caso especifico se requeriria calibracion experimental.

Este archivo crecera en fases posteriores (PSD, geometria del recipiente,
control de descarga, exportacion VTK, etc.). Por ahora solo contiene lo
que necesita la Fase 1 (Hello World DEM: una esfera + un piso).
"""

# ---------------------------------------------------------------------------
# Reproducibilidad
# ---------------------------------------------------------------------------
RANDOM_SEED = 42  # semilla para distribuciones aleatorias (PSD, posiciones) en fases futuras

# ---------------------------------------------------------------------------
# Fisica global
# ---------------------------------------------------------------------------
GRAVITY = 9.81  # m/s^2

# ---------------------------------------------------------------------------
# Material demostrativo (aprox. material rocoso granular, NO calibrado)
# ---------------------------------------------------------------------------
YOUNG_MODULUS = 1.0e7        # Pa. Rigidez de contacto (modelo lineal). REVERTIDO de 5e6 a 1e7:
                              # bajarlo fue un error de diagnostico -- un material MAS blando
                              # permite MAS penetracion antes de frenar el impacto, no menos.
                              # Con material blando una particula rapida (~5 m/s al aterrizar
                              # tras caer del recipiente) se hundia demasiado profundo antes de
                              # que la fuerza de contacto lograra frenarla, y a esa profundidad
                              # el calculo de contacto esfera-caja deja de funcionar bien (caso
                              # limite conocido de los modelos de contacto por penetracion).
                              # La roca real tiene E ~ 1e9-1e10 Pa; 1e7 ya es una reduccion
                              # deliberada por costo computacional (ver docs/methodology.md),
                              # pero no tan baja como para permitir penetraciones grandes.
POISSON_RATIO = 0.3          # adimensional
FRICTION_ANGLE_DEG = 30.0    # grados. Angulo de friccion particula-particula y particula-pared
DENSITY = 2700.0             # kg/m^3, aprox. densidad de roca granular generica
NUMERICAL_DAMPING = 0.4      # damping no viscoso de Cundall (adimensional, 0-1). Subido
                              # de 0.2 a 0.4: disipa mas energia en cada contacto, amortigua
                              # picos de velocidad en eventos de congestion violenta (descarga
                              # por abertura angosta). NO es restitucion fisica directa.

# ---------------------------------------------------------------------------
# Timestep
# ---------------------------------------------------------------------------
# Usamos GlobalStiffnessTimeStepper: NO fijamos dt a mano, se calcula en cada
# paso a partir de la rigidez de los contactos y la masa de los cuerpos
# (criterio tipo Rayleigh). Este factor es la fraccion del timestep critico
# que realmente se usa (<1 por margen de seguridad numerica).
TIMESTEP_SAFETY_FACTOR = 0.3   # bajado de 0.8 -> 0.5 -> 0.3: la descarga por abertura
                                # angosta genera congestion momentanea con picos de fuerza
                                # muy superiores al promedio. Mas margen = menos riesgo de
                                # tunneling numerico.
TIMESTEP_UPDATE_INTERVAL = 1   # recalcular el timestep en CADA paso (antes 10, antes 100).
                                # Mas costoso, pero en eventos violentos el timestep estable
                                # puede cambiar de un paso a otro.

# ---------------------------------------------------------------------------
# Geometria Fase 1: piso + 1 esfera de prueba
# ---------------------------------------------------------------------------
FLOOR_SIZE = 8.0         # m, lado de la losa cuadrada que actua como piso. Historial:
                          # 3.0 -> 1.5 (Fase 5, caida mas suave, menos margen necesario) -> 8.0
                          # (junto con BUCKET_BASE_ELEVATION=10.0, a pedido explicito). SIN
                          # VALIDAR TODAVIA: la corrida de prueba a 10.0m (esferas puras) aborto
                          # por umbral de anomalias antes de escribir las metricas finales
                          # (footprint real), asi que el numero de 8.0m sigue siendo una
                          # ESTIMACION, no algo confirmado con datos -- reusar el mismo criterio
                          # al bajar a 5.0m (revisar pile_width_x_m / pile_length_y_m en el CSV de
                          # resultados de la proxima corrida que SI termine, y ajustar si hace falta).
                          # IMPORTANTE: el piso es una caja FINITA (no un plano infinito):
                          # una particula que cae fuera de su huella en X,Y no genera contacto
                          # y sigue cayendo en caida libre. Debe ser bastante mas grande que el
                          # recipiente para atrapar tambien el material que se dispersa
                          # lateralmente durante la descarga (Fase 4), ademas de dejar espacio
                          # para que la pila final se extienda (Fase 5).
FLOOR_THICKNESS = 0.2    # m, espesor del piso (subido de 0.1: margen extra contra tunneling
                          # numerico durante colisiones caoticas de alta energia, ver Fase 4)

TEST_SPHERE_RADIUS = 0.05   # m
TEST_SPHERE_HEIGHT = 0.5    # m, altura inicial del CENTRO de la esfera sobre el piso

# ---------------------------------------------------------------------------
# Control de ejecucion Fase 1
# ---------------------------------------------------------------------------
MAX_STEPS = 200_000                  # limite de seguridad de iteraciones (evita loop infinito)
PRINT_INTERVAL = 2_000               # cada cuantos pasos se imprime y se revisa el estado
SETTLED_VELOCITY_THRESHOLD = 0.001   # m/s, umbral de rapidez para considerar "en reposo"
SETTLED_CHECKS_REQUIRED = 3          # chequeos consecutivos bajo el umbral para confirmar reposo

# ---------------------------------------------------------------------------
# Fase 2: multiples particulas esfericas (monodispersas por ahora; la
# distribucion de tamanos real -- PSD -- se introduce en la Fase 3 junto
# con el recipiente/tolva).
# ---------------------------------------------------------------------------
PHASE2_NUM_PARTICLES = 100
PHASE2_SPHERE_RADIUS = 0.03   # m, mismo radio para todas
PHASE2_GRID_SPACING = 0.08    # m, separacion entre centros en la grilla inicial (> 2*radio, evita solape inicial)
PHASE2_JITTER = 0.01          # m, desplazamiento aleatorio maximo en x,y (evita una caida perfectamente simetrica/artificial)
PHASE2_DROP_HEIGHT = 0.30     # m, altura minima de la capa de particulas sobre el piso
PHASE2_LAYER_GAP = 0.07       # m, rango de altura aleatoria adicional por particula (evita que todas choquen en el mismo instante)

# ---------------------------------------------------------------------------
# Criterio de equilibrio cuasi-estatico (se reutiliza en fases posteriores
# para decidir cuando la pila terminó de formarse -- ver seccion 10 del
# encargo original). unbalancedForce() es una metrica estandar de YADE:
# razon entre la fuerza neta media sobre los cuerpos y la fuerza media de
# contacto; cerca de 0 indica equilibrio mecanico.
# ---------------------------------------------------------------------------
UNBALANCED_FORCE_THRESHOLD = 0.01

# ---------------------------------------------------------------------------
# Fase 3: distribucion granulometrica (PSD)
# ---------------------------------------------------------------------------
# Metodologia (ver docs/methodology.md): en vez de asumir una forma
# funcional (lognormal, Rosin-Rammler) sin datos reales que la respalden,
# dividimos el rango [D_MIN, D_MAX] en PSD_NUM_CLASSES clases con limites
# espaciados GEOMETRICAMENTE (como una serie real de tamices), y dentro de
# cada clase el diametro se sortea uniforme. Es una aproximacion razonable
# para una primera version; no reemplaza un ajuste calibrado contra un
# tamizaje real.
D_MIN = 0.020   # m, diametro minimo de particula (2 cm)
D_MAX = 0.050   # m, diametro maximo de particula (5 cm)
D50_TARGET = 0.032   # m, diametro mediano OBJETIVO/referencial. Con clases discretas no
                       # se fuerza exactamente: el script reporta el D50 REAL obtenido.
PSD_NUM_CLASSES = 4   # pequena, mediana, grande, muy grande
PSD_CLASS_FRACTIONS = [0.35, 0.30, 0.20, 0.15]  # fraccion EN NUMERO de particulas por
                                                  # clase (de pequena a grande). Debe sumar 1.0.

# ---------------------------------------------------------------------------
# Fase 3: recipiente / tolva (bucket)
# ---------------------------------------------------------------------------
BUCKET_WIDTH = 0.60            # m, dimension interior en X
BUCKET_LENGTH = 0.60           # m, dimension interior en Y
BUCKET_HEIGHT = 1.00           # m, altura de las paredes
BUCKET_WALL_THICKNESS = 0.02   # m, espesor de paredes/repisas/compuerta
BUCKET_BASE_ELEVATION = 5.0    # m, altura del FONDO del recipiente sobre el piso principal.
                                 # HISTORIAL: 1.20 -> 0.35 (Fase 5, evitar desparrame) -> 0.70
                                 # (a pedido explicito) -> 10.0 (a pedido explicito, PROBADO en
                                 # simulation/investigacion_caida_10m.py con esferas puras: SI
                                 # funciona -- 133/147 llegan al piso y casi se asientan -- pero
                                 # acumula 10.2% de anomalias 'fuera de dominio' en toda la corrida,
                                 # apenas sobre el umbral de aborto (10%), probablemente el mismo
                                 # problema de penetracion de contacto de la Fase 4 (particula rapida
                                 # se hunde mas de lo que el modelo tolera bien), ahora mas frecuente
                                 # por el impacto teorico de ~14 m/s) -> 5.0 (BAJADO a pedido
                                 # explicito, para reducir la energia de impacto sin tocar
                                 # YOUNG_MODULUS/umbrales de anomalia).
                                 # Velocidad de impacto teorica en caida libre SIN friccion/colisiones
                                 # (cota superior, v=sqrt(2*g*h)): a 0.70m ~3.71 m/s; a 5.0m ~9.90 m/s;
                                 # a 10.0m ~14.0 m/s. A 5.0m sigue bastante por encima de los ~5 m/s
                                 # que ya eran limite en Fase 4, asi que TODAVIA es esperable algo de
                                 # penetracion/anomalias de contacto -- sin validar aun, hay que correr
                                 # y revisar el % de anomalas en la descarga.
OUTLET_WIDTH = 0.45   # m, ancho de la abertura central inferior (en X). Debe ser < BUCKET_WIDTH;
                        # el resto del fondo queda fijo permanentemente como "repisa".
                        # SUBIDO de 0.20 (4x D_MAX) a 0.35 (7x D_MAX) en la Fase 4: con 4x se
                        # observo arqueo real y persistente (62% de las particulas se trababa
                        # en la boca). Con 7x el arqueo bajo a 34% (51/150) pero seguia siendo
                        # notorio -- y se confirmo (Fase 7, probando BUCKET_BASE_ELEVATION a
                        # 0.35 y a 0.70m) que la altura de caida NO afecta este numero: el
                        # arqueo ocurre en la boca por falta de presion/columna de material,
                        # no por lo que pasa despues de cruzarla. SUBIDO ahora a 0.45 (9x D_MAX)
                        # para atacar la causa directamente -- una boca mas ancha reduce la
                        # probabilidad de que las particulas formen un arco estable.
                        # Angostar este valor de vuelta hacia 4-5x sigue siendo un buen
                        # experimento posterior para OBSERVAR el arqueo a proposito.


# ---------------------------------------------------------------------------
# Fase 7: tolva/embudo (reemplaza el fondo plano con repisas por dos
# paredes inclinadas que convergen hacia la abertura -- solucion clasica
# de la industria contra el arqueo, ver simulation/geometry.py)
# ---------------------------------------------------------------------------
HOPPER_WALL_ANGLE_DEG = 60.0   # grados medidos desde la HORIZONTAL (no desde la vertical).
                                 # Debe ser mayor que FRICTION_ANGLE_DEG con margen: si la pared
                                 # de la tolva esta mas cerca de la horizontal que el angulo de
                                 # friccion del material, las particulas NO deslizan por la pared
                                 # (se quedan pegadas ahi, "funnel flow" o bloqueo total) -- con
                                 # FRICTION_ANGLE_DEG=30.0 y este valor hay un margen de 30.0
                                 # grados. La altura vertical real de la tolva (desde la punta de
                                 # la abertura hasta donde se encuentra con la pared vertical del
                                 # recipiente) se DERIVA de este angulo y de BUCKET_WIDTH/OUTLET_WIDTH
                                 # -- ver geometry.compute_hopper_rise(P), no es un numero fijo aparte
                                 # (evita otro bug de "umbral duplicado" como el de la Fase 5).
                                 #
                                 # VALIDADO (Fase 7): con este angulo (60 grados) el arqueo bajo a
                                 # CERO (146/150 particulas discharged, 0 atascadas en el recipiente,
                                 # contra 51/150 con el fondo plano de repisas). Costo nuevo: 4/150
                                 # (2.7%) de anomalias aisladas por 'fuera de dominio' -- las
                                 # particulas ahora caen mas antes de tocar la tolva (se generan por
                                 # encima de compute_hopper_rise) y las facets no tienen espesor como
                                 # las cajas viejas, asi que un evento de tunel ocasional es un poco
                                 # mas facil -- bien manejado por el sistema de anomalias, muy por
                                 # debajo del umbral de aborto (10%).
# ---------------------------------------------------------------------------
# Fase 3: generacion de particulas dentro del recipiente
# ---------------------------------------------------------------------------
PHASE3_NUM_PARTICLES = 150          # BAJADO TEMPORALMENTE de 500 a 150 (ver docs/methodology.md):
                                      # con 500 particulas la descarga por la abertura es muy violenta
                                      # (congestion + picos de fuerza) y genera inestabilidad numerica
                                      # dificil de resolver solo por tuning. Primero validamos el
                                      # MECANISMO de descarga en un regimen mas tranquilo; una vez
                                      # solido, subimos gradualmente (200, 300, 500...) observando
                                      # en que punto empieza a ponerse inestable (ver Fase 10).
PHASE3_PACKING_SAFETY = 1.35        # multiplica D_MAX para fijar la separacion de la grilla inicial
                                      # (evita solapes al crear las particulas; deja espacio de sobra
                                      # para las particulas mas chicas -- no es empaquetamiento denso)
PHASE3_LAYER_Z_JITTER = 0.01        # m, variacion aleatoria de altura dentro de cada capa
PHASE3_XY_JITTER_FRACTION = 0.25    # fraccion del espaciado de grilla usada como jitter aleatorio en X,Y

# NOTA Fase 5 (cierre): con PHASE3_NUM_PARTICLES=150, al final de la descarga
# 99/150 particulas llegaron al piso principal y formaron la pila (metricas OK,
# altura ~2.5cm, footprint razonable); 51/150 quedaron atascadas en el
# recipiente por arqueo mecanico (columna de material insuficiente para seguir
# empujando a traves de la abertura de 7x D_MAX). Se acepta como resultado
# valido de esta fase (su objetivo es 'formar pila + metricas basicas', no
# 'descarga completa'). Al subir PHASE3_NUM_PARTICLES en Fase 10 (mas columna
# de material = mas presion) se espera que el arqueo residual disminuya; si
# persiste con mas particulas, ahi si amerita revisar OUTLET_WIDTH de nuevo.


# ---------------------------------------------------------------------------
# Fase 6: exportacion VTK/VTU para ParaView
# ---------------------------------------------------------------------------
VTK_EXPORT_ENABLED = True            # si False, las corridas no exportan VTK (util para pruebas rapidas)
VTK_OUTPUT_DIR = "output/vtk"        # carpeta donde se escriben las series .vtu
VTK_OUTPUT_PREFIX = "pila"           # prefijo de archivo: pila-spheres-00000000.vtk, etc.
                                       # (formato VTK legacy ASCII real de esta version de YADE,
                                       # no .vtu/XML -- igual de valido para ParaView)
                                       # La cadencia de exportacion reutiliza PRINT_INTERVAL (un
                                       # snapshot por cada bloque de PRINT_INTERVAL iteraciones,
                                       # el mismo ritmo al que ya se imprime progreso y se escribe
                                       # el CSV de historial) -- evita un segundo parametro de
                                       # cadencia desincronizado del resto del monitoreo.


# ---------------------------------------------------------------------------
# Fase 8 (paso 1/2): clumps "hello world" -- piedras angulosas simples
# (unas pocas, cayendo sobre el piso, para validar el mecanismo de clump
# de YADE en un caso minimo antes de integrarlo al pipeline completo)
# ---------------------------------------------------------------------------
PHASE8_N_CLUMPS = 20           # cantidad de "piedras" (clumps) a soltar -- subido de 6 a 20
                                 # (con solo 6, una sola anomalia aislada ya supera el 10% del
                                 # umbral de aborto por problema sistemico; con mas piedras se
                                 # puede distinguir mejor un evento aislado real de un problema
                                 # sistemico)
PHASE8_MEMBER_RADIUS = 0.04    # m, radio base de la esfera principal de cada piedra
PHASE8_DROP_HEIGHT = 0.5       # m, altura inicial sobre el piso principal
PHASE8_SPACING = 0.30          # m, separacion horizontal entre piedras (evita que
                                 # se toquen entre si desde el arranque)
