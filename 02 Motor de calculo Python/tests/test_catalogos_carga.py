# Título: Pruebas de identidad de las filas de los catálogos contra las constantes del código
"""Pruebas de pat_sim/datos/catalogos_carga.py: cada tabla de catálogo se genera desde las constantes actuales y, al reconstruir la
constante desde sus filas (tests/catalogos_inversas.py), da el mismo valor y el mismo tipo de Python. Incluye casos límite: tabla vacía,
valor nulo, tipo erróneo, números no finitos, claves repetidas y llaves foráneas que no existen."""
import math

import pytest

from catalogos_inversas import estricto, filas_de_todas
import catalogos_inversas as INV
from pat_sim.datos import catalogos_carga as CC, catalogos_esquema as ES

TABLAS = list(ES.tablas())
RUBROS_MANTENEDOR = ("tomate", "pellet", "chip", "lena")


@pytest.fixture(scope="module")
def F():
    """Filas de las 34 tablas, generadas una sola vez."""
    return filas_de_todas()


@pytest.mark.parametrize("tabla", TABLAS)
def test_filas_con_las_columnas_exactas_y_tipos_normalizados(F, tabla):
    assert F[tabla], tabla
    nombres = set(ES.nombres(tabla))
    for f in F[tabla]:
        assert set(f) == nombres
        estricto(CC.normalizar(f, tabla), f)


@pytest.mark.parametrize("tabla", TABLAS)
def test_al_menos_tres_entradas_por_tabla(F, tabla):
    minimo = 2 if tabla == "cat_desafio" else 3
    assert len(F[tabla]) >= minimo


@pytest.mark.parametrize("tabla", TABLAS)
def test_llaves_foraneas_apuntan_a_filas_existentes(F, tabla):
    for col, destino, col_destino in ES.llaves_foraneas(tabla):
        existentes = {f[col_destino] for f in F[destino]}
        usados = {f[col] for f in F[tabla] if f[col] is not None}
        assert usados <= existentes, (tabla, col, sorted(usados - existentes, key=str)[:5])


def test_orden_de_carga_respeta_las_llaves_foraneas():
    orden = CC.orden_carga()
    assert sorted(orden) == sorted(TABLAS) and len(orden) == 34
    for t in orden:
        for _col, destino, _k in ES.llaves_foraneas(t):
            assert orden.index(destino) < orden.index(t)


def test_etapas_reparten_todas_las_filas(F):
    for t in TABLAS:
        por_etapa = [CC.filas(t, e) for e in CC.etapas()]
        assert sum(len(x) for x in por_etapa) == len(F[t]), t
    assert {CC.etapa_de(t) for t in TABLAS if t != "cat_parametro_defecto"} == {1, 2, 3, 4}
    assert CC.tablas_pendientes() == () and len(CC.tablas_con_filas()) == 34


def test_parametro_defecto_se_reparte_entre_las_etapas_3_y_4(F):
    e3, e4 = CC.filas("cat_parametro_defecto", 3), CC.filas("cat_parametro_defecto", 4)
    assert {f["ambito"] for f in e3} == set(CC.AMBITOS_ETAPA3) and {f["ambito"] for f in e4} == set(CC.AMBITOS_ETAPA4)
    assert len(e3) + len(e4) == len(F["cat_parametro_defecto"])
    with pytest.raises(ValueError):
        CC.etapa_de("cat_parametro_defecto")


def test_tablas_de_etapa_y_etapa_desconocida():
    assert CC.tablas_de_etapa(1)[0] == "cat_fuente" and "cat_layout_familia" in CC.tablas_de_etapa(1)
    assert "cat_parametro_defecto" in CC.tablas_de_etapa(3) and "cat_parametro_defecto" in CC.tablas_de_etapa(4)
    with pytest.raises(ValueError):
        CC.tablas_de_etapa(5)
    with pytest.raises(ValueError):
        CC.etapa_de("cat_inexistente")


def test_generacion_determinista_y_huella_independiente_del_orden(F):
    for t in ("cat_simbolo", "cat_factor_costo", "cat_parametro_defecto"):
        otra = CC.filas(t)
        estricto(otra, F[t])
        assert CC.huella(otra) == CC.huella(list(reversed(otra))) == CC.huella(F[t])


