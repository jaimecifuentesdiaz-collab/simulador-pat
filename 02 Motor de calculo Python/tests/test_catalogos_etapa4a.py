# Título: Pruebas de la etapa 4a de los catálogos: equipos de biomasa y agar, escenarios, temporada, dinámico, holguras y layout
"""Pruebas de la etapa 4a de la migración de catálogos (parámetros de los equipos de biomasa, agar y genéricos de la ISO 10628,
escenarios de pellet, chip, leña y agar, temporada, modelo dinámico, holguras de capacidad y familias del layout).

Los módulos de la etapa leen sus tablas por pat_sim/datos/catalogos.py. Con el origen codigo entregan las constantes del código; con
local, la copia SQLite; con nube, Supabase falso (el servidor de test_catalogos_lectura.py). En los tres orígenes se comprueba
contra tests/referencia/catalogos_etapa4a.json, generado con el código de antes de la etapa:
- los parámetros de un equipo nuevo de cada uno de los 92 tipos de la etapa son iguales, con su tipo de Python;
- los balances de pellet, chip, leña y agar, la temporada, el modelo dinámico y el layout son iguales bit a bit, también con una
  planta vacía;
- la estructura que entrega cada módulo es idéntica a su constante, con el mismo tipo de Python en cada valor y el mismo orden.
También se prueba que una edición del docente llega al cálculo, que una fila que falta no lo detiene, que una familia de layout que no
existe se dibuja como general y que importar los módulos no lee ningún catálogo.
"""
from __future__ import annotations

import ast
import dataclasses
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

import catalogos_etapa4a_generador as GEN
from catalogos_inversas import estricto
from test_catalogos_etapa1 import en_origen, mismo_orden
from pat_sim.catalogos import biomasa as B
from pat_sim.catalogos.registro import TIPOS
from pat_sim.datos import catalogos as CAT, catalogos_adaptadores_etapa4a as AD, catalogos_carga as CC
from pat_sim.escenarios import agar as EA, capacidades as CA, chip as EC, lena as EL, pellet as EP
from pat_sim.motor import dinamico as DI, layout as LA, temporada as TE

TABLAS = ("cat_equipo_parametro", "cat_parametro_defecto", "cat_layout_familia", "cat_simbolo")
ORIGENES = ("codigo", "local", "nube")
RAIZ = Path(__file__).resolve().parents[1]
ESCENARIOS = dict(pellet=EP, chip=EC, lena=EL, agar=EA)
CLASES = [c for c in TIPOS.values() if c.__module__ in GEN.MODULOS_EQUIPOS]


def _temporada(d: dict) -> dict:
    """SUPUESTOS de la temporada con cada Supuesto como tupla, para comparar el tipo de Python de cada valor."""
    return {k: [dataclasses.astuple(s) for s in v] for k, v in d.items()}


ACCESORES = [
    ("ca.holguras", CA.holguras_por_rubro, CA.HOLGURAS), ("di.supuestos", DI.supuestos_por_rubro, DI.SUPUESTOS),
    ("di.cargas", DI.supuestos_cargas, DI.SUPUESTOS_CARGAS), ("la.familias", LA.familias, LA.FAMILIAS),
    ("la.por_simbolo", LA.por_simbolo, LA._POR_SIMBOLO),
    ("te.supuestos", lambda: _temporada(TE.supuestos_por_rubro()), _temporada(TE.SUPUESTOS)),
] + [(f"{r}.base", m.base, m.BASE) for r, m in ESCENARIOS.items()] + [(f"{r}.params", m.params, m.PARAMS) for r, m in ESCENARIOS.items()]


@pytest.mark.parametrize("origen", ORIGENES)
def test_resultados_iguales_a_la_referencia(origen, tmp_path):
    """Los parámetros de los equipos, los balances, la temporada, el modelo dinámico, el layout y la planta vacía son iguales bit a bit a
    los generados con el código de antes de la etapa, en cada origen."""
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
                    mismo_orden(valor[k], constante[k], f"{nombre}[{k!r}]")
        for cls in CLASES:
            estricto([p.a_dict() for p in B.parametros_vigentes(cls)], [p.a_dict() for p in cls.params_base], cls.tipo)


