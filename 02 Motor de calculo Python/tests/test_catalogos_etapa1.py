# Título: Pruebas de la etapa 1 de los catálogos: normas, símbolos, taxonomía, lazos típicos, fuentes y citas en los tres orígenes
"""Pruebas de la etapa 1 de la migración de catálogos (normas, símbolos, taxonomía, lazos típicos, fuentes y citas).

Los módulos de la etapa leen sus tablas por pat_sim/datos/catalogos.py. Con el origen codigo entregan las constantes del código; con
local, la copia SQLite; con nube, Supabase falso (el servidor de test_catalogos_lectura.py, que usa APIErrorFalso de nube_falsa.py).
En los tres orígenes se comprueba contra tests/referencia/catalogos_etapa1.json, generado con el código de antes de la etapa:
- el SVG de cada símbolo ISO 10628 y de cada elemento ISA-5.1 es igual como texto;
- los mensajes y las pistas del validador, los textos de instrumentación, la taxonomía y las citas son iguales;
- la estructura que entrega cada módulo es idéntica a su constante, con el mismo tipo de Python en cada valor y el mismo orden.
También se prueba que una edición del docente llega al programa, que una fila que falta no lo detiene y que importar los módulos no
lee ningún catálogo.
"""
from __future__ import annotations

import ast
import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import catalogos_etapa1_generador as GEN
from catalogos_inversas import estricto
from test_catalogos_lectura import _servidor
from pat_sim.catalogos import plantas_agar as PA, plantas_genericas as PG, plantas_tomate as PT, taxonomia as TX
from pat_sim.datos import catalogos as CAT, catalogos_adaptadores_etapa1 as AD, catalogos_carga as CC, fuentes_indice as FI
from pat_sim.motor import calculadoras as CAL, instrumentacion as IN, validador as VA
from pat_sim.simbolos import iso10628 as ISO, isa51 as ISA

TABLAS = ("cat_fuente", "cat_cita", "cat_grupo_funcion", "cat_funcion_proceso", "cat_iso_categoria", "cat_norma_letra", "cat_simbolo",
          "cat_isa_senal", "cat_isa_pista", "cat_lazo_tipico", "cat_lazo_miembro")
ORIGENES = ("codigo", "local", "nube")
RAIZ = Path(__file__).resolve().parents[1]

ACCESORES = [
    ("iso.letras_equipo", ISO.letras_equipo, ISO.LETRAS_EQUIPO), ("iso.letras_valvula", ISO.letras_valvula, ISO.LETRAS_VALVULA),
    ("iso.categorias", ISO.categorias, ISO.CATEGORIAS), ("iso.simbolos", ISO.simbolos, ISO.SIMBOLOS),
    ("isa.primera_letra", ISA.primera_letra, ISA.PRIMERA_LETRA), ("isa.letras_sucesivas", ISA.letras_sucesivas, ISA.LETRAS_SUCESIVAS),
    ("isa.modificadores", ISA.modificadores, ISA.MODIFICADORES), ("isa.senales", ISA.senales, ISA.SENALES),
    ("isa.elementos", ISA.elementos, ISA.ELEMENTOS), ("isa.simbolos_isa51", ISA.simbolos_isa51, ISA.SIMBOLOS_ISA51),
    ("isa.simbolos_isa54", ISA.simbolos_isa54, ISA.SIMBOLOS_ISA54), ("isa.nombre_simbolo", ISA.nombre_simbolo, ISA.NOMBRE_SIMBOLO),
    ("tx.grupos", TX.grupos, TX.GRUPOS), ("tx.nombres", TX.nombres, TX.NOMBRES), ("tx.funcion_simbolo", TX.funcion_simbolo, TX.FUNCION_SIMBOLO),
    ("tx.funcion_familia", TX.funcion_familia, TX.FUNCION_FAMILIA), ("tx.fuente", TX.fuente, TX.FUENTE),
    ("in.tipicos", IN.tipicos, IN.TIPICOS), ("in.nombre_tipico", IN.nombre_tipico, IN.NOMBRE_TIPICO),
    ("va.isa_general", VA.isa_general, VA.ISA_GENERAL), ("pt.citas", PT.citas, PT.FUENTES), ("pa.citas", PA.citas, PA.FUENTES),
    ("pg.referencias", PG.referencias, PG.REFERENCIAS), ("cal.fuentes", CAL.fuentes, CAL.FUENTES), ("fi.extras", FI.extras, FI.EXTRAS),
]
UNIDAS = ("citas", "referencias", "fuentes", "isa_general", "grupos", "nombres", "tipicos", "nombre_tipico", "extras", "fuente")


