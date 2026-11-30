# Título: División de las funciones largas del motor en funciones privadas de hasta 60 líneas, con firmas y resultados intactos
"""División de las funciones largas del motor (plano_detalle, linea_fluida, lienzo, red_intercambio, lamina, temporada, validador, tablero,
sintesis, layout y costo_total): ninguna función de esos módulos pasa de 60 líneas salvo seis ya existentes menores de 100, las firmas
públicas no cambian y las funciones divididas siguen entregando su resultado en los escenarios."""
import ast
import importlib
import inspect

import pytest

MODULOS = ("plano_detalle", "linea_fluida", "lienzo", "red_intercambio", "lamina", "temporada", "validador", "tablero", "sintesis",
           "layout", "costo_total")
PREVIAS = {("plano_detalle", "a_svg"): 61, ("lienzo", "_datos_lienzo"): 94, ("red_intercambio", "diagrama_rejilla_svg"): 89,
           ("temporada", "programa_temporada"): 85, ("validador", "revisar_lazos"): 89, ("sintesis", "_construir"): 89}
FIRMAS = {
    ("plano_detalle", "_construir"): ["lay", "ids", "pos", "dims", "red", "nombres", "bombas"],
    ("plano_detalle", "simbolo"): ["forma", "L", "W", "efectos"],
    ("linea_fluida", "simular_linea"): ["pl", "horas", "tick_min", "semilla", "fallas", "tanques", "programa", "muestra_min",
                                        "alimentacion_t_h"],
    ("lienzo", "aplicar_evento"): ["pl", "ev", "tipos", "precedencia", "libre"],
    ("red_intercambio", "disenar_red"): ["m", "biomasa", "U"],
    ("lamina", "generar_lamina"): ["lay", "nombres", "formato", "escala", "proyecto", "titulo", "fecha", "numero_plano", "revision", "plano",
                                   "modo", "capas", "autor"],
    ("temporada", "llegadas_temporada"): ["pl", "semilla", "camion_t", "cv_servicio", "pico", "ancho", "umbral_h", "tasa_h", "capacidad_t_h",
                                          "base", "programa", "dist_descarga"],
    ("validador", "revisar_ficticia"): ["pl", "motivo", "precedencia"],
    ("tablero", "construir"): ["i", "ctx"],
    ("sintesis", "armar_planta"): ["tipo_planta_id", "demanda", "criterio", "percentil", "factor_servicio", "alternativas", "catalogo",
                                   "economia", "desafio", "semilla", "variante"],
    ("layout", "_rotulos_vista"): ["orden", "X", "Z", "s", "ocupado", "W"],
    ("costo_total", "costo_total_opcion"): ["opcion", "requerida", "horas", "economia"],
}


