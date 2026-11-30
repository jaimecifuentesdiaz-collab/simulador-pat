# Título: Reconstrucción de las constantes de los catálogos desde las filas, para las pruebas de identidad
"""Reconstruye cada constante de catálogo del código a partir de las filas de pat_sim.datos.catalogos_carga.

Es lo que harán los adaptadores de lectura: devuelven la misma estructura que hoy está escrita en el código, con los mismos valores
y los mismos tipos de Python (float, int, bool, tupla o lista). Las pruebas las comparan con la constante original con estricto().
Las filas de entrada son un diccionario {tabla: lista de filas}, que arma filas_de_todas()."""
from __future__ import annotations

from pat_sim.datos import catalogos_carga as CC


def estricto(a, b, ruta: str = "valor") -> None:
    """Falla si a y b difieren en valor o en tipo de Python, incluso dentro de listas, tuplas y diccionarios."""
    assert type(a) is type(b), f"{ruta}: tipo {type(a).__name__} frente a {type(b).__name__} ({a!r} frente a {b!r})"
    if isinstance(a, dict):
        assert set(a) == set(b), f"{ruta}: claves distintas {sorted(set(a) ^ set(b), key=str)}"
        for k in a:
            estricto(a[k], b[k], f"{ruta}[{k!r}]")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), f"{ruta}: largo {len(a)} frente a {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            estricto(x, y, f"{ruta}[{i}]")
    else:
        assert a == b, f"{ruta}: {a!r} frente a {b!r}"


def filas_de_todas() -> dict[str, list[dict]]:
    """Filas de las 34 tablas, generadas desde el código."""
    return {t: CC.filas(t) for t in CC.orden_carga()}


def _grupo(filas: list[dict], clave: str) -> dict[str, list[dict]]:
    """Agrupa filas por el valor de una columna, conservando el orden."""
    salida: dict = {}
    for f in filas:
        salida.setdefault(f[clave], []).append(f)
    return salida


def inv_grupos(F) -> list:
    """GRUPOS de taxonomia: (id, nombre, funciones del grupo en el orden de cat_funcion_proceso)."""
    por_grupo = _grupo(F["cat_funcion_proceso"], "grupo_id")
    return [(g["id"], g["nombre"], tuple(f["id"] for f in por_grupo.get(g["id"], []))) for g in sorted(F["cat_grupo_funcion"], key=lambda x: x["orden"])]


def inv_letras(F, norma: str) -> dict:
    """Diccionario letra a significado de una norma de cat_norma_letra."""
    return {f["letra"]: f["significado"] for f in F["cat_norma_letra"] if f["norma"] == norma}


def inv_layout(F) -> dict:
    """FAMILIAS de motor/layout."""
    return {f["id"]: (f["variable"], f["referencia"], (f["largo_m"], f["ancho_m"], f["alto_m"]),
                      (f["exp_largo"], f["exp_ancho"], f["exp_alto"]), f["justificacion"]) for f in F["cat_layout_familia"]}


def inv_simbolos_iso(F) -> dict:
    """SIMBOLOS de iso10628: código a (nombre, categoría, letra, svg)."""
    return {f["codigo"]: (f["nombre"], f["iso_categoria"], f["letra"], f["svg"]) for f in F["cat_simbolo"] if f["norma"] == "ISO 10628"}


def inv_elementos_isa(F) -> dict:
    """ELEMENTOS de isa51: código a nombre, grupo, símbolo, ubicación, letras, isa51 y fuente."""
    return {f["codigo"]: dict(nombre=f["nombre"], grupo=f["parametros"]["grupo"], simbolo=f["parametros"]["simbolo"],
                              ubicacion=f["parametros"]["ubicacion"], letras=f["letra"], isa51=f["parametros"]["isa51"],
                              fuente=f["fuente"]) for f in F["cat_simbolo"] if f["norma"] == "ISA-5.1"}


def inv_tipicos(F) -> dict:
    """TIPICOS de motor/instrumentacion."""
    miembros = _grupo(sorted(F["cat_lazo_miembro"], key=lambda m: m["orden"]), "variable")
    return {f["variable"]: dict(letra=f["letra"], nombre=f["nombre"], parametros=tuple(f["parametros"]),
                                miembros=tuple((m["etiqueta"], m["simbolo"], m["rol"]) for m in miembros[f["variable"]]))
            for f in F["cat_lazo_tipico"]}


