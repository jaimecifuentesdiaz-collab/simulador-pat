# Título: Pruebas de la etapa 4b de los catálogos: línea de tomate, caldera a gas y planta basada en Agrozzi
"""Pruebas de la etapa 4b de la migración de catálogos (parámetros por defecto de los equipos de la línea de tomate y de la caldera a gas,
también la del escenario de agar, y parámetros de partida de la planta basada en Agrozzi).

Los módulos de la etapa leen sus tablas por pat_sim/datos/catalogos.py. Con el origen codigo entregan las constantes del código; con
local, la copia SQLite; con nube, Supabase falso (el servidor de test_catalogos_lectura.py). En los tres orígenes se comprueba:
- que todas las pruebas de tests/test_agrozzi.py pasan con su tolerancia 1e-6 (cascada 9.073,8 kW, pinch 9.722,9 kW y hot break
  15.956,0 kW, sin tocar la prueba ni sus referencias);
- que los parámetros de los equipos, los balances de la planta y de sus variantes, las 40 plantas de tomate, el agar con su caldera, las
  plantas automáticas y la planta vacía son iguales bit a bit a tests/referencia/catalogos_etapa4b.json, generado con el código de antes
  de la etapa;
- que la estructura que entrega cada función es idéntica a su constante, con el mismo tipo de Python en cada valor y el mismo orden.
También se prueba que una edición del docente llega al cálculo y se avisa (decisión D4), que una fila que falta no lo detiene y que
importar los módulos no lee ningún catálogo.
"""
from __future__ import annotations

import ast
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import catalogos_etapa4b_generador as GEN
import test_agrozzi as TA
from catalogos_inversas import estricto
from test_catalogos_etapa1 import en_origen, mismo_orden
from pat_sim.catalogos import biomasa as B, servicios as S, tomate as T
from pat_sim.datos import catalogos as CAT, catalogos_adaptadores_etapa4a as AD4, catalogos_adaptadores_etapa4b as AD, catalogos_carga as CC
from pat_sim.datos import referencia_equipos as RE
from pat_sim.escenarios import agar as EA, agrozzi as AG

TABLAS = ("cat_equipo_parametro", "cat_parametro_defecto")
ORIGENES = ("codigo", "local", "nube")
RAIZ = Path(__file__).resolve().parents[1]
CLASES = AD.clases_validadas()
REF = json.loads((Path(__file__).parent / "referencia" / "results.json").read_text(encoding="utf-8"))


def _parametrizado(f) -> tuple[list[str], list]:
    """Nombres y valores del parametrize de una prueba, con el sustituto de pytest del banco o con pytest."""
    if getattr(f, "_param", None):
        return f._param[0]
    marca = next(m for m in getattr(f, "pytestmark", []) if m.name == "parametrize")
    return [n.strip() for n in marca.args[0].split(",")], list(marca.args[1])


def _casos(f) -> list[dict]:
    """Argumentos de cada caso de una prueba de test_agrozzi.py: ninguno, la planta base si pide base, o cada valor de su parametrize."""
    nombres = list(inspect.signature(f).parameters)
    if not nombres:
        return [{}]
    if nombres == ["base"]:
        pl = AG.crear()
        return [dict(base=(pl, AG.resumen(pl)))]
    claves, valores = _parametrizado(f)
    return [dict(zip(claves, v if len(claves) > 1 else (v,))) for v in valores]


def _correr_test_agrozzi() -> int:
    """Corre cada prueba de tests/test_agrozzi.py con cada uno de sus casos y devuelve cuántas corridas hizo."""
    n = 0
    for nombre, f in vars(TA).items():
        if nombre.startswith("test_") and callable(f):
            for kw in _casos(f):
                f(**kw)
                n += 1
    return n


@pytest.mark.parametrize("origen", ORIGENES)
def test_pruebas_de_agrozzi_pasan_en_cada_origen(origen, tmp_path):
    """Todas las pruebas de tests/test_agrozzi.py, con sus referencias y su tolerancia, pasan con los catálogos leídos de cada origen."""
    with en_origen(origen, tmp_path, TABLAS):
        assert _correr_test_agrozzi() >= 30


@pytest.mark.parametrize("origen", ORIGENES)
def test_tres_cifras_de_referencia(origen, tmp_path):
    """Cascada, pinch y hot break de la planta basada en Agrozzi con tolerancia relativa 1e-6 frente a tests/referencia/results.json."""
    with en_origen(origen, tmp_path, TABLAS):
        r = AG.resumen(AG.crear())
    for clave, esperado in (("cascada", REF["casc"]), ("pinch", REF["pinch"][0]), ("Qhb", REF["base"]["Qhb"])):
        assert r[clave] == pytest.approx(esperado, rel=1e-6, abs=1e-6), clave


