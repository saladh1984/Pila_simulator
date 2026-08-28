# Metodologia y decisiones de diseño

Este documento reune, en un solo lugar, las decisiones metodologicas que
el codigo referencia como "ver docs/methodology.md" a lo largo del
proyecto (config/parameters.py, simulation/materials.py,
simulation/particles.py, simulation/discharge.py,
simulation/phase4_discharge.py). Complementa a README.md, que lleva el
registro fase por fase con resultados y bugs encontrados; este archivo
explica el POR QUE de las decisiones que se repiten en varios lugares
del codigo.

## 1. Modelo de material: demostrativo, no calibrado

Los parametros de `config/parameters.py` (`YOUNG_MODULUS`,
`POISSON_RATIO`, `FRICTION_ANGLE_DEG`, `DENSITY`) aproximan un material
rocoso granular generico, pero NO estan calibrados contra ensayos
experimentales reales (granulometria de tamizaje, angulo de reposo
medido en laboratorio, ensayos de compresion o de caja de corte directo).
Son razonables como orden de magnitud, no como prediccion cuantitativa
de un material especifico.

### El modulo de Young y un error de diagnostico real

`YOUNG_MODULUS = 1.0e7` Pa es una reduccion DELIBERADA frente al valor
real de una roca (~1e9-1e10 Pa): un modulo mas alto exige un paso de
tiempo (`dt`) mucho mas chico para mantener la estabilidad numerica del
esquema explicito, lo que sube el costo computacional. Reducirlo es una
decision de compromiso estandar en DEM demostrativo.

Sin embargo, durante la Fase 4 se cometio un error de diagnostico real
que vale la pena documentar: al ver inestabilidad numerica en la
descarga, la primera reaccion fue bajar el modulo AUN MAS (a 5e6),
razonando (mal) que "un material mas blando absorbe mejor los impactos".
Es al reves: un material MAS blando permite MAS penetracion entre
cuerpos antes de que la fuerza de contacto logre frenarlos. Con
partículas llegando a ~5 m/s tras caer del recipiente, esa penetracion
extra empujaba el calculo de contacto esfera-caja fuera de su rango
valido (un caso limite conocido de los modelos de contacto por
penetracion: a penetraciones grandes, la geometria de contacto deja de
representar bien la fisica real). El arreglo fue revertir a 1e7 -- ni el
valor real de la roca, ni el valor "mas blando" que parecia intuitivo,
sino el punto de compromiso original.

Leccion: en un modelo de penetracion, ablandar el material NO es
sinonimo de "mas amortiguado" -- ese rol lo cumple `NUMERICAL_DAMPING`
(damping no viscoso de Cundall), no la rigidez de contacto.

## 2. Distribucion granulometrica (PSD): clases geometricas, no una forma funcional asumida

En vez de asumir una distribucion funcional (lognormal, Rosin-Rammler)
sin datos reales que la respalden, `simulation/particles.py` divide el
rango `[D_MIN, D_MAX]` en `PSD_NUM_CLASSES` clases con limites espaciados
GEOMETRICAMENTE -- como una serie real de tamices -- y dentro de cada
clase el diametro de cada particula se sortea uniforme. Es una
aproximacion razonable para una primera version, explicita sobre sus
limites: no reemplaza un ajuste calibrado contra un tamizaje real, y no
pretende ser mas preciso de lo que es.

`D50_TARGET` es referencial, no forzado: con clases discretas, el script
reporta el D50 REAL obtenido de la muestra, en vez de forzar
artificialmente que coincida con el objetivo.

## 3. Colocacion inicial de particulas: grilla simple y robusta, no empaquetamiento denso

Las particulas se generan en una grilla 3D espaciada segun el diametro
MAXIMO posible (`D_MAX` para esferas, o `D_MAX * FOOTPRINT_RADIUS_RATIO`
para piedras/clumps, ver `simulation/clump_shapes.py`), con jitter
aleatorio en X, Y y en la altura de cada capa. Es deliberadamente simple
y robusto (evita solapes iniciales violentos) a costa de dejar espacio
de sobra para las particulas mas chicas -- no es un empaquetamiento
denso optimizado.

### Limitacion descubierta en la Fase 9/10: la columna interna crece con N

Esta eleccion tiene un costo que solo se hizo visible al escalar (ver
README.md, Fase 9 y Fase 10): como el numero de particulas POR CAPA esta
fijo por el tamaño del recipiente y el espaciado de la grilla, subir el
numero total de particulas (`PHASE3_NUM_PARTICLES`) sin agrandar el
recipiente obliga a generar MAS CAPAS -- lo que aumenta la altura de la
columna interna de particulas apiladas dentro del recipiente ANTES de
que la compuerta se abra, y con ella la energia de caida libre interna.
Este efecto es mucho mas severo con piedras/clumps (footprint ~2.5x mas
grande que una esfera del mismo diametro nominal: a 150 piedras, 38
capas / ~6.4m de columna) que con esferas puras (a 150 esferas, 4 capas
/ ~0.27m), pero se confirmo que TAMBIEN afecta a esferas puras al
escalar lo suficiente (a 1000 esferas, ~21 capas). Es la causa raiz,
confirmada por aritmetica y no solo por hipotesis, de varios sintomas
observados: picos de velocidad de impacto muy por encima de lo esperable
por la altura de caida externa, tasas de anomalias que crecen con N, y
probablemente parte del angulo de reposo anomalamente bajo medido con
pocas particulas. Queda como trabajo futuro agrandar
`BUCKET_WIDTH`/`BUCKET_LENGTH` (revalidando la geometria de la tolva) si
se necesita escalar mas alla de ~500-1000 particulas sin este artefacto.