def inv_citas(F, ambito: str) -> dict:
    """Citas cortas de un ámbito: clave a texto."""
    return {f["clave"]: f["texto"] for f in F["cat_cita"] if f["ambito"] == ambito}


def completar_referencia(r: dict) -> dict:
    """Entrada de REFERENCIAS con todas las claves y los valores por omisión que lee motor/costeo.py."""
    base = dict(consulta="", magnitud="", unidad="", S=None, C=None, anio=None, correlacion=None, rango=None, categoria="Supuesto",
                fuente="", url="")
    return {k: v for k, v in dict(base, **r).items() if k not in ("cepci", "por_metro")}


def inv_referencias(F) -> dict:
    """REFERENCIAS de motor/costeo sin las claves cepci y por_metro, que no tienen columna (las repone el adaptador)."""
    from pat_sim.motor import costeo as CO
    salida = {}
    for f in F["cat_costo_referencia"]:
        rango = (f["rango_min"], f["rango_max"]) if f["rango_min"] is not None else None
        salida[f["clave"]] = completar_referencia(dict(
            nombre=f["nombre"], consulta=f["consulta_web"], magnitud=f["magnitud"], unidad=f["unidad"], S=f["tamano_ref"],
            C=f["costo_ref_usd"], anio=f["anio"], correlacion=getattr(CO, f["correlacion"]) if f["correlacion"] else None,
            rango=rango, categoria=f["categoria"], fuente=f["fuente"], url=f["url"]))
    return salida


def inv_linea(F) -> dict:
    """_LINEA de motor/costeo: tipo a (clave, nombre, consulta, magnitud, unidad, variable, S, C)."""
    ref = {f["clave"]: f for f in F["cat_costo_referencia"]}
    return {e["tipo"]: (e["costo_clave"], ref[e["costo_clave"]]["nombre"], ref[e["costo_clave"]]["consulta_web"],
                        ref[e["costo_clave"]]["magnitud"], ref[e["costo_clave"]]["unidad"], e["variable_costo"],
                        ref[e["costo_clave"]]["tamano_ref"], ref[e["costo_clave"]]["costo_ref_usd"])
            for e in F["cat_equipo"] if e["variable_costo"]}


def inv_familias_costo(F) -> dict:
    """FAMILIAS de motor/factores_costo: clave de costeo a (familia de Hand, equipo de Turton, clase, nota)."""
    salida = {}
    for e in F["cat_equipo"]:
        fam = (e["familia_hand"] or None, e["equipo_turton"] or None, e["clase_costo"], e["nota_costo"])
        if e["costo_clave"] and any(fam[:3]):
            salida.setdefault(e["costo_clave"], fam)
    return salida


def inv_simbolo_propio(F) -> dict:
    """SIMBOLO_PROPIO de plantas_genericas: tipos con clase que no son iso_, versiones simples ni alimentación genérica."""
    return {e["tipo"]: e["simbolo"] for e in F["cat_equipo"]
            if e["clase_en_codigo"] and not e["tipo"].startswith(("iso_", "simple_")) and e["tipo"] != "alimentacion_generica"}


def inv_nombre_unidad_clave(F) -> tuple[dict, dict, dict]:
    """NOMBRE_TIPO, UNIDAD_TIPO y CLAVE_COSTEO de referencia_equipos_datos, de los tipos que tienen nombre de referencia."""
    con = [e for e in F["cat_equipo"] if e["nombre_referencia"]]
    return ({e["tipo"]: e["nombre_referencia"] for e in con}, {e["tipo"]: e["unidad_capacidad"] for e in con},
            {e["tipo"]: e["costo_clave"] for e in con if e["costo_clave"]})


def inv_filas_referencia(F) -> list:
    """FILAS de referencia_equipos_datos: las columnas que trae cada fila original, con 0 y 1 donde el código usa enteros."""
    claves_int = ("precio_puntual", "usar_en_ajuste")
    salida = []
    for f in sorted(F["cat_equipo_referencia"], key=lambda x: x["id"]):
        d = {k: v for k, v in f.items() if k not in ("id", "capacidad", "unidad", "nota_conversion")}
        salida.append({k: (int(v) if k in claves_int else v) for k, v in d.items()})
    return salida


