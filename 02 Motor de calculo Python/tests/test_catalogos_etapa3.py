# Título: Pruebas de la etapa 3 de los catálogos: plantas, demanda, desafíos, curso y calidad en los tres orígenes
"""Pruebas de la etapa 3 de la migración de catálogos (plantas genéricas, plantas de tomate y agar, demanda, desafíos, curso, operación y calidad).

Los módulos de la etapa leen sus tablas por pat_sim/datos/catalogos.py. Con el origen codigo entregan las constantes del código; con
local, la copia SQLite; con nube, Supabase falso (el servidor de test_catalogos_lectura.py). En los tres orígenes se comprueba
contra tests/referencia/catalogos_etapa3.json, generado con el código de antes de la etapa:
- las plantas, las demandas, la compatibilidad, los estados y la precedencia son iguales;
- los modelos y tamaños de tomate y agar, las variables de calidad, los perfiles y las distribuciones de demanda son iguales;
- los desafíos, las asignaciones, el curso, la operación y la síntesis automática son iguales;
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

import catalogos_etapa3_generador as GEN
from catalogos_inversas import estricto, sin_numpy
from test_catalogos_etapa1 import en_origen, mismo_orden
from pat_sim.catalogos import calidad as Q, plantas_agar as PA, plantas_genericas as PG, plantas_tomate as PT
from pat_sim.datos import catalogos as CAT, catalogos_adaptadores_etapa3 as AD, catalogos_carga as CC, mantenedor as M
from pat_sim.motor import curso as CU, demanda as DM, operacion as OP, sintesis as SI

TABLAS = ("cat_tipo_demanda", "cat_tipo_planta", "cat_operacion_tipo", "cat_compatibilidad", "cat_modelo_planta", "cat_tamano_planta",
          "cat_estado_material", "cat_precedencia", "cat_perfil_demanda", "cat_distribucion_llegada", "cat_desafio", "cat_calidad_variable",
          "cat_parametro_defecto", "cat_equipo", "cat_cita", "cat_simbolo", "cat_iso_categoria", "cat_tamano_comercial")
ORIGENES = ("codigo", "local", "nube")
RAIZ = Path(__file__).resolve().parents[1]

ACCESORES = [
    ("pg.plantas", PG.plantas, PG.PLANTAS), ("pg.demandas", PG.demandas, PG.DEMANDAS), ("pg.simbolos_propios", PG.simbolos_propios, PG.SIMBOLO_PROPIO),
    ("pg.ids_plantas", PG.ids_plantas, PG.IDS_PLANTAS), ("pg.ids_demandas", PG.ids_demandas, PG.IDS_DEMANDAS),
    ("pg.existentes", PG.existentes, PG.EXISTENTES),
    ("pt.modelos", PT.modelos, PT.MODELOS), ("pt.tamanos", PT.tamanos, PT.TAMANOS), ("pt.variantes_viejas", PT.variantes_viejas, PT._LEGADAS),
    ("pa.modelos", PA.modelos, PA.MODELOS), ("pa.tamanos", PA.tamanos, PA.TAMANOS),
    ("m.estados_semilla", M.estados_semilla, M.semilla_estados()), ("m.precedencia_semilla", M.precedencia_semilla, M.semilla_precedencia()),
    ("m.desafios_semilla", lambda: sin_numpy(M.desafios_semilla()), sin_numpy(M.semilla_desafios())),
    ("m.demanda_mensual_agar", M.demanda_mensual_agar, M.AGAR_DEMANDA_T),
    ("dm.perfiles", DM.perfiles, DM.PERFILES), ("dm.distribuciones", DM.distribuciones, DM.DISTRIBUCIONES),
    ("dm.explicaciones_agar", DM.explicaciones_agar, DM.EXPLICACION_AGAR), ("dm.ids_distribuciones", DM.ids_distribuciones, DM.IDS_DISTRIBUCIONES),
    ("cu.rangos", CU.rangos, CU.RANGOS), ("op.criterios", OP.criterios, OP.CRITERIOS), ("si.balance_simple", SI.balance_simple, SI.SIMPLE),
]
UNIDAS = ("plantas", "modelos", "tamanos", "variantes_viejas", "perfiles", "distribuciones", "rangos", "criterios", "balance_simple")


@pytest.mark.parametrize("origen", ORIGENES)
def test_resultados_iguales_a_la_referencia(origen, tmp_path):
    """Las plantas, la compatibilidad, los modelos y tamaños, la calidad, la demanda, los desafíos, el curso, la operación y la síntesis son
    iguales a los generados con el código de antes de la etapa, en cada origen."""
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
                    mismo_orden(valor[k], constante[k], f"{nombre}[{k!r}]")


@pytest.mark.parametrize("origen", ORIGENES)
def test_cada_origen_entrega_lo_suyo(origen, tmp_path):
    """Con codigo las funciones devuelven la misma constante; con local y nube, una estructura armada desde las filas leídas."""
    with en_origen(origen, tmp_path, TABLAS):
        estado = CAT.estado()
        if origen == "codigo":
            assert PG.plantas() is PG.PLANTAS and PG.demandas() is PG.DEMANDAS and PT.modelos() is PT.MODELOS and PA.tamanos() is PA.TAMANOS
            assert DM.perfiles() is DM.PERFILES and DM.distribuciones() is DM.DISTRIBUCIONES and CU.rangos() is CU.RANGOS
            assert OP.criterios() is OP.CRITERIOS and SI.balance_simple() is SI.SIMPLE and estado == {}
            return
        assert {t: estado[t]["origen"] for t in TABLAS} == {t: origen for t in TABLAS}
        for nombre, f, constante in ACCESORES:
            if not nombre.endswith(UNIDAS) and isinstance(constante, (dict, list)):
                assert f() is not constante, nombre
        assert PG.plantas() is PG.plantas() and DM.perfiles() is DM.perfiles() and PT.tamanos() is PT.tamanos()


def test_importar_los_modulos_no_lee_catalogos():
    """Importar los módulos de la etapa en un proceso nuevo no lee ningún catálogo ni abre la red: la caché queda vacía."""
    codigo = ("import sys\nfrom pat_sim.datos import catalogos as CAT\n"
              "import pat_sim.catalogos.plantas_genericas, pat_sim.catalogos.plantas_tomate, pat_sim.catalogos.plantas_agar\n"
              "import pat_sim.catalogos.calidad, pat_sim.datos.mantenedor, pat_sim.datos.catalogos_adaptadores_etapa3\n"
              "import pat_sim.motor.demanda, pat_sim.motor.curso, pat_sim.motor.operacion, pat_sim.motor.sintesis, pat_sim.motor.precedencia\n"
              "assert CAT.estado() == {} and not CAT._CACHE and not CAT._ULTIMA, CAT.estado()\n"
              "assert not [m for m in sys.modules if m.split('.')[0] in ('supabase', 'httpx', 'requests')], 'importó un cliente de red'\n"
              "print('ok')")
    entorno = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    entorno.pop(CAT.VARIABLE_ORIGEN, None)
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env=entorno, cwd=str(RAIZ), timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]


def _cambio_planta(tabla: str, f: dict) -> dict:
    """Cambio del docente en una fila de plantas, demandas, modelos, tamaños, compatibilidad, calidad o desafíos (sin cambio si no se toca)."""
    if tabla == "cat_tipo_planta" and f["id"] == "tomate":
        return dict(f, nombre="Pasta de tomate editada")
    if tabla == "cat_tipo_demanda" and f["id"] == "mercado_constante":
        return dict(f, nombre="Demanda constante editada")
    if tabla == "cat_compatibilidad" and (f["planta_id"], f["demanda_id"]) == ("tomate", "agricola_tomate"):
        return dict(f, nivel=1, justificacion="Justificación editada")
    if tabla == "cat_modelo_planta" and (f["familia"], f["id"]) == ("tomate", "hot28_me3"):
        return dict(f, nombre="Modelo editado")
    if tabla == "cat_tamano_planta" and (f["familia"], f["id"]) == ("tomate", "chica"):
        return dict(f, dias=61)
    if tabla == "cat_calidad_variable" and (f["rubro"], f["id"]) == ("tomate", "brix"):
        return dict(f, sd=0.5)
    if tabla == "cat_desafio" and f["titulo"] == M.TITULO_DESAFIO_AGAR:
        return dict(f, demanda=dict(f["demanda"], valores=[50.0] + list(f["demanda"]["valores"][1:])))
    return f


def _cambio_motor(tabla: str, f: dict) -> dict:
    """Cambio del docente en una fila de perfiles, distribuciones, rangos del curso, criterios o síntesis (sin cambio si no se toca)."""
    if tabla == "cat_perfil_demanda" and f["id"] == "agricola_tomate":
        return dict(f, nombre="Tomate editado")
    if tabla == "cat_distribucion_llegada" and f["id"] == "normal":
        return dict(f, nombre="Normal editada", explicacion_agar="Explicación editada del agar")
    if tabla != "cat_parametro_defecto":
        return f
    clave = (f["ambito"], f["dueno"], f["clave"])
    if clave == ("distribucion_llegada", "normal", "media"):
        return dict(f, valor_num=0.55)
    if clave == ("perfil_demanda", "agricola_tomate", "superficie_ha"):
        return dict(f, valor_num=6000.0)
    if clave == ("criterio_operacion", "operacion", "diseno"):
        return dict(f, valor_num=20.0)
    if clave == ("rango_curso", "tomate", "season"):
        return dict(f, maximo=500000.0)
    if clave == ("sintesis", "agar", "solidos"):
        return dict(f, valor_num=0.25)
    return f


def _edicion_docente(tabla: str, filas: list) -> list:
    """Filas de una tabla con los cambios del docente en plantas, demanda, modelos, calidad, desafíos, perfiles, distribuciones y curso."""
    return [_cambio_motor(tabla, _cambio_planta(tabla, f)) for f in filas]


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_plantas_y_modelos_llega_al_programa(origen, tmp_path):
    """Un cambio en una planta, una demanda, una compatibilidad, un modelo, un tamaño y una variable de calidad llega a las funciones de
    acceso y al cálculo."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        assert PG.planta("tomate")["nombre"] == "Pasta de tomate editada" and PG.planta("pellet")["nombre"] == PG.PLANTAS["pellet"]["nombre"]
        assert PG.demanda("mercado_constante")["nombre"] == "Demanda constante editada"
        assert PG.compatibilidad("tomate", "agricola_tomate") == (1, "Justificación editada")
        assert PG.compatibilidad("pellet", "mercado_constante") == PG._COMPAT["mercado_constante"]["pellet"]
        assert PT.modelos()["hot28_me3"]["nombre"] == "Modelo editado" and PT.tamanos()["chica"]["dias"] == 61
        assert PT.variante("hot28_me3|chica")["dias"] == 61
        from pat_sim.escenarios import agrozzi
        pl = agrozzi.crear().resolver()
        assert [v.sd for v in Q.variables(pl) if v.id == "brix"] == [0.5]
        assert M.demanda_mensual_agar()[0] == 50.0 and M.demanda_mensual_agar()[1:] == M.AGAR_DEMANDA_T[1:]


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_edicion_de_demanda_curso_y_sintesis_llega_al_programa(origen, tmp_path):
    """Un cambio en un perfil, una distribución, un parámetro, un rango del curso, un criterio y la síntesis simple llega al programa."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_docente):
        assert DM.listar_perfiles()[0]["nombre"] == "Tomate editado" and DM.parametros_defecto("agricola_tomate")["superficie_ha"] == 6000.0
        assert DM.parametros_defecto("agricola_fruta") == {c: p["valor"] for c, p in DM.PERFILES["agricola_fruta"]["parametros"].items()}
        assert DM.nombre_distribucion("normal") == "Normal editada" and DM.parametros_distribucion("normal")["media"] == 0.55
        assert DM.explicaciones_agar()["normal"] == "Explicación editada del agar"
        assert DM.pesos_distribucion(10, "normal") != DM.pesos_distribucion(10, "normal", {"media": 0.5})
        assert OP.criterios()[0] == ("diseno", "Diseño y balances", 20) and OP.criterios()[1:] == OP.CRITERIOS[1:]
        assert CU.rangos()["tomate"][0].maximo == 500000.0 and CU.rangos()["tomate"][1:] == CU.RANGOS["tomate"][1:]
        assert SI.balance_simple()["agar"]["solidos"] == 0.25 and SI.balance_simple()["agar"]["x"] == SI.SIMPLE["agar"]["x"]
        assert DM.generar("mercado_agar", semilla=11)["serie"][0] != DM.generar("mercado_agar", params=dict(demanda_anual_t=600.0), semilla=11)["serie"][0]


def _edicion_con_faltas(tabla: str, filas: list) -> list:
    """Filas sin un perfil, sin una distribución, sin una compatibilidad, sin un modelo y sin los parámetros de los rangos del curso."""
    if tabla == "cat_perfil_demanda":
        filas = [f for f in filas if f["id"] != "mercado_constante"]
    if tabla == "cat_distribucion_llegada":
        filas = [f for f in filas if f["id"] != "gamma"]
    if tabla == "cat_compatibilidad":
        filas = [f for f in filas if (f["planta_id"], f["demanda_id"]) != ("tomate", "agricola_tomate")]
    if tabla == "cat_parametro_defecto":
        filas = [f for f in filas if f["ambito"] not in ("rango_curso", "distribucion_llegada")]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_fila_que_falta_no_detiene_el_programa(origen, tmp_path):
    """Si el catálogo no trae un perfil, una distribución, una compatibilidad o los parámetros de una distribución, el programa usa lo del
    código para lo que falta y no se detiene."""
    with en_origen(origen, tmp_path, TABLAS, editar=_edicion_con_faltas):
        assert set(DM.perfiles()) == set(DM.PERFILES) and DM.perfiles()["mercado_constante"]["nombre"] == DM.PERFILES["mercado_constante"]["nombre"]
        assert set(DM.distribuciones()) >= set(DM.DISTRIBUCIONES) - {"gamma"}
        assert PG.compatibilidad("tomate", "agricola_tomate") == PG.compatibilidad("tomate", "agricola_tomate")
        assert DM.parametros_distribucion("normal") == {k: p["valor"] for k, p in DM.DISTRIBUCIONES["normal"]["parametros"].items()}
        assert CU.variante("ana", "tomate")["identificador"] == "ana"


def _con_generador_malo(tabla: str, filas: list) -> list:
    """Filas de cat_perfil_demanda y cat_distribucion_llegada con un generador y una densidad que no existen en motor/demanda.py."""
    if tabla == "cat_perfil_demanda":
        return [dict(f, generador="_gen_no_existe") if f["id"] == "mercado_constante" else f for f in filas]
    if tabla == "cat_distribucion_llegada":
        return [dict(f, densidad="_f_no_existe") if f["id"] == "gamma" else f for f in filas]
    return filas


@pytest.mark.parametrize("origen", ("local", "nube"))
def test_funcion_inexistente_deja_las_constantes_del_codigo(origen, tmp_path):
    """Una función generadora o de densidad que el código no tiene no se busca por nombre: quedan las constantes y el aviso."""
    with en_origen(origen, tmp_path, TABLAS, editar=_con_generador_malo):
        assert DM.perfiles() is DM.PERFILES and DM.distribuciones() is DM.DISTRIBUCIONES
        assert "no existe en motor/demanda.py" in CAT.estado()["cat_perfil_demanda"]["aviso"]
        assert "no existe en motor/demanda.py" in CAT.estado()["cat_distribucion_llegada"]["aviso"]


def test_cifras_de_agrozzi_no_cambian_con_los_catalogos_leidos(tmp_path):
    """Con los catálogos de la etapa 3 leídos de la nube, las tres cifras de referencia de la planta basada en Agrozzi son las mismas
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
    estricto(AD.demandas_genericas(F["cat_tipo_demanda"]), PG.DEMANDAS)
    estricto(AD.perfiles_demanda(F["cat_perfil_demanda"]).keys(), DM.PERFILES.keys())
    estricto(AD.explicaciones_de_agar(F["cat_distribucion_llegada"]), DM.EXPLICACION_AGAR)
    estricto(AD.rangos_del_curso(F["cat_parametro_defecto"]), CU.RANGOS)
    estricto(AD.criterios_de_operacion(F["cat_parametro_defecto"]), OP.CRITERIOS)
    estricto(AD.sintesis_simple(F["cat_parametro_defecto"]), SI.SIMPLE)
    estricto(AD.demanda_mensual_agar(F["cat_desafio"]), M.AGAR_DEMANDA_T)
    estricto(AD.modelos_tomate(F["cat_modelo_planta"]), PT.MODELOS)
    estricto(AD.modelos_agar(F["cat_modelo_planta"]), PA.MODELOS)
    estricto(AD.estados_del_mantenedor(F["cat_estado_material"]), M.semilla_estados())


