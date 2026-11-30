# Título: Adaptadores de la etapa 1 de los catálogos: de las filas de cada tabla a la estructura que escribe el código
"""Adaptadores de la etapa 1 del plan de migración: normas, símbolos, taxonomía, lazos típicos, fuentes y citas.

Cada función recibe las filas normalizadas de una tabla cat_* (las que entrega catalogos.leer) y devuelve la misma estructura, con
los mismos valores y los mismos tipos de Python, que hoy está escrita como constante en el módulo del programa. Son la inversa de
catalogos_filas_etapa1.py: los módulos las pasan a catalogos.catalogo(tabla, adaptador, respaldo) y la constante del código queda como
respaldo.

Las filas de la nube y del espejo llegan ordenadas por la clave primaria, que no es el orden del código, y ese orden importa en las
listas de la interfaz y en las láminas. Por eso cada adaptador deja primero las claves que ya conoce el código, en el orden del código,
y después las nuevas, ordenadas por su texto (una fila que agrega el docente).

Cada adaptador tiene su propio nombre porque catalogos.catalogo guarda en su caché la estructura por tabla, versión, origen y nombre
del adaptador. Una estructura que depende de dos tablas (los grupos de la taxonomía y los lazos típicos) usa dos adaptadores y la
une el módulo que la lee, así cada tabla se actualiza con su propia versión.
"""
from __future__ import annotations

from typing import Mapping, Sequence

NORMA_ISO = "ISO 10628"
NORMA_ISA = "ISA-5.1"
LETRAS_ISO_EQUIPO = "ISO 10628 equipo"
LETRAS_ISO_VALVULA = "ISO 10628 valvula"
LETRAS_ISA_PRIMERA = "ISA-5.1 primera letra"
LETRAS_ISA_SUCESIVA = "ISA-5.1 letra sucesiva"
LETRAS_ISA_MODIFICADOR = "ISA-5.1 modificador"


def en_orden(datos: Mapping, referencia: Sequence) -> dict:
    """Copia de datos con primero las claves de referencia (en su orden) y después las demás, ordenadas por su texto."""
    conocidas = [k for k in referencia if k in datos]
    vistas = set(conocidas)
    nuevas = sorted((k for k in datos if k not in vistas), key=str)
    return {k: datos[k] for k in conocidas + nuevas}


def _letras(filas: Sequence[dict], norma: str, referencia: Sequence) -> dict[str, str]:
    """Diccionario letra a significado de una norma de cat_norma_letra, en el orden de la constante del código."""
    return en_orden({f["letra"]: f["significado"] for f in filas if f["norma"] == norma}, referencia)


def letras_equipo(filas: Sequence[dict]) -> dict[str, str]:
    """LETRAS_EQUIPO de simbolos/iso10628 desde cat_norma_letra."""
    from ..simbolos import iso10628
    return _letras(filas, LETRAS_ISO_EQUIPO, iso10628.LETRAS_EQUIPO)


def letras_valvula(filas: Sequence[dict]) -> dict[str, str]:
    """LETRAS_VALVULA de simbolos/iso10628 desde cat_norma_letra."""
    from ..simbolos import iso10628
    return _letras(filas, LETRAS_ISO_VALVULA, iso10628.LETRAS_VALVULA)


def primera_letra(filas: Sequence[dict]) -> dict[str, str]:
    """PRIMERA_LETRA de simbolos/isa51 desde cat_norma_letra."""
    from ..simbolos import isa51
    return _letras(filas, LETRAS_ISA_PRIMERA, isa51.PRIMERA_LETRA)


def letras_sucesivas(filas: Sequence[dict]) -> dict[str, str]:
    """LETRAS_SUCESIVAS de simbolos/isa51 desde cat_norma_letra."""
    from ..simbolos import isa51
    return _letras(filas, LETRAS_ISA_SUCESIVA, isa51.LETRAS_SUCESIVAS)


