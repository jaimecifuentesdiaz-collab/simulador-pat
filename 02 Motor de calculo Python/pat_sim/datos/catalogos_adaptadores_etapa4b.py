# Título: Adaptadores de la etapa 4b de los catálogos: partida de la planta basada en Agrozzi y control de los valores validados
"""Adaptadores de la etapa 4b del plan de migración: parámetros de partida de la planta basada en Agrozzi (BASE de escenarios/agrozzi.py,
rubro agrozzi del ámbito escenario de cat_parametro_defecto) y el control de la decisión D4, que compara lo que trae el catálogo con los
valores del programa que fijan las tres cifras de referencia del modelo (tests/referencia/results.json).

Los parámetros por defecto de los equipos de la línea de tomate y de la caldera a gas no necesitan un adaptador nuevo: los arma
combinar_parametros de la etapa 4a desde cat_equipo_parametro, por medio de la clase ParametrosDeCatalogo de catalogos/biomasa.py.

Cada función recibe las filas normalizadas de una tabla cat_* (las que entrega catalogos.leer). base_de_agrozzi devuelve la misma
estructura, con los mismos valores y los mismos tipos de Python, que la constante BASE: parte de la constante, cambia solo lo que la tabla
trae y deja al final, en el orden de la tabla, las claves nuevas. Un parámetro que la tabla no trae queda como en el código, así una
edición incompleta del docente no detiene el cálculo. Las funciones de diferencias devuelven la lista de valores del catálogo que no son
los validados, para que la aplicación avise que las cifras pueden no ser las de referencia.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from . import catalogos_carga as CC
from .catalogos_adaptadores_etapa4a import AMBITO_ESCENARIO, TABLA_EQUIPO, TABLA_PARTIDA

RUBRO_AGROZZI = "agrozzi"
MODULOS_VALIDADOS = ("tomate", "servicios")
MAX_EN_AVISO = 3


def _valor(fila: Mapping):
    """Valor de Python con su tipo exacto de una fila con tipo_valor, valor_num y valor_texto."""
    return CC.valor_de(fila["tipo_valor"], fila["valor_num"], fila["valor_texto"])


def _filas_agrozzi(filas: Sequence[dict]) -> list[dict]:
    """Filas de cat_parametro_defecto del ámbito escenario y dueño agrozzi, en su orden de parámetro."""
    propias = (f for f in filas if f["ambito"] == AMBITO_ESCENARIO and f["dueno"] == RUBRO_AGROZZI)
    return sorted(propias, key=lambda f: (f["orden"], f["clave"]))


def _constante_base() -> dict:
    """La constante BASE de escenarios/agrozzi.py."""
    from ..escenarios import agrozzi
    return agrozzi.BASE


def base_de_agrozzi(filas: Sequence[dict]) -> dict:
    """BASE de escenarios/agrozzi.py desde cat_parametro_defecto (ámbito escenario, dueño agrozzi): las claves del código en su orden,
    cambiadas por su fila si la tabla la trae, y después las claves nuevas de la tabla."""
    codigo, propias = _constante_base(), _filas_agrozzi(filas)
    por = {f["clave"]: f for f in propias}
    salida = {k: _valor(por[k]) if k in por else v for k, v in codigo.items()}
    salida.update({f["clave"]: _valor(f) for f in propias if f["clave"] not in codigo})
    return salida


def clases_validadas() -> list:
    """Clases de equipo cuyos parámetros fijan las cifras de referencia: la línea de tomate y la caldera a gas, en el orden del código."""
    from ..catalogos import servicios, tomate
    return list(tomate.CATALOGO) + list(servicios.CATALOGO)


def _mismo(a, b) -> bool:
    """True si dos valores son idénticos: el mismo tipo de Python y la misma representación (bit a bit en los números)."""
    return type(a) is type(b) and repr(a) == repr(b)


def _diferencia(tabla: str, dueno: str, clave: str, nombre: str, validado, catalogo) -> dict:
    """Una diferencia entre el valor validado del programa y el del catálogo."""
    return dict(tabla=tabla, dueno=dueno, clave=clave, nombre=nombre, validado=validado, catalogo=catalogo)


def diferencias_de_equipos(filas: Sequence[dict]) -> list[dict]:
    """Parámetros de los equipos de tomate y de la caldera a gas en cat_equipo_parametro cuyo valor no es el de params_base. Una fila que
    falta o un parámetro nuevo no cuentan: el cálculo usa entonces el valor del código o no lo usa."""
    por = {(f["tipo"], f["clave"]): f for f in filas}
    salida = []
    for cls in clases_validadas():
        for p in cls.params_base:
            f = por.get((cls.tipo, p.clave))
            if f is not None and not _mismo(_valor(f), p.valor):
                salida.append(_diferencia(TABLA_EQUIPO, cls.tipo, p.clave, p.nombre, p.valor, _valor(f)))
    return salida


def diferencias_de_partida(filas: Sequence[dict]) -> list[dict]:
    """Parámetros de partida de la planta basada en Agrozzi en cat_parametro_defecto cuyo valor no es el de la constante BASE."""
    codigo = _constante_base()
    return [_diferencia(TABLA_PARTIDA, RUBRO_AGROZZI, f["clave"], f["nombre"] or f["clave"], codigo[f["clave"]], _valor(f))
            for f in _filas_agrozzi(filas) if f["clave"] in codigo and not _mismo(_valor(f), codigo[f["clave"]])]


def _mostrar(valor) -> str:
    """Valor para un aviso: sí o no para los lógicos, números con coma decimal y el texto tal cual."""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, (int, float)):
        return f"{valor:g}".replace(".", ",")
    return "sin valor" if valor is None else str(valor)


def texto_diferencias(diferencias: Sequence[Mapping]) -> str:
    """Aviso de una línea con las diferencias (vacío si no hay): cuántos parámetros cambian y los primeros con su valor validado."""
    if not diferencias:
        return ""
    partes = [f"{d['nombre']} ({d['dueno']}): {_mostrar(d['catalogo'])} en vez de {_mostrar(d['validado'])}" for d in diferencias[:MAX_EN_AVISO]]
    extra = len(diferencias) - MAX_EN_AVISO
    cuantos = "1 parámetro" if len(diferencias) == 1 else f"{len(diferencias)} parámetros"
    return (f"Los catálogos leídos cambian {cuantos} de la planta basada en Agrozzi respecto de los valores validados del programa, así "
            f"que sus resultados pueden no coincidir con las cifras de referencia del modelo: {'; '.join(partes)}"
            + (f"; y {extra} más" if extra > 0 else ""))
