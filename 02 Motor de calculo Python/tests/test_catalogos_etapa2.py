# Título: Pruebas de la etapa 2 de los catálogos: equipos, tamaños comerciales, referencias de mercado, costeo e internación en los tres orígenes
"""Pruebas de la etapa 2 de la migración de catálogos (equipos, tamaños comerciales, referencias de mercado, costeo e internación).

Los módulos de la etapa leen sus tablas por pat_sim/datos/catalogos.py. Con el origen codigo entregan las constantes del código; con
local, la copia SQLite; con nube, Supabase falso (el servidor de test_catalogos_lectura.py). En los tres orígenes se comprueba
contra tests/referencia/catalogos_etapa2.json, generado con el código de antes de la etapa:
- el costo de los cuatro rubros con los cinco métodos de costeo, la internación, la inversión, el VAN y la TIR son iguales;
- el catálogo comercial, la selección de equipos, el ajuste de Williams con equipos reales y la hoja de economía son iguales;
- la estructura que entrega cada módulo es idéntica a su constante, con el mismo tipo de Python en cada valor y el mismo orden.
También se prueba que una edición del docente llega al programa, que una fila que falta no lo detiene y que importar los módulos no
lee ningún catálogo.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import catalogos_etapa2_generador as GEN
from catalogos_inversas import estricto
from test_catalogos_etapa1 import en_origen, mismo_orden
from pat_sim.datos import catalogos as CAT, catalogos_adaptadores_etapa2 as AD, catalogos_carga as CC
from pat_sim.datos import mantenedor as M, referencia_equipos as RE, referencia_equipos_datos as RD
from pat_sim.datos.bd import BaseDatos
from pat_sim.motor import costeo as CO, factores_costo as FC, internacion as IN, libro_planta as LP

TABLAS = ("cat_costo_referencia", "cat_equipo", "cat_equipo_referencia", "cat_tamano_comercial", "cat_diametro_nominal", "cat_factor_costo",
          "cat_internacion_pais", "cat_parametro_global")
ORIGENES = ("codigo", "local", "nube")
RAIZ = Path(__file__).resolve().parents[1]

ACCESORES = [
    ("co.referencias", CO.referencias, CO.REFERENCIAS), ("co.linea", CO.linea, CO._LINEA), ("co.diametros", CO.diametros, CO.DN_PULG),
    ("fc.lang", FC.lang, FC.LANG), ("fc.hand", FC.hand, FC.HAND), ("fc.desglose_ptw", FC.desglose_ptw, FC.DESGLOSE_PTW),
    ("fc.turton_bm", FC.turton_bm, FC.TURTON_BM), ("fc.om", FC.om, FC.OM), ("fc.metodos", FC.metodos, FC.METODOS),
    ("fc.familias", FC.familias, FC.FAMILIAS), ("in.paises", IN.paises, IN.PAISES), ("in.parametros_base", IN.parametros_base, IN.PARAMETROS),
    ("in.clases", IN.clases, IN.CLASES), ("lp.parametros_economia", LP.parametros_economia, LP.ECONOMIA),
    ("m.tamanos_comerciales", M.tamanos_comerciales, M.TAMANOS_COMERCIALES),
    ("m.modelos_comerciales", M.modelos_comerciales, M.semilla_catalogo_comercial()),
    ("m.parametros_semilla", M.parametros_semilla, M.semilla_parametros()),
    ("rd.unidad_tipo", RD.unidad_tipo, RD.UNIDAD_TIPO), ("rd.nombre_tipo", RD.nombre_tipo, RD.NOMBRE_TIPO),
    ("rd.clave_costeo", RD.clave_costeo, RD.CLAVE_COSTEO), ("rd.filas", RD.filas, RD.FILAS), ("re.filas_semilla", RE.filas_semilla, RE._filas_semilla()),
]
UNIDAS = ("linea", "familias", "turton_bm", "metodos", "parametros_base", "clases", "lang", "hand", "om", "desglose_ptw")


@pytest.mark.parametrize("origen", ORIGENES)
def test_resultados_iguales_a_la_referencia(origen, tmp_path):
    """El costo de los cuatro rubros con los cinco métodos, la internación, el VAN, el catálogo comercial, la selección de equipos y el
    ajuste de Williams son iguales a los generados con el código de antes de la etapa, en cada origen."""
    with en_origen(origen, tmp_path, TABLAS):
        malas = GEN.diferencias(GEN.generar(), GEN.referencia())
    assert not malas, "\n".join(malas)


@pytest.mark.parametrize("origen", ORIGENES)
def test_estructura_adaptada_identica_a_la_constante(origen, tmp_path):
    """Cada función de acceso entrega la constante del código: mismos valores, mismo tipo de Python en cada valor y mismo orden."""
    with en_origen(origen, tmp_path, TABLAS):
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
    with en_origen(origen, tmp_path, TABLAS):
        estado = CAT.estado()
        if origen == "codigo":
            assert CO.referencias() is CO.REFERENCIAS and CO.linea() is CO._LINEA and FC.lang() is FC.LANG and IN.paises() is IN.PAISES
            assert estado == {}
            return
        assert {t: estado[t]["origen"] for t in TABLAS} == {t: origen for t in TABLAS}
        for nombre, f, constante in ACCESORES:
            if not nombre.endswith(UNIDAS) and isinstance(constante, (dict, list, set)):
                assert f() is not constante, nombre
        assert CO.referencias() is CO.referencias() and CO.linea() is CO.linea() and FC.familias() is FC.familias()


def test_importar_los_modulos_no_lee_catalogos():
    """Importar los módulos de la etapa en un proceso nuevo no lee ningún catálogo ni abre la red: la caché queda vacía."""
    codigo = ("import sys\nfrom pat_sim.datos import catalogos as CAT\n"
              "import pat_sim.motor.costeo, pat_sim.motor.factores_costo, pat_sim.motor.internacion, pat_sim.motor.libro_planta\n"
              "import pat_sim.datos.mantenedor, pat_sim.datos.referencia_equipos, pat_sim.datos.referencia_equipos_datos\n"
              "import pat_sim.motor.seleccion, pat_sim.motor.fichas\n"
              "assert CAT.estado() == {} and not CAT._CACHE and not CAT._ULTIMA, CAT.estado()\n"
              "assert not [m for m in sys.modules if m.split('.')[0] in ('supabase', 'httpx', 'requests')], 'importó un cliente de red'\n"
              "print('ok')")
    entorno = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    entorno.pop(CAT.VARIABLE_ORIGEN, None)
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=entorno, cwd=str(RAIZ), timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]


def _cambio(tabla: str, f: dict) -> dict:
    """Cambio del docente en una fila de costeo, diámetro, factor, país, equipo o parámetro (None si la fila no se toca)."""
    if tabla == "cat_costo_referencia" and f["clave"] == "bomba_centrifuga":
        return dict(f, costo_ref_usd=9000.0, fuente="Fuente editada")
    if tabla == "cat_factor_costo" and (f["metodo"], f["clave"], f["atributo"]) == ("lang", "original", "solidos"):
        return dict(f, valor_num=3.5)
    if tabla == "cat_factor_costo" and (f["metodo"], f["clave"], f["atributo"]) == ("om", "mantencion", "valor"):
        return dict(f, valor_num=7.0)
    if tabla == "cat_internacion_pais" and f["pais"] == "Brasil":
        return dict(f, region_flete="china")
    if tabla == "cat_parametro_global" and f["clave"] == "arancel":
        return dict(f, valor_num=0.08)
    if tabla == "cat_parametro_global" and f["clave"] == "dolar":
        return dict(f, valor_num=1000.0)
    if tabla == "cat_equipo" and f["tipo"] == "bomba_calor":
        return dict(f, familia_hand="bomba")
    if tabla == "cat_equipo" and f["tipo"] == "trituradora":
        return dict(f, unidad_capacidad="kg/h", nombre_referencia="Trituradora editada")
    if tabla == "cat_equipo_referencia" and f["id"] == 1:
        return dict(f, precio_usd=123.45)
    return f


def _edicion_docente(tabla: str, filas: list) -> list:
    """Filas de una tabla con los cambios del docente, un diámetro nominal nuevo y un tamaño comercial nuevo al final."""
    salida = [_cambio(tabla, f) for f in filas]
    if tabla == "cat_diametro_nominal":
        salida.append(dict(filas[0], dn_mm=700, pulgadas="28"))
    if tabla == "cat_tamano_comercial":
        base = next(f for f in filas if f["tipo"] == "trituradora")
        salida.append(dict(base, modelo="Trituradora 250 t/h", capacidad=250.0))
    return salida


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_costeo_e_internacion_llega_al_programa(origen, tmp_path):
    """Un cambio en la referencia de una bomba, los factores de Lang y de operación, un país, el arancel y los diámetros llega al
    costeo, a la internación y a la inversión."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        r = CO.precio_bibliografia("bomba_centrifuga", 7.5)
        assert r["precio_usd"] == 9000.0 and r["fuente"] == "Fuente editada" and CO.referencias()["bomba_centrifuga"]["S"] == 7.5
        assert CO.referencias()["caneria"]["por_metro"] is True and CO.referencias()["caldera_gas"]["cepci"] == CO.CEPCI_ENE_2010
        assert FC.lang()["original"]["solidos"] == 3.5 and FC.lang()["original"]["mixta"] == FC.LANG["original"]["mixta"]
        assert FC.operacion_fija(1000.0)["filas"][0]["pct"] == 7.0 and FC.operacion_fija(1000.0)["mantencion"] == 70.0
        assert IN.paises()["Brasil"][1] == "china" and IN.flete_tabla("Brasil", "40'", IN.parametros()) == IN.parametros()["flete_china_40"]
        assert IN.parametros()["arancel"] == 0.08 and IN.tasa_arancel("Otro país sin tratado", True, False, IN.parametros())[0] == 0.08
        assert CO.diametro_nominal(650) == 700 and CO.pulgadas(700) == "28" and CO.diametro_nominal(60) == 65


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_equipos_tamanos_y_parametros_llega_al_programa(origen, tmp_path):
    """Un cambio en un tipo de equipo, un tamaño comercial nuevo, un equipo real y el dólar llega a las funciones de acceso, al catálogo
    comercial de la base y a la hoja de economía del libro de Excel."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        assert FC.familia("bomba_calor")["hand"] == "bomba" and FC.familia("hot_break")["hand"] == FC.FAMILIAS["hot_break"][0]
        assert RD.unidad_tipo()["trituradora"] == "kg/h" and RD.nombre_tipo()["trituradora"] == "Trituradora editada"
        assert M.tamanos_comerciales()["trituradora"] == (50, 100, 150, 200, 250, 300) and type(M.tamanos_comerciales()["trituradora"][4]) is int
        assert M.modelos_comerciales()[-1]["modelo"] == "Trituradora 250 t/h" and M.modelos_comerciales()[:-1] == M.semilla_catalogo_comercial()
        assert LP.economia_base()["dolar"] == 1000.0 and LP.economia_base()["tasa"] == 0.10
        assert [p["valor"] for p in M.parametros_semilla() if p["clave"] == "dolar"] == [1000.0]
        assert RE.filas_semilla()[0]["precio_usd"] == 123.45 and RE.filas_semilla()[1:] == RE._filas_semilla()[1:]
        bd = BaseDatos(tmp_path / "m.db")
        M.sembrar(bd, desafios=False)
        assert any(f["modelo"] == "Trituradora 250 t/h" for f in M.catalogo_comercial(bd, "trituradora"))
        RE.sembrar(bd)
        assert 123.45 in [f["precio_usd"] for t in RE.tipos(bd) for f in RE.referencias(t, bd)]


def _edicion_con_faltas(tabla: str, filas: list) -> list:
    """Filas sin las referencias de cable y genérica, sin una línea de costeo, con un país sin región y un factor de Hand incompleto."""
    if tabla == "cat_costo_referencia":
        filas = [f for f in filas if f["clave"] not in ("cable_electrico", "generico")]
    if tabla == "cat_equipo":
        filas = [dict(f, variable_costo="") if f["tipo"] == "trituradora" else f for f in filas]
    if tabla == "cat_factor_costo":
        filas = [f for f in filas if not (f["metodo"] == "hand" and f["clave"] == "bomba" and f["atributo"] == "factor")]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_fila_que_falta_o_incompleta_no_detiene_el_programa(origen, tmp_path):
    """Si el catálogo no trae una referencia que el código usa por su nombre, el programa usa la del código; si quita una línea de
    costeo, el equipo se costea como genérico; si trae una fila incompleta, usa la estructura del código y deja el aviso."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_con_faltas):
        assert CO.referencias()["cable_electrico"] == CO.REFERENCIAS["cable_electrico"] and CO.referencia("no_existe")["nombre"] == "Equipo genérico"
        assert "trituradora" not in CO.linea() and set(CO.linea()) == set(CO._LINEA) - {"trituradora"}
        assert FC.hand() is FC.HAND and "El adaptador de cat_factor_costo falló" in CAT.estado()["cat_factor_costo"]["aviso"]
        assert FC.lang() == FC.LANG and FC.om() == FC.OM