## 4. Reduccion temporal de PHASE3_NUM_PARTICLES (500 -> 150)

`PHASE3_NUM_PARTICLES` se bajo TEMPORALMENTE de 500 (el valor
originalmente deseado) a 150 durante la Fase 3-4: con 500 particulas, la
descarga por la abertura resultaba muy violenta (congestion + picos de
fuerza) y generaba inestabilidad numerica dificil de resolver solo
ajustando parametros. La estrategia fue validar primero el MECANISMO de
descarga en un regimen mas tranquilo (150), y subir gradualmente una vez
solido -- exactamente lo que se hizo en la Fase 10 (ver README.md),
confirmando ademas el limite real de escalamiento de este recipiente
(seccion 3 arriba).

## 5. Apertura de la compuerta: eliminar el cuerpo, no moverlo

`simulation/discharge.py` elimina el cuerpo de la compuerta
(`O.bodies.erase`) en vez de moverlo con un motor de velocidad. Es una
simplificacion explicita: mover la compuerta requeriria decidir hacia
donde moverla sin que choque con las paredes o con las particulas ya
cayendo, lo que agrega complejidad sin aportar a la pregunta que el
proyecto busca responder (como se forma la pila una vez que el material
puede fluir). La compuerta es un cuerpo auxiliar, no material granular
que interese conservar -- eliminarla es razonable para esta version.

## 6. Manejo de anomalias numericas individuales: aislar, no abortar

En DEM explicito, es un fenomeno CONOCIDO que, ocasionalmente, un cuerpo
individual desarrolle una velocidad o superposicion de contacto
numericamente invalida durante un evento de impacto violento (un
"artefacto" aislado) sin que eso signifique que el resto de la
simulacion sea invalido. `simulation/monitoring.py` implementa esta
filosofia explicitamente: un cuerpo anomalo se elimina y se reporta,
pero la simulacion sigue; solo se aborta de verdad si la fraccion de
cuerpos afectados se vuelve sistemica (`max_anomalous_fraction`, 10% por
defecto). Este umbral demostro ser util en la practica durante la Fase
8/9/10: distingue entre "un puñado de cuerpos aislados" (aceptable) y
"algo estructuralmente mal" (como los intentos de reducir jitter o
altura de caida en la Fase 9, que efectivamente empeoraron la tasa de
anomalias en vez de mejorarla, y el umbral lo dejo en evidencia de
inmediato en vez de dejar pasar un resultado silenciosamente degradado).

## 7. Angulo de reposo: ajuste lineal de la zona de talud recto, no apice-a-borde

`analysis/repose_angle.py` (Fase 9) estima el angulo de reposo agrupando
particulas en anillos radiales concentricos, tomando un percentil alto
de altura por anillo, y ajustando una recta SOLO en la zona intermedia
del perfil (excluyendo el apice, redondeado por el radio finito de las
particulas, y el borde/pie, aplanado por particulas sueltas que rodaron
mas lejos). Incluir apice o borde en el ajuste distorsiona -- 
generalmente subestima -- el angulo real de la zona de talud recto. El
ajuste usa minimos cuadrados por formula cerrada (sin numpy/scipy),
consistente con el resto del proyecto.

## 8. Metricas de la pila validas para cualquier forma de particula

`analysis/pile_analysis.py` (Fase 9) calcula volumen y diametro
equivalente a partir de la MASA de cada cuerpo (no de su geometria
exacta), aprovechando que todos los materiales del proyecto comparten la
misma densidad -- las mismas funciones sirven para esferas puras (Fase
5-7) y para piedras/clumps (Fase 8), sin necesitar conocer la forma
exacta de cada una. La unica excepcion es el numero de coordinacion, que
si necesita conocer que cuerpos tienen geometria de colision real
(esferas, o esferas MIEMBRO en el caso de clumps, no el cuerpo del clump
en si) -- ver el docstring de `compute_coordination_number` para el
detalle y el bug real que esto causo (Z=0.72 imposible, corregido
agregando contactos a nivel de particula real).

## 9. Limitaciones conocidas, resumen (detalle completo en README.md)

- El recipiente actual (0.60m x 0.60m) tiene un limite practico de
  escalamiento antes de que la columna interna de generacion (seccion 3)
  degrade los resultados: ~500-1000 particulas para esferas puras, mucho
  antes (bajo 150) para piedras/clumps por su footprint mayor.
- El angulo de reposo medido (esferas: 0.11 grados a N=150, 3.27 grados
  a N=500; piedras: 5.43 grados a N=150) esta muy por debajo de los
  ~25-35 grados esperables para `FRICTION_ANGLE_DEG=30`. Mejora con N
  creciente, consistente con la hipotesis de que N chico + impactos de
  alta energia favorecen una pila mas esparcida que apilada -- pero no
  se ha llegado a un N donde el valor sea fisicamente realista.
- El modelo de material no esta calibrado contra ensayos reales (seccion
  1). Cualquier resultado cuantitativo (angulo de reposo, porosidad,
  numero de coordinacion) debe leerse como una demostracion del METODO,
  no como una prediccion de un material real especifico.