def inv_tamanos_comerciales(F) -> dict:
    """TAMANOS_COMERCIALES: tipo a tamaños, enteros cuando la capacidad es entera."""
    salida: dict = {}
    for f in F["cat_tamano_comercial"]:
        c = f["capacidad"]
        salida.setdefault(f["tipo"], []).append(int(c) if c.is_integer() else c)
    return {t: tuple(v) for t, v in salida.items()}


def _hojas(F, metodo: str) -> dict:
    """Filas de un método de cat_factor_costo agrupadas por clave: atributo a (valor, categoria, fuente, orden)."""
    salida: dict = {}
    for f in F["cat_factor_costo"]:
        if f["metodo"] == metodo:
            v = CC.valor_de(f["tipo_valor"], f["valor_num"], f["valor_texto"])
            salida.setdefault(f["clave"], {})[f["atributo"]] = (v, f["categoria"], f["fuente"], f["orden"])
    return dict(sorted(salida.items(), key=lambda kv: next(iter(kv[1].values()))[3]))


def inv_lang(F) -> dict:
    """LANG de factores_costo."""
    return {k: dict(nombre=h["nombre"][0], solidos=h["solidos"][0], mixta=h["mixta"][0], fluidos=h["fluidos"][0],
                    categoria=h["nombre"][1], fuente=h["nombre"][2]) for k, h in _hojas(F, "lang").items()}


def inv_hand(F) -> dict:
    """HAND de factores_costo: clave a (factor, nombre, fuente, categoría)."""
    return {k: (h["factor"][0], h["nombre"][0], h["nombre"][2], h["nombre"][1]) for k, h in _hojas(F, "hand").items()}


def inv_turton(F) -> dict:
    """TURTON_BM de factores_costo, con FM como diccionario y fp como tupla o None."""
    salida = {}
    for k, h in _hojas(F, "turton_bm").items():
        fm = {a.split(".", 1)[1]: v[0] for a, v in h.items() if a.startswith("FM.")}
        fp = tuple(h[f"fp.{i}"][0] for i in range(5)) if "fp.0" in h else None
        salida[k] = dict(nombre=h["nombre"][0], B1=h["B1"][0], B2=h["B2"][0], FM=fm, fp=fp, categoria=h["nombre"][1], fuente=h["nombre"][2])
    return salida


def inv_desglose(F) -> list:
    """DESGLOSE_PTW de factores_costo, en su orden."""
    return [(k, h["nombre"][0], h["solidos"][0], h["mixta"][0], h["fluidos"][0], h["grupo"][0]) for k, h in _hojas(F, "desglose_ptw").items()]


def inv_om(F) -> dict:
    """OM de factores_costo: clave a (valor, (mínimo, máximo), base, fuente, categoría)."""
    return {k: (h["valor"][0], (h["minimo"][0], h["maximo"][0]), h["base"][0], h["valor"][2], h["valor"][1]) for k, h in _hojas(F, "om").items()}


def inv_metodos(F) -> dict:
    """METODOS de factores_costo."""
    return {k: dict(nombre=h["nombre"][0], fuente=h["nombre"][2], categoria=h["nombre"][1]) for k, h in _hojas(F, "metodos").items()}


def inv_clases(F) -> dict:
    """CLASES de internacion: clave a (nombre, mínimo, máximo)."""
    return {k: (h["nombre"][0], h["minimo"][0], h["maximo"][0]) for k, h in _hojas(F, "aace_clase").items()}


def inv_paises(F) -> dict:
    """PAISES de internacion: país a (acuerdo, región de flete)."""
    return {f["pais"]: (f["acuerdo"], f["region_flete"]) for f in F["cat_internacion_pais"]}


def _valor_global(f: dict):
    """Valor tipado de una fila de cat_parametro_global."""
    return CC.valor_de(f["tipo_valor"], f["valor_num"], f["valor_texto"])


def inv_parametros_internacion(F) -> dict:
    """PARAMETROS de internacion."""
    return {f["clave"]: dict(valor=_valor_global(f), fuente=f["fuente"], estado=f["categoria"], nombre=f["nombre"], unidad=f["unidad"])
            for f in F["cat_parametro_global"] if f["grupo"] == "internacion"}


def inv_semilla_parametros(F) -> list:
    """Resultado de semilla_parametros() del mantenedor."""
    return [dict(clave=f["clave"], nombre=f["nombre"], valor=_valor_global(f), unidad=f["unidad"], categoria=f["categoria"],
                 fuente=f["fuente"], fecha=f["fecha"]) for f in F["cat_parametro_global"] if f["grupo"] == "mantenedor"]


