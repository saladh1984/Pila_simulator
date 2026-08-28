# Guia de visualizacion en ParaView (Fase 7)

Esta guia asume ParaView instalado nativamente en Windows (no dentro de
WSL2), apuntando directo a los archivos que YADE escribe en tu carpeta
de OneDrive. Si en algun paso los nombres de menu no coinciden
exactamente con tu version de ParaView, decime que version tenes
(Help > About ParaView) y ajusto los pasos.

## 0. Donde estan los archivos

Cada vez que corres `simulation/phase6_vtk_export.py` (o cualquier fase
posterior que reutilice `vtk_export.py`), se generan snapshots en:

```
C:\Users\Lenovo Legion\OneDrive - Universidad Central de Chile\Documentos\Pila_simulator\output\vtk\
```

con nombres `pila-spheres-00000000.vtk`, `pila-spheres-00000001.vtk`,
... (uno por cada bloque de `PRINT_INTERVAL` pasos, formato VTK legacy
ASCII -- no es un error, ParaView lo lee sin problema).

Cada corrida BORRA los `.vtk` de la corrida anterior antes de empezar
(ver el inicio de `phase6_vtk_export.py`), asi que la carpeta siempre
refleja la ULTIMA corrida.

## 1. Abrir la serie temporal completa

1. Abrí ParaView.
2. `File > Open...`
3. Navegá hasta la carpeta `output\vtk\` de arriba.
4. Deberias ver una sola entrada agrupada, algo como
   `pila-spheres-..vtk` (con un icono de "varios archivos" o un rango
   numerico) -- ParaView agrupa automaticamente archivos que comparten
   prefijo y difieren solo en el numero final. Seleccionala (no
   selecciones los archivos individuales uno por uno).
5. Click en `OK`, y despues en el boton verde `Apply` del panel
   `Properties` (a la izquierda). Si no aparece nada en la vista 3D
   todavia, es normal -- por defecto YADE exporta solo PUNTOS (un punto
   por particula, sin tamano visual), lo arreglamos en el paso 2.

Si en vez de una entrada agrupada ParaView te muestra 24 archivos
sueltos para seleccionar de a uno, algo cambio en como se nombran (por
ejemplo si volviste a correr la fase con otra cantidad de particulas
y cambio el numero de digitos del contador). En ese caso avisame el
nombre exacto de los archivos que ves y ajusto la guia.

## 2. Ver las particulas como ESFERAS reales (no puntos)

Los datos vienen como una nube de puntos, cada uno con un valor escalar
`radius` (el radio real de esa particula, en metros). Para que se vean
como esferas del tamano correcto:

1. Con la fuente `pila-spheres-..vtk` seleccionada en el panel
   `Pipeline Browser`, anda a `Filters > Alphabetical > Glyph` (o
   `Filters > Common > Glyph`).
2. En el panel `Properties` del filtro Glyph:
   - `Glyph Type`: `Sphere`
   - `Scale Array`: `radius`
   - `Scale Factor`: `2.0` (el array `radius` es el radio, no el
     diametro; Glyph con esfera unitaria de diametro 1 necesita el
     doble del radio para que el tamano quede a escala real -- si las
     esferas se ven muy grandes o chicas, es el primer numero para
     ajustar)
   - `Glyph Mode`: `All Points` (importante -- el modo por defecto
     puede mostrar solo una muestra aleatoria de puntos en vez de las
     150 particulas completas)
3. Click en `Apply`. Ahora deberias ver 150 esferas (o menos, segun el
   frame, ya que las que se marcan "anomalas" se eliminan de la
   simulacion y dejan de aparecer en frames posteriores).

## 3. Colorear por velocidad, radio o id

En la barra de herramientas de la vista 3D (arriba de la ventana de
render) hay un dropdown que por defecto dice `Solid Color`. Cambialo a:

- `velocity` -- para ver que particulas se estan moviendo rapido
  durante la descarga (util para ver el "chorro" saliendo de la
  abertura) vs. las que ya estan en reposo en la pila.
- `radius` -- para ver la distribucion granulometrica (PSD) espacial:
  si las particulas grandes tienden a quedar en el centro/base de la
  pila o dispersarse distinto que las chicas (segregacion por tamano,
  un fenomeno real de flujo granular).
- `particle_id` -- menos util visualmente (es solo un identificador
  arbitrario), pero sirve para confirmar que el conteo de particulas
  visibles baja cuando una se elimina por anomala.

Al lado del dropdown de color hay un boton para ver/editar la escala
de colores (`Edit Color Map` / el icono de paleta) -- por defecto
ParaView ajusta el rango de color al frame actual, lo cual hace que
los colores "salten" entre frames. Para una animacion consistente:
`Edit Color Map > Rescale to Data Range Over All Timesteps` (el nombre
exacto puede variar levemente segun version).

## 4. Reproducir la animacion

1. Si no ves la barra de reproduccion (Play/Pause/frame slider) en la
   parte superior, activala con `View > Animation View` o buscando el
   icono de Play en la barra de herramientas principal.
2. Con 24 frames (la cantidad de esta corrida), el slider debería
   mostrar 24 pasos. Dale Play para ver asentamiento -> apertura ->
   descarga -> pila formada.
3. Si la animacion se ve "congelada" en el mismo frame, revisá que el
   filtro Glyph (no la fuente original) sea el que esta con el ojito
   visible en el Pipeline Browser.

## 5. Guardar una animacion o capturas

- Capturas individuales: `File > Save Screenshot...`
- Video: `File > Save Animation...` (elegí formato AVI o una secuencia
  de PNG si no tenes el codec de video disponible; una secuencia de
  PNG despues se puede convertir a video con ffmpeg si hace falta).

## Nota: el recipiente/piso no aparece

Esta primera version de `vtk_export.py` exporta SOLO las particulas
esfericas -- el piso y las paredes del recipiente son cajas fijas
(`utils.box`) que deliberadamente no se exportaron todavia (ver el
comentario al inicio de `simulation/vtk_export.py` para el motivo).
Si mas adelante queres ver el contenedor en la animacion, la opcion
mas simple es recrearlo directamente en ParaView con
`Sources > Box` usando las dimensiones de `config/parameters.py`
(`BUCKET_WIDTH`, `BUCKET_LENGTH`, `BUCKET_HEIGHT`,
`BUCKET_BASE_ELEVATION`, `FLOOR_SIZE`) en vez de exportar geometria fija
en cada frame (seria redundante -- no cambia entre frames).