@pytest.mark.parametrize("origen", ORIGENES)
def test_cada_origen_entrega_lo_suyo(origen, tmp_path):
    """Con codigo las funciones devuelven la misma constante y el equipo usa params_base de su clase; con local y nube, estructuras armadas
    desde las filas leídas, que se guardan mientras no cambie la lectura."""
    with en_origen(origen, tmp_path, TABLAS):
        estado = CAT.estado()
        if origen == "codigo":
            assert CA.holguras_por_rubro() is CA.HOLGURAS and TE.supuestos_por_rubro() is TE.SUPUESTOS and LA.familias() is LA.FAMILIAS
            assert DI.supuestos_por_rubro() is DI.SUPUESTOS and DI.supuestos_cargas() is DI.SUPUESTOS_CARGAS and EP.base() is EP.BASE
            assert all(B.parametros_vigentes(c) is c.params_base for c in CLASES) and "params_base" not in vars(B.SecadorBiomasa("T1"))
            assert estado == {}
            return
        assert {t: estado[t]["origen"] for t in TABLAS} == {t: origen for t in TABLAS}
        assert CA.holguras_por_rubro() is not CA.HOLGURAS and EA.base() is not EA.BASE and LA.familias() is not LA.FAMILIAS
        assert all(B.parametros_vigentes(c) is not c.params_base for c in CLASES if c.params_base)
        assert B.parametros_vigentes(B.SecadorBiomasa) is B.parametros_vigentes(B.SecadorBiomasa) and EP.base() is EP.base()


def test_importar_los_modulos_no_lee_catalogos():
    """Importar los módulos de la etapa en un proceso nuevo no lee ningún catálogo ni abre la red: la caché queda vacía."""
    codigo = ("import sys\nfrom pat_sim.datos import catalogos as CAT\n"
              "import pat_sim.catalogos.registro, pat_sim.catalogos.biomasa, pat_sim.catalogos.agar, pat_sim.catalogos.iso_generico\n"
              "import pat_sim.escenarios.pellet, pat_sim.escenarios.chip, pat_sim.escenarios.lena, pat_sim.escenarios.agar\n"
              "import pat_sim.escenarios.capacidades, pat_sim.motor.temporada, pat_sim.motor.dinamico, pat_sim.motor.layout\n"
              "import pat_sim.datos.catalogos_adaptadores_etapa4a\n"
              "assert CAT.estado() == {} and not CAT._CACHE and not CAT._ULTIMA, CAT.estado()\n"
              "assert not [m for m in sys.modules if m.split('.')[0] in ('supabase', 'httpx', 'requests')], 'importó un cliente de red'\n"
              "print('ok')")
    entorno = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    entorno.pop(CAT.VARIABLE_ORIGEN, None)
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=entorno, cwd=str(RAIZ), timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]


_CAMBIOS_PARTIDA = {
    ("escenario", "pellet", "produccion"): dict(valor_num=6.0), ("escenario", "chip", "dias"): dict(minimo=120.0),
    ("temporada", "pellet", "camion"): dict(valor_num=30.0), ("dinamico", "biomasa", "ganancia"): dict(valor_num=3.0),
    ("dinamico", "cargas", "Xc"): dict(valor_num=0.35, justificacion="Justificación editada"),
    ("holgura_capacidad", "pellet", "T1"): dict(valor_num=0.5),
}


def _cambio(tabla: str, f: dict) -> dict:
    """Cambio del docente en un parámetro de equipo, de escenario, de temporada, del modelo dinámico, de holgura o de layout."""
    if tabla == "cat_parametro_defecto":
        return dict(f, **_CAMBIOS_PARTIDA.get((f["ambito"], f["dueno"], f["clave"]), {}))
    if tabla == "cat_equipo_parametro" and (f["tipo"], f["clave"]) == ("secador_biomasa", "T_aire_salida"):
        return dict(f, valor_num=95.0, fuente="Fuente editada")
    if tabla == "cat_layout_familia" and f["id"] == "tolva":
        return dict(f, largo_m=9.0)
    if tabla == "cat_simbolo" and (f["norma"], f["codigo"]) == ("ISO 10628", "criba"):
        return dict(f, familia_layout="molienda")
    return f


