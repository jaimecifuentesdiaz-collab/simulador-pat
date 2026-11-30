# Título: Filas de la etapa 4 de los catálogos: parámetros de los equipos, escenarios, temporada, modelo dinámico y holguras
"""Generadores de filas de la etapa 4 del plan de migración: parámetros por defecto de cada tipo de equipo (cat_equipo_parametro)
y los parámetros de partida de los escenarios, la temporada, el modelo dinámico y las holguras de capacidad
(cat_parametro_defecto, que se completa con los ámbitos de la etapa 3).

Las filas de escenario guardan el rubro como dueño y toman nombre, rango, paso y decimales de la lista PARAMS del escenario;
los de PARAMS van primero y en su orden, y los que no están en PARAMS quedan sin rango. Un parámetro con solo justificación (sin valor) se guarda con tipo_valor nulo."""
from __future__ import annotations

import re

from .catalogos_carga import fila_parametro, parametro_tipado
from .catalogos_filas_etapa3 import parametros_defecto_etapa3


def parametros_equipo() -> list[dict]:
    """cat_equipo_parametro: parámetros por defecto de cada tipo de equipo con su valor tipado, fuente y rango."""
    from . import mantenedor as M
    filas = []
    for e in M.semilla_catalogo():
        for i, p in enumerate(e["parametros"], 1):
            tipo, num, texto = parametro_tipado(p["valor"])
            filas.append(dict(tipo=e["tipo"], clave=p["clave"], orden=i, nombre=p["nombre"], tipo_valor=tipo, valor_num=num,
                              valor_texto=texto, unidad=p["unidad"], categoria=p["categoria"], fuente=p["fuente"],
                              justificacion=p["justificacion"], minimo=p["minimo"], maximo=p["maximo"]))
    return filas


def _decimales(formato: str, valor) -> int | None:
    """Cantidad de decimales de un formato «%.Nf» o «%d»; el valor entero lleva 0."""
    m = re.fullmatch(r"%\.(\d+)f", formato)
    return int(m.group(1)) if m else 0 if formato == "%d" and isinstance(valor, int) else None


def parametros_escenario() -> list[dict]:
    """Parámetros de partida (BASE) de los cinco escenarios con el nombre, rango y paso de su lista PARAMS."""
    from ..escenarios import agar, agrozzi, chip, lena, pellet
    filas = []
    for modulo in (agrozzi, pellet, chip, lena, agar):
        rubro = modulo.__name__.rsplit(".", 1)[-1]
        meta = {p[0]: p for p in getattr(modulo, "PARAMS", [])}
        orden = [k for k in meta if k in modulo.BASE] + [k for k in modulo.BASE if k not in meta]
        for i, k in enumerate(orden, 1):
            v, m = modulo.BASE[k], meta.get(k)
            filas.append(fila_parametro("escenario", rubro, k, i, v, nombre=m[1] if m else "", fuente=f"escenarios/{rubro}.py",
                                        minimo=m[2] if m else None, maximo=m[3] if m else None, paso=m[4] if m else None,
                                        decimales=_decimales(m[5], v) if m else None))
    return filas


def parametros_temporada() -> list[dict]:
    """Parámetros de partida de la temporada de cada rubro (carga de un camión, arranque, limpieza, paradas) con su justificación."""
    from ..motor import temporada as T
    return [fila_parametro("temporada", rubro, s.clave, i, s.valor, nombre=s.nombre, unidad=s.unidad, categoria="Supuesto",
                           justificacion=s.justificacion)
            for rubro, lista in T.SUPUESTOS.items() for i, s in enumerate(lista, 1)]


def _supuestos_dinamicos(dueno: str, datos: dict) -> list[dict]:
    """Filas de un diccionario de supuestos con la clave «justificacion»; una justificación sin valor lleva tipo_valor nulo."""
    just = datos.get("justificacion", {})
    claves = [k for k in datos if k != "justificacion"] + [k for k in just if k not in datos]
    return [fila_parametro("dinamico", dueno, k, i, datos.get(k), categoria="Supuesto", justificacion=just.get(k, ""))
            for i, k in enumerate(claves, 1)]


def parametros_dinamico() -> list[dict]:
    """Parámetros del modelo dinámico: supuestos del control de temperatura (tomate y biomasa) y del secado por cargas."""
    from ..motor import dinamico as DI
    filas = []
    for rubro, datos in DI.SUPUESTOS.items():
        filas += _supuestos_dinamicos(rubro, datos)
    return filas + _supuestos_dinamicos("cargas", DI.SUPUESTOS_CARGAS)


def parametros_holgura() -> list[dict]:
    """Holguras de capacidad de cada rubro por equipo (fracción sobre la carga de diseño)."""
    from ..escenarios import capacidades as CA
    return [fila_parametro("holgura_capacidad", rubro, k, i, v, categoria="Supuesto")
            for rubro, d in CA.HOLGURAS.items() for i, (k, v) in enumerate(d.items(), 1)]


def parametros_defecto() -> list[dict]:
    """cat_parametro_defecto: parámetros de partida de las etapas 3 y 4."""
    return (parametros_defecto_etapa3() + parametros_escenario() + parametros_temporada() + parametros_dinamico()
            + parametros_holgura())


GENERADORES = {"cat_equipo_parametro": parametros_equipo, "cat_parametro_defecto": parametros_defecto}