def _con_correlacion_mala(tabla: str, filas: list) -> list:
    """Filas de cat_costo_referencia con una correlación que no existe en motor/costeo.py."""
    if tabla == "cat_costo_referencia":
        return [dict(f, correlacion="no_existe") if f["clave"] == "caldera_gas" else f for f in filas]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_correlacion_inexistente_deja_las_referencias_del_codigo(origen, tmp_path):
    """Una función de correlación que el código no tiene no se ejecuta: las referencias son las del código y queda el aviso."""
    with en_origen(origen, tmp_path, TABLAS, editar=_con_correlacion_mala):
        assert CO.referencias() is CO.REFERENCIAS and CO.linea() == CO._LINEA
        assert "no existe en motor/costeo.py" in CAT.estado()["cat_costo_referencia"]["aviso"]


def test_cifras_de_agrozzi_no_cambian_con_los_catalogos_leidos(tmp_path):
    """Con los catálogos de la etapa 2 leídos de la nube, las tres cifras de referencia de la planta basada en Agrozzi son las mismas
    que en tests/referencia/results.json (tolerancia relativa 1e-6, como test_agrozzi.py) y la inversión es la misma que con el código."""
    from pat_sim.escenarios import agrozzi
    ref = json.loads((Path(__file__).parent / "referencia" / "results.json").read_text(encoding="utf-8"))
    with en_origen("nube", tmp_path, TABLAS):
        r = agrozzi.resumen(agrozzi.crear())
        inversion = CO.costear(agrozzi.crear().resolver())["totales"]
    for clave, esperado in (("cascada", ref["casc"]), ("pinch", ref["pinch"][0]), ("Qhb", ref["base"]["Qhb"])):
        assert r[clave] == pytest.approx(esperado, rel=1e-6, abs=1e-6), clave
    assert inversion == CO.costear(agrozzi.crear().resolver())["totales"]


