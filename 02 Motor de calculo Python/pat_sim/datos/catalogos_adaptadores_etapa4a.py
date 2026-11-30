# Título: Adaptadores de la etapa 4a de los catálogos: de las filas de cada tabla a la estructura que escribe el código
"""Adaptadores de la etapa 4a del plan de migración: parámetros por defecto de los equipos de biomasa, agar y genéricos de la ISO 10628,
parámetros de partida de los escenarios de pellet, chip, leña y agar, supuestos de la temporada y del modelo dinámico, holguras de
capacidad y familias de dimensiones del layout.

Cada función recibe las filas normalizadas de una tabla cat_* (las que entrega catalogos.leer) y devuelve la misma estructura, con los
mismos valores y los mismos tipos de Python, que hoy está escrita como constante en el módulo del programa. Son la inversa de
catalogos_filas_etapa4.py (y de familias_layout de catalogos_filas_etapa1.py): los módulos las pasan a
catalogos.catalogo(tabla, adaptador, respaldo) y la constante del código queda como respaldo. Siguen el método de las etapas 1 a 3: cada
adaptador tiene nombre propio, parte de la constante del código y cambia solo lo que la tabla trae, deja primero las claves que conoce
el código en su orden y después las nuevas. Lo que la tabla no trae (un parámetro, un supuesto o una holgura que falta) queda como en el
código, así una edición incompleta del docente no detiene el cálculo.

Las columnas reales no conservan si el código escribió un límite como entero: un mínimo o un máximo igual al del código conserva el
tipo del código, y uno editado queda como float. El valor de cada parámetro vuelve con su tipo exacto por tipo_valor.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from . import catalogos_carga as CC
from .catalogos_adaptadores_etapa1 import NORMA_ISO, en_orden

TABLA_PARTIDA = "cat_parametro_defecto"
TABLA_EQUIPO = "cat_equipo_parametro"
TABLA_LAYOUT = "cat_layout_familia"
TABLA_SIMBOLO = "cat_simbolo"
AMBITO_ESCENARIO = "escenario"
AMBITO_TEMPORADA = "temporada"
AMBITO_DINAMICO = "dinamico"
AMBITO_HOLGURA = "holgura_capacidad"
RUBROS_ESCENARIO = ("pellet", "chip", "lena", "agar")
DUENO_CARGAS = "cargas"
CLAVE_JUSTIFICACION = "justificacion"


def _valor(fila: Mapping):
    """Valor de Python con su tipo exacto de una fila con tipo_valor, valor_num y valor_texto."""
    return CC.valor_de(fila["tipo_valor"], fila["valor_num"], fila["valor_texto"])


def _del_ambito(filas: Sequence[dict], ambito: str) -> dict[str, list[dict]]:
    """Filas de cat_parametro_defecto de un ámbito agrupadas por dueño, cada grupo en su orden de parámetro."""
    por: dict[str, list[dict]] = {}
    for f in sorted((f for f in filas if f["ambito"] == ambito), key=lambda f: (f["dueno"], f["orden"], f["clave"])):
        por.setdefault(f["dueno"], []).append(f)
    return por


def _limite(valor, codigo):
    """Límite de un parámetro: el del código si la tabla trae el mismo número (conserva si era entero) o el de la tabla."""
    if valor is None:
        return None
    return codigo if codigo is not None and not isinstance(codigo, bool) and valor == codigo else valor


def parametros_por_tipo(filas: Sequence[dict]) -> dict[str, list[dict]]:
    """Filas de cat_equipo_parametro agrupadas por tipo de equipo, cada grupo en su orden; las une con params_base combinar_parametros."""
    por: dict[str, list[dict]] = {}
    for f in sorted(filas, key=lambda f: (f["tipo"], f["orden"], f["clave"])):
        por.setdefault(f["tipo"], []).append(f)
    return por


def _parametro(f: Mapping, codigo=None):
    """Parametro de motor/equipos desde una fila de cat_equipo_parametro; codigo es el parámetro del código con la misma clave."""
    from ..motor.equipos import Parametro
    return Parametro(f["clave"], f["nombre"], _valor(f), f["unidad"], f["categoria"], f["fuente"], f["justificacion"],
                     _limite(f["minimo"], getattr(codigo, "minimo", None)), _limite(f["maximo"], getattr(codigo, "maximo", None)))


def combinar_parametros(base: Sequence, filas: Sequence[dict]) -> list:
    """Parámetros de una clase: los de params_base en su orden, cambiados por su fila si la tabla la trae, y después los nuevos."""
    por = {f["clave"]: f for f in filas}
    salida = [p if p.clave not in por else _parametro(por[p.clave], p) for p in base]
    conocidas = {p.clave for p in base}
    return salida + [_parametro(f) for f in filas if f["clave"] not in conocidas]


def _modulo_escenario(rubro: str):
    """Módulo de escenarios/ de un rubro de la etapa."""
    import importlib
    return importlib.import_module(f"{__package__.rsplit('.', 1)[0]}.escenarios.{rubro}")


def _param_escenario(f: Mapping, codigo):
    """Entrada de PARAMS (clave, etiqueta, mínimo, máximo, paso, formato) desde una fila; codigo si a la fila le falta el rango."""
    if not f["nombre"] or None in (f["minimo"], f["maximo"], f["paso"]) or (f["tipo_valor"] != "int" and f["decimales"] is None):
        return codigo
    conv = int if f["tipo_valor"] == "int" else float
    formato = "%d" if f["tipo_valor"] == "int" else f"%.{f['decimales']}f"
    return (f["clave"], f["nombre"], conv(f["minimo"]), conv(f["maximo"]), conv(f["paso"]), formato)


def _escenario(base: Mapping, params: Sequence, filas: Sequence[dict]) -> tuple[dict, list]:
    """BASE y PARAMS de un escenario: los del código cambiados por sus filas y, al final, los parámetros nuevos de la tabla."""
    por = {f["clave"]: f for f in filas}
    nuevo = {k: _valor(por[k]) if k in por else v for k, v in base.items()}
    nuevo.update({f["clave"]: _valor(f) for f in filas if f["clave"] not in base})
    vistos = {p[0] for p in params}
    lista = [_param_escenario(por[p[0]], p) if p[0] in por else p for p in params]
    lista += [x for x in (_param_escenario(f, None) for f in filas if f["clave"] not in vistos) if x is not None]
    return nuevo, lista


def escenarios_de_partida(filas: Sequence[dict]) -> dict[str, tuple[dict, list]]:
    """BASE y PARAMS de los escenarios de pellet, chip, leña y agar desde cat_parametro_defecto (ámbito escenario), por rubro."""
    por = _del_ambito(filas, AMBITO_ESCENARIO)
    salida = {}
    for rubro in RUBROS_ESCENARIO:
        m = _modulo_escenario(rubro)
        salida[rubro] = _escenario(m.BASE, m.PARAMS, por.get(rubro, []))
    return salida


def _supuesto(f: Mapping):
    """Supuesto de motor/operacion (clave, nombre, valor, unidad y justificación) desde una fila de cat_parametro_defecto."""
    from ..motor.operacion import Supuesto
    return Supuesto(f["clave"], f["nombre"], _valor(f), f["unidad"], f["justificacion"])


def supuestos_de_temporada(filas: Sequence[dict]) -> dict[str, list]:
    """SUPUESTOS de motor/temporada desde cat_parametro_defecto (ámbito temporada): rubro a su lista de Supuesto, en el orden del código."""
    from ..motor import temporada
    por = _del_ambito(filas, AMBITO_TEMPORADA)
    salida = {}
    for rubro in list(temporada.SUPUESTOS) + sorted(r for r in por if r not in temporada.SUPUESTOS):
        codigo, propias = temporada.SUPUESTOS.get(rubro, []), {f["clave"]: f for f in por.get(rubro, [])}
        lista = [_supuesto(propias[s.clave]) if s.clave in propias else s for s in codigo]
        vistos = {s.clave for s in codigo}
        salida[rubro] = lista + [_supuesto(f) for f in por.get(rubro, []) if f["clave"] not in vistos]
    return salida


def _dinamico(codigo: Mapping, filas: Sequence[dict]) -> dict:
    """Diccionario de supuestos del modelo dinámico (valores y al final su diccionario justificacion) cambiado por las filas de un dueño."""
    por = {f["clave"]: f for f in filas}
    just_codigo = codigo.get(CLAVE_JUSTIFICACION, {})
    valores = {k: _valor(por[k]) if k in por and por[k]["tipo_valor"] != "nulo" else v for k, v in codigo.items() if k != CLAVE_JUSTIFICACION}
    valores.update({f["clave"]: _valor(f) for f in filas if f["clave"] not in codigo and f["tipo_valor"] != "nulo"})
    just = {k: por[k]["justificacion"] if k in por else v for k, v in just_codigo.items()}
    just.update({f["clave"]: f["justificacion"] for f in filas if f["clave"] not in just_codigo and f["justificacion"]})
    return {**valores, CLAVE_JUSTIFICACION: just}


def supuestos_dinamicos(filas: Sequence[dict]) -> dict[str, dict]:
    """SUPUESTOS de motor/dinamico (tomate y biomasa) desde cat_parametro_defecto (ámbito dinamico)."""
    from ..motor import dinamico
    por = _del_ambito(filas, AMBITO_DINAMICO)
    return {rubro: _dinamico(datos, por.get(rubro, [])) for rubro, datos in dinamico.SUPUESTOS.items()}


def supuestos_de_cargas(filas: Sequence[dict]) -> dict:
    """SUPUESTOS_CARGAS de motor/dinamico (secado por cargas) desde cat_parametro_defecto (ámbito dinamico, dueño cargas)."""
    from ..motor import dinamico
    return _dinamico(dinamico.SUPUESTOS_CARGAS, _del_ambito(filas, AMBITO_DINAMICO).get(DUENO_CARGAS, []))


def holguras_de_capacidad(filas: Sequence[dict]) -> dict[str, dict[str, float]]:
    """HOLGURAS de escenarios/capacidades desde cat_parametro_defecto (ámbito holgura_capacidad): rubro a equipo y holgura."""
    from ..escenarios import capacidades
    por = _del_ambito(filas, AMBITO_HOLGURA)
    salida = {}
    for rubro in list(capacidades.HOLGURAS) + sorted(r for r in por if r not in capacidades.HOLGURAS):
        d = dict(capacidades.HOLGURAS.get(rubro, {}))
        d.update({f["clave"]: _valor(f) for f in por.get(rubro, [])})
        salida[rubro] = d
    return salida


def familias_de_layout(filas: Sequence[dict]) -> dict[str, tuple]:
    """FAMILIAS de motor/layout desde cat_layout_familia: familia a (variable, tamaño de referencia, dimensiones, exponentes, justificación)."""
    from ..motor import layout
    d = {f["id"]: (f["variable"], f["referencia"], (f["largo_m"], f["ancho_m"], f["alto_m"]), (f["exp_largo"], f["exp_ancho"], f["exp_alto"]),
                   f["justificacion"]) for f in filas}
    return en_orden({**layout.FAMILIAS, **d}, layout.FAMILIAS)


def familias_por_simbolo(filas: Sequence[dict]) -> dict[str, str]:
    """_POR_SIMBOLO de motor/layout desde la columna familia_layout de cat_simbolo (ISO 10628); un símbolo sin familia usa la general."""
    from ..motor import layout
    d = dict(layout._POR_SIMBOLO)
    for f in filas:
        if f["norma"] == NORMA_ISO and f["familia_layout"]:
            d[f["codigo"]] = f["familia_layout"]
        elif f["norma"] == NORMA_ISO:
            d.pop(f["codigo"], None)
    return en_orden(d, layout._POR_SIMBOLO)