def test_huella_distingue_valor_tipo_y_tabla_vacia(F):
    a, b = [dict(F["cat_diametro_nominal"][0])], [dict(F["cat_diametro_nominal"][0], pulgadas="otra")]
    assert CC.huella(a) != CC.huella(b)
    assert CC.huella([{"x": 1}]) != CC.huella([{"x": 1.0}]) != CC.huella([{"x": True}])
    assert CC.huella([]) == CC.huella([]) and len(CC.huella([])) == 64 and CC.huella([]) != CC.huella(a)


def test_tabla_vacia_se_acepta_como_resultado_de_un_generador(monkeypatch):
    monkeypatch.setattr(CC, "_generadores", lambda: {"cat_diametro_nominal": lambda: []})
    assert CC.filas("cat_diametro_nominal") == []
    assert CC.tablas_con_filas() == ("cat_diametro_nominal",) and "cat_fuente" in CC.tablas_pendientes()
    with pytest.raises(ValueError):
        CC.filas("cat_fuente")


def test_clave_repetida_y_columnas_de_mas_dan_error(monkeypatch):
    fila = dict(dn_mm=15, pulgadas="1/2", fuente="")
    monkeypatch.setattr(CC, "_generadores", lambda: {"cat_diametro_nominal": lambda: [fila, dict(fila)]})
    with pytest.raises(ValueError):
        CC.filas("cat_diametro_nominal")
    monkeypatch.setattr(CC, "_generadores", lambda: {"cat_diametro_nominal": lambda: [dict(fila, extra=1)]})
    with pytest.raises(ValueError):
        CC.filas("cat_diametro_nominal")


def test_normalizar_convierte_tipos_y_rechaza_los_erroneos():
    base = dict(dn_mm=15, pulgadas="1/2", fuente="")
    estricto(CC.normalizar(base, "cat_diametro_nominal"), base)
    for malo in (dict(base, dn_mm=15.5), dict(base, dn_mm=True), dict(base, dn_mm="15"), dict(base, pulgadas=None), dict(base, pulgadas=3)):
        with pytest.raises(ValueError):
            CC.normalizar(malo, "cat_diametro_nominal")
    with pytest.raises(ValueError):
        CC.normalizar({k: v for k, v in base.items() if k != "fuente"}, "cat_diametro_nominal")


def test_normalizar_reales_logicos_listas_y_json():
    fila = dict(id="x", nombre="n", logica="agricola", unidad="", periodo="", inventariable=1, descripcion="", generador="g", fuente="")
    assert CC.normalizar(fila, "cat_perfil_demanda")["inventariable"] is True
    for malo in (dict(fila, inventariable=2), dict(fila, inventariable="si"), dict(fila, inventariable=None)):
        with pytest.raises(ValueError):
            CC.normalizar(malo, "cat_perfil_demanda")
    lazo = dict(variable="v", letra="T", nombre="n", parametros=("a", "b"), fuente="")
    estricto(CC.normalizar(lazo, "cat_lazo_tipico")["parametros"], ["a", "b"])
    with pytest.raises(ValueError):
        CC.normalizar(dict(lazo, parametros=["a", 1]), "cat_lazo_tipico")
    simbolo = dict(norma="ISO 10628", codigo="x", nombre="", iso_categoria=None, letra="", svg="", parametros=(1, 2), grupo_funcion=None,
                   familia_layout=None, fuente="")
    estricto(CC.normalizar(simbolo, "cat_simbolo")["parametros"], [1, 2])


def test_numeros_no_finitos_y_tipos_no_admitidos_dan_error():
    fila = dict(id="a", variable="v", referencia=1, largo_m=1, ancho_m=1, alto_m=1, exp_largo=0, exp_ancho=0, exp_alto=0, justificacion="")
    assert CC.normalizar(fila, "cat_layout_familia")["referencia"] == 1.0
    for malo in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            CC.normalizar(dict(fila, referencia=malo), "cat_layout_familia")
    with pytest.raises(ValueError):
        CC.normalizar(dict(fila, referencia="1"), "cat_layout_familia")
    with pytest.raises(ValueError):
        CC.normalizar(dict(fila, referencia=None), "cat_layout_familia")
    json_malo = dict(norma="ISO 10628", codigo="x", nombre="", iso_categoria=None, letra="", svg="", parametros={"a": math.nan},
                     grupo_funcion=None, familia_layout=None, fuente="")
    with pytest.raises(ValueError):
        CC.normalizar(json_malo, "cat_simbolo")
    with pytest.raises(ValueError):
        CC.normalizar(dict(json_malo, parametros={"a": object()}), "cat_simbolo")
    with pytest.raises(ValueError):
        CC.normalizar(dict(json_malo, parametros={1: 2}), "cat_simbolo")


