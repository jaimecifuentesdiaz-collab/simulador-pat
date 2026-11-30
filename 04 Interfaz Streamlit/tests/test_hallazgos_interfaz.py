# Título: Pruebas de los hallazgos de interfaz (etapa siguiente, escape de $)
"""Pruebas de la barra de etapas y del escape del signo $. Desde 04 Interfaz Streamlit: python -m pytest -q tests/test_hallazgos_interfaz.py"""
import shutil
from pathlib import Path
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
BD_ORIGEN = Path(__file__).resolve().parents[2] / "03 Base de datos" / "simulador_pat.db"


def test_esc_no_duplica_barras():
    """C.esc escapa cada $ una sola vez, aunque el texto ya venga escapado."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ui import comun as C
    assert C.esc("US$ 5 M") == "US\\$ 5 M"
    assert C.esc(C.esc("US$ 5 M")) == "US\\$ 5 M"


def test_etapa_siguiente_no_deja_error(tmp_path, monkeypatch):
    """Pulsar «Etapa siguiente ›» cambia de pantalla sin la excepción de la clave 'pagina' ya instanciada."""
    bd = tmp_path / "t.db"; shutil.copyfile(BD_ORIGEN, bd)
    monkeypatch.setenv("PAT_SIM_DB", str(bd)); monkeypatch.setenv("PAT_INICIO", "ejemplo")
    at = AppTest.from_file(APP, default_timeout=170); at.session_state["pagina"] = "Diseño"; at.run()
    antes = at.session_state["pagina"]
    boton = [b for b in at.button if b.key == "flujo_sig"][0]
    boton.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["pagina"] != antes
