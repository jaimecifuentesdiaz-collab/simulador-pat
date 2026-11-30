# Título: Filas de la etapa 2 de los catálogos: equipos, tamaños comerciales, referencias de mercado, costeo e internación
"""Generadores de filas de la etapa 2 del plan de migración: costo de referencia por clave, tipos de equipo, equipos reales
consultados en internet, tamaños comerciales, diámetros nominales, factores de costo, países de internación y parámetros con fecha.

Lee las constantes del código sin modificarlas. Dos comprobaciones detienen la carga con el detalle si el código dice dos cosas
distintas: la clave de costeo por tipo de equipo (referencia_equipos_datos y motor/costeo) y los valores repetidos de la tabla
ECONOMIA del libro de Excel (libro_planta) frente a los parámetros del mantenedor."""
from __future__ import annotations

from .catalogos_carga import parametro_tipado

FUENTE_DN = "Supuesto: la equivalencia DN a pulgadas de motor/costeo.py (DN_PULG) no trae fuente; el docente debe completarla"
FUENTE_INTERNACION = "Servicio Nacional de Aduanas: acuerdo o decreto citado en la columna acuerdo"
EQUIVALENTE_ECONOMIA = {"precio_gas": "henry_hub", "dolar": "dolar", "tasa": "tasa_descuento", "anios": "anios_evaluacion",
                        "precio_biomasa": "precio_biomasa"}


def costos_referencia() -> list[dict]:
    """cat_costo_referencia: una fila por clave de costeo; la correlación guarda solo el nombre de la función del motor."""
    from ..motor import costeo as CO
    salida = []
    for k, r in CO.REFERENCIAS.items():
        rango = r.get("rango") or (None, None)
        corr = r.get("correlacion")
        salida.append(dict(clave=k, nombre=r["nombre"], consulta_web=r.get("consulta", ""), magnitud=r.get("magnitud", ""),
                           unidad=r.get("unidad", ""), tamano_ref=r.get("S"), costo_ref_usd=r.get("C"), anio=r.get("anio"),
                           rango_min=rango[0], rango_max=rango[1], correlacion=corr.__name__ if corr else "",
                           categoria=r.get("categoria", "Supuesto"), fuente=r.get("fuente", ""), url=r.get("url", "")))
    return salida


def _clave_costeo(tipo: str) -> str | None:
    """Clave de costeo de un tipo: la de la línea de costeo y, si no tiene, la de la tabla de referencias de equipos reales."""
    from ..motor import costeo as CO, factores_costo as FC
    from . import referencia_equipos_datos as RD
    lin = CO._LINEA.get(tipo)
    de_ref = RD.CLAVE_COSTEO.get(tipo)
    if lin and de_ref and lin[0] != de_ref:
        raise ValueError(f"La clave de costeo de {tipo} difiere: línea de costeo {lin[0]!r}, referencias {de_ref!r}")
    clave = lin[0] if lin else (de_ref or (tipo if tipo in FC.FAMILIAS else None))
    return clave if clave in CO.REFERENCIAS else None


def _familia(clave: str | None) -> tuple[str, str, str, str]:
    """Familia de costeo de Hand, equipo de Turton, clase y nota de una clave de costeo; vacíos si no tiene (el material a granel no tiene familia ni equipo)."""
    from ..motor import factores_costo as FC
    hand, turton, clase, nota = FC.FAMILIAS.get(clave, ("", "", "", ""))
    return hand or "", turton or "", clase, nota


def _fila_equipo(tipo: str, **datos) -> dict:
    """Fila de cat_equipo con los valores por omisión de los tipos sin clase y los datos de costeo y de referencias."""
    from ..motor import costeo as CO
    from . import referencia_equipos_datos as RD
    clave = _clave_costeo(tipo)
    lin = CO._LINEA.get(tipo)
    hand, turton, clase, nota = _familia(clave)
    base = dict(tipo=tipo, nombre=RD.NOMBRE_TIPO.get(tipo, tipo), rubro="general", rubros=[], clase_en_codigo=False, modulo="",
                simbolo="", iso_categoria=None, iso_letra="", nombre_referencia=RD.NOMBRE_TIPO.get(tipo, ""),
                unidad_capacidad=RD.UNIDAD_TIPO.get(tipo, ""), costo_clave=clave, variable_costo=lin[5] if lin else "",
                familia_hand=hand, equipo_turton=turton, clase_costo=clase, nota_costo=nota, fuente="Solo referencia comercial")
    return {**base, **datos}


def _equipos_con_clase() -> list[dict]:
    """Filas de cat_equipo de los tipos con clase en el registro de catálogos."""
    from ..catalogos.registro import TIPOS
    salida = []
    for tipo, c in TIPOS.items():
        modulo = c.__module__.removeprefix("pat_sim.").replace(".", "/") + ".py"
        salida.append(_fila_equipo(tipo, nombre=c.nombre_tipo, rubro=c.rubro, rubros=list(getattr(c, "rubros", ()) or ()),
                                   clase_en_codigo=True, modulo=modulo, simbolo=c.simbolo, iso_categoria=int(c.iso_categoria),
                                   iso_letra=c.iso_letra, fuente=f"{modulo} (clase del registro de catálogos)"))
    return salida


