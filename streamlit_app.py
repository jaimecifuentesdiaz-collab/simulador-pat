# Título: Punto de entrada para Streamlit Community Cloud
"""Punto de entrada para Streamlit Community Cloud. Ejecuta la interfaz que está en «04 Interfaz Streamlit».

Busca la carpeta junto a este archivo (el repositorio armado) y, si no está, en las carpetas superiores y en la carpeta desde
donde se lanzó la aplicación (el árbol de trabajo, donde este archivo vive en «08 Publicacion GitHub/raiz»).
"""
import runpy
from pathlib import Path

CARPETA_INTERFAZ = "04 Interfaz Streamlit"


def buscar_app(inicio: Path, lanzado_desde: Path | None = None) -> Path:
    """Ruta de app.py dentro de «04 Interfaz Streamlit», buscada junto a inicio, en sus carpetas superiores y en lanzado_desde (y sus
    superiores). Si no existe, lanza FileNotFoundError con las carpetas revisadas."""
    bases = [inicio, *inicio.parents]
    if lanzado_desde is not None:
        bases += [lanzado_desde, *lanzado_desde.parents]
    for base in bases:
        candidata = base / CARPETA_INTERFAZ / "app.py"
        if candidata.is_file():
            return candidata
    raise FileNotFoundError(f"No se encontró «{CARPETA_INTERFAZ}/app.py» desde {inicio}: copie la carpeta junto a streamlit_app.py")


runpy.run_path(str(buscar_app(Path(__file__).resolve().parent, Path.cwd())), run_name="__main__")