def _filas_de(tablas, editar) -> dict:
    """Filas de cada tabla generadas desde el código y, si se da, cambiadas por editar(tabla, filas)."""
    filas = {t: CC.filas(t) for t in tablas}
    return filas if editar is None else {t: editar(t, f) for t, f in filas.items()}


def _leer_desde(origen: str, tmp_path: Path, filas: dict, invertir: bool) -> dict:
    """Lee las tablas desde la copia SQLite (filas en orden inverso, como llegan de una base ordenada por clave) o desde Supabase falso."""
    bd = str(tmp_path / f"espejo_{origen}.db")
    if origen == "local":
        for t, f in filas.items():
            CAT.escribir_espejo(bd, t, list(reversed(f)) if invertir else f, 1)
        return {t: CAT.leer(t, bd=bd, origen="local") for t in filas}
    servidor = _servidor(*filas)
    for t, f in filas.items():
        servidor.datos[t] = [dict(g, actualizado="2026-11-27T12:00:00+00:00", actualizado_por=None) for g in f]
    return CAT.sincronizar(servidor.cliente(), bd=bd, tablas=list(filas))


@contextlib.contextmanager
def en_origen(origen: str, tmp_path: Path, tablas=TABLAS, invertir: bool = True, editar=None):
    """Deja los catálogos de la etapa 1 leídos desde el origen y fija PAT_SIM_CATALOGOS; al salir limpia la caché y el entorno.
    editar(tabla, filas) cambia las filas de una tabla antes de cargarla."""
    previo = os.environ.get(CAT.VARIABLE_ORIGEN)
    CAT.invalidar()
    CAT.activar(None)
    try:
        os.environ[CAT.VARIABLE_ORIGEN] = origen
        if origen != "codigo":
            lecturas = _leer_desde(origen, tmp_path, _filas_de(tablas, editar), invertir)
            assert {t: l.origen for t, l in lecturas.items()} == {t: origen for t in lecturas}, [l.aviso for l in lecturas.values() if l.aviso]
        yield
    finally:
        os.environ.pop(CAT.VARIABLE_ORIGEN, None) if previo is None else os.environ.__setitem__(CAT.VARIABLE_ORIGEN, previo)
        CAT.invalidar()
        CAT.activar(None)


def mismo_orden(a, b, ruta: str) -> None:
    """Falla si dos diccionarios tienen las mismas claves en distinto orden."""
    if isinstance(a, dict) and isinstance(b, dict):
        assert list(a) == list(b), f"{ruta}: orden de claves {list(a)[:6]} frente a {list(b)[:6]}"


@pytest.mark.parametrize("origen", ORIGENES)
def test_svg_mensajes_y_textos_iguales_a_la_referencia(origen, tmp_path):
    """El SVG de cada símbolo, los mensajes y pistas del validador, los textos de instrumentación, la taxonomía, las citas y el CSV de
    fuentes son iguales a los generados con el código de antes de la etapa, en cada origen."""
    with en_origen(origen, tmp_path):
        malas = GEN.diferencias(GEN.generar(), GEN.referencia())
    assert not malas, "\n".join(malas)


@pytest.mark.parametrize("origen", ORIGENES)
def test_estructura_adaptada_identica_a_la_constante(origen, tmp_path):
    """Cada función de acceso entrega la constante del código: mismos valores, mismo tipo de Python en cada valor y mismo orden."""
    with en_origen(origen, tmp_path):
        for nombre, f, constante in ACCESORES:
            valor = f()
            estricto(valor, constante, nombre)
            mismo_orden(valor, constante, nombre)
            if isinstance(constante, dict):
                for k in constante:
                    estricto(valor[k], constante[k], f"{nombre}[{k!r}]")


