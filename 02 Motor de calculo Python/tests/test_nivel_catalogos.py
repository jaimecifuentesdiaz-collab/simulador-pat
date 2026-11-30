"""Color del aviso de catálogos en el panel de la cuenta: gris si todas las tablas tienen datos pero ninguna salió de Supabase,
naranjo si falta alguna tabla o hubo otro problema."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "04 Interfaz Streamlit"))

from pat_sim.datos.catalogos import Lectura
from ui import nube_ui as N


def _l(origen: str, filas: tuple = ({"a": 1},)) -> Lectura:
    """Lectura de prueba de una tabla con el origen y las filas dadas."""
    return Lectura("cat_x", filas, origen, 1)


def test_sin_avisos_es_ok():
    """Sin avisos el nivel es «ok», aunque las tablas salgan del programa."""
    assert N._nivel_catalogos({"a": _l("codigo")}, []) == "ok"


def test_sin_nube_y_con_datos_es_programa():
    """Todas las tablas con datos desde la copia local o el programa y ninguna desde Supabase: «programa» (gris)."""
    lecturas = {"a": _l("codigo"), "b": _l("local")}
    assert N._nivel_catalogos(lecturas, ["Supabase no entregó las versiones"]) == "programa"


def test_tabla_sin_datos_es_aviso():
    """Si alguna tabla quedó sin datos el nivel es «aviso» (naranjo)."""
    lecturas = {"a": _l("codigo"), "b": _l("codigo", ())}
    assert N._nivel_catalogos(lecturas, ["falta b"]) == "aviso"


def test_aviso_con_alguna_tabla_de_la_nube_es_aviso():
    """Con alguna tabla bajada de Supabase, un aviso es un problema real: «aviso» (naranjo)."""
    lecturas = {"a": _l("nube"), "b": _l("codigo")}
    assert N._nivel_catalogos(lecturas, ["Supabase dejó de responder"]) == "aviso"