def _edicion_docente(tabla: str, filas: list) -> list:
    """Filas de una tabla con los cambios del docente de la etapa 4a."""
    return [_cambio(tabla, f) for f in filas]


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_equipos_y_escenarios_llega_al_calculo(origen, tmp_path):
    """Un cambio en un parámetro de equipo y en la partida de un escenario llega al equipo nuevo, al balance y a la pantalla Escenario."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        seco = B.SecadorBiomasa("T9")
        assert seco.v("T_aire_salida") == 95.0 and seco.params["T_aire_salida"].fuente == "Fuente editada"
        assert B.SecadorBanda("T8").v("T_aire_salida") == 45.0 and type(seco.v("T_aire_entrada")) is float
        assert EP.base()["produccion"] == 6.0 and EP.base()["M0"] == EP.BASE["M0"]
        assert [p for p in EC.params() if p[0] == "dias"] == [("dias", "Días de operación al año", 120, 366, 1, "%d")]
        pl = EP.crear()
        assert pl._p["produccion"] == 6.0 and pl.equipos["T1"].v("T_aire_salida") == EP.BASE["Tas"]
        assert pl.equipos["A2"].resultado.detalle["producto_t_h"] == pytest.approx(6.0, rel=1e-6)


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_temporada_dinamico_holguras_y_layout_llega_al_calculo(origen, tmp_path):
    """Un cambio en la temporada, el modelo dinámico, una holgura, una familia del layout y la familia de un símbolo llega al cálculo."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        pl = EP.crear()
        assert TE.supuestos(pl)["camion"] == 30.0 and DI.supuestos(pl)["ganancia"] == 3.0
        cargas = DI.secado_cargas_planta(pl)
        assert cargas["supuestos"]["Xc"] == 0.35 and cargas["justificacion"]["Xc"] == "Justificación editada"
        carga = float(pl.equipos["T1"].resultado.detalle["carga_t_h"])
        assert pl.equipos["T1"].v("capacidad") == math.ceil(carga * 1.5 * 10) / 10
        assert CA.holguras_por_rubro()["pellet"]["Z1"] == CA.HOLGURAS["pellet"]["Z1"]
        assert LA.familias()["tolva"][2] == (9.0, 5.0, 4.0) and LA.familia(pl.equipos["F1"]) == "molienda"
        f = max(LA.ESCALA_MIN, min(LA.ESCALA_MAX, LA.tamano(pl.equipos["B1"])[1] / LA.FAMILIAS["tolva"][1]))
        assert LA.dimensiones(pl.equipos["B1"])["largo"] == pytest.approx(9.0 * f ** (1 / 3), rel=1e-12)


def _con_faltas(tabla: str, filas: list) -> list:
    """Filas sin un parámetro de un equipo, sin la temporada, sin el escenario de chip y sin una familia del layout."""
    if tabla == "cat_equipo_parametro":
        return [f for f in filas if (f["tipo"], f["clave"]) != ("secador_biomasa", "perdidas")]
    if tabla == "cat_parametro_defecto":
        return [f for f in filas if f["ambito"] != "temporada" and (f["ambito"], f["dueno"]) != ("escenario", "chip")]
    if tabla == "cat_layout_familia":
        return [f for f in filas if f["id"] != "intercambiador"]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_fila_que_falta_no_detiene_el_calculo(origen, tmp_path):
    """Si el catálogo no trae un parámetro, la temporada, un escenario o una familia, el programa usa lo del código y el balance no cambia."""
    with en_origen(origen, tmp_path, TABLAS, editar=_con_faltas):
        estricto([p.a_dict() for p in B.parametros_vigentes(B.SecadorBiomasa)], [p.a_dict() for p in B.SecadorBiomasa.params_base], "secador")
        estricto(_temporada(TE.supuestos_por_rubro()), _temporada(TE.SUPUESTOS), "temporada")
        estricto(EC.base(), EC.BASE, "chip.base")
        estricto(EC.params(), EC.PARAMS, "chip.params")
        assert LA.familias()["intercambiador"] == LA.FAMILIAS["intercambiador"]
        malas = GEN.diferencias(GEN.balances(), GEN.referencia()["balances"])
    assert not malas, "\n".join(malas)


def _familia_mala(tabla: str, filas: list) -> list:
    """Filas de cat_simbolo con un símbolo que apunta a una familia de layout que no existe."""
    if tabla == "cat_simbolo":
        return [dict(f, familia_layout="no_existe") if (f["norma"], f["codigo"]) == ("ISO 10628", "tolva") else f for f in filas]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_familia_inexistente_se_dibuja_como_general(origen, tmp_path):
    """Un símbolo con una familia de layout que el catálogo no tiene toma la familia general y el layout se calcula igual."""
    with en_origen(origen, tmp_path, TABLAS, editar=_familia_mala):
        pl = EP.crear()
        assert LA.por_simbolo()["tolva"] == "no_existe" and LA.familia(pl.equipos["B1"]) == "general"
        assert LA.dimensiones(pl.equipos["B1"])["familia"] == "general" and LA.estado_layout(pl)["posiciones"]