def test_nulo_cero_y_texto_vacio_se_guardan_distintos():
    casos = [None, 0, 0.0, "", False, True, 1, 1.0, -0.0, "0", 450000.0, 76]
    for v in casos:
        t, n, x = CC.parametro_tipado(v)
        estricto(CC.valor_de(t, n, x), v)
    tipos = [CC.parametro_tipado(v)[0] for v in (None, 0, 0.0, "", False)]
    assert tipos == ["nulo", "int", "float", "texto", "bool"]
    assert CC.parametro_tipado("") == ("texto", None, "") and CC.parametro_tipado(None) == ("nulo", None, None)


def test_parametro_tipado_rechaza_tipos_no_admitidos_y_valor_de_los_incoherentes():
    for malo in ([1], (1,), {"a": 1}, object(), b"x"):
        with pytest.raises(ValueError):
            CC.parametro_tipado(malo)
    for args in (("float", None, None), ("color", 1.0, None), ("int", None, "x")):
        with pytest.raises(ValueError):
            CC.valor_de(*args)


def test_fila_parametro_guarda_el_tipo_y_la_lista_de_opciones():
    f = CC.fila_parametro("escenario", "x", "k", 1, 5, opciones=("a", "b"), decimales=0)
    assert (f["tipo_valor"], f["valor_num"], f["valor_texto"], f["opciones"]) == ("int", 5.0, None, ["a", "b"])
    CC.normalizar(f, "cat_parametro_defecto")


def test_fuentes_csv_y_factores(F):
    import csv as _csv
    from pat_sim.datos import bd, fuentes_indice
    from pat_sim.motor import factores_costo as FC
    leidas = []
    for ruta in (bd.CSV_FUENTES, bd.CSV_FUENTES_BIOMASA, bd.CSV_FUENTES_AGAR):
        with open(ruta, encoding="utf-8", newline="") as fh:
            leidas += list(_csv.DictReader(fh))
    csv_filas = [{k: f[k] for k in ("cita", "archivo", "doi", "url", "fecha_consulta", "nota", "sha1")} for f in F["cat_fuente"][:len(leidas)]]
    estricto(csv_filas, [{k: v for k, v in r.items() if k is not None} for r in leidas])
    estricto([dict(clave=f["clave"], referencia=f["cita"], archivo=f["archivo"], isbn=f["isbn"], doi=f["doi"], url=f["url"], verificado=f["verificado"])
              for f in F["cat_fuente"][len(leidas):]], FC.FUENTES_FACTORES)
    por_archivo = {f["archivo"]: f for f in F["cat_fuente"]}
    for cita, archivo, url, nota in fuentes_indice.EXTRAS:
        f = por_archivo[archivo]
        assert (f["cita"], f["url"], f["nota"]) == (cita, url or "", nota)
    assert len(F["cat_fuente"]) == 103


def test_citas_de_los_cuatro_ambitos(F):
    from pat_sim.catalogos import plantas_agar, plantas_genericas, plantas_tomate
    from pat_sim.motor import calculadoras
    estricto(INV.inv_citas(F, "plantas_tomate"), plantas_tomate.FUENTES)
    estricto(INV.inv_citas(F, "plantas_agar"), plantas_agar.FUENTES)
    estricto(INV.inv_citas(F, "plantas_genericas"), plantas_genericas.REFERENCIAS)
    estricto(INV.inv_citas(F, "calculadoras"), calculadoras.FUENTES)
    assert all(f["fuente_clave"] is None for f in F["cat_cita"])