def test_adaptadores_reciben_las_filas_del_codigo():
    """Los adaptadores aplicados a las filas generadas desde el código devuelven la constante, sin pasar por ningún origen."""
    F = {t: CC.filas(t) for t in TABLAS}
    estricto(AD.referencias_costeo(F["cat_costo_referencia"]), CO.REFERENCIAS)
    estricto(AD.unir_linea(AD.lineas_de_equipo(F["cat_equipo"]), AD.referencias_costeo(F["cat_costo_referencia"])), CO._LINEA)
    estricto(AD.diametros_nominales(F["cat_diametro_nominal"]), CO.DN_PULG)
    estricto(AD.familias_costo(F["cat_equipo"]), FC.FAMILIAS)
    estricto(AD.factores_turton(F["cat_factor_costo"]), FC.TURTON_BM)
    estricto(AD.paises_internacion(F["cat_internacion_pais"]), IN.PAISES)
    estricto(AD.economia_libro(F["cat_parametro_global"]), LP.ECONOMIA)
    estricto(AD.datos_referencia(F["cat_equipo_referencia"]), RD.FILAS)


def test_adaptadores_tienen_nombre_propio():
    """catalogos.catalogo guarda en su caché por tabla, versión, origen y nombre del adaptador: dos adaptadores de una misma tabla no
    pueden llamarse igual."""
    nombres = [f.__qualname__ for n, f in vars(AD).items() if callable(f) and getattr(f, "__module__", "") == AD.__name__ and not n.startswith("_")]
    assert len(nombres) == len(set(nombres)) and len(nombres) >= 20