def _tipos_sin_clase(con_clase: set[str]) -> list[str]:
    """Tipos que existen solo como referencia comercial o como clave de costeo con familia, sin clase en el registro."""
    from ..motor import costeo as CO, factores_costo as FC
    from . import mantenedor as M, referencia_equipos_datos as RD
    usadas = {_clave_costeo(t) for t in con_clase}
    nombres = set(RD.NOMBRE_TIPO) | set(M.TAMANOS_COMERCIALES) | {f["tipo"] for f in RD.FILAS}
    familias = {k for k in FC.FAMILIAS if k in CO.REFERENCIAS and k not in usadas}
    return sorted((nombres | familias) - con_clase)


def equipos() -> list[dict]:
    """cat_equipo: tipos con clase en el registro y tipos que solo existen como referencia comercial o como clave de costeo."""
    filas = _equipos_con_clase()
    nuevos = _tipos_sin_clase({f["tipo"] for f in filas})
    nombres = {f["tipo"]: f for f in filas}
    return filas + [_fila_equipo(t, nombre=_nombre_sin_clase(t)) for t in nuevos if t not in nombres]


def _nombre_sin_clase(tipo: str) -> str:
    """Nombre de un tipo sin clase: el de la tabla de referencias de equipos reales o, si no, el de su clave de costeo."""
    from ..motor import costeo as CO
    from . import referencia_equipos_datos as RD
    return RD.NOMBRE_TIPO.get(tipo) or CO.REFERENCIAS.get(tipo, {}).get("nombre", tipo)


def equipos_referencia() -> list[dict]:
    """cat_equipo_referencia: equipos reales consultados en internet, con la capacidad ya pasada a la unidad de trabajo."""
    from . import referencia_equipos as RE
    return [dict(f, id=i + 1) for i, f in enumerate(RE._filas_semilla())]


def tamanos_comerciales() -> list[dict]:
    """cat_tamano_comercial: tamaños discretos por tipo con el precio ya escalado con Williams (no se recalcula al editar)."""
    from . import mantenedor as M
    return M.semilla_catalogo_comercial()


def diametros_nominales() -> list[dict]:
    """cat_diametro_nominal: equivalencia entre el diámetro nominal en milímetros y su medida en pulgadas."""
    from ..motor import costeo as CO
    return [dict(dn_mm=k, pulgadas=v, fuente=FUENTE_DN) for k, v in CO.DN_PULG.items()]


def _hoja(metodo: str, clave: str, atributo: str, orden: int, valor, categoria: str, fuente: str, unidad: str = "") -> dict:
    """Una fila de cat_factor_costo: un valor por método, clave y atributo, con el tipo exacto de Python."""
    tipo, num, texto = parametro_tipado(valor)
    return dict(metodo=metodo, clave=clave, atributo=atributo, orden=orden, tipo_valor=tipo, valor_num=num, valor_texto=texto,
                unidad=unidad, categoria=categoria, fuente=fuente)


def _factores_lang_y_hand() -> list[dict]:
    """Filas de los factores de Lang por tipo de planta y de Hand por tipo de equipo."""
    from ..motor import factores_costo as FC
    f = []
    for i, (k, v) in enumerate(FC.LANG.items(), 1):
        f += [_hoja("lang", k, a, i, v[a], v["categoria"], v["fuente"]) for a in ("nombre", "solidos", "mixta", "fluidos")]
    for i, (k, (factor, nombre, fuente, cat)) in enumerate(FC.HAND.items(), 1):
        f += [_hoja("hand", k, "nombre", i, nombre, cat, fuente), _hoja("hand", k, "factor", i, factor, cat, fuente)]
    return f


def _factores_turton() -> list[dict]:
    """Filas del módulo desnudo de Turton: B1, B2, factores de material FM y constantes de presión fp (nulo si no hay)."""
    from ..motor import factores_costo as FC
    f = []
    for i, (k, v) in enumerate(FC.TURTON_BM.items(), 1):
        cat, fte = v["categoria"], v["fuente"]
        hojas = [("nombre", v["nombre"]), ("B1", v["B1"]), ("B2", v["B2"])] + [(f"FM.{m}", x) for m, x in v["FM"].items()]
        hojas += [("fp", None)] if v["fp"] is None else [(f"fp.{j}", x) for j, x in enumerate(v["fp"])]
        f += [_hoja("turton_bm", k, a, i, x, cat, fte) for a, x in hojas]
    return f