@pytest.mark.parametrize("origen", ORIGENES)
def test_resultados_iguales_a_la_referencia(origen, tmp_path):
    """Parámetros de los equipos, balances de la planta y sus variantes, plantas de tomate, agar, plantas automáticas y planta vacía
    iguales bit a bit a los generados con el código de antes de la etapa, en cada origen."""
    with en_origen(origen, tmp_path, TABLAS):
        malas = GEN.diferencias(GEN.generar(), GEN.referencia())
    assert not malas, "\n".join(malas)


@pytest.mark.parametrize("origen", ORIGENES)
def test_estructura_adaptada_identica_a_la_constante(origen, tmp_path):
    """base() entrega BASE con el mismo tipo de Python en cada valor y el mismo orden; cada clase de tomate y la caldera, su params_base;
    y no hay diferencias con lo validado."""
    with en_origen(origen, tmp_path, TABLAS):
        estricto(AG.base(), AG.BASE, "agrozzi.base")
        mismo_orden(AG.base(), AG.BASE, "agrozzi.base")
        for cls in CLASES:
            estricto([p.a_dict() for p in B.parametros_vigentes(cls)], [p.a_dict() for p in cls.params_base], cls.tipo)
        assert AG.diferencias_con_lo_validado() == [] and AG.aviso_validacion() == ""


@pytest.mark.parametrize("origen", ORIGENES)
def test_cada_origen_entrega_lo_suyo(origen, tmp_path):
    """Con codigo base() es la constante y el equipo usa params_base de su clase; con local y nube, estructuras armadas desde las filas
    leídas, que se guardan mientras no cambie la lectura."""
    with en_origen(origen, tmp_path, TABLAS):
        if origen == "codigo":
            assert AG.base() is AG.BASE and all(B.parametros_vigentes(c) is c.params_base for c in CLASES)
            assert "params_base" not in vars(T.HotBreak("W1")) and "params_base" not in vars(S.CalderaGas("D1")) and CAT.estado() == {}
            return
        assert {t: CAT.estado()[t]["origen"] for t in TABLAS} == {t: origen for t in TABLAS}
        assert AG.base() is not AG.BASE and AG.base() is AG.base()
        assert all(B.parametros_vigentes(c) is not c.params_base for c in CLASES)
        assert B.parametros_vigentes(S.CalderaGas) is B.parametros_vigentes(S.CalderaGas)
        assert "params_base" in vars(EA.crear().equipos["D1"])


def test_importar_los_modulos_no_lee_catalogos():
    """Importar los módulos de la etapa en un proceso nuevo no lee ningún catálogo ni abre la red: la caché queda vacía."""
    codigo = ("import sys\nfrom pat_sim.datos import catalogos as CAT\n"
              "import pat_sim.catalogos.tomate, pat_sim.catalogos.servicios, pat_sim.catalogos.registro, pat_sim.escenarios.agrozzi\n"
              "import pat_sim.datos.catalogos_adaptadores_etapa4b, pat_sim.datos.referencia_equipos\n"
              "assert CAT.estado() == {} and not CAT._CACHE and not CAT._ULTIMA, CAT.estado()\n"
              "assert not [m for m in sys.modules if m.split('.')[0] in ('supabase', 'httpx', 'requests')], 'importó un cliente de red'\n"
              "print('ok')")
    entorno = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    entorno.pop(CAT.VARIABLE_ORIGEN, None)
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=entorno, cwd=str(RAIZ), timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]


def _cambio(tabla: str, f: dict) -> dict:
    """Cambio del docente: temperatura del hot break de la partida, rendimiento de la caldera y temperatura del esterilizador."""
    if tabla == "cat_parametro_defecto" and (f["ambito"], f["dueno"], f["clave"]) == ("escenario", "agrozzi", "Thb"):
        return dict(f, valor_num=95.0)
    if tabla == "cat_equipo_parametro" and (f["tipo"], f["clave"]) == ("caldera_gas", "eta_pci"):
        return dict(f, valor_num=0.9, fuente="Fuente editada")
    if tabla == "cat_equipo_parametro" and (f["tipo"], f["clave"]) == ("esterilizador", "T_salida"):
        return dict(f, valor_num=105.0)
    return f