def test_taxonomia_grupos_funciones_y_categorias(F):
    from pat_sim.catalogos import plantas_genericas as PG, taxonomia as TX
    from pat_sim.simbolos import iso10628 as ISO
    estricto(INV.inv_grupos(F), TX.GRUPOS if all(isinstance(g[2], tuple) for g in TX.GRUPOS) else None)
    estricto({f["id"]: f["nombre"] for f in F["cat_funcion_proceso"]}, PG.FUNCIONES)
    estricto({f["numero"]: f["nombre"] for f in F["cat_iso_categoria"]}, ISO.CATEGORIAS)
    estricto({f["numero"]: f["grupo_funcion"] for f in F["cat_iso_categoria"]}, TX.FUNCION_FAMILIA)
    assert {f["fuente"] for f in F["cat_grupo_funcion"]} == {TX.FUENTE}


def test_letras_de_las_normas(F):
    from pat_sim.simbolos import iso10628 as ISO, isa51 as ISA
    for norma, const in (("ISO 10628 equipo", ISO.LETRAS_EQUIPO), ("ISO 10628 valvula", ISO.LETRAS_VALVULA), ("ISA-5.1 primera letra", ISA.PRIMERA_LETRA),
                         ("ISA-5.1 letra sucesiva", ISA.LETRAS_SUCESIVAS), ("ISA-5.1 modificador", ISA.MODIFICADORES)):
        estricto(INV.inv_letras(F, norma), const)
    assert len(F["cat_norma_letra"]) == 76


def test_simbolos_iso_isa_y_sus_vinculos(F):
    from pat_sim.catalogos import taxonomia as TX
    from pat_sim.motor import layout as LA
    from pat_sim.simbolos import iso10628 as ISO, isa51 as ISA
    estricto(INV.inv_simbolos_iso(F), ISO.SIMBOLOS)
    estricto(INV.inv_elementos_isa(F), ISA.ELEMENTOS)
    iso = [f for f in F["cat_simbolo"] if f["norma"] == "ISO 10628"]
    estricto({f["codigo"]: f["grupo_funcion"] for f in iso if f["grupo_funcion"]}, TX.FUNCION_SIMBOLO)
    estricto({f["codigo"]: f["familia_layout"] for f in iso if f["familia_layout"]}, LA._POR_SIMBOLO)
    assert len(iso) == 76 and len(F["cat_simbolo"]) == 113


def test_svg_de_cada_elemento_isa_es_el_que_dibuja_el_codigo(F):
    from pat_sim.simbolos import isa51 as ISA
    for f in (x for x in F["cat_simbolo"] if x["norma"] == "ISA-5.1"):
        e = ISA.ELEMENTOS[f["codigo"]]
        assert f["svg"] == ISA.simbolo_svg(e["simbolo"], e["letras"], "", 30, 30, e["ubicacion"])


def test_senales_pistas_y_lazos_tipicos(F):
    from pat_sim.motor import instrumentacion as INS, validador as VA
    from pat_sim.simbolos import isa51 as ISA
    estricto({f["codigo"]: (f["nombre"], f["trazo"], f["marca"]) for f in F["cat_isa_senal"]}, ISA.SENALES)
    estricto({f["numero"]: f["texto"] for f in F["cat_isa_pista"]}, VA.ISA_GENERAL)
    estricto(INV.inv_tipicos(F), INS.TIPICOS)
    assert all("ISA" in f["fuente"] or "buena práctica" in f["fuente"].lower() for f in F["cat_isa_pista"])


def test_familias_de_layout(F):
    from pat_sim.motor import layout as LA
    estricto(INV.inv_layout(F), LA.FAMILIAS)
    assert len(F["cat_layout_familia"]) == 20


def test_referencias_de_costo_y_lineas_de_costeo(F):
    from pat_sim.motor import costeo as CO
    original = {k: INV.completar_referencia(v) for k, v in CO.REFERENCIAS.items()}
    estricto(INV.inv_referencias(F), original)
    esperada = {t: (k, n, CO.REFERENCIAS[k]["consulta"], *resto) for t, (k, n, _q, *resto) in CO._LINEA.items()}
    estricto(INV.inv_linea(F), esperada)
    distintas = {t for t, v in CO._LINEA.items() if v[2] != CO.REFERENCIAS[v[0]]["consulta"]}
    assert distintas == {"secador_agar", "molino_agar", "envasado_agar"}
    derivadas = {k for k, v in CO.REFERENCIAS.items() if "cepci" in v or "por_metro" in v}
    assert derivadas == {"caldera_gas", "generador_biomasa", "caneria", "cable_electrico"}
    assert all(CO.REFERENCIAS[k]["cepci"] == CO.CEPCI_ENE_2010 for k in ("caldera_gas", "generador_biomasa"))
    assert all(CO.REFERENCIAS[k]["por_metro"] is True for k in ("caneria", "cable_electrico"))


