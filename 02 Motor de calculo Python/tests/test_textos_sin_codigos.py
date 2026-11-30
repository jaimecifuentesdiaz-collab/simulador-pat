# Título: Ningún texto visible lleva códigos internos de trabajo ni «del PAT»
"""Ningún texto visible lleva códigos internos de trabajo ni «del PAT».

Revisa las cadenas de texto del código (no los comentarios ni los docstrings) y los textos sembrados en la base.
"""
import ast
import re
import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PROHIBIDO = re.compile(r"\bPAT ?\d{3}\b|\bT2\d\b|\bdel PAT\b")
PERMITIDO = ("equipos_referencia.csv", "SIM_", "Curso 2026-2")


def _cadenas(ruta):
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    docs = set()
    for n in ast.walk(arbol):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
            b = n.body[0]
            if isinstance(b, ast.Expr) and isinstance(getattr(b, "value", None), ast.Constant):
                docs.add(id(b.value))
    for n in ast.walk(arbol):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            yield n.lineno, n.value


def test_textos_del_codigo_sin_codigos_internos():
    malos = []
    for carpeta in ("02 Motor de calculo Python/pat_sim", "04 Interfaz Streamlit"):
        for ruta in (RAIZ / carpeta).rglob("*.py"):
            if "tests" in ruta.parts or ruta.name == "textos_neutros.py":
                continue
            for linea, texto in _cadenas(ruta):
                t = texto
                for ok in PERMITIDO:
                    t = t.replace(ok, "")
                if PROHIBIDO.search(t) and not t.lstrip().startswith("<style>"):
                    malos.append(f"{ruta.relative_to(RAIZ)}:{linea}: {texto[:70]!r}")
    assert not malos, "\n".join(malos[:20])


def test_textos_de_la_base_sin_codigos_internos():
    bd = RAIZ / "03 Base de datos" / "simulador_pat.db"
    if not bd.exists():
        return
    con = sqlite3.connect(bd)
    malos = []
    for (tabla,) in con.execute("select name from sqlite_master where type='table'").fetchall():
        if tabla.startswith(("sqlite_", "proyectos", "versiones", "corridas", "usuarios", "estudiantes", "entregas", "asignaciones", "cursos", "curso")):
            continue
        for fila in con.execute(f'select * from "{tabla}"'):
            for v in fila:
                if isinstance(v, str) and PROHIBIDO.search(v):
                    malos.append(f"{tabla}: {v[:70]!r}")
    con.close()
    assert not malos, "\n".join(malos[:20])
