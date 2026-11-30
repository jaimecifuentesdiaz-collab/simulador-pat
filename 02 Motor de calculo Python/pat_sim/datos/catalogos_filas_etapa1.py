# Título: Filas de la etapa 1 de los catálogos: normas, símbolos, taxonomía, lazos típicos, fuentes y citas
"""Generadores de filas de la etapa 1 del plan de migración: fuentes y citas, taxonomía de funciones, categorías y letras de la
ISO 10628, familias de layout, símbolos, señales y pistas de ISA-5.1 y lazos típicos de instrumentación.

Cada función lee las constantes del código sin modificarlas y devuelve una lista de diccionarios con las columnas de la tabla.
cat_layout_familia pertenece al bloque de layout (etapa 4 del diseño), pero se carga aquí porque cat_simbolo la referencia."""
from __future__ import annotations

import csv
import re

FUENTE_ISO = "UNE-EN ISO 10628:2001, Tabla C.1"
FUENTE_SIMBOLO_ISO = "UNE-EN ISO 10628:2001, Tabla C.1 y Anexo D (simbolos/iso10628.py)"
DATOS_DIBUJO_ISO = {"caja": "60 x 60", "modulo": "1 módulo = 5 unidades"}
FUENTE_ISA_LETRAS = "ISA-5.1 (Carballo y Romero, 2011, Tabla 3, p. 18)"
FUENTE_ISA_SENALES = "ISA-5.1 (Carballo y Romero, 2011, Tabla 15, p. 34)"
FUENTE_ISA_LAZOS = "Carballo y Romero (2011) y estructura de ISA-5.4 (motor/instrumentacion.py)"


def _leer_csv(ruta) -> list[dict]:
    """Filas de un CSV de fuentes con las columnas cita, archivo, doi, url, fecha_consulta, nota y sha1."""
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def fuentes() -> list[dict]:
    """cat_fuente: fuentes de los tres CSV del paquete (la clave es el archivo) y las fuentes de los factores de costo."""
    from . import bd
    from ..motor import factores_costo as FC
    salida = []
    for ruta in (bd.CSV_FUENTES, bd.CSV_FUENTES_BIOMASA, bd.CSV_FUENTES_AGAR):
        for r in _leer_csv(ruta):
            salida.append(dict(clave=r["archivo"], cita=r["cita"], archivo=r["archivo"], doi=r["doi"], isbn="", url=r["url"],
                               fecha_consulta=r["fecha_consulta"], nota=r["nota"], sha1=r["sha1"], verificado=""))
    for f in FC.FUENTES_FACTORES:
        salida.append(dict(clave=f["clave"], cita=f["referencia"], archivo=f["archivo"], doi=f["doi"], isbn=f["isbn"], url=f["url"],
                           fecha_consulta="", nota="", sha1="", verificado=f["verificado"]))
    return salida


def citas() -> list[dict]:
    """cat_cita: citas cortas por ámbito (tomate, agar, plantas genéricas y calculadoras); sin enlace a cat_fuente por ahora."""
    from ..catalogos import plantas_agar, plantas_genericas, plantas_tomate
    from ..motor import calculadoras
    ambitos = (("plantas_tomate", plantas_tomate.FUENTES), ("plantas_agar", plantas_agar.FUENTES),
               ("plantas_genericas", plantas_genericas.REFERENCIAS), ("calculadoras", calculadoras.FUENTES))
    return [dict(ambito=a, clave=k, texto=t, fuente_clave=None) for a, d in ambitos for k, t in d.items()]


def grupos_funcion() -> list[dict]:
    """cat_grupo_funcion: los 15 grupos de la taxonomía con su orden en la lista."""
    from ..catalogos import taxonomia as TX
    return [dict(id=k, nombre=n, orden=i + 1, fuente=TX.FUENTE) for i, (k, n, _f) in enumerate(TX.GRUPOS)]


def funciones_proceso() -> list[dict]:
    """cat_funcion_proceso: funciones de las cadenas de operaciones, cada una con el grupo de la taxonomía que la contiene."""
    from ..catalogos import plantas_genericas as PG, taxonomia as TX
    grupo = {f: g for g, _n, fs in TX.GRUPOS for f in fs}
    return [dict(id=k, nombre=n, grupo_id=grupo[k], fuente="") for k, n in PG.FUNCIONES.items()]


def categorias_iso() -> list[dict]:
    """cat_iso_categoria: las 24 categorías de la Tabla C.1 con el grupo de función que se deduce de cada una."""
    from ..catalogos import taxonomia as TX
    from ..simbolos import iso10628 as ISO
    return [dict(numero=k, nombre=n, grupo_funcion=TX.FUNCION_FAMILIA.get(k), fuente=FUENTE_ISO) for k, n in ISO.CATEGORIAS.items()]


def letras_norma() -> list[dict]:
    """cat_norma_letra: letras código de la ISO 10628 (equipos y válvulas) y letras de identificación de ISA-5.1."""
    from ..simbolos import iso10628 as ISO, isa51 as ISA
    bloques = (("ISO 10628 equipo", ISO.LETRAS_EQUIPO, "UNE-EN ISO 10628:2001, Anexo D.2"),
               ("ISO 10628 valvula", ISO.LETRAS_VALVULA, "UNE-EN ISO 10628:2001, Anexo D.3"),
               ("ISA-5.1 primera letra", ISA.PRIMERA_LETRA, FUENTE_ISA_LETRAS),
               ("ISA-5.1 letra sucesiva", ISA.LETRAS_SUCESIVAS, FUENTE_ISA_LETRAS),
               ("ISA-5.1 modificador", ISA.MODIFICADORES, FUENTE_ISA_LETRAS))
    return [dict(norma=n, letra=l, significado=s, fuente=f) for n, d, f in bloques for l, s in d.items()]