def test_diametros_nominales(F):
    from pat_sim.motor import costeo as CO
    estricto({f["dn_mm"]: f["pulgadas"] for f in F["cat_diametro_nominal"]}, CO.DN_PULG)
    assert all(f["fuente"].startswith("Supuesto") for f in F["cat_diametro_nominal"])


def test_tipos_de_equipo_simbolos_nombres_unidades_y_claves(F):
    from pat_sim.catalogos import plantas_genericas as PG, registro
    from pat_sim.datos import referencia_equipos_datos as RD
    estricto(INV.inv_simbolo_propio(F), PG.SIMBOLO_PROPIO)
    nombres, unidades, claves = INV.inv_nombre_unidad_clave(F)
    estricto(nombres, RD.NOMBRE_TIPO)
    estricto(unidades, RD.UNIDAD_TIPO)
    sin_referencia = {t: c for t, c in RD.CLAVE_COSTEO.items() if t not in claves}
    estricto({**claves, **sin_referencia}, RD.CLAVE_COSTEO)
    assert set(sin_referencia) == {"estanque_pulmon", "torre_enfriamiento"}
    assert {e["tipo"] for e in F["cat_equipo"] if e["clase_en_codigo"]} == set(registro.TIPOS)
    assert len(F["cat_equipo"]) == 113


def test_familias_de_costo_por_clave(F):
    from pat_sim.motor import factores_costo as FC
    estricto(INV.inv_familias_costo(F), FC.FAMILIAS)


def test_clave_de_costeo_distinta_en_dos_lugares_detiene_la_carga(monkeypatch):
    from pat_sim.datos import catalogos_filas_etapa2 as E2, referencia_equipos_datos as RD
    monkeypatch.setitem(RD.CLAVE_COSTEO, "hot_break", "otra_clave")
    with pytest.raises(ValueError):
        E2.equipos()


def test_equipos_de_referencia_y_tamanos_comerciales(F):
    from pat_sim.datos import mantenedor as M, referencia_equipos_datos as RD
    estricto(INV.inv_filas_referencia(F), RD.FILAS)
    estricto(INV.inv_tamanos_comerciales(F), M.TAMANOS_COMERCIALES if "generico" in M.TAMANOS_COMERCIALES else None)
    assert len(F["cat_equipo_referencia"]) == 52 and len(F["cat_tamano_comercial"]) == 99
    assert [f["id"] for f in F["cat_equipo_referencia"]] == list(range(1, 53))


def test_factores_de_lang_hand_turton_y_desglose(F):
    from pat_sim.motor import factores_costo as FC
    estricto(INV.inv_lang(F), FC.LANG)
    estricto(INV.inv_hand(F), FC.HAND)
    estricto(INV.inv_turton(F), FC.TURTON_BM)
    estricto(INV.inv_desglose(F), FC.DESGLOSE_PTW)


def test_factores_de_operacion_metodos_y_clases_aace(F):
    from pat_sim.motor import factores_costo as FC, internacion as IN
    estricto(INV.inv_om(F), FC.OM)
    estricto(INV.inv_metodos(F), FC.METODOS)
    estricto(INV.inv_clases(F), IN.CLASES)
    assert {f["metodo"] for f in F["cat_factor_costo"]} == {"lang", "hand", "turton_bm", "desglose_ptw", "om", "metodos", "aace_clase"}


def test_paises_y_parametros_de_internacion(F):
    from pat_sim.motor import internacion as IN
    estricto(INV.inv_paises(F), IN.PAISES)
    estricto(INV.inv_parametros_internacion(F), IN.PARAMETROS)