def inv_demandas(F) -> list:
    """_DEMANDAS de plantas_genericas."""
    return [dict(f) for f in F["cat_tipo_demanda"]]


def _operacion(o: dict) -> dict:
    """Operación de _PLANTAS desde una fila de cat_operacion_tipo."""
    return dict(codigo=o["codigo"], nombre=o["nombre"], funcion=o["funcion"], tipo_equipo=o["tipo_equipo"], entrada=tuple(o["estados_entrada"]),
                salida=o["estado_salida"], opcional=o["opcional"], servicios=tuple(o["servicios"]), nota=o["nota"],
                alternativas=tuple(o["alternativas"]), rama=o["rama"], equivalentes=tuple(o["equivalentes"]))


def inv_plantas(F, rubros_mantenedor) -> list:
    """_PLANTAS de plantas_genericas, con «estados» solo en las plantas cuyo rubro no está en el mantenedor."""
    ops = _grupo(sorted(F["cat_operacion_tipo"], key=lambda o: o["orden"]), "planta_id")
    estados = _grupo(sorted(F["cat_estado_material"], key=lambda e: e["orden"]), "rubro")
    salida = []
    for p in F["cat_tipo_planta"]:
        d = dict(id=p["id"], nombre=p["nombre"], producto=p["producto"], materia_prima=p["materia_prima"], unidad=p["unidad"],
                 region=p["region"], rubro=p["rubro"], escenario=p["escenario"], demanda_defecto=p["demanda_defecto"],
                 produccion=dict(valor=p["produccion_valor"], unidad=p["produccion_unidad"], fuente=p["produccion_fuente"]),
                 servicios=p["servicios"], referencias=tuple(p["referencias"]), operaciones=[_operacion(o) for o in ops[p["id"]]],
                 equipos_servicio=tuple(p["equipos_servicio"]))
        if p["rubro"] not in rubros_mantenedor:
            d["estados"] = [(e["codigo"], e["nombre"], e["etapa"]) for e in estados[p["rubro"]]]
        salida.append(d)
    return salida


def inv_estados(F, rubros) -> list:
    """_ESTADOS del mantenedor: (rubro, orden, código, nombre, etapa, fuente) de los rubros indicados."""
    return [(e["rubro"], int(e["orden"]), e["codigo"], e["nombre"], e["etapa"], e["fuente"]) for e in F["cat_estado_material"] if e["rubro"] in rubros]


def inv_precedencia(F) -> list:
    """_PRECEDENCIA del mantenedor: (rubro, tipo, acepta, entrega, opcional, fuente)."""
    return [(p["rubro"], p["tipo"], p["acepta"], p["entrega"], p["opcional"], p["fuente"]) for p in F["cat_precedencia"]]


def _parametros_de(F, ambito: str, dueno: str) -> list[dict]:
    """Filas de cat_parametro_defecto de un ámbito y un dueño, en su orden."""
    return sorted((f for f in F["cat_parametro_defecto"] if f["ambito"] == ambito and f["dueno"] == dueno), key=lambda f: f["orden"])


def _valor_param(f: dict):
    """Valor tipado de una fila de cat_parametro_defecto."""
    return CC.valor_de(f["tipo_valor"], f["valor_num"], f["valor_texto"])


def inv_perfiles(F) -> dict:
    """PERFILES de motor/demanda con su función generadora."""
    from pat_sim.motor import demanda as D
    salida = {}
    for p in F["cat_perfil_demanda"]:
        pars = {f["clave"]: dict(valor=_valor_param(f), unidad=f["unidad"], fuente=f["fuente"], nombre=f["nombre"],
                                 opciones=tuple(f["opciones"]) if f["opciones"] else None)
                for f in _parametros_de(F, "perfil_demanda", p["id"])}
        salida[p["id"]] = dict(nombre=p["nombre"], logica=p["logica"], unidad=p["unidad"], periodo=p["periodo"], inventariable=p["inventariable"],
                               descripcion=p["descripcion"], parametros=pars, generador=getattr(D, p["generador"]))
    return salida