def test_adaptadores_tienen_nombre_propio():
    """catalogos.catalogo guarda en su caché por tabla, versión, origen y nombre del adaptador: dos adaptadores de una misma tabla no
    pueden llamarse igual."""
    nombres = [f.__qualname__ for n, f in vars(AD).items() if callable(f) and getattr(f, "__module__", "") == AD.__name__ and not n.startswith("_")]
    assert len(nombres) == len(set(nombres)) and len(nombres) >= 20


def test_referencia_cubre_plantas_demanda_desafios_y_curso():
    """La referencia guardada trae las plantas, los modelos de tomate y agar, la demanda, los desafíos, el curso y la síntesis."""
    ref = GEN.referencia()
    assert {"plantas", "tomate", "agar", "calidad", "demanda", "desafios", "asignaciones", "curso", "sintesis"} <= set(ref)


def _funciones_largas(arbol) -> list[str]:
    """Nombres de las funciones de 30 líneas o más en un árbol de sintaxis."""
    return [n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno + 1 >= 30]


@pytest.mark.parametrize("relativa", ["pat_sim/datos/catalogos_adaptadores_etapa3.py", "tests/catalogos_etapa3_generador.py",
                                      "tests/test_catalogos_etapa3.py"])
def test_reglas_del_codigo(relativa):
    """Sintaxis de Python 3.10, título en la primera línea, sin comentarios internos, funciones de menos de 30 líneas y una descripción
    en cada función."""
    texto = (RAIZ / relativa).read_text(encoding="utf-8")
    arbol = ast.parse(texto, feature_version=(3, 10))
    assert texto.startswith("# Título: ")
    assert not [l for l in texto.splitlines()[1:] if l.lstrip().startswith("#")]
    assert _funciones_largas(arbol) == []
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef))
