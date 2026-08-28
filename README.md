# Simulacion DEM de descarga de particulas granulares (YADE + Python + ParaView)

Proyecto educativo/investigativo de simulacion tridimensional por el
Metodo de Elementos Discretos (DEM) de la descarga de material granular
desde un recipiente elevado, formando una pila sobre una superficie
horizontal. Resuelto fisicamente por YADE (no es una animacion
prefabricada): gravedad, contactos particula-particula y
particula-pared, friccion, disipacion y dinamica rotacional real.

## Estado del proyecto

- [x] Fase 0 - Auditoria tecnologica (WSL2 Ubuntu 26.04 + YADE 2026.1.0 instalado via apt, ParaView instalado)
- [x] Fase 1 - Hello World DEM (1 esfera + piso + gravedad + contacto)
- [x] Fase 2 - Multiples particulas esfericas (100 esferas)
- [x] Fase 3 - Recipiente / tolva + PSD + asentamiento (500 particulas)
- [x] Fase 4 - Apertura automatica de descarga (validado con 150 particulas;
      requirio varias vueltas de calibracion numerica -- ver docs/methodology.md)
- [x] Fase 5 - Formacion de pila + metricas basicas (150 particulas: 99 llegaron
      al piso y formaron la pila -- 51 quedaron atascadas en el recipiente por
      arqueo, esperable con este N reducido; se revisita en Fase 10 al escalar
      de vuelta a 500 particulas)
- [x] Fase 6 - Exportacion VTK (24 snapshots .vtk legacy ASCII por corrida,
      con campos radius/velocity/particle_id -- ver simulation/phase6_vtk_export.py)
- [x] Fase 7 - Visualizacion en ParaView + rediseno de tolva. Se valido
      la carga de la serie VTK, el filtro Glyph (esferas reales por
      radio), animacion y Time Manager. Ademas, el fondo plano con
      repisas se reemplazo por una tolva en V (paredes inclinadas via
      utils.facet(), angulo configurable en HOPPER_WALL_ANGLE_DEG) que
      elimino el arqueo por completo (0/150 atascadas, antes 51/150).
- [x] Fase 8 (paso 1/2) - Clumps validados en caso minimo (20 piedras de
      3 esferas c/u cayendo al piso, 0 anomalias, asentamiento limpio).
      Uso correcto: O.bodies.appendClumped(sphereList) -> (clumpId,
      memberIds); NO appendClump (no existe en esta version de YADE).
- [x] Fase 8 (paso 2/2) - Clumps integrados al pipeline completo (tolva +
      descarga), reemplazando las 150 esferas PSD por piedras de 3
      esferas c/u. Bug real encontrado y corregido en el camino: al
      eliminar un clump anomalo (O.bodies.erase(clump_id)), sus esferas
      miembro NO se eliminaban solas -- quedaban huerfanas cayendo libres
      para siempre y sumando energia cinetica sin limite (impedia la
      convergencia y agotaba el presupuesto acumulado de MAX_STEPS).
      Arreglo: particles.fill_bucket_with_clumps() ahora retorna
      clump_to_members (dict clump_id -> ids de sus esferas), que se pasa
      como extra_erase_map a monitoring.run_until_settled() para cascadear
      la eliminacion. Resultado final: 135/150 piedras validas (10.0%
      anomalas, vs 2.7% con esferas puras en la misma tolva -- se acepta
      como limitacion conocida, ver nota abajo), 0 atascadas en el
      recipiente, pila de 12.27kg, huella 0.90x0.64m, altura 5.08cm.
      LIMITACION CONOCIDA: la tasa de anomalias de piedras (10.0%) quedo
      justo en el borde del umbral de aborto automatico
      (max_anomalous_fraction=0.10, comparado con '>' asi que no aborto).
      CAUSA RAIZ CONFIRMADA en la Fase 9 (ver investigacion abajo, con
      aritmetica de respaldo, no solo hipotesis): NO es el jitter de
      posicionamiento ni la asimetria de la piedra (se probaron y
      descartaron). Es que particles.fill_bucket_with_clumps() usa
      clump_shapes.FOOTPRINT_RADIUS_RATIO=2.5 para el espaciado de
      grilla, y en el recipiente fijo de BUCKET_WIDTH=BUCKET_LENGTH=0.60m
      eso deja espacio para solo 4 piedras por capa (2x2) -- para meter
      las 150 piedras se necesitan 38 capas, formando una columna interna
      de ~6.4m de alto DENTRO del recipiente (antes de que la compuerta
      se abra). Eso da una velocidad de caida libre teorica de ~11.2 m/s
      desde la capa superior, consistente con los picos de ~7.4-7.7 m/s
      medidos en la practica (algo de energia se disipa en colisiones
      intermedias). Con esferas puras, en cambio, caben 49 por capa
      (7x7) y solo se necesitan 4 capas (~0.27m, ~2.3 m/s) -- por eso el
      pipeline de esferas nunca tuvo este problema. Arreglo real
      identificado pero DIFERIDO a la Fase 10 (Escalamiento), que de
      todas formas va a revisar BUCKET_WIDTH/BUCKET_LENGTH y
      PHASE3_NUM_PARTICLES: agrandar el recipiente para piedras (o
      ajustar N) para que quepan en pocas capas, sin la columna interna
      artificial.