def inv_distribuciones(F) -> tuple[dict, dict]:
    """DISTRIBUCIONES y EXPLICACION_AGAR de motor/demanda."""
    from pat_sim.motor import demanda as D
    dist, agar = {}, {}
    for d in F["cat_distribucion_llegada"]:
        pars = {f["clave"]: dict(valor=_valor_param(f), nombre=f["nombre"], significado=f["categoria"], unidad=f["unidad"], fuente=f["fuente"])
                for f in _parametros_de(F, "distribucion_llegada", d["id"])}
        dist[d["id"]] = dict(nombre=d["nombre"], densidad=getattr(D, d["densidad"]), forma=d["forma"], explicacion=d["explicacion"], parametros=pars)
        agar[d["id"]] = d["explicacion_agar"]
    return dist, agar


def inv_rangos(F) -> dict:
    """RANGOS de motor/curso como tuplas (clave, etiqueta, mínimo, máximo, paso, destino, fuente); entero si decimales es 0."""
    salida: dict = {}
    for f in sorted((x for x in F["cat_parametro_defecto"] if x["ambito"] == "rango_curso"), key=lambda x: (x["dueno"], x["orden"])):
        conv = int if f["decimales"] == 0 else float
        salida.setdefault(f["dueno"], []).append((f["clave"], f["nombre"], conv(f["minimo"]), conv(f["maximo"]), conv(f["paso"]), f["categoria"], f["fuente"]))
    return salida


def inv_criterios(F) -> list:
    """CRITERIOS de motor/operacion: (clave, nombre, peso)."""
    return [(f["clave"], f["nombre"], _valor_param(f)) for f in _parametros_de(F, "criterio_operacion", "operacion")]


def inv_sintesis(F) -> dict:
    """SIMPLE de motor/sintesis: planta a sólidos, humedad por proceso y nota."""
    salida = {}
    for planta in sorted({f["dueno"] for f in F["cat_parametro_defecto"] if f["ambito"] == "sintesis"}):
        h = {f["clave"]: _valor_param(f) for f in _parametros_de(F, "sintesis", planta)}
        salida[planta] = dict(solidos=h["solidos"], x={k[2:]: v for k, v in h.items() if k.startswith("x.")}, nota=h["nota"])
    return salida


def _sin_prefijo(id_: str) -> str:
    """Id de una variante antigua de tomate sin el prefijo legada_."""
    return id_.removeprefix("legada_")


def inv_modelos(F, familia: str, vigentes: bool) -> list:
    """_MODELOS (vigentes) o _VARIANTES (antiguas) de una familia, sin las claves de cita; cambios vuelve a ser tupla."""
    salida = []
    for m in sorted((x for x in F["cat_modelo_planta"] if x["familia"] == familia and x["vigente"] == vigentes), key=lambda x: x["orden"]):
        p = {k: v for k, v in m["parametros"].items() if k != "citas"}
        if "cambios" in p:
            p["cambios"] = tuple(p["cambios"])
        salida.append(dict(id=_sin_prefijo(m["id"]), nombre=m["nombre"], corto=m["corto"], descripcion=m["descripcion"], **p))
    return salida


def inv_fuente_de_agar(F) -> dict:
    """_FUENTE_DE de plantas_agar: (parámetro, valor) a clave de cita."""
    salida = {}
    for m in (x for x in F["cat_modelo_planta"] if x["familia"] == "agar"):
        for param, clave in m["parametros"]["citas"].items():
            if param != "combinacion":
                salida[(param, m["parametros"][param])] = clave
    return salida


def inv_tamanos(F, familia: str, campo: str, citas: dict) -> list:
    """_TAMANOS de plantas_tomate o plantas_agar, con las fuentes tomadas del catálogo de citas."""
    salida = []
    for t in sorted((x for x in F["cat_tamano_planta"] if x["familia"] == familia), key=lambda x: x["orden"]):
        d = {"id": t["id"], "nombre": t["nombre"], campo: t["cantidad"], "dias": t["dias"], "horas_dia": t["horas_dia"],
             "descripcion": t["descripcion"], "fuentes": dict(zip((campo, "dias", "horas_dia"), (citas[c] for c in t["citas"])))}
        if t["media_t_h"] is not None:
            d["media_t_h"] = t["media_t_h"]
        salida.append(d)
    return salida