def _factores_desglose_y_om() -> list[dict]:
    """Filas del desglose de Peters y Timmerhaus (% del costo de los equipos entregados) y de la operación fija (% anual)."""
    from ..motor import factores_costo as FC
    f = []
    for i, (k, nombre, s, m, fl, grupo) in enumerate(FC.DESGLOSE_PTW, 1):
        datos = (("nombre", nombre, ""), ("solidos", s, "%"), ("mixta", m, "%"), ("fluidos", fl, "%"), ("grupo", grupo, ""))
        f += [_hoja("desglose_ptw", k, a, i, x, "Literatura", FC._F_T17, u) for a, x, u in datos]
    for i, (k, (valor, (lo, hi), base, fuente, cat)) in enumerate(FC.OM.items(), 1):
        datos = (("valor", valor, "%"), ("minimo", lo, "%"), ("maximo", hi, "%"), ("base", base, ""))
        f += [_hoja("om", k, a, i, x, cat, fuente, u) for a, x, u in datos]
    return f


def _factores_metodos_y_clases() -> list[dict]:
    """Filas de los cinco métodos de costeo y de las clases de estimación de la AACE (rango de error relativo)."""
    from ..motor import factores_costo as FC, internacion as IN
    f = [_hoja("metodos", k, "nombre", i, v["nombre"], v["categoria"], v["fuente"]) for i, (k, v) in enumerate(FC.METODOS.items(), 1)]
    for i, (k, (nombre, lo, hi)) in enumerate(IN.CLASES.items(), 1):
        datos = (("nombre", nombre), ("minimo", lo), ("maximo", hi))
        f += [_hoja("aace_clase", k, a, i, x, "Literatura", IN.FUENTE_CLASES) for a, x in datos]
    return f


def factores_costo() -> list[dict]:
    """cat_factor_costo: factores de Lang, Hand, Turton, desglose, operación fija, métodos y clases AACE en formato largo."""
    return _factores_lang_y_hand() + _factores_turton() + _factores_desglose_y_om() + _factores_metodos_y_clases()


def paises_internacion() -> list[dict]:
    """cat_internacion_pais: acuerdo comercial con Chile y región de flete de cada país de origen."""
    from ..motor import internacion as IN
    return [dict(pais=k, acuerdo=a, region_flete=r, fuente=FUENTE_INTERNACION if a else "") for k, (a, r) in IN.PAISES.items()]


def comprobar_economia(parametros: list[dict]) -> None:
    """Error con el detalle si un valor de ECONOMIA (libro de Excel) difiere del parámetro equivalente del mantenedor."""
    from ..motor import libro_planta as LP
    por_clave = {p["clave"]: p for p in parametros}
    for clave, _n, _u, valor, _f, _lo, _hi, _e in LP.ECONOMIA:
        otra = EQUIVALENTE_ECONOMIA.get(clave)
        if otra and por_clave[otra]["valor"] != valor:
            raise ValueError(f"ECONOMIA[{clave}] = {valor!r} difiere de {otra} = {por_clave[otra]['valor']!r}")


def _fila_global(p: dict, grupo: str, minimo, maximo) -> dict:
    """Fila de cat_parametro_global desde un parámetro con clave, nombre, valor, unidad, categoría, fuente y fecha."""
    tipo, num, texto = parametro_tipado(p["valor"])
    return dict(clave=p["clave"], grupo=grupo, nombre=p["nombre"], tipo_valor=tipo, valor_num=num, valor_texto=texto, unidad=p["unidad"],
                categoria=p["categoria"], fuente=p["fuente"], fecha=p.get("fecha"), minimo=minimo, maximo=maximo)


def parametros_globales() -> list[dict]:
    """cat_parametro_global: parámetros del mantenedor con sus límites de ECONOMIA y parámetros de internación con fecha."""
    from ..motor import internacion as IN, libro_planta as LP
    from . import mantenedor as M
    semilla = M.semilla_parametros()
    comprobar_economia(semilla)
    limites = {EQUIVALENTE_ECONOMIA[c]: (lo, hi) for c, _n, _u, _v, _f, lo, hi, _e in LP.ECONOMIA if c in EQUIVALENTE_ECONOMIA}
    filas = [_fila_global(p, "mantenedor", *limites.get(p["clave"], (None, None))) for p in semilla]
    for k, v in IN.PARAMETROS.items():
        p = dict(clave=k, nombre=v["nombre"], valor=v["valor"], unidad=v["unidad"], categoria=v["estado"], fuente=v["fuente"])
        filas.append(_fila_global(p, "internacion", None, None))
    return filas


GENERADORES = {
    "cat_costo_referencia": costos_referencia, "cat_equipo": equipos, "cat_equipo_referencia": equipos_referencia,
    "cat_tamano_comercial": tamanos_comerciales, "cat_diametro_nominal": diametros_nominales, "cat_factor_costo": factores_costo,
    "cat_internacion_pais": paises_internacion, "cat_parametro_global": parametros_globales,
}
