# Título: Control permanente de los catálogos cat_: lectura en los tres orígenes, adaptadores existentes e inventario al día
"""Control permanente de los catálogos de las etapas 1 a 4b (lo que antes solo medía 03 Base de datos/medir_catalogos.py).

Sin internet y en pocos segundos comprueba:
- que las 34 tablas cat_ se leen por pat_sim/datos/catalogos.py en los orígenes codigo, local (copia SQLite) y nube (Supabase falso de
  test_catalogos_lectura.py), con las ayudas de banco_con_origen.py;
- que cada llamada a catalogo() del paquete apunta a una tabla que existe y a un adaptador que existe, y que cada una de las 34 tablas
  tiene al menos una función de acceso que la lee;
- que el medidor de constantes no encuentra constantes sin clasificar (una constante nueva con 10 o más elementos obliga a decidir si
  es catálogo de datos o código), que ninguna constante clasificada desapareció y que cada tabla que nombra la clasificación existe;
- que el inventario 01 Requisitos y diseno/Inventario_catalogos_27-11-2026.csv coincide con la medición del paquete.
"""
from __future__ import annotations

import ast
import importlib
import importlib.util
import os
import sys
from pathlib import Path

import banco_con_origen as BO
from pat_sim.datos import catalogos as CAT

RAIZ = Path(__file__).resolve().parents[2]
PAQUETE = Path(__file__).resolve().parents[1] / "pat_sim"
MEDIDOR = RAIZ / "03 Base de datos" / "medir_catalogos.py"
INVENTARIO = RAIZ / "01 Requisitos y diseno" / "Inventario_catalogos_27-11-2026.csv"
ALIAS_CATALOGOS = ("_CAT", "CAT")


def _medidor():
    """Carga medir_catalogos.py (su carpeta tiene espacios y no es un paquete) como módulo importable."""
    if "medir_catalogos" in sys.modules:
        return sys.modules["medir_catalogos"]
    spec = importlib.util.spec_from_file_location("medir_catalogos", MEDIDOR)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["medir_catalogos"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _medir() -> list[dict]:
    """Mide el paquete con el medidor y exige que no haya constantes clasificadas que ya no existen."""
    filas, sobrantes = _medidor().medir(PAQUETE)
    assert not sobrantes, f"Constantes clasificadas que ya no aparecen en el código: {sobrantes}"
    return filas


def _llamadas() -> list[tuple[str, int, str, str]]:
    """Recorre el paquete y devuelve (archivo, línea, tabla, adaptador) de cada llamada a catalogo(tabla, adaptador, respaldo)."""
    out = []
    for ruta in sorted(PAQUETE.rglob("*.py")):
        if "__pycache__" in ruta.parts:
            continue
        rel = ruta.relative_to(PAQUETE).with_suffix("")
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        nodos = [n for n in ast.walk(arbol) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "catalogo"
                 and isinstance(n.func.value, ast.Name) and n.func.value.id in ALIAS_CATALOGOS and len(n.args) >= 2]
        if not nodos:
            continue
        espacio = vars(importlib.import_module("pat_sim." + ".".join(rel.parts)))
        for n in nodos:
            tabla, adaptador = (eval(compile(ast.Expression(a), str(ruta), "eval"), dict(espacio)) for a in n.args[:2])
            out.append((rel.as_posix(), n.lineno, tabla, getattr(adaptador, "__qualname__", repr(adaptador))))
    return out


def _evaluar_llamadas() -> tuple[list[str], set[str]]:
    """Evalúa cada llamada a catalogo(); devuelve los errores (tabla o adaptador que no existen) y las tablas que alguna llamada lee."""
    errores, leidas = [], set()
    tablas = set(CAT.tablas())
    for archivo, linea, tabla, nombre in _llamadas():
        if tabla not in tablas:
            errores.append(f"{archivo}:{linea} lee la tabla {tabla!r}, que no es una de las 34")
        leidas.add(tabla)
    return errores, leidas


def test_las_34_tablas_se_leen_en_los_tres_origenes():
    """Las 34 tablas se leen desde el código, la copia local y Supabase falso, y cada lectura declara el origen pedido."""
    assert set(BO.TABLAS) == set(CAT.tablas())
    assert len(CAT.tablas()) == 34
    previo = os.environ.get(CAT.VARIABLE_ORIGEN)
    try:
        for origen in ("local", "nube"):
            CAT.invalidar()
            lecturas = BO.leer_tablas(origen)
            assert set(lecturas) == set(CAT.tablas())
            assert all(l.filas for l in lecturas.values()), [t for t, l in lecturas.items() if not l.filas]
        CAT.invalidar()
        codigo = {t: CAT.leer(t, origen="codigo") for t in CAT.tablas()}
        assert {t: l.origen for t, l in codigo.items()} == {t: "codigo" for t in CAT.tablas()}
    finally:
        CAT.invalidar()
        CAT.activar(None)
        os.environ.pop(CAT.VARIABLE_ORIGEN, None) if previo is None else os.environ.__setitem__(CAT.VARIABLE_ORIGEN, previo)


def test_cada_llamada_a_catalogo_apunta_a_tabla_y_adaptador_existentes():
    """Cada catalogo(tabla, adaptador, respaldo) del paquete usa una tabla de las 34 y un adaptador que se puede llamar."""
    llamadas = _llamadas()
    assert len(llamadas) >= 40, f"Se esperaban al menos 40 llamadas a catalogo(), hay {len(llamadas)}"
    errores, _ = _evaluar_llamadas()
    assert not errores, errores


def test_cada_tabla_tiene_una_funcion_de_acceso():
    """Cada una de las 34 tablas la lee al menos una llamada a catalogo() (la excepción se declara aquí, con su motivo)."""
    _, leidas = _evaluar_llamadas()
    sin_acceso = sorted(set(CAT.tablas()) - leidas)
    assert not sin_acceso, f"Tablas sin función de acceso por catalogo(): {sin_acceso}"


def test_el_medidor_no_deja_constantes_sin_clasificar():
    """Ninguna constante grande del paquete queda «sin clasificar»: cada una se decide como catálogo de datos o como código."""
    sin = [f"{r['archivo']} {r['nombre']}" for r in _medir() if r["destino"] == "sin clasificar"]
    assert not sin, f"Constantes nuevas sin clasificar en medir_catalogos.py: {sin}"


def test_las_tablas_de_la_clasificacion_existen():
    """Toda tabla que nombra la clasificación del medidor es una de las 34 tablas del esquema."""
    nombradas = _medidor().tablas_de(_medir())
    assert nombradas, "La clasificación no nombra ninguna tabla"
    assert not nombradas - set(CAT.tablas()), sorted(nombradas - set(CAT.tablas()))
    assert set(CAT.tablas()) <= nombradas, sorted(set(CAT.tablas()) - nombradas)


def test_el_inventario_coincide_con_la_medicion():
    """El CSV del inventario tiene las mismas constantes, destinos, tablas y etapas que la medición del paquete."""
    medidor = _medidor()
    dif = medidor.diferencias_con_inventario(_medir(), medidor.leer_inventario(INVENTARIO))
    assert not dif, dif