- [x] Fase 9 - Analisis de pila y angulo de reposo. Se completo la
      arquitectura reservada en analysis/pile_analysis.py (volumen +
      porosidad aproximada, PSD espacial, mapa espacial de velocidades,
      numero de coordinacion) y se agrego analysis/repose_angle.py
      (ajuste lineal por minimos cuadrados de la zona de talud recto del
      perfil radial de altura, ver simulation/phase9_pile_analysis.py).
      Diseño clave: como todos los materiales comparten la misma
      densidad, volumen y diametro equivalente se calculan desde la masa
      sin depender de la forma exacta del cuerpo -- las funciones sirven
      igual para esferas o piedras/clumps.
      BUG REAL encontrado y corregido en el camino: compute_coordination_number
      inicialmente conto contactos a nivel de ESFERA MIEMBRO y dividio por
      numero de esferas (dio Z=0.72, imposible para una pila ya
      convergida) -- el cuerpo del clump no tiene geometria de colision
      propia, asi que los contactos reales ocurren entre esferas miembro,
      y dos piedras vecinas pueden tocarse por mas de una esfera a la vez
      (séria doble conteo). Arreglo: se agregan los contactos al nivel de
      PARTICULA REAL (par unico piedra-piedra) via un parametro opcional
      id_to_particle_map. Con el arreglo, Z=1.72 sobre 135 piedras (116
      contactos) -- sensato para una pila muy plana (ver mas abajo).
      HALLAZGO PRINCIPAL (investigacion con 3 corridas controladas, ver
      simulation/investigacion_*.py): el angulo de reposo de la pila de
      piedras salio muy bajo (5.43 grados, vs ~25-35 esperables con
      FRICTION_ANGLE_DEG=30). Se probaron y descartaron dos hipotesis
      antes de encontrar la causa real (documentado con transparencia,
      incluyendo un experimento propio mal diseñado -- ver abajo):
        1. Forma de piedra: DESCARTADA. Esferas puras en la MISMA tolva y
           misma altura formaron una pila peor (angulo 0.11 grados,
           numero de coordinacion Z=0.0 -- las esferas quedaron
           literalmente esparcidas sin tocarse entre si). Las piedras se
           comportan mejor que las esferas, no peor.
        2. Altura de caida (BUCKET_BASE_ELEVATION): el primer intento de
           descartarla (bajarla de 0.70m a 0.35m) parecio no cambiar nada
           (pico de velocidad identico, ~7.6 m/s en ambos casos) -- pero
           ese experimento estaba MAL DISEÑADO: BUCKET_BASE_ELEVATION solo
           desplaza el recipiente respecto al piso, no cambia la
           distancia de caida INTERNA dentro del recipiente durante el
           asentamiento (que ocurre antes de que la compuerta se abra).
           Correccion honesta: nunca se vario la variable real.
        3. Jitter de posicionamiento (PHASE3_XY_JITTER_FRACTION): se
           probo bajarlo de 0.25 a 0.05 -- NO mejoro nada (pico de
           velocidad similar, tasa de anomalias igual o peor). Hipotesis
           DESCARTADA con evidencia directa.
        4. CAUSA RAIZ REAL (confirmada por aritmetica, no simulacion):
           ver la nota de limitacion en Fase 8 arriba -- la columna
           interna de 38 capas (~6.4m) que se forma al generar 150
           piedras en el recipiente de 0.60x0.60m. Esto explica de forma
           consistente TODOS los sintomas observados: los picos de
           velocidad (~11.2 m/s teorico vs ~7.4-7.7 m/s medido), la tasa
           de anomalias de piedras, y probablemente tambien contribuye al
           angulo de reposo bajo (impactos de alta energia con pocas
           particulas tienden a esparcir la pila en vez de apilarla).
      Arreglo real identificado, DIFERIDO a la Fase 10 (agrandar el
      recipiente para piedras y/o ajustar N -- ver nota de Fase 8).