def modificadores(filas: Sequence[dict]) -> dict[str, str]:
    """MODIFICADORES de simbolos/isa51 desde cat_norma_letra."""
    from ..simbolos import isa51
    return _letras(filas, LETRAS_ISA_MODIFICADOR, isa51.MODIFICADORES)


def categorias_iso(filas: Sequence[dict]) -> dict[int, str]:
    """CATEGORIAS de simbolos/iso10628 desde cat_iso_categoria: número de la Tabla C.1 a nombre."""
    from ..simbolos import iso10628
    return en_orden({f["numero"]: f["nombre"] for f in filas}, iso10628.CATEGORIAS)


def simbolos_iso(filas: Sequence[dict]) -> dict[str, tuple[str, int, str, str]]:
    """SIMBOLOS de simbolos/iso10628 desde cat_simbolo: código a (nombre, categoría, letra, dibujo SVG)."""
    from ..simbolos import iso10628
    return en_orden({f["codigo"]: (f["nombre"], f["iso_categoria"], f["letra"], f["svg"]) for f in filas if f["norma"] == NORMA_ISO},
                    iso10628.SIMBOLOS)


def elementos_isa(filas: Sequence[dict]) -> dict[str, dict]:
    """ELEMENTOS de simbolos/isa51 desde cat_simbolo: código a nombre, grupo, símbolo, ubicación, letras, isa51 y fuente."""
    from ..simbolos import isa51
    d = {f["codigo"]: dict(nombre=f["nombre"], grupo=f["parametros"]["grupo"], simbolo=f["parametros"]["simbolo"],
                           ubicacion=f["parametros"]["ubicacion"], letras=f["letra"], isa51=f["parametros"]["isa51"], fuente=f["fuente"])
         for f in filas if f["norma"] == NORMA_ISA}
    return en_orden(d, isa51.ELEMENTOS)


def senales_isa(filas: Sequence[dict]) -> dict[str, tuple[str, str, str]]:
    """SENALES de simbolos/isa51 desde cat_isa_senal: código a (nombre, trazo, marca)."""
    from ..simbolos import isa51
    return en_orden({f["codigo"]: (f["nombre"], f["trazo"], f["marca"]) for f in filas}, isa51.SENALES)


def pistas_isa(filas: Sequence[dict]) -> dict[int, str]:
    """ISA_GENERAL de motor/validador desde cat_isa_pista: número de regla a texto de la pista general."""
    return {f["numero"]: f["texto"] for f in sorted(filas, key=lambda f: f["numero"])}


def grupos_funcion(filas: Sequence[dict]) -> list[tuple[str, str]]:
    """Grupos de la taxonomía desde cat_grupo_funcion, por su orden: lista de (id, nombre). Las funciones de cada grupo las trae
    cat_funcion_proceso (funciones_por_grupo) y las une catalogos/taxonomia.grupos."""
    return [(f["id"], f["nombre"]) for f in sorted(filas, key=lambda f: f["orden"])]


def fuente_taxonomia(filas: Sequence[dict]) -> str:
    """FUENTE de catalogos/taxonomia desde cat_grupo_funcion: la fuente del primer grupo de la lista."""
    return sorted(filas, key=lambda f: f["orden"])[0]["fuente"]


def funciones_por_grupo(filas: Sequence[dict]) -> dict[str, tuple[str, ...]]:
    """Funciones de proceso de cada grupo desde cat_funcion_proceso, en el orden de la constante GRUPOS del código."""
    from ..catalogos import taxonomia
    ref = {g: fs for g, _n, fs in taxonomia.GRUPOS}
    salida: dict[str, list[str]] = {}
    for f in filas:
        salida.setdefault(f["grupo_id"], []).append(f["id"])
    return {g: tuple(sorted(fs, key=lambda x, r=ref.get(g, ()): (r.index(x) if x in r else len(r), x))) for g, fs in salida.items()}


def funcion_de_simbolo(filas: Sequence[dict]) -> dict[str, str]:
    """FUNCION_SIMBOLO de catalogos/taxonomia desde cat_simbolo: símbolo ISO 10628 a grupo de función, solo los que tienen grupo."""
    from ..catalogos import taxonomia
    return en_orden({f["codigo"]: f["grupo_funcion"] for f in filas if f["norma"] == NORMA_ISO and f["grupo_funcion"]},
                    taxonomia.FUNCION_SIMBOLO)