def test_parametros_globales_del_mantenedor_y_economia(F):
    from pat_sim.datos import mantenedor as M
    from pat_sim.motor import libro_planta as LP
    estricto(INV.inv_semilla_parametros(F), M.semilla_parametros())
    por_clave = {f["clave"]: f for f in F["cat_parametro_global"]}
    for clave, _nombre, _unidad, valor, _fuente, minimo, maximo, entero in LP.ECONOMIA:
        equivalente = {"precio_gas": "henry_hub", "dolar": "dolar", "tasa": "tasa_descuento", "anios": "anios_evaluacion",
                       "precio_biomasa": "precio_biomasa"}.get(clave)
        if equivalente:
            f = por_clave[equivalente]
            assert (f["valor_num"], f["minimo"], f["maximo"], f["tipo_valor"] == "int") == (float(valor), float(minimo), float(maximo), entero)


def test_economia_distinta_del_mantenedor_detiene_la_carga(monkeypatch):
    from pat_sim.datos import catalogos_filas_etapa2 as E2
    from pat_sim.motor import libro_planta as LP
    cambiada = [(c, n, u, v + 1 if c == "dolar" else v, f, lo, hi, e) for c, n, u, v, f, lo, hi, e in LP.ECONOMIA]
    monkeypatch.setattr(LP, "ECONOMIA", cambiada)
    with pytest.raises(ValueError):
        E2.parametros_globales()


def test_demandas_y_plantas_con_sus_operaciones_y_estados(F):
    from pat_sim.catalogos import plantas_genericas as PG
    estricto(INV.inv_demandas(F), PG._DEMANDAS)
    estricto(INV.inv_plantas(F, RUBROS_MANTENEDOR), PG._PLANTAS)
    assert len(F["cat_operacion_tipo"]) == 78 and len(F["cat_estado_material"]) == 78


def test_compatibilidad_igual_a_la_funcion_del_codigo_y_a_las_70_explicitas(F):
    from pat_sim.catalogos import plantas_genericas as PG
    filas = {(f["planta_id"], f["demanda_id"]): f for f in F["cat_compatibilidad"]}
    assert len(filas) == 100
    for (p, d), f in filas.items():
        estricto((f["nivel"], f["justificacion"]), PG.compatibilidad(p, d))
    explicitas = {(p, d): v for d, por_planta in PG._COMPAT.items() for p, v in por_planta.items()}
    assert len(explicitas) == 70
    for k, v in explicitas.items():
        estricto((filas[k]["nivel"], filas[k]["justificacion"]), v)


def test_estados_y_precedencia_del_mantenedor(F):
    from pat_sim.datos import mantenedor as M
    estricto(INV.inv_estados(F, RUBROS_MANTENEDOR), M._ESTADOS)
    estricto(INV.inv_precedencia(F), M._PRECEDENCIA)
    reales = [dict(e) for e in F["cat_estado_material"] if e["rubro"] in RUBROS_MANTENEDOR]
    assert all(isinstance(e["orden"], float) and e["orden"].is_integer() for e in reales)
    estricto([dict(e, orden=int(e["orden"])) for e in reales], M.semilla_estados())
    estricto(F["cat_precedencia"], M.semilla_precedencia())


def test_perfiles_de_demanda_y_distribuciones_de_llegada(F):
    from pat_sim.motor import demanda as D
    sin_metodo = {k: {c: v for c, v in p.items() if c != "metodo"} for k, p in D.PERFILES.items()}
    estricto(INV.inv_perfiles(F), sin_metodo)
    assert sorted(k for k, p in D.PERFILES.items() if "metodo" in p) == ["exportacion_ventana", "mercado_agar", "mercado_impulsos"]
    distribuciones, agar = INV.inv_distribuciones(F)
    estricto(distribuciones, D.DISTRIBUCIONES)
    estricto(agar, D.EXPLICACION_AGAR)


def test_rangos_del_curso_criterios_de_operacion_y_sintesis(F):
    import dataclasses
    from pat_sim.motor import curso, operacion, sintesis
    estricto(INV.inv_rangos(F), {k: [dataclasses.astuple(r) for r in v] for k, v in curso.RANGOS.items()})
    estricto(INV.inv_criterios(F), operacion.CRITERIOS)
    estricto(INV.inv_sintesis(F), sintesis.SIMPLE)