- [x] Fase 10 - Escalamiento de numero de particulas. Se agrego
      simulation/phase10_scaling.py (mismo pipeline de esferas+tolva,
      N controlado por variable de entorno PILA_N, sin tocar
      config/parameters.py). Se probo N=500 y N=1000.
      BUG REAL encontrado y corregido en el camino: P.MAX_STEPS se
      comparaba contra O.iter (contador GLOBAL, nunca se reinicia entre
      llamadas), asi que en la practica era un presupuesto ACUMULADO de
      toda la corrida, no por etapa -- invisible mientras el asentamiento
      siempre convergia rapido (N=150), pero critico al escalar: con
      N=500 el asentamiento no llegaba a converger y agotaba los 200000
      pasos, dejando a la descarga sin presupuesto (0/451 particulas
      llegaban a la pila pese a ser todas validas). Arreglo en
      simulation/monitoring.py: ahora se guarda O.iter al INICIO de cada
      llamada y el limite se aplica sobre pasos-desde-esa-llamada, asi
      que asentamiento y descarga tienen cada uno su propio presupuesto
      completo de P.MAX_STEPS pasos.
      RESULTADO N=500 (con el arreglo): 441/500 validas (59 anomalas,
      11.8%), 0 atascadas en el recipiente -- el 0% de arqueo de la tolva
      se sostiene al escalar. Ademas mejora el diagnostico de la Fase 9:
      angulo de reposo subio de 0.11 grados (N=150, esferas) a 3.27
      grados (N=500), y el numero de coordinacion paso de Z=0.0
      (particulas sueltas sin tocarse) a Z=2.20 (486 contactos reales) --
      confirma que un N chico era parte del problema del angulo de
      reposo bajo, aunque el valor esperado (~25-35 grados) sigue lejos.
      RESULTADO N=1000: abortó durante el asentamiento (10.1% de
      cuerpos anomalos, supero el umbral automatico) ANTES de que el
      arreglo de MAX_STEPS pudiera ayudar -- es el mismo fenomeno de
      columna interna de la Fase 9 (mas particulas en el mismo
      recipiente de 0.60x0.60m obliga a mas capas apiladas: a N=1000 son
      ~21 capas en vez de las 4 de N=150, con mas energia de caida
      interna). CONCLUSION: el limite practico de escalamiento de ESTE
      recipiente (sin agrandarlo) esta entre 500 y 1000 particulas.
      Agrandar BUCKET_WIDTH/BUCKET_LENGTH (y revalidar la geometria de
      la tolva) queda como trabajo futuro si se necesita superar ese
      limite -- ver la nota equivalente en Fase 8/9 para el pipeline de
      piedras, que tiene el mismo limite mucho antes (antes de N=150).
- [x] Fase 11 - Git y GitHub

## Entorno tecnico

- SO: Windows + WSL2 (distro Ubuntu, Ubuntu 26.04 LTS "resolute")
- YADE: 2026.1.0-3build1 (instalado via `apt install yade`, repo `universe`)
- YADE trae su propio interprete Python embebido (NO es el `python3` del
  sistema). Todo script de este proyecto se ejecuta con:

  ```bash
  yade -n -x ruta/al/script.py
  ```

  `-n` = sin interfaz grafica (headless). `-x` = salir al terminar el script.

## Como correr la Fase 1 (Hello World DEM)

Desde la terminal de Ubuntu (WSL2), parado en la raiz del proyecto:

```bash
cd "/mnt/c/Users/Lenovo Legion/OneDrive - Universidad Central de Chile/Documentos/Pila_simulator"
yade -n -x simulation/phase1_hello_world.py
```

Deberias ver, paso a paso, como la esfera cae, choca con el piso y
finalmente queda en reposo, con un bloque final `RESULTADO FASE 1` que
confirma exito o advertencia.

## Estructura del proyecto