def funcion_de_familia(filas: Sequence[dict]) -> dict[int, str]:
    """FUNCION_FAMILIA de catalogos/taxonomia desde cat_iso_categoria: categoría de la Tabla C.1 a grupo de función."""
    from ..catalogos import taxonomia
    return en_orden({f["numero"]: f["grupo_funcion"] for f in filas if f["grupo_funcion"]}, taxonomia.FUNCION_FAMILIA)


def lazos_tipicos(filas: Sequence[dict]) -> dict[str, dict]:
    """Datos propios de cada lazo típico desde cat_lazo_tipico: variable a letra, nombre y parámetros (tupla). Los miembros los trae
    cat_lazo_miembro (miembros_de_lazo) y los une motor/instrumentacion.tipicos."""
    from ..motor import instrumentacion
    d = {f["variable"]: dict(letra=f["letra"], nombre=f["nombre"], parametros=tuple(f["parametros"])) for f in filas}
    return en_orden(d, instrumentacion.TIPICOS)


def miembros_de_lazo(filas: Sequence[dict]) -> dict[str, tuple[tuple[str, str, str], ...]]:
    """Instrumentos de cada lazo típico desde cat_lazo_miembro: variable a tupla de (etiqueta, símbolo, rol) en su orden."""
    salida: dict[str, list] = {}
    for f in sorted(filas, key=lambda f: (f["variable"], f["orden"])):
        salida.setdefault(f["variable"], []).append((f["etiqueta"], f["simbolo"], f["rol"]))
    return {v: tuple(m) for v, m in salida.items()}


def _citas(filas: Sequence[dict], ambito: str, referencia: Sequence) -> dict[str, str]:
    """Citas cortas de un ámbito de cat_cita: clave a texto, en el orden de la constante del código."""
    return en_orden({f["clave"]: f["texto"] for f in filas if f["ambito"] == ambito}, referencia)


def citas_tomate(filas: Sequence[dict]) -> dict[str, str]:
    """FUENTES de catalogos/plantas_tomate desde cat_cita (ámbito plantas_tomate)."""
    from ..catalogos import plantas_tomate
    return _citas(filas, "plantas_tomate", plantas_tomate.FUENTES)


def citas_agar(filas: Sequence[dict]) -> dict[str, str]:
    """FUENTES de catalogos/plantas_agar desde cat_cita (ámbito plantas_agar)."""
    from ..catalogos import plantas_agar
    return _citas(filas, "plantas_agar", plantas_agar.FUENTES)


def citas_genericas(filas: Sequence[dict]) -> dict[str, str]:
    """REFERENCIAS de catalogos/plantas_genericas desde cat_cita (ámbito plantas_genericas)."""
    from ..catalogos import plantas_genericas
    return _citas(filas, "plantas_genericas", plantas_genericas.REFERENCIAS)


def citas_calculadoras(filas: Sequence[dict]) -> dict[str, str]:
    """FUENTES de motor/calculadoras desde cat_cita (ámbito calculadoras)."""
    from ..motor import calculadoras
    return _citas(filas, "calculadoras", calculadoras.FUENTES)


def extras_de_fuentes(filas: Sequence[dict]) -> list[tuple]:
    """EXTRAS de datos/fuentes_indice desde cat_fuente: (cita, archivo, url o None, nota) de cada fuente adicional que ya conoce el
    código; la fila del catálogo (clave igual al archivo) cambia su cita, su enlace y su nota, y la que falta queda con la del código."""
    from . import fuentes_indice
    por_clave = {f["clave"]: f for f in filas}
    salida = []
    for cita, archivo, url, nota in fuentes_indice.EXTRAS:
        f = por_clave.get(archivo)
        salida.append((f["cita"], archivo, f["url"] or None, f["nota"]) if f else (cita, archivo, url, nota))
    return salida