def familias_layout() -> list[dict]:
    """cat_layout_familia: dimensiones de referencia de cada familia de equipo y exponentes de escala."""
    from ..motor import layout as LA
    return [dict(id=k, variable=v[0], referencia=v[1], largo_m=v[2][0], ancho_m=v[2][1], alto_m=v[2][2], exp_largo=v[3][0],
                 exp_ancho=v[3][1], exp_alto=v[3][2], justificacion=v[4]) for k, v in LA.FAMILIAS.items()]


def _simbolos_iso() -> list[dict]:
    """Filas de cat_simbolo de la norma ISO 10628, con su grupo de función y su familia de layout."""
    from ..catalogos import taxonomia as TX
    from ..motor import layout as LA
    from ..simbolos import iso10628 as ISO
    return [dict(norma="ISO 10628", codigo=k, nombre=n, iso_categoria=c, letra=l, svg=s,
                 parametros=dict(DATOS_DIBUJO_ISO), grupo_funcion=TX.FUNCION_SIMBOLO.get(k),
                 familia_layout=LA._POR_SIMBOLO.get(k), fuente=FUENTE_SIMBOLO_ISO) for k, (n, c, l, s) in ISO.SIMBOLOS.items()]


def _svg_isa(e: dict) -> str:
    """Dibujo de un elemento de instrumentación centrado en (30, 30), sin número de lazo; vacío si isa51.py no lo puede dibujar."""
    from ..simbolos import isa51 as ISA
    try:
        return ISA.simbolo_svg(e["simbolo"], e["letras"], "", 30, 30, e["ubicacion"])
    except Exception:
        return ""


def _simbolos_isa() -> list[dict]:
    """Filas de cat_simbolo de los elementos de instrumentación ISA-5.1 e ISA-5.4, con el dibujo que arma isa51.py."""
    from ..simbolos import isa51 as ISA
    return [dict(norma="ISA-5.1", codigo=k, nombre=e["nombre"], iso_categoria=None, letra=e["letras"], svg=_svg_isa(e),
                 parametros=dict(grupo=e["grupo"], simbolo=e["simbolo"], ubicacion=e["ubicacion"], isa51=e["isa51"]),
                 grupo_funcion=None, familia_layout=None, fuente=e["fuente"]) for k, e in ISA.ELEMENTOS.items()]


def simbolos() -> list[dict]:
    """cat_simbolo: 76 símbolos ISO 10628 y 37 elementos de instrumentación ISA-5.1 e ISA-5.4."""
    return _simbolos_iso() + _simbolos_isa()


def senales_isa() -> list[dict]:
    """cat_isa_senal: líneas de señal de ISA-5.1 con su trazo y su marca."""
    from ..simbolos import isa51 as ISA
    return [dict(codigo=k, nombre=n, trazo=t, marca=m, fuente=FUENTE_ISA_SENALES) for k, (n, t, m) in ISA.SENALES.items()]


def _fuente_pista(texto: str) -> str:
    """Páginas de ISA citadas dentro del texto de una pista; «buena práctica» si no cita ninguna."""
    m = re.search(r"\((?:ejemplos )?(ISA pp?\. [^)]*)\)", texto)
    return f"Carballo y Romero (2011): {m.group(1)}" if m else "Buena práctica, sin página de ISA"


def pistas_isa() -> list[dict]:
    """cat_isa_pista: pistas generales de ISA-5.1 del validador de lazos, con la página que cita cada una."""
    from ..motor import validador as VA
    return [dict(numero=k, texto=t, fuente=_fuente_pista(t)) for k, t in VA.ISA_GENERAL.items()]


def lazos_tipicos() -> list[dict]:
    """cat_lazo_tipico: lazo típico por variable medida con los parámetros de equipo que puede controlar."""
    from ..motor import instrumentacion as INS
    return [dict(variable=k, letra=v["letra"], nombre=v["nombre"], parametros=list(v["parametros"]), fuente=FUENTE_ISA_LAZOS)
            for k, v in INS.TIPICOS.items()]


def lazos_miembros() -> list[dict]:
    """cat_lazo_miembro: instrumentos de cada lazo típico en orden, con su símbolo y su rol."""
    from ..motor import instrumentacion as INS
    return [dict(variable=k, orden=i + 1, etiqueta=m[0], simbolo=m[1], rol=m[2])
            for k, v in INS.TIPICOS.items() for i, m in enumerate(v["miembros"])]


GENERADORES = {
    "cat_fuente": fuentes, "cat_cita": citas, "cat_grupo_funcion": grupos_funcion, "cat_funcion_proceso": funciones_proceso,
    "cat_iso_categoria": categorias_iso, "cat_norma_letra": letras_norma, "cat_layout_familia": familias_layout,
    "cat_simbolo": simbolos, "cat_isa_senal": senales_isa, "cat_isa_pista": pistas_isa, "cat_lazo_tipico": lazos_tipicos,
    "cat_lazo_miembro": lazos_miembros,
}