def inv_variables_calidad(F, rubros: tuple) -> list:
    """Variables de calidad de uno o más rubros como diccionarios sin equipo_control ni consigna (dependen de la planta)."""
    return [dict(id=f["id"], nombre=f["nombre"], unidad=f["unidad"], lo=f["lo"], hi=f["hi"], sd=f["sd"], media=f["media_defecto"],
                 fuente_espec=f["fuente_espec"], fuente_media=f["fuente_media"], categoria=f["categoria"], decimales=f["decimales"])
            for f in sorted(F["cat_calidad_variable"], key=lambda x: (rubros.index(x["rubro"]) if x["rubro"] in rubros else 99, x["orden"]))
            if f["rubro"] in rubros]


def inv_desafios(F) -> list:
    """semilla_desafios() del mantenedor."""
    return [dict(titulo=d["titulo"], producto=d["producto"], rubro=d["rubro"], enunciado=d["enunciado"], autor=d["autor"], activo=d["activo"],
                 demanda=d["demanda"], precios=d["precios"]) for d in sorted(F["cat_desafio"], key=lambda x: x["id"])]


def inv_parametros_equipo(F) -> dict:
    """Parámetros por defecto de cada tipo: tipo a la lista de diccionarios de Parametro.a_dict()."""
    salida: dict = {}
    for f in sorted(F["cat_equipo_parametro"], key=lambda x: (x["tipo"], x["orden"])):
        salida.setdefault(f["tipo"], []).append(dict(clave=f["clave"], nombre=f["nombre"], valor=CC.valor_de(f["tipo_valor"], f["valor_num"], f["valor_texto"]),
                                                     unidad=f["unidad"], categoria=f["categoria"], fuente=f["fuente"], justificacion=f["justificacion"],
                                                     minimo=f["minimo"], maximo=f["maximo"]))
    return salida


def inv_escenario(F, rubro: str) -> tuple[dict, list]:
    """BASE y PARAMS de un escenario: BASE por clave y PARAMS como (clave, etiqueta, mínimo, máximo, paso, formato)."""
    filas = _parametros_de(F, "escenario", rubro)
    base = {f["clave"]: _valor_param(f) for f in filas}
    params = []
    for f in filas:
        if f["nombre"]:
            conv = int if f["tipo_valor"] == "int" else float
            fmt = "%d" if f["tipo_valor"] == "int" else f"%.{f['decimales']}f"
            params.append((f["clave"], f["nombre"], conv(f["minimo"]), conv(f["maximo"]), conv(f["paso"]), fmt))
    return base, params


def inv_temporada(F) -> dict:
    """SUPUESTOS de motor/temporada como tuplas (clave, nombre, valor, unidad, justificación) por rubro."""
    salida: dict = {}
    for f in sorted((x for x in F["cat_parametro_defecto"] if x["ambito"] == "temporada"), key=lambda x: (x["dueno"], x["orden"])):
        salida.setdefault(f["dueno"], []).append((f["clave"], f["nombre"], _valor_param(f), f["unidad"], f["justificacion"]))
    return salida


def inv_dinamico(F, dueno: str) -> dict:
    """Diccionario de supuestos de motor/dinamico de un dueño: valores y su diccionario «justificacion»."""
    filas = _parametros_de(F, "dinamico", dueno)
    salida = {f["clave"]: _valor_param(f) for f in filas if f["tipo_valor"] != "nulo"}
    salida["justificacion"] = {f["clave"]: f["justificacion"] for f in filas if f["justificacion"]}
    return salida


def inv_holguras(F) -> dict:
    """HOLGURAS de escenarios/capacidades: rubro a equipo y holgura."""
    salida: dict = {}
    for f in sorted((x for x in F["cat_parametro_defecto"] if x["ambito"] == "holgura_capacidad"), key=lambda x: (x["dueno"], x["orden"])):
        salida.setdefault(f["dueno"], {})[f["clave"]] = _valor_param(f)
    return salida


def sin_numpy(x):
    """Copia de un valor anidado con los números de numpy pasados a float, int o bool de Python."""
    import numpy as np
    if isinstance(x, dict):
        return {k: sin_numpy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(sin_numpy(v) for v in x)
    if isinstance(x, np.generic):
        return x.item()
    return x


def limites_reales(parametros: list) -> list:
    """Parámetros con minimo y maximo como float: las columnas son reales y no conservan si el código los escribió enteros."""
    return [dict(p, minimo=None if p["minimo"] is None else float(p["minimo"]), maximo=None if p["maximo"] is None else float(p["maximo"]))
            for p in parametros]