```
Pila_simulator/
├── README.md
├── .gitignore
├── streamlit_app.py          # dashboard interactivo (ver seccion mas abajo)
├── config/
│   └── parameters.py       # todos los parametros ajustables del proyecto
├── simulation/              # scripts de escena y motores DEM (crece por fase)
├── analysis/                 # analisis de resultados (pila, angulo de reposo, etc.)
│   └── render_pile_animation.py  # genera output/video/pila_simulacion.mp4 desde VTK
├── paraview/                  # guia de visualizacion en ParaView
├── docs/                       # documentacion cientifica (methodology.md)
└── output/
    ├── vtk/    # series temporales VTU/VTK para ParaView (Fase 6+)
    ├── data/   # CSV de historial de simulacion y resultados finales
    ├── video/  # video renderizado de la formacion de la pila
    └── logs/   # logs de ejecucion
```

## Experimento: distancia de caida larga (etapa compuerta -> piso)

A pedido explicito, se probo alejar mucho el recipiente del piso
(`BUCKET_BASE_ELEVATION`), mas alla del valor oficial de 0.70m usado en
Fase 9: primero 10m, luego 5m (`simulation/investigacion_caida_10m.py`,
esferas puras para aislar el efecto sin el problema ya conocido de la
columna interna de apilamiento de las piedras/clumps).

- **A 10m** (~14 m/s de impacto teorico): la corrida llego casi al final
  (133/147 esferas asentadas) pero aborto por superar el 10% de
  anomalias "fuera de dominio" -- coherente con el problema de
  penetracion de contacto ya documentado en Fase 4 (una particula muy
  rapida se hunde mas de lo que el modelo de contacto tolera bien),
  ahora mas frecuente por la velocidad de impacto mas alta.
- **A 5m** (~9.9 m/s de impacto teorico): la corrida SI termino
  completa (142/150 validas, 5.3% anomalas). Resultado: el material NO
  forma una pila -- se dispersa en una capa casi de una sola particula
  de espesor sobre una huella de 5.85m x 4.34m, con angulo de reposo
  ~0.002 grados y numero de coordinacion Z=0.0 (CERO contactos
  particula-particula). Confirmado con el usuario que este desparrame
  es el resultado fisico esperado y buscado (simular una caida/punto de
  descarga alto tipo pique, no una pila conica) -- no se considera un
  error ni requiere mas ajuste.

Video de esta corrida: `output/video/caida_5m_esferas.mp4` (tambien
visible en el dashboard de Streamlit, pestana "Experimento: caida
larga"). Generado con el mismo script de render, ahora parametrizable:

```bash
python3 analysis/render_pile_animation.py --vtk-dir output/vtk_caida10m \
    --out output/video/caida_5m_esferas.mp4 --label "Caida de 5m, esferas puras"
```

## Dashboard interactivo (Streamlit) y video de la simulacion

Ademas de ParaView (para inspeccion tecnica frame a frame), el proyecto
incluye un dashboard liviano en Streamlit (`streamlit_app.py`) para
explorar los resultados sin herramientas especializadas: video de la
formacion de la pila, metricas de la corrida oficial (Fase 9), tabla
comparativa de escalamiento de N (Fase 10), graficos de energia
cinetica/velocidad por corrida, y un explorador de todos los CSV crudos
en `output/data/`.

El video (`output/video/pila_simulacion.mp4`) se genera con
`analysis/render_pile_animation.py`, que parsea a mano los snapshots VTK
legacy ASCII exportados por `simulation/vtk_export.py` (sin depender de
la libreria `vtk` ni de ParaView) y los renderiza como una animacion 3D
coloreada por velocidad de particula, usando matplotlib + ffmpeg.

Para correr el dashboard, en tu terminal WSL2 (con tu python normal, NO
el interprete embebido de YADE):

```bash
cd "/mnt/c/Users/Lenovo Legion/OneDrive - Universidad Central de Chile/Documentos/Pila_simulator"
pip install streamlit pandas
streamlit run streamlit_app.py
```

Si aun no existe el video, generalo primero (requiere numpy, matplotlib
y el binario `ffmpeg` instalado en el sistema):

```bash
pip install numpy matplotlib
python3 analysis/render_pile_animation.py
```

## Importante: modelo demostrativo vs. modelo calibrado

Los parametros fisicos actuales (rigidez, friccion, densidad, etc.) son
**demostrativos**: representan aproximadamente un material rocoso
granular pero no han sido calibrados contra ensayos experimentales
(granulometria real, angulo de reposo medido, ensayos de compresion o
descarga). Ver `docs/methodology.md` (se agrega en fases posteriores)
para la discusion completa.