def test_cifras_de_agrozzi_no_cambian_con_los_catalogos_leidos(tmp_path):
    """Con los catálogos de la etapa 4a leídos de la nube, las tres cifras de referencia de la planta basada en Agrozzi son las mismas
    que en tests/referencia/results.json (tolerancia relativa 1e-6, como test_agrozzi.py)."""
    from pat_sim.escenarios import agrozzi
    ref = json.loads((Path(__file__).parent / "referencia" / "results.json").read_text(encoding="utf-8"))
    with en_origen("nube", tmp_path, TABLAS):
        r = agrozzi.resumen(agrozzi.crear())
    for clave, esperado in (("cascada", ref["casc"]), ("pinch", ref["pinch"][0]), ("Qhb", ref["base"]["Qhb"])):
        assert r[clave] == pytest.approx(esperado, rel=1e-6, abs=1e-6), clave


def test_adaptadores_reciben_las_filas_del_codigo():
    """Los adaptadores aplicados a las filas generadas desde el código devuelven la constante, sin pasar por ningún origen."""
    F = {t: CC.filas(t) for t in TABLAS}
    estricto(AD.holguras_de_capacidad(F["cat_parametro_defecto"]), CA.HOLGURAS)
    estricto(_temporada(AD.supuestos_de_temporada(F["cat_parametro_defecto"])), _temporada(TE.SUPUESTOS))
    estricto(AD.supuestos_dinamicos(F["cat_parametro_defecto"]), DI.SUPUESTOS)
    estricto(AD.supuestos_de_cargas(F["cat_parametro_defecto"]), DI.SUPUESTOS_CARGAS)
    estricto(AD.familias_de_layout(F["cat_layout_familia"]), LA.FAMILIAS)
    estricto(AD.familias_por_simbolo(F["cat_simbolo"]), LA._POR_SIMBOLO)
    estricto(AD.escenarios_de_partida(F["cat_parametro_defecto"]), {r: (m.BASE, m.PARAMS) for r, m in ESCENARIOS.items()})
    por = AD.parametros_por_tipo(F["cat_equipo_parametro"])
    for cls in CLASES:
        estricto([p.a_dict() for p in AD.combinar_parametros(cls.params_base, por.get(cls.tipo, []))], [p.a_dict() for p in cls.params_base], cls.tipo)


def test_adaptadores_tienen_nombre_propio():
    """catalogos.catalogo guarda en su caché por tabla, versión, origen y nombre del adaptador: dos adaptadores de una misma tabla no
    pueden llamarse igual."""
    nombres = [f.__qualname__ for n, f in vars(AD).items() if callable(f) and getattr(f, "__module__", "") == AD.__name__ and not n.startswith("_")]
    assert len(nombres) == len(set(nombres)) and len(nombres) >= 8


def test_referencia_cubre_equipos_balances_temporada_dinamico_y_layout():
    """La referencia guardada trae los 92 tipos de equipo, los balances de los cuatro escenarios, la temporada, el modelo dinámico, el
    layout de cada rubro y la planta vacía."""
    ref = GEN.referencia()
    assert {"tipos", "balances", "rubros", "vacia", "sintesis"} <= set(ref) and len(ref["tipos"]) == len(CLASES) == 92
    assert set(ref["balances"]) == set(GEN.RUBROS) and all({"temporada", "dinamico", "layout"} <= set(v) for v in ref["rubros"].values())


def _funciones_largas(arbol) -> list[str]:
    """Nombres de las funciones de 30 líneas o más en un árbol de sintaxis."""
    return [n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno + 1 >= 30]


@pytest.mark.parametrize("relativa", ["pat_sim/datos/catalogos_adaptadores_etapa4a.py", "tests/catalogos_etapa4a_generador.py",
                                      "tests/test_catalogos_etapa4a.py"])
def test_reglas_del_codigo(relativa):
    """Sintaxis de Python 3.10, título en la primera línea, sin comentarios internos, funciones de menos de 30 líneas y una descripción
    en cada función."""
    texto = (RAIZ / relativa).read_text(encoding="utf-8")
    arbol = ast.parse(texto, feature_version=(3, 10))
    assert texto.startswith("# Título: ")
    assert not [l for l in texto.splitlines()[1:] if l.lstrip().startswith("#")]
    assert _funciones_largas(arbol) == []
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef))