@pytest.mark.parametrize("origen", ORIGENES)
def test_cada_origen_entrega_lo_suyo(origen, tmp_path):
    """Con codigo las funciones devuelven la misma constante; con local y nube, una estructura armada desde las filas leídas."""
    with en_origen(origen, tmp_path):
        estado = CAT.estado()
        if origen == "codigo":
            assert ISO.simbolos() is ISO.SIMBOLOS and ISA.elementos() is ISA.ELEMENTOS and ISA.senales() is ISA.SENALES
            assert estado == {}
            return
        assert {t: estado[t]["origen"] for t in TABLAS} == {t: origen for t in TABLAS}
        for nombre, f, constante in ACCESORES:
            if not nombre.endswith(UNIDAS) and isinstance(constante, (dict, list, set)):
                assert f() is not constante, nombre
        assert ISO.simbolos() is ISO.simbolos()


def test_importar_los_modulos_no_lee_catalogos():
    """Importar los módulos de la etapa en un proceso nuevo no lee ningún catálogo ni abre la red: la caché queda vacía."""
    codigo = ("import sys\nfrom pat_sim.datos import catalogos as CAT\n"
              "import pat_sim.simbolos.iso10628, pat_sim.simbolos.isa51, pat_sim.catalogos.taxonomia, pat_sim.motor.instrumentacion\n"
              "import pat_sim.motor.validador, pat_sim.motor.calculadoras, pat_sim.catalogos.plantas_tomate, pat_sim.catalogos.plantas_agar\n"
              "import pat_sim.catalogos.plantas_genericas, pat_sim.datos.fuentes_indice\n"
              "assert CAT.estado() == {} and not CAT._CACHE and not CAT._ULTIMA, CAT.estado()\n"
              "assert not [m for m in sys.modules if m.split('.')[0] in ('supabase', 'httpx', 'requests')], 'importó un cliente de red'\n"
              "print('ok')")
    entorno = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    entorno.pop(CAT.VARIABLE_ORIGEN, None)
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=entorno, cwd=str(RAIZ), timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]


def _edicion_simbolos(tabla: str, f: dict) -> dict:
    """Cambio del docente en un símbolo ISO 10628 (bomba) y en una letra, una señal y una pista de ISA-5.1."""
    if tabla == "cat_simbolo" and f["norma"] == "ISO 10628" and f["codigo"] == "bomba":
        return dict(f, svg='<circle cx="30" cy="30" r="5"/>', nombre="Bomba editada")
    if tabla == "cat_isa_pista" and f["numero"] == 1:
        return dict(f, texto="Pista editada por el docente.")
    if tabla == "cat_isa_senal" and f["codigo"] == "electrica":
        return dict(f, nombre="Señal eléctrica editada")
    if tabla == "cat_norma_letra" and (f["norma"], f["letra"]) == ("ISA-5.1 primera letra", "T"):
        return dict(f, significado="Temperatura editada")
    return f


def _edicion_resto(tabla: str, f: dict) -> dict:
    """Cambio del docente en un lazo típico, un grupo de función y una cita de las plantas de tomate."""
    if tabla == "cat_lazo_tipico" and f["variable"] == "nivel":
        return dict(f, nombre="altura")
    if tabla == "cat_grupo_funcion" and f["id"] == "secado":
        return dict(f, nombre="Secado editado")
    if tabla == "cat_cita" and (f["ambito"], f["clave"]) == ("plantas_tomate", "tvr"):
        return dict(f, texto="Cita editada.")
    return f


