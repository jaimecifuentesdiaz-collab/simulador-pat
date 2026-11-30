# Título: El JavaScript de los componentes de la interfaz compila
"""El JavaScript de los componentes de la interfaz compila.

Extrae los bloques <script> de cada index.html de «04 Interfaz Streamlit/ui/componentes» y revisa cada
archivo .js con «node --check». Las pruebas del motor no ejecutan el JavaScript: el 27-11-2026 una limpieza de
comentarios pegó líneas de código dentro de comentarios «//» del lienzo y la pantalla quedó en blanco sin que
ninguna prueba fallara (reparado el 28-11-2026). Si el computador no tiene Node.js, la prueba no revisa nada.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
COMPONENTES = RAIZ / "04 Interfaz Streamlit" / "ui" / "componentes"
SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S)


def _codigos():
    for ruta in sorted(COMPONENTES.rglob("*")):
        if ruta.suffix == ".html":
            js = "\n".join(SCRIPT.findall(ruta.read_text(encoding="utf-8")))
        elif ruta.suffix == ".js":
            js = ruta.read_text(encoding="utf-8")
        else:
            continue
        if js.strip():
            yield ruta, js


def test_javascript_de_los_componentes_compila():
    node = shutil.which("node")
    if node is None:
        return
    malos = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, (ruta, js) in enumerate(_codigos()):
            archivo = Path(tmp) / f"c{i}.js"
            archivo.write_text(js, encoding="utf-8")
            r = subprocess.run([node, "--check", str(archivo)], capture_output=True, text=True)
            if r.returncode != 0:
                malos.append(f"{ruta.relative_to(RAIZ)}: {(r.stderr.strip().splitlines() or [''])[-1]}")
    assert not malos, "JavaScript que no compila:\n" + "\n".join(malos)


def test_hay_componentes_que_revisar():
    assert len(list(_codigos())) >= 3
