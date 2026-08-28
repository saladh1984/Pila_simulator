"""
streamlit_app.py
===================
Dashboard interactivo (Streamlit) para explorar los resultados del proyecto
Pila_simulator: video de la formacion de la pila, metricas de la corrida
oficial (Fase 9), comparacion de escalamiento de N (Fase 10), historiales
de energia/velocidad, y un explorador de los CSV crudos generados por las
distintas corridas.

No modifica ni vuelve a correr la simulacion (eso requiere YADE via
`yade -n -x script.py`, un interprete distinto al python normal). Este
dashboard solo LEE los archivos ya generados en output/data/ y
output/video/.

Para correrlo (en tu terminal WSL2, con el entorno python normal, NO el
de YADE):

    pip install streamlit pandas
    streamlit run streamlit_app.py

Si aun no existe output/video/pila_simulacion.mp4, generalo primero con:

    python3 analysis/render_pile_animation.py

(requiere numpy, matplotlib y el binario ffmpeg instalado en el sistema).
"""
import glob
import os

import pandas as pd
import streamlit as st

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, 'output', 'data')
VIDEO_PATH = os.path.join(PROJECT_ROOT, 'output', 'video', 'pila_simulacion.mp4')
DROP_VIDEO_PATH = os.path.join(PROJECT_ROOT, 'output', 'video', 'caida_5m_esferas.mp4')

st.set_page_config(page_title="Pila_simulator -- Dashboard DEM", layout="wide")

st.title("Pila_simulator -- Dashboard de resultados DEM (YADE)")
st.caption(
    "Simulacion de descarga granular desde una tolva hasta la formacion de "
    "una pila, resuelta con el Metodo de Elementos Discretos (YADE). "
    "Fases 0-11 del proyecto."
)


def load_metric_csv(filename):
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    return dict(zip(df['metric'], df['value']))


def load_history_csv(filename):
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


def fnum(d, key, default=float('nan')):
    if d is None or key not in d:
        return default
    try:
        return float(d[key])
    except (TypeError, ValueError):
        return default


tab_video, tab_pile, tab_scaling, tab_drop, tab_history, tab_raw = st.tabs([
    "Video de la simulacion",
    "Resultados de la pila (Fase 9)",
    "Escalamiento (Fase 10)",
    "Experimento: caida larga",
    "Historial energia / velocidad",
    "Explorador CSV crudo",
])

# ---------------------------------------------------------------------------
with tab_video:
    st.subheader("Formacion de la pila (clumps, N=150) -- corrida oficial Fase 9")
    if os.path.exists(VIDEO_PATH):
        st.video(VIDEO_PATH)
        st.caption(
            "Color de cada esfera = velocidad instantanea (m/s). Generado a partir de "
            "los 47 snapshots VTK exportados durante la simulacion "
            "(ver analysis/render_pile_animation.py). Los ultimos frames se repiten "
            "unos segundos para apreciar la pila ya formada."
        )
    else:
        st.warning(
            "No se encontro output/video/pila_simulacion.mp4 todavia. "
            "Generalo corriendo, en esta misma carpeta:\n\n"
            "python3 analysis/render_pile_animation.py"
        )

    st.divider()
    st.subheader("Experimento: caida de 5m (esferas puras) -- desparrame")
    if os.path.exists(DROP_VIDEO_PATH):
        st.video(DROP_VIDEO_PATH)
        st.caption(
            "Mismo pipeline pero con BUCKET_BASE_ELEVATION=5.0m y esferas puras en vez "
            "de piedras: el material NO forma una pila, se dispersa (ver pestana "
            "'Experimento: caida larga')."
        )
    else:
        st.info(
            "No se encontro output/video/caida_5m_esferas.mp4. Generalo con:\n\n"
            "python3 analysis/render_pile_animation.py --vtk-dir output/vtk_caida10m "
            "--out output/video/caida_5m_esferas.mp4 --label \"Caida de 5m, esferas puras\""
        )