def test_modelos_y_tamanos_de_tomate_y_agar(F):
    from pat_sim.catalogos import plantas_agar as PA, plantas_tomate as PT
    estricto(INV.inv_modelos(F, "tomate", True), PT._MODELOS)
    estricto(INV.inv_modelos(F, "tomate", False), PT._VARIANTES)
    estricto(INV.inv_modelos(F, "agar", True), PA._MODELOS)
    estricto(INV.inv_fuente_de_agar(F), PA._FUENTE_DE)
    estricto(INV.inv_tamanos(F, "tomate", "temporada_t", PT.FUENTES), PT._TAMANOS)
    estricto(INV.inv_tamanos(F, "agar", "agar_t_ano", PA.FUENTES), PA._TAMANOS)


def test_un_solo_modelo_base_por_familia_y_ids_sin_choque(F):
    base = [(f["familia"], f["id"]) for f in F["cat_modelo_planta"] if f["es_base"]]
    assert sorted(base) == [("agar", "base"), ("tomate", "agrozzi")]
    assert all(f["id"].startswith("legada_") for f in F["cat_modelo_planta"] if not f["vigente"])


def test_desafios_y_variables_de_calidad(F):
    from pat_sim.catalogos import calidad as CQ
    from pat_sim.datos import mantenedor as M
    from pat_sim.escenarios import agar, agrozzi, pellet
    estricto(INV.inv_desafios(F), INV.sin_numpy(M.semilla_desafios()))
    def sin_planta(vs):
        """Variables de calidad como diccionarios, sin el equipo de control ni la consigna, que no se guardan."""
        return [{k: v for k, v in x.a_dict().items() if k not in ("equipo_control", "consigna")} for x in vs]
    estricto(INV.inv_variables_calidad(F, ("tomate",)), sin_planta(CQ.variables_tomate(agrozzi.crear())))
    biomasa = CQ.variables_biomasa(pellet.crear())
    estricto(INV.inv_variables_calidad(F, ("biomasa", "enplus")), sin_planta(biomasa))
    estricto(INV.inv_variables_calidad(F, ("agar",)), sin_planta(CQ.variables_agar(agar.crear())))
    assert len(F["cat_calidad_variable"]) == 12


def test_parametros_por_defecto_de_cada_equipo(F):
    from pat_sim.catalogos.registro import TIPOS
    reconstruido = INV.inv_parametros_equipo(F)
    assert set(reconstruido) == set(TIPOS) and sum(len(v) for v in reconstruido.values()) == 366
    for tipo, cls in TIPOS.items():
        estricto(INV.limites_reales(reconstruido[tipo]), INV.limites_reales([p.a_dict() for p in cls.params_base]))


def test_parametros_de_los_cinco_escenarios(F):
    from pat_sim.escenarios import agar, agrozzi, chip, lena, pellet
    for modulo in (agrozzi, pellet, chip, lena, agar):
        base, params = INV.inv_escenario(F, modulo.__name__.rsplit(".", 1)[-1])
        estricto(base, modulo.BASE)
        estricto(params, [tuple(p) for p in getattr(modulo, "PARAMS", [])])


def test_temporada_modelo_dinamico_y_holguras(F):
    import dataclasses
    from pat_sim.escenarios import capacidades
    from pat_sim.motor import dinamico, temporada
    estricto(INV.inv_temporada(F), {k: [dataclasses.astuple(s) for s in v] for k, v in temporada.SUPUESTOS.items()})
    for rubro, datos in dinamico.SUPUESTOS.items():
        estricto(INV.inv_dinamico(F, rubro), datos)
    estricto(INV.inv_dinamico(F, "cargas"), dinamico.SUPUESTOS_CARGAS)
    estricto(INV.inv_holguras(F), capacidades.HOLGURAS)


def test_parametro_con_solo_justificacion_se_guarda_con_tipo_nulo(F):
    solo = [f for f in F["cat_parametro_defecto"] if f["ambito"] == "dinamico" and f["tipo_valor"] == "nulo"]
    assert [f["clave"] for f in solo] == ["Nc"] and solo[0]["valor_num"] is None and solo[0]["justificacion"]


def test_total_de_filas_y_resumen_por_tabla(F):
    assert sum(len(v) for v in F.values()) == 2081
    assert {t: len(f) for t, f in F.items()}["cat_parametro_defecto"] == 317