def _edicion_docente(tabla: str, filas: list) -> list:
    """Filas de una tabla con los cambios del docente y, en cat_simbolo, un símbolo ISO 10628 nuevo al final."""
    salida = [_edicion_resto(tabla, _edicion_simbolos(tabla, f)) for f in filas]
    if tabla == "cat_simbolo":
        salida.append(dict(filas[0], norma="ISO 10628", codigo="zz_nuevo", nombre="Símbolo nuevo", iso_categoria=20, letra="A", svg="<g/>",
                           parametros={}, grupo_funcion=None, familia_layout=None))
    return salida


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_simbolos_pistas_y_letras_llega_al_programa(origen, tmp_path):
    """Un cambio en los símbolos, las letras, las señales y las pistas llega al dibujo, al validador y a la interpretación de letras."""
    with en_origen(origen, tmp_path, editar=_edicion_docente):
        assert ISO.simbolos()["bomba"][0] == "Bomba editada" and '<circle cx="30" cy="30" r="5"/>' in ISO.svg("bomba")
        assert list(ISO.simbolos())[-1] == "zz_nuevo" and list(ISO.simbolos())[:-1] == list(ISO.SIMBOLOS)
        assert ISO.svg("zz_nuevo").endswith("<g/></g>") and "Símbolo nuevo" in ISO.svg("zz_nuevo")
        assert VA.isa_general()[1] == "Pista editada por el docente." and VA.isa_general()[2] == VA.ISA_GENERAL[2]
        assert ISA.senales()["electrica"][0] == "Señal eléctrica editada" and ISA.senales()["electrica"][1:] == ISA.SENALES["electrica"][1:]
        assert ISA.primera_letra()["T"] == "Temperatura editada" and ISA.interpretar("TI")["variable"] == "Temperatura editada"


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_lazos_grupos_y_citas_llega_al_programa(origen, tmp_path):
    """Un cambio en un lazo típico, un grupo de función y una cita llega a los lazos, a la taxonomía y a las fuentes de las plantas."""
    from pat_sim.escenarios import agrozzi
    with en_origen(origen, tmp_path, editar=_edicion_docente):
        assert IN.nombre_tipico()["nivel"] == "altura" and IN.tipicos()["nivel"]["miembros"] == IN.TIPICOS["nivel"]["miembros"]
        assert TX.nombres()["secado"] == "Secado editado" and TX.nombres()["lavado"] == TX.NOMBRES["lavado"]
        assert PT.citas()["tvr"] == "Cita editada." and PT.fuentes("agrozzi")["evaporador"] == "Cita editada."
        assert "control de altura en W1" in IN.agregar_lazo(agrozzi.crear(), "nivel", "W1")["mensaje"]


def test_cifras_de_agrozzi_no_cambian_con_los_catalogos_leidos(tmp_path):
    """Con los catálogos de la etapa 1 leídos de la nube, las tres cifras de referencia de la planta basada en Agrozzi son las mismas
    que en tests/referencia/results.json (tolerancia relativa 1e-6, como test_agrozzi.py) y las mismas que con el código."""
    from pat_sim.escenarios import agrozzi
    ref = json.loads((Path(__file__).parent / "referencia" / "results.json").read_text(encoding="utf-8"))
    with en_origen("nube", tmp_path):
        r = agrozzi.resumen(agrozzi.crear())
    for clave, esperado in (("cascada", ref["casc"]), ("pinch", ref["pinch"][0]), ("Qhb", ref["base"]["Qhb"])):
        assert r[clave] == pytest.approx(esperado, rel=1e-6, abs=1e-6), clave
    assert r == agrozzi.resumen(agrozzi.crear())


def _edicion_con_faltas(tabla: str, filas: list) -> list:
    """Filas sin un símbolo ISO 10628 que el dibujo necesita, con un elemento ISA sin parámetros, sin las citas de agar y sin una pista."""
    if tabla == "cat_simbolo":
        filas = [f for f in filas if not (f["norma"] == "ISO 10628" and f["codigo"] in ("equipo_general", "tolva"))]
        filas = [dict(f, parametros={}) if f["norma"] == "ISA-5.1" and f["codigo"] == "transmisor" else f for f in filas]
    if tabla == "cat_cita":
        filas = [f for f in filas if f["ambito"] != "plantas_agar"]
    if tabla == "cat_isa_pista":
        filas = [f for f in filas if f["numero"] != 7]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_fila_que_falta_o_incompleta_no_detiene_el_programa(origen, tmp_path):
    """Si el catálogo no trae una fila o trae una incompleta, el programa usa el dibujo, el texto o la estructura del código."""
    with en_origen(origen, tmp_path, editar=_edicion_con_faltas):
        assert ISO.svg("tolva") == ISO.svg("equipo_general") and ISO.svg("no_existe") == ISO.svg("equipo_general")
        assert ISA.elementos() is ISA.ELEMENTOS
        assert "El adaptador de cat_simbolo falló" in CAT.estado()["cat_simbolo"]["aviso"]
        assert PA.citas() == PA.FUENTES and PA.fuentes_modelo("base") == FUENTES_AGAR_BASE
        assert VA.isa_general()[7] == VA.ISA_GENERAL[7]