def test_referencia_cubre_los_cuatro_rubros_y_los_cinco_metodos():
    """La referencia guardada trae el costeo de los cuatro rubros con los cinco métodos de costeo y los países de internación."""
    ref = GEN.referencia()
    assert set(ref["costeo"]) == {"agrozzi", "pellet", "chip", "lena"}
    assert {k.split("|")[0] for k in ref["costeo"]["agrozzi"] if "|" in k} >= set(FC.METODOS)
    assert len(ref["internacion"]["aranceles"]) == len(IN.PAISES) * 4 and ref["internacion"]["van"]


def _funciones_largas(arbol) -> list[str]:
    """Nombres de las funciones de 30 líneas o más en un árbol de sintaxis."""
    return [n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno + 1 >= 30]


@pytest.mark.parametrize("relativa", ["pat_sim/datos/catalogos_adaptadores_etapa2.py", "tests/catalogos_etapa2_generador.py",
                                      "tests/test_catalogos_etapa2.py"])
def test_reglas_del_codigo(relativa):
    """Sintaxis de Python 3.10, título en la primera línea, sin comentarios internos, funciones de menos de 30 líneas y una descripción
    en cada función."""
    texto = (RAIZ / relativa).read_text(encoding="utf-8")
    arbol = ast.parse(texto, feature_version=(3, 10))
    assert texto.startswith("# Título: ")
    assert not [l for l in texto.splitlines()[1:] if l.lstrip().startswith("#")]
    assert _funciones_largas(arbol) == []
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef))