def _funciones(nombre):
    mod = importlib.import_module(f"pat_sim.motor.{nombre}")
    arbol = ast.parse(open(mod.__file__, encoding="utf-8").read())
    return mod, [n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


@pytest.mark.parametrize("nombre", MODULOS)
def test_ninguna_funcion_pasa_de_60_lineas(nombre):
    _mod, funs = _funciones(nombre)
    largas = {f.name: f.end_lineno - f.lineno + 1 for f in funs if f.end_lineno - f.lineno + 1 > 60}
    esperadas = {n: v for (m, n), v in PREVIAS.items() if m == nombre}
    assert set(largas) <= set(esperadas), largas
    for n, v in largas.items():
        assert v <= esperadas[n], (n, v)


@pytest.mark.parametrize("nombre", MODULOS)
def test_las_funciones_nuevas_son_privadas_y_tienen_docstring(nombre):
    _mod, funs = _funciones(nombre)
    publicas_divididas = {n for (m, n) in FIRMAS if m == nombre}
    for f in funs:
        if f.name.startswith("_") and f.name not in publicas_divididas and f.col_offset == 0:
            assert ast.get_docstring(f), f"{nombre}.{f.name} sin docstring"


@pytest.mark.parametrize("clave", list(FIRMAS))
def test_firmas_publicas_sin_cambios(clave):
    modulo, nombre = clave
    mod = importlib.import_module(f"pat_sim.motor.{modulo}")
    assert list(inspect.signature(getattr(mod, nombre)).parameters) == FIRMAS[clave]


def test_llegadas_temporada_reproducible_con_la_misma_semilla():
    from pat_sim.escenarios import agrozzi
    from pat_sim.motor import temporada as TM
    pl = agrozzi.crear()
    pl.resolver()
    a = TM.llegadas_temporada(pl, semilla=3)
    b = TM.llegadas_temporada(pl, semilla=3)
    assert a == b
    assert a["camiones"] > 0 and len(a["dias"]) > 0
    assert abs(a["total_llegada_t"] - a["total_procesado_t"] - a["total_degradado_t"] - a["cola_final_t"]) < 1e-6


def test_lamina_de_planta_vacia_y_de_agrozzi():
    from pat_sim.escenarios import agrozzi
    from pat_sim.motor import layout as LY, lamina as LM
    vacia = LM.generar_lamina(None)
    assert vacia["escala_txt"] == "1:100" and vacia["avisos"] and vacia["prims"]
    pl = agrozzi.crear()
    pl.resolver()
    lay = LY.estado_layout(pl)
    nombres = {k: e.nombre for k, e in pl.equipos.items()}
    lam = LM.generar_lamina(lay, nombres, "A1")
    assert lam["formato"] == "A1" and lam["prims"] and lam["escala"] in (50, 100, 200, 500, 1000)


def test_armar_planta_deja_la_sintesis_en_la_planta():
    from pat_sim.motor import sintesis as SN
    pl = SN.armar_planta("pellet", alternativas=False)
    assert pl.resuelta
    assert pl._p["tipo_planta"] == "pellet"
    assert pl._p["sintesis"]["tipo_planta"] == "pellet" and pl._p["sintesis"]["decisiones"]


def test_vista_del_layout_con_rotulos_que_chocan():
    from pat_sim.motor import layout as LY
    items = [(0.0, 2.0, 3.0, "AA", "cerca"), (2.0, 4.0, 3.0, "BB", "lejos"), (1.0, 5.0, 5.0, "CC", "corte"), (3.0, 7.0, 2.0, "DD", "electrico")]
    svg = LY._vista(items, "Vista", "x (m)", 6.0, cables=[[(0.0, 2.0), (6.0, 2.0)]], h_bandeja=4.0)
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>") and "AA" in svg and "DD" in svg


# ---------------------------------------------------------------------------------------------------------------------------------
# Funciones de costeo (C3c): factores_costo.aplicar y libro_planta.validar
# ---------------------------------------------------------------------------------------------------------------------------------
import copy
import hashlib
import math

MODULOS_COSTEO = ("factores_costo", "libro_planta")
PREVIAS_COSTEO = {("libro_planta", "plantilla_xlsx"): 83}
FIRMAS_COSTEO = {
    ("factores_costo", "aplicar"): ["metodo", "filas", "f_inst", "tipo", "lang_fuente", "material", "P_barg", "precio_en_material",
                                    "ampliacion", "incluir_terreno", "entrega_pct"],
    ("libro_planta", "validar"): ["pl", "tablas", "temporada", "economia", "datos_medidos"],
}
ESCENARIOS_COSTEO = ("agrozzi", "pellet", "chip", "lena", "agar")
METODOS_COSTEO = ("factor_unico", "lang", "hand", "modulo_desnudo", "desglose")
OPCIONES_COSTEO = (dict(), dict(entrega_pct=10.0), dict(incluir_terreno=False, tipo="fluidos"),
                   dict(material="carbono", precio_en_material=False, P_barg=50.0, ampliacion=True),
                   dict(lang_fuente="ptw_capital_total", tipo="solidos"), dict(f_inst=2.0, tipo="mixta", P_barg=500.0))
DM_COSTEO = {"descarga_h": [1.1, 0.9, 1.3, 1.0, 1.2, 0.8], "falla_h": [3.0, 5.5, 2.0, 7.25, 4.0]}

# Huellas (sha256 de la representación, 16 primeros caracteres) de los resultados que daban las dos funciones antes de dividirlas.
# En HUELLAS_APLICAR el total se compara con tolerancia relativa TOL_TOTAL y la huella se calcula con los decimales redondeados a
# CIFRAS_HUELLA cifras significativas: el último bit de una suma cambia entre versiones de Python y NumPy (Windows 3.12, nube 3.13).
HUELLAS_APLICAR = {
    'agrozzi': {'factor_unico': ('56493474.70231786', '55215cff3b8d650c'), 'lang': ('106900262.31596379', 'c1066fdc52128b9f'), 'hand': ('75009580.57313938', 'c048a036fd72fc78'), 'modulo_desnudo': ('71154953.90465991', '7d10fd124339f711'), 'desglose': ('108930014.13208969', '190483f65d727d7b')},
    'pellet': {'factor_unico': ('14017972.762326937', '453f4f14173775f0'), 'lang': ('17382286.225285403', 'cb80f75e68063ba4'), 'hand': ('13867193.412203293', 'c56aa86ca1d1a34d'), 'modulo_desnudo': ('18710023.52210552', '4068bb2bb64976f9'), 'desglose': ('21699821.8360821', '7b8edf9dc2ae4a20')},
    'chip': {'factor_unico': ('16842909.110017404', 'd90e7b9ce7957940'), 'lang': ('20885207.29642158', '50c64ac946c60773'), 'hand': ('16673266.519148774', 'a322aca90edcbfda'), 'modulo_desnudo': ('22860474.48509866', '69cab52ef6948138'), 'desglose': ('26072823.30230694', '83f3dd9232c6dbe2')},
    'lena': {'factor_unico': ('5565426.309516941', 'db8b8b747d022045'), 'lang': ('6901128.623801007', 'a1f705b1c033796b'), 'hand': ('5458256.272343329', '78e3ff60f58fc869'), 'modulo_desnudo': ('7925874.970137751', '37abcba33d9732c0'), 'desglose': ('8615279.927132225', 'a83d0241ba233602')},
    'agar': {'factor_unico': ('1556646.0991263192', '9348cfb75558af18'), 'lang': ('2246068.184143412', 'af181b31ea47fd72'), 'hand': ('1602847.0472091243', 'd2bdb93536340569'), 'modulo_desnudo': ('1810506.8853336438', '3b6a67fd526718b2'), 'desglose': ('2555443.967083276', '25541a1de27564c7')},
}
HUELLAS_VALIDAR = {
    'agrozzi': '16f054fea72f81d7',
    'pellet': '106614d1c5eb1e5b',
    'chip': 'f9cc9d9295e163cc',
    'lena': '012b67da05bd6ccf',
    'agar': 'd4bbfc0b289ce0ff',
    'vacia_tomate': '939d12525918907a',
    'vacia_pellet': '8fe9475223345cee',
    'vacia_chip': 'f65c8c7e0a69d71d',
    'vacia_lena': '6b19c363f15b283a',
}


TOL_TOTAL = 1e-12
CIFRAS_HUELLA = 10


def _redondear(objeto, cifras: int = CIFRAS_HUELLA):
    """Copia del objeto con cada decimal redondeado a `cifras` cifras significativas (listas, tuplas y diccionarios anidados)."""
    if isinstance(objeto, float):
        return float(f"{objeto:.{cifras}g}")
    if isinstance(objeto, dict):
        return {k: _redondear(v, cifras) for k, v in objeto.items()}
    if isinstance(objeto, (list, tuple)):
        return type(objeto)(_redondear(v, cifras) for v in objeto)
    return objeto


def _huella(objeto) -> str:
    """Huella de 16 caracteres de la representación exacta del objeto (los decimales se comparan bit a bit)."""
    return hashlib.sha256(repr(objeto).encode("utf-8")).hexdigest()[:16]


def _planta_escenario(nombre):
    from pat_sim.escenarios import agrozzi, pellet, chip, lena, agar
    return {"agrozzi": agrozzi, "pellet": pellet, "chip": chip, "lena": lena, "agar": agar}[nombre].crear()


def _planta_vacia(rubro):
    from pat_sim.motor import desafio as DS
    return DS.planta_vacia(dict(titulo="Prueba " + rubro, enunciado="x", producto="X", rubro=rubro,
                                demanda=dict(periodo="mes", unidad="t", valores=[10, 20], fuente="Supuesto"), precios=[]))


def _huellas_aplicar(nombre) -> dict:
    """Huella de aplicar para cada método de costeo, sumando una lista fija de opciones, sobre las filas de costeo del escenario."""
    from pat_sim.motor import costeo, factores_costo as FC
    pl = _planta_escenario(nombre)
    pl.resolver()
    filas = costeo.costear(pl)["filas"]
    return {m: (FC.aplicar(m, filas)["total_usd"], _huella(_redondear([FC.aplicar(m, filas, **kw) for kw in OPCIONES_COSTEO])))
            for m in METODOS_COSTEO}


def _poner(t, hoja, clave, valor):
    for f in t[hoja]:
        if f and f[0] == clave:
            f[2] = valor
            return
    raise AssertionError((hoja, clave))


def _variantes_libro(t) -> dict:
    """Libros derivados de t con un cambio o una falla cada uno: hojas ausentes, celdas fuera de rango o ilegibles, filas vacías,
    series cortas y rubro distinto."""
    out = {"base": copy.deepcopy(t), "tablas_vacias": {}}
    for hoja in t:
        u = copy.deepcopy(t)
        del u[hoja]
        out["sin_" + hoja] = u
        u = copy.deepcopy(t)
        u[hoja] = u[hoja][4:]
        out["sin_encabezado_" + hoja] = u
    if len(t["Parametros"]) > 5:
        for nombre, col, valor in (("doble", 4, None), ("texto", 4, "abc"), ("unidad_rara", 5, "xx"), ("equipo_inexistente", 0, "ZZ"),
                                   ("fuente_nueva", 6, "Fuente de prueba"), ("negativo", 4, -1.0), ("enorme", 4, 1e12)):
            u = copy.deepcopy(t)
            fila = u["Parametros"][4]
            fila[col] = fila[col] * 2 if valor is None and isinstance(fila[col], (int, float)) else valor
            out["param_" + nombre] = u
    for hoja, clave, valor in (("Temporada", "camion", 1e9), ("Temporada", "base", "linea"), ("Temporada", "base", "otra"),
                               ("Temporada", "semilla", 3.5), ("Temporada", "con_programa", "no"), ("Temporada", "tasa", None),
                               ("Temporada", "umbral", "x"), ("Economia", "tasa", 5), ("Economia", "tasa", 0.3), ("Economia", "anios", "x"),
                               ("Economia", "anios", 12.5), ("Economia", "dolar", None), ("Economia", "inversion", -3.0),
                               ("Economia", "precio_gas", 3.0)):
        u = copy.deepcopy(t)
        try:
            _poner(u, hoja, clave, valor)
        except AssertionError:
            continue
        out[f"{hoja}_{clave}_{valor!r}"] = u
    for hoja in ("Temporada", "Economia", "Parametros"):
        u = copy.deepcopy(t)
        u[hoja].insert(5, [])
        u[hoja].insert(7, ["", None])
        out["filas_vacias_" + hoja] = u
    u = copy.deepcopy(t)
    u["Datos medidos"] = u["Datos medidos"][:7]
    out["datos_cortos"] = u
    u = copy.deepcopy(t)
    u["Datos medidos"] = [["descarga_h", "falla_h"], [1.0, -2.0], [2.0, "x"], [3.0, 4.0], [4.0, 5.0], [5.0, 6.0]]
    out["datos_con_errores"] = u
    u = copy.deepcopy(t)
    for f in u["Leame"]:
        if f and f[0] == "Rubro":
            f[1] = "otro"
    out["rubro_otro"] = u
    return out


EXTRAS_LIBRO = (dict(), dict(temporada=dict(semilla=7, base="linea"), economia=dict(tasa=0.2, anios=10), datos_medidos=DM_COSTEO))


def _huellas_validar(pl) -> str:
    """Huella de validar sobre las variantes del libro de la planta, con y sin los valores actuales de la sesión."""
    from pat_sim.motor import libro_planta as LP
    t = LP.leer_xlsx(LP.plantilla_xlsx(pl, datos_medidos=DM_COSTEO, fecha="02-11-2026"))
    return _huella([(k, LP.validar(pl, v, **ex)) for k, v in _variantes_libro(t).items() for ex in EXTRAS_LIBRO])


@pytest.mark.parametrize("nombre", MODULOS_COSTEO)
def test_costeo_ninguna_funcion_pasa_de_60_lineas(nombre):
    _mod, funs = _funciones(nombre)
    largas = {f.name: f.end_lineno - f.lineno + 1 for f in funs if f.end_lineno - f.lineno + 1 > 60}
    esperadas = {n: v for (m, n), v in PREVIAS_COSTEO.items() if m == nombre}
    assert set(largas) <= set(esperadas), largas
    for n, v in largas.items():
        assert v <= esperadas[n], (n, v)


@pytest.mark.parametrize("nombre", MODULOS_COSTEO)
def test_costeo_las_funciones_nuevas_son_privadas_y_tienen_docstring(nombre):
    _mod, funs = _funciones(nombre)
    publicas_divididas = {n for (m, n) in FIRMAS_COSTEO if m == nombre}
    for f in funs:
        if f.name.startswith("_") and f.name not in publicas_divididas and f.col_offset == 0:
            doc = ast.get_docstring(f)
            assert doc, f"{nombre}.{f.name} sin docstring"


@pytest.mark.parametrize("clave", list(FIRMAS_COSTEO))
def test_costeo_firmas_publicas_sin_cambios(clave):
    modulo, nombre = clave
    mod = importlib.import_module(f"pat_sim.motor.{modulo}")
    assert list(inspect.signature(getattr(mod, nombre)).parameters) == FIRMAS_COSTEO[clave]


def test_costeo_las_funciones_nuevas_de_aplicar_y_validar_existen_y_son_cortas():
    esperadas = {"factores_costo": ("_aplicar_factor_unico", "_base_sin_granel", "_desglose_lang", "_desglose_ptw_por_items",
                                    "_inversion_lang_o_desglose", "_inversion_hand", "_inversion_turton"),
                 "libro_planta": ("_avisar_rubro", "_validar_hojas_de_equipos", "_validar_temporada", "_validar_economia",
                                  "_validar_datos_medidos")}
    for modulo, nombres in esperadas.items():
        _mod, funs = _funciones(modulo)
        largos = {f.name: f.end_lineno - f.lineno + 1 for f in funs}
        for n in nombres:
            assert n in largos and largos[n] <= 60, (modulo, n)
        publica = "aplicar" if modulo == "factores_costo" else "validar"
        assert largos[publica] <= 60


@pytest.mark.parametrize("escenario", ESCENARIOS_COSTEO)
def test_aplicar_da_los_mismos_resultados_en_los_escenarios(escenario):
    from pat_sim.motor import costeo, factores_costo as FC
    got = _huellas_aplicar(escenario)
    esperado = HUELLAS_APLICAR[escenario]
    assert got.keys() == esperado.keys(), got
    for metodo, (total, huella) in esperado.items():
        assert math.isclose(got[metodo][0], float(total), rel_tol=TOL_TOTAL), (metodo, got[metodo][0], total)
        assert got[metodo][1] == huella, (metodo, got[metodo][1])
    pl = _planta_escenario(escenario)
    pl.resolver()
    filas = costeo.costear(pl)["filas"]
    fu = FC.aplicar("factor_unico", filas)
    assert fu["total_usd"] == fu["base_usd"] * FC.costos.F_INSTALACION and fu["excluidos_usd"] == 0.0
    for m in METODOS_COSTEO:
        r = FC.aplicar(m, filas)
        assert list(r) == ["metodo", "nombre", "fuente", "categoria", "tipo_planta", "base_usd", "excluidos_usd", "total_usd",
                           "factor_efectivo", "recuperacion_usd", "desglose", "por_equipo", "avisos"]
        assert len(r["por_equipo"]) == len(filas) and r["total_usd"] > 0


def test_aplicar_con_lista_vacia_y_metodo_desconocido():
    from pat_sim.motor import factores_costo as FC
    for m in METODOS_COSTEO:
        r = FC.aplicar(m, [])
        assert r["base_usd"] == 0.0 and r["total_usd"] == 0.0 and r["por_equipo"] == []
        assert r["factor_efectivo"] == (FC.costos.F_INSTALACION if m == "factor_unico" else 0.0)
    with pytest.raises(ValueError):
        FC.aplicar("inventado", [])


@pytest.mark.parametrize("escenario", ESCENARIOS_COSTEO)
def test_validar_da_los_mismos_resultados_en_los_escenarios(escenario):
    from pat_sim.motor import libro_planta as LP
    pl = _planta_escenario(escenario)
    assert _huellas_validar(pl) == HUELLAS_VALIDAR[escenario]
    t = LP.leer_xlsx(LP.plantilla_xlsx(pl, datos_medidos=DM_COSTEO, fecha="02-11-2026"))
    v = LP.validar(pl, t, datos_medidos=DM_COSTEO)
    assert v["errores"] == [] and v["cambios"] == [] and v["planta"] == [] and v["rubro"] == pl.rubro
    assert list(v) == ["cambios", "errores", "avisos", "planta", "temporada", "economia", "datos_medidos", "rubro"]


@pytest.mark.parametrize("rubro", ["tomate", "pellet", "chip", "lena"])
def test_validar_con_planta_vacia_de_cada_rubro(rubro):
    pl = _planta_vacia(rubro)
    assert _huellas_validar(pl) == HUELLAS_VALIDAR["vacia_" + rubro]


def test_validar_sin_hojas_avisa_hoja_por_hoja():
    from pat_sim.motor import libro_planta as LP
    pl = _planta_escenario("pellet")
    v = LP.validar(pl, {})
    assert v["errores"] == [] and v["cambios"] == [] and v["temporada"] is None and v["economia"] is None and v["datos_medidos"] is None
    assert len(v["avisos"]) == 5 and v["avisos"][0].startswith("El libro no trae la hoja Parametros")