# ---------------------------------------------------------------------------
with tab_pile:
    st.subheader("Metricas de la pila final (corrida oficial, clumps N=150)")
    metrics = load_metric_csv('final_results.csv')
    if metrics is None:
        st.warning("No se encontro output/data/final_results.csv")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Angulo de reposo", f"{fnum(metrics, 'pile_angle_of_repose_deg'):.2f} grados")
        c2.metric("N. de coordinacion Z", f"{fnum(metrics, 'pile_mean_coordination_number'):.2f}")
        c3.metric(
            "Clumps en la pila",
            f"{fnum(metrics, 'num_clumps_in_pile'):.0f} / {fnum(metrics, 'num_clumps_total'):.0f}",
        )
        c4.metric("Masa total de la pila", f"{fnum(metrics, 'pile_total_mass_kg'):.2f} kg")

        st.info(
            "El angulo de reposo (~5.4 grados) sale muy por debajo de los 25-35 grados "
            "esperables para el angulo de friccion configurado. La causa raiz "
            "identificada en Fase 9 fue geometrica, no fisica: la tolva de tamano fijo "
            "obliga a apilar las 150 piedras en 38 capas internas (~6.4 m de caida libre "
            "interna) antes de abrir la compuerta. Detalle completo en README.md (Fase 9) "
            "y docs/methodology.md."
        )

        st.markdown("**Todas las metricas registradas en esta corrida:**")
        df_metrics = pd.DataFrame(list(metrics.items()), columns=["metrica", "valor"])
        st.dataframe(df_metrics, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
with tab_scaling:
    st.subheader("Comparacion de escalamiento de N (Fase 10)")

    m150 = load_metric_csv('final_results.csv')
    m500 = load_metric_csv('fase10_scaling_N500_final_results.csv')
    hist1000 = load_history_csv('fase10_scaling_N1000_history.csv')

    rows = [{
        'N': 150,
        'validas': fnum(m150, 'num_clumps_valid'),
        'anomalas': fnum(m150, 'num_clumps_anomalous'),
        'angulo_reposo_deg': fnum(m150, 'pile_angle_of_repose_deg'),
        'Z_coordinacion': fnum(m150, 'pile_mean_coordination_number'),
        'tiempo_computo_s': None,
        'estado': 'completa (pipeline Fase 9)',
    }, {
        'N': 500,
        'validas': fnum(m500, 'num_particles_valid'),
        'anomalas': fnum(m500, 'num_particles_anomalous'),
        'angulo_reposo_deg': fnum(m500, 'pile_angle_of_repose_deg'),
        'Z_coordinacion': fnum(m500, 'pile_mean_coordination_number'),
        'tiempo_computo_s': fnum(m500, 'wall_clock_seconds'),
        'estado': 'completa (pipeline Fase 10)',
    }]

    if hist1000 is not None and len(hist1000):
        last = hist1000.iloc[-1]
        rows.append({
            'N': 1000,
            'validas': None,
            'anomalas': float(last['n_anomalous']),
            'angulo_reposo_deg': None,
            'Z_coordinacion': None,
            'tiempo_computo_s': None,
            'estado': f"ABORTADA en asentamiento (iter {int(last['iteration'])}, nunca llego a descarga)",
        })

    df_scaling = pd.DataFrame(rows)
    st.dataframe(df_scaling, use_container_width=True, hide_index=True)

    st.markdown("**Particulas validas vs anomalas por N**")
    chart_df = df_scaling[df_scaling['validas'].notna()][['N', 'validas', 'anomalas']].set_index('N')
    if not chart_df.empty:
        st.bar_chart(chart_df)

    st.warning(
        "N=1000 se abortó durante la etapa de asentamiento y nunca llegó a la etapa de "
        "descarga. El bug de presupuesto de pasos (MAX_STEPS acumulado entre etapas) se "
        "encontró y corrigió durante esta fase, pero incluso ya corregido, N=1000 en este "
        "tamano de tolva excede el limite practico de asentamiento en un tiempo "
        "razonable. Limite practico actual del proyecto: entre 500 y 1000 particulas, "
        "ver README.md (Fase 10)."
    )

# ---------------------------------------------------------------------------
with tab_drop:
    st.subheader("Experimento: distancia de caida entre apertura de compuerta y piso")
    st.caption(
        "A pedido explicito, se probo alejar el piso del recipiente (BUCKET_BASE_ELEVATION) "
        "mucho mas alla de los 0.70m de la corrida oficial: primero 10m, luego 5m. Se uso el "
        "pipeline con ESFERAS PURAS (no piedras/clumps) para aislar el efecto de la caida, sin "
        "el problema ya conocido de la columna interna de apilamiento de las piedras (ver pestana "
        "Resultados de la pila)."
    )

    drop_metrics = load_metric_csv('investigacion_caida_10m_final_results.csv')
    if drop_metrics is None:
        st.warning(
            "No se encontro output/data/investigacion_caida_10m_final_results.csv todavia. "
            "Corre: yade -n -x simulation/investigacion_caida_10m.py"
        )
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Altura de caida (config)", f"{fnum(drop_metrics, 'bucket_base_elevation_m'):.1f} m")
        c2.metric("Angulo de reposo", f"{fnum(drop_metrics, 'pile_angle_of_repose_deg'):.4f} grados")
        c3.metric("N. de coordinacion Z", f"{fnum(drop_metrics, 'pile_mean_coordination_number'):.2f}")
        c4.metric(
            "Huella (ancho x largo)",
            f"{fnum(drop_metrics, 'pile_width_x_m'):.2f} x {fnum(drop_metrics, 'pile_length_y_m'):.2f} m",
        )

        st.warning(
            "Resultado esperado y confirmado: con esferas lisas cayendo desde varios metros de "
            "altura, el material NO se amontona en una pila -- rebota y se dispersa en una capa "
            "casi de una sola particula de espesor (angulo de reposo ~0 grados, numero de "
            "coordinacion Z=0, es decir CERO contactos particula-particula). No es un error de "
            "la simulacion: es el comportamiento fisico esperable de esferas duras y lisas "
            "impactando a alta velocidad (a 5m, ~9.9 m/s de impacto teorico). Confirmado con el "
            "usuario como el resultado buscado (simular una caida/dispersion tipo pique o punto "
            "de descarga alto, no una pila conica)."
        )

        st.markdown("**Todas las metricas registradas en esta corrida:**")
        df_drop = pd.DataFrame(list(drop_metrics.items()), columns=["metrica", "valor"])
        st.dataframe(df_drop, use_container_width=True, hide_index=True)

    drop_hist = load_history_csv('investigacion_caida_10m_history.csv')
    if drop_hist is not None:
        st.markdown("**Historial de esta corrida (energia cinetica vs. tiempo):**")
        st.line_chart(drop_hist[['simulation_time', 'kinetic_energy']].set_index('simulation_time'))

# ---------------------------------------------------------------------------
with tab_history:
    st.subheader("Historial de energia cinetica / velocidad por corrida")
    history_files = sorted(glob.glob(os.path.join(DATA_DIR, '*history.csv')))
    labels = {os.path.basename(f): f for f in history_files}
    if not labels:
        st.warning("No se encontraron archivos *_history.csv en output/data/")
    else:
        choice = st.selectbox("Elige una corrida", list(labels.keys()))
        df_hist = pd.read_csv(labels[choice])
        stages_present = ", ".join(df_hist['stage'].unique())
        st.caption(f"{len(df_hist)} filas registradas. Etapas presentes: {stages_present}")

        metric = st.radio(
            "Metrica a graficar (eje x = tiempo simulado, continuo entre etapas)",
            ['kinetic_energy', 'max_height', 'number_of_contacts', 'n_anomalous', 'unbalanced_force'],
            horizontal=True,
        )
        chart_df = df_hist[['simulation_time', metric]].set_index('simulation_time')
        st.line_chart(chart_df)

        if 'descarga' in df_hist['stage'].values:
            t_switch = df_hist[df_hist['stage'] == 'descarga']['simulation_time'].min()
            st.caption(f"La etapa de descarga comienza en simulation_time ~= {t_switch:.2f} s.")

        st.markdown("**Datos crudos:**")
        st.dataframe(df_hist, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
with tab_raw:
    st.subheader("Explorador de CSV crudos (output/data/)")
    all_csv = sorted(glob.glob(os.path.join(DATA_DIR, '*.csv')))
    names = [os.path.basename(f) for f in all_csv]
    if not names:
        st.warning("No hay archivos CSV en output/data/")
    else:
        choice = st.selectbox("Archivo", names, key='raw_csv_choice')
        path = os.path.join(DATA_DIR, choice)
        df_raw = pd.read_csv(path)
        st.dataframe(df_raw, use_container_width=True)
        st.download_button(
            "Descargar CSV",
            data=df_raw.to_csv(index=False).encode('utf-8'),
            file_name=choice,
            mime='text/csv',
        )

st.divider()
st.caption("Proyecto Pila_simulator -- DEM con YADE. Repositorio: github.com/saladh1984/Pila_simulator")