FUENTES_AGAR_BASE = {k: PA.FUENTES[PA._FUENTE_DE[(k, PA.modelo("base")[k])]] for k in PA._BASE_P}


def test_en_orden_deja_primero_las_claves_del_codigo():
    """en_orden conserva el orden de la referencia, agrega las claves nuevas al final por su texto y ignora las que ya no están."""
    assert list(AD.en_orden({"c": 1, "z": 2, "a": 3, "b": 4}, ["b", "x", "a"])) == ["b", "a", "c", "z"]
    assert list(AD.en_orden({}, ["a"])) == []
    assert list(AD.en_orden({3: "x", 1: "y"}, [])) == [1, 3]


def test_adaptadores_tienen_nombre_propio():
    """catalogos.catalogo guarda en su caché por tabla, versión, origen y nombre del adaptador: dos adaptadores de una misma tabla no
    pueden llamarse igual."""
    nombres = [f.__qualname__ for n, f in vars(AD).items() if callable(f) and getattr(f, "__module__", "") == AD.__name__ and not n.startswith("_")]
    assert len(nombres) == len(set(nombres)) and len(nombres) >= 18


def test_referencia_cubre_todos_los_simbolos():
    """La referencia guardada trae el SVG de los 76 símbolos ISO 10628 y de los 37 elementos ISA-5.1 e ISA-5.4."""
    ref = GEN.referencia()
    assert len(ref["iso"]["simbolos"]) == 76 + 1 and len(ref["isa"]["elementos"]) == 37
    assert set(ref["iso"]["claves"]) == set(ISO.SIMBOLOS) and set(ref["isa"]["claves"]) == set(ISA.ELEMENTOS)


def test_adaptadores_reciben_las_filas_del_codigo():
    """Los adaptadores aplicados a las filas generadas desde el código devuelven la constante, sin pasar por ningún origen."""
    F = {t: CC.filas(t) for t in TABLAS}
    estricto(AD.simbolos_iso(F["cat_simbolo"]), ISO.SIMBOLOS)
    estricto(AD.elementos_isa(F["cat_simbolo"]), ISA.ELEMENTOS)
    estricto(AD.senales_isa(F["cat_isa_senal"]), ISA.SENALES)
    estricto(AD.pistas_isa(F["cat_isa_pista"]), VA.ISA_GENERAL)
    estricto(AD.categorias_iso(F["cat_iso_categoria"]), ISO.CATEGORIAS)
    estricto(AD.citas_calculadoras(F["cat_cita"]), CAL.FUENTES)
    estricto(AD.extras_de_fuentes(F["cat_fuente"]), FI.EXTRAS)
    estricto(AD.funciones_por_grupo(F["cat_funcion_proceso"]), {g: f for g, _n, f in TX.GRUPOS if f})


def _funciones_largas(arbol) -> list[str]:
    """Nombres de las funciones de 30 líneas o más en un árbol de sintaxis."""
    return [n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno + 1 >= 30]


@pytest.mark.parametrize("relativa", ["pat_sim/datos/catalogos_adaptadores_etapa1.py", "tests/catalogos_etapa1_generador.py",
                                      "tests/test_catalogos_etapa1.py", "tests/banco_con_origen.py"])
def test_reglas_del_codigo(relativa):
    """Sintaxis de Python 3.10, título en la primera línea, sin comentarios internos, funciones de menos de 30 líneas y una descripción
    en cada función."""
    texto = (RAIZ / relativa).read_text(encoding="utf-8")
    arbol = ast.parse(texto, feature_version=(3, 10))
    assert texto.startswith("# Título: ")
    assert not [l for l in texto.splitlines()[1:] if l.lstrip().startswith("#")]
    assert _funciones_largas(arbol) == []
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef))

