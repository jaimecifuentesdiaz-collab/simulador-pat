# Título: Simulador de plantas PAT
"""Simulador de plantas PAT: interfaz Streamlit sobre el motor pat_sim y la base SQLite.

Ejecutar: streamlit run app.py (o con el acceso directo «Simulador PAT» del Escritorio)
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import streamlit as st

st.set_page_config(page_title="Simulador PAT", page_icon="🏭", layout="wide", initial_sidebar_state="expanded")

from ui import comun as C  # noqa: E402
from ui import p_escenario, p_diseno, p_operacion, p_calidad, p_instrumentacion, p_balances, p_calor, p_alternativas, p_economia, p_calculadoras, p_evaluacion, p_informe  # noqa: E402
from ui import p_temporada, p_dinamico, p_curso  # noqa: E402
from ui import p_tablero, p_datos_entrada, p_linea, p_experimentos  # noqa: E402
from ui import p_desafio, p_mantenedor, p_layout, p_costeo, p_riesgo_economico, p_seleccion  # noqa: E402
from ui import p_demanda  # noqa: E402
from ui import p_docente  # noqa: E402
from ui import p_auxiliares  # noqa: E402
from ui import p_proyectos, proyectos as PRY  # noqa: E402
from pat_sim.motor.resumen import resumen_planta  # noqa: E402
import importlib, os, ui  # noqa: E402


def _recargar_interfaz():
    """Si un archivo de ui/ cambió con el simulador abierto y Streamlit no lo notó (archivos editados desde otra
    máquina sobre OneDrive), se recargan los módulos de la interfaz para no tener que reiniciar: primero los que usan
    los demás (comun, lienzo, p_operacion) y después las pestañas. El motor no se recarga porque la planta de la sesión
    usa sus clases."""
    vistos = ui.__dict__.setdefault("_pat_mtimes", {})
    mods = {n: sys.modules[n] for n in sys.modules if n.startswith("ui.") and getattr(sys.modules[n], "__file__", None)}
    actual = {n: os.path.getmtime(m.__file__) for n, m in mods.items() if os.path.exists(m.__file__)}
    primera = not vistos
    cambio = any(vistos.get(n, 0) < t for n, t in actual.items() if n in vistos)
    if primera or cambio:
        base = ["ui.comun", "ui.lienzo", "ui.p_operacion"]
        for n in [x for x in base if x in actual] + sorted(x for x in actual if x not in base):
            importlib.reload(mods[n])
    vistos.update(actual)


_recargar_interfaz()

st.html(C.ESTILO)
from ui import acceso  # noqa: E402
acceso.exigir()
C.iniciar_estado()
bd = C.obtener_bd(); ss = st.session_state; pl = C.planta()
if not ss.get("_mant_sembrado"):
    try:
        from pat_sim.datos import mantenedor as MANT
        MANT.sembrar(bd)
    except Exception as e:
        st.warning(f"No se pudo preparar el mantenedor: {e}")
    ss._mant_sembrado = True

GRUPOS = [
    ("Proyecto", [("Proyectos", p_proyectos)]),
    ("Planta", [("Desafío", p_desafio), ("Demanda", p_demanda), ("Escenario", p_escenario), ("Diseño", p_diseno), ("Selección de equipos", p_seleccion), ("Equipos auxiliares", p_auxiliares), ("Lazos de control", p_instrumentacion),
                ("Balances", p_balances), ("Recuperación de calor", p_calor), ("Alternativas", p_alternativas), ("Layout", p_layout)]),
    ("Energía y economía", [("Costeo", p_costeo), ("Economía", p_economia), ("Riesgo económico", p_riesgo_economico)]),
    ("Operación", [("Operación", p_operacion), ("Calidad SPC", p_calidad), ("Temporada", p_temporada), ("Dinámica", p_dinamico),
                   ("Línea", p_linea)]),
    ("Análisis como FlexSim", [("Experimentos", p_experimentos), ("Tableros", p_tablero), ("Datos de entrada", p_datos_entrada)]),
    ("Herramientas y curso", [("Calculadoras", p_calculadoras), ("Evaluación", p_evaluacion), ("Curso", p_curso), ("Docente", p_docente), ("Informe", p_informe), ("Mantenedor", p_mantenedor)]),
]
PAGINAS = {n: m for _, g in GRUPOS for n, m in g}
ETIQUETAS = {"Diseño": "Planta ficticia (Diseño)", "Selección de equipos": "Planta real (equipos)", "Equipos auxiliares": "Equipos auxiliares"}
GRUPO_DE = {n: gr for gr, g in GRUPOS for n, _ in g}
ALIAS = {"Instrumentación": "Lazos de control"}


def _estilo_indice() -> str:
    """CSS del índice: sin los círculos del selector, la pantalla elegida resaltada y el nombre de cada grupo arriba de su
    primera pantalla (con::before, porque el selector de Streamlit no admite encabezados). (04-11-2026): pantallas
    a 1,1 rem y grupos a 0,85 rem en gris y negrita suave, en una línea con la barra de 18,75 rem que trae Streamlit 1.65."""
    reglas, k = [], 1
    for grupo, g in GRUPOS:
        reglas.append(f'section[data-testid="stSidebar"] [role="radiogroup"] > div:nth-child({k})::before{{content:"{grupo}";}}')
        k += len(g)
    r = 'section[data-testid="stSidebar"] [role="radiogroup"]'
    return f"""<style>
{r}{{gap:0;width:100%}}
{r} > div{{display:flex;flex-direction:column;width:100%}}
{r} > div::before{{font-size:0.85rem;font-weight:600;letter-spacing:0.03em;color:#6b6b6b;margin:14px 0 4px 2px;pointer-events:none;white-space:nowrap}}
{r} label{{width:100%;margin:0;padding:6px 10px;border-radius:6px;cursor:pointer}}
{r} label [data-testid="stMarkdownContainer"]{{font-size:1.1rem;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
{r} label p{{white-space:nowrap}}
{r} label > span:first-child{{display:none !important}}
{r} label > div > div:first-child:not(:last-child){{display:none !important}}
{r} label > div{{padding-left:0 !important;margin-left:0 !important}}
{r} label:hover{{background:rgba(27,122,90,0.08)}}
{r} label:has(input:checked){{background:rgba(27,122,90,0.16);box-shadow:inset 3px 0 0 #1b7a5a}}
{r} label:has(input:checked) p{{font-weight:600;color:#1b7a5a}}
""" + "\n".join(reglas) + "\n</style>"


st.html(_estilo_indice())
TODAS = hasattr(st, "REG") or os.environ.get("PAT_TODAS_LAS_PAGINAS") == "1"

if ss.get("pagina") in ALIAS:
    ss.pagina = ALIAS[ss.pagina]
if ss.get("pagina") not in PAGINAS:
    try:
        _p = st.query_params.get("p")
    except Exception:
        _p = None
    _p = ALIAS.get(_p, _p)
    ss.pagina = _p if _p in PAGINAS else "Desafío"

with st.sidebar:
    st.markdown("### Simulador PAT")
    zona_proyecto = st.container()
    st.radio("Pantallas", list(PAGINAS), key="pagina", label_visibility="collapsed", format_func=lambda n: ETIQUETAS.get(n, n))
    if pl.avisos:
        st.warning(f"{len(pl.avisos)} aviso(s) del cálculo; véalos en Diseño.")
try:
    st.query_params["p"] = ss.pagina
except Exception:
    pass

try:
    PRY.oferta_partida()
except Exception as e:
    st.caption(f"No se pudo buscar el último proyecto: {e}")

try:
    from ui import flujo as FL
    FL.barra(ss.pagina, PAGINAS)
except Exception as e:
    st.caption(f"No se pudo mostrar la guía del proceso: {e}")


def _correr(nombre, modulo):
    """Ejecuta mostrar() del módulo de una pantalla y, si falla, muestra en pantalla el error con el nombre de la pantalla y su traza, sin detener la aplicación."""
    try:
        modulo.mostrar()
    except Exception as e:
        st.error(f"Error en la pantalla {nombre}: {e}")
        st.exception(e)


if TODAS:
    for nombre, modulo in PAGINAS.items():
        _correr(nombre, modulo)
else:
    _correr(ss.pagina, PAGINAS[ss.pagina])

with zona_proyecto:
    try:
        PRY.barra_lateral(autoguardado=True)
    except Exception as e:
        st.caption(f"No se pudo mostrar el proyecto abierto: {e}")