def _edicion_docente(tabla: str, filas: list) -> list:
    """Filas de una tabla con los cambios del docente de la etapa 4b."""
    return [_cambio(tabla, f) for f in filas]


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_del_docente_llega_al_calculo_y_se_avisa(origen, tmp_path):
    """Un cambio en la partida y en la caldera llega a la planta basada en Agrozzi y al agar, y el aviso de la decisión D4 lo informa. El
    parámetro de un equipo que la planta fija desde su partida (la temperatura del esterilizador, Tst) cambia el equipo nuevo, no la planta."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        pl = AG.crear()
        assert AG.base()["Thb"] == 95.0 and pl._p["Thb"] == 95.0 and pl.equipos["W1"].v("T_salida") == 95.0
        assert GEN.equipos_de_planta(pl)["W1"] == GEN.referencia()["agrozzi"]["quiebre_95"]["equipos"]["W1"]
        cal = pl.equipos["D1"]
        assert cal.v("eta_pci") == 0.9 and cal.params["eta_pci"].fuente == "Fuente editada"
        assert cal.eta_pcs == pytest.approx(0.9 * 50.0 / 55.5, rel=1e-12) and EA.crear().equipos["D1"].v("eta_pci") == 0.9
        assert T.Esterilizador("W9").v("T_salida") == 105.0 and pl.equipos["W5"].v("T_salida") == AG.BASE["Tst"]
        r = AG.resumen(pl)
        assert r["Qhb"] == pytest.approx(REF["base"]["Qhb"] * (95.0 - 25.0) / (90.0 - 25.0), rel=1e-9)
        claves = {(d["dueno"], d["clave"]): (d["validado"], d["catalogo"]) for d in AG.diferencias_con_lo_validado()}
        assert claves == {("caldera_gas", "eta_pci"): (0.85, 0.9), ("esterilizador", "T_salida"): (103.0, 105.0), ("agrozzi", "Thb"): (90.0, 95.0)}
        aviso = AG.aviso_validacion()
        assert aviso.startswith("Los catálogos leídos cambian 3 parámetros") and "0,9 en vez de 0,85" in aviso
        assert RE.kw_por_t_h("hot_break") == pytest.approx(1000.0 / 3600.0 * 3.98 * (95.0 - 25.0), rel=1e-12)


def _con_faltas(tabla: str, filas: list) -> list:
    """Filas sin la partida de la planta basada en Agrozzi, sin la caldera a gas y sin un parámetro del evaporador de múltiple efecto."""
    if tabla == "cat_equipo_parametro":
        return [f for f in filas if f["tipo"] != "caldera_gas" and (f["tipo"], f["clave"]) != ("evaporador_multiefecto", "Ra")]
    if tabla == "cat_parametro_defecto":
        return [f for f in filas if (f["ambito"], f["dueno"]) != ("escenario", "agrozzi")]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_fila_que_falta_no_detiene_el_calculo(origen, tmp_path):
    """Si el catálogo no trae la partida, la caldera o un parámetro de un equipo, el programa usa lo del código y nada cambia."""
    with en_origen(origen, tmp_path, TABLAS, editar=_con_faltas):
        estricto(AG.base(), AG.BASE, "agrozzi.base")
        assert B.parametros_vigentes(S.CalderaGas) is S.CalderaGas.params_base
        estricto([p.a_dict() for p in B.parametros_vigentes(T.EvaporadorMultiefecto)],
                 [p.a_dict() for p in T.EvaporadorMultiefecto.params_base], "evaporador_multiefecto")
        assert AG.aviso_validacion() == ""
        malas = GEN.diferencias(GEN.agrozzi_y_variantes(), GEN.referencia()["agrozzi"])
    assert not malas, "\n".join(malas)


def test_adaptadores_reciben_las_filas_del_codigo():
    """Los adaptadores aplicados a las filas generadas desde el código devuelven la constante y ninguna diferencia, sin pasar por un
    origen."""
    F = {t: CC.filas(t) for t in TABLAS}
    estricto(AD.base_de_agrozzi(F["cat_parametro_defecto"]), AG.BASE, "agrozzi.base")
    mismo_orden(AD.base_de_agrozzi(F["cat_parametro_defecto"]), AG.BASE, "agrozzi.base")
    por = AD4.parametros_por_tipo(F["cat_equipo_parametro"])
    for cls in CLASES:
        estricto([p.a_dict() for p in AD4.combinar_parametros(cls.params_base, por.get(cls.tipo, []))], [p.a_dict() for p in cls.params_base], cls.tipo)
    assert AD.diferencias_de_equipos(F["cat_equipo_parametro"]) == [] and AD.diferencias_de_partida(F["cat_parametro_defecto"]) == []


def test_parametro_nuevo_va_al_final_con_su_tipo():
    """Una clave nueva de la partida queda al final con su tipo exacto y no se informa como diferencia; un 76 entero sigue entero."""
    filas = CC.filas("cat_parametro_defecto")
    nueva = dict(next(f for f in filas if (f["ambito"], f["dueno"], f["clave"]) == ("escenario", "agrozzi", "days")), clave="extra", orden=99)
    base = AD.base_de_agrozzi(filas + [nueva])
    assert list(base)[-1] == "extra" and base["extra"] == 76 and type(base["extra"]) is int and type(base["days"]) is int
    assert AD.diferencias_de_partida(filas + [nueva]) == []


def test_aviso_corto_con_muchas_diferencias():
    """El aviso muestra las tres primeras diferencias, cuenta las demás y escribe lógicos y números en español."""
    d = [dict(dueno="agrozzi", clave=f"k{i}", nombre=f"Parámetro {i}", validado=True, catalogo=False) for i in range(5)]
    texto = AD.texto_diferencias(d)
    assert "5 parámetros" in texto and texto.endswith("; y 2 más") and "no en vez de sí" in texto
    assert AD.texto_diferencias([]) == ""
    assert "1 parámetro de" in AD.texto_diferencias([dict(dueno="x", clave="k", nombre="Uno", validado=0.5, catalogo=0.25)])


def test_adaptadores_tienen_nombre_propio():
    """catalogos.catalogo guarda en su caché por tabla, versión, origen y nombre del adaptador: los de la etapa 4b no se llaman igual que
    los de la etapa 4a."""
    def propios(m):
        """Nombres de las funciones públicas definidas en el módulo."""
        return {f.__qualname__ for n, f in vars(m).items() if callable(f) and getattr(f, "__module__", "") == m.__name__ and not n.startswith("_")}
    assert len(propios(AD)) >= 5 and not propios(AD) & propios(AD4)


def test_referencia_cubre_equipos_plantas_y_planta_vacia():
    """La referencia guardada trae los 11 tipos de equipo de la etapa, la planta basada en Agrozzi y sus variantes con sus tres cifras, las
    40 plantas de tomate, el agar, la caldera sola, las plantas automáticas y la planta vacía."""
    ref = GEN.referencia()
    assert set(ref) == {"tipos", "agrozzi", "tomate", "agar", "caldera", "otros", "sintesis", "vacia"}
    assert len(ref["tipos"]) == len(CLASES) == 11 and len(ref["tomate"]) == 40 and set(GEN.VARIANTES_AGROZZI) < set(ref["agrozzi"])
    cifras = dict(ref["agrozzi"]["cifras"])
    for clave, esperado in (("cascada", REF["casc"]), ("pinch", REF["pinch"][0]), ("Qhb", REF["base"]["Qhb"])):
        assert float(cifras[clave][1]) == pytest.approx(esperado, rel=1e-6)


def _funciones_largas(arbol, limite: int) -> list[str]:
    """Nombres de las funciones de limite líneas o más en un árbol de sintaxis."""
    return [n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno + 1 >= limite]


@pytest.mark.parametrize("relativa", ["pat_sim/datos/catalogos_adaptadores_etapa4b.py", "tests/catalogos_etapa4b_generador.py",
                                      "tests/test_catalogos_etapa4b.py"])
def test_reglas_del_codigo(relativa):
    """Sintaxis de Python 3.10, título en la primera línea, sin comentarios internos, funciones de menos de 30 líneas y una descripción
    en cada función."""
    texto = (RAIZ / relativa).read_text(encoding="utf-8")
    arbol = ast.parse(texto, feature_version=(3, 10))
    assert texto.startswith("# Título: ")
    assert not [l for l in texto.splitlines()[1:] if l.lstrip().startswith("#")]
    assert _funciones_largas(arbol, 30) == []
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef))


@pytest.mark.parametrize("relativa", ["pat_sim/catalogos/tomate.py", "pat_sim/catalogos/servicios.py", "pat_sim/escenarios/agrozzi.py"])
def test_archivos_de_la_etapa_sin_funciones_de_cien_lineas(relativa):
    """Los archivos que cambió la etapa siguen sin funciones de 100 líneas o más y con descripción en cada función pública nueva."""
    arbol = ast.parse((RAIZ / relativa).read_text(encoding="utf-8"), feature_version=(3, 10))
    assert _funciones_largas(arbol, 100) == []
    nuevas = {"base", "diferencias_con_lo_validado", "aviso_validacion"}
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef) and n.name in nuevas)
