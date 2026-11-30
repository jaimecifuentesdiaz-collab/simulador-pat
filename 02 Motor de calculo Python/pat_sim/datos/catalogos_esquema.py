# Título: Especificación de columnas de los catálogos y DDL del espejo SQLite
"""Especificación de columnas de las 34 tablas de catálogo (prefijo cat_) y de catalogo_version.

Una sola descripción en Python de las tablas de Supabase (supabase/05_catalogos.sql) de la que salen el DDL del espejo SQLite y
la lista de columnas que usan la carga y la lectura. Una prueba compara esta especificación con el SQL para que no se separen.

Formato de cada columna: «nombre:tipo», con «?» si admite nulo y «!» si es una identidad generada. Tipos abstractos: texto, real,
entero, logico, fecha, tiempo, json, lista y uuid. Las columnas de registro (actualizado y actualizado_por) existen en todas las
tablas y se agregan solas. La clave primaria va separada por comas y las llaves foráneas como «columna>tabla.columna».
"""
from __future__ import annotations

from typing import NamedTuple

TIPOS_PG = {
    "texto": ("text",), "real": ("double precision",), "entero": ("smallint", "integer", "bigint"), "logico": ("boolean",),
    "fecha": ("date",), "tiempo": ("timestamp with time zone",), "json": ("jsonb",), "lista": ("text[]",), "uuid": ("uuid",),
}
TIPOS_SQLITE = {
    "texto": "TEXT", "real": "REAL", "entero": "INTEGER", "logico": "INTEGER", "fecha": "TEXT", "tiempo": "TEXT", "json": "TEXT",
    "lista": "TEXT", "uuid": "TEXT",
}
COLUMNAS_REGISTRO = ("actualizado:tiempo", "actualizado_por:uuid?")
TABLA_VERSION = "catalogo_version"
TABLA_VERSION_LOCAL = "cat_version_local"
DDL_VERSION_LOCAL = (
    "CREATE TABLE IF NOT EXISTS cat_version_local (\n"
    "  catalogo TEXT NOT NULL PRIMARY KEY,\n  version INTEGER NOT NULL DEFAULT 0,\n  filas INTEGER NOT NULL DEFAULT 0,\n"
    "  huella TEXT NOT NULL DEFAULT '',\n  sincronizado TEXT NOT NULL DEFAULT '',\n"
    "  origen TEXT NOT NULL DEFAULT 'codigo' CHECK (origen IN ('nube', 'codigo')),\n"
    "  cambios_locales INTEGER NOT NULL DEFAULT 0 CHECK (cambios_locales IN (0, 1))\n)"
)


class Columna(NamedTuple):
    """Una columna: nombre, tipo abstracto, si es obligatoria y si es una identidad generada."""
    nombre: str
    tipo: str
    obligatoria: bool
    identidad: bool


ESPECIFICACION = {
    "catalogo_version": dict(
        columnas=("catalogo:texto", "version:entero", "filas:entero", "huella:texto",),
        pk="catalogo",
    ),
    "cat_fuente": dict(
        columnas=("clave:texto", "cita:texto", "archivo:texto", "doi:texto", "isbn:texto", "url:texto",
            "fecha_consulta:texto", "nota:texto", "sha1:texto", "verificado:texto",),
        pk="clave",
    ),
    "cat_cita": dict(
        columnas=("ambito:texto", "clave:texto", "texto:texto", "fuente_clave:texto?",),
        pk="ambito,clave", fk="fuente_clave>cat_fuente.clave",
    ),
    "cat_grupo_funcion": dict(
        columnas=("id:texto", "nombre:texto", "orden:entero", "fuente:texto",),
        pk="id",
    ),
    "cat_funcion_proceso": dict(
        columnas=("id:texto", "nombre:texto", "grupo_id:texto", "fuente:texto",),
        pk="id", fk="grupo_id>cat_grupo_funcion.id",
    ),
    "cat_iso_categoria": dict(
        columnas=("numero:entero", "nombre:texto", "grupo_funcion:texto?", "fuente:texto",),
        pk="numero", fk="grupo_funcion>cat_grupo_funcion.id",
    ),
    "cat_norma_letra": dict(
        columnas=("norma:texto", "letra:texto", "significado:texto", "fuente:texto",),
        pk="norma,letra",
    ),
    "cat_layout_familia": dict(
        columnas=("id:texto", "variable:texto", "referencia:real", "largo_m:real", "ancho_m:real", "alto_m:real",
            "exp_largo:real", "exp_ancho:real", "exp_alto:real", "justificacion:texto",),
        pk="id",
    ),
    "cat_simbolo": dict(
        columnas=("norma:texto", "codigo:texto", "nombre:texto", "iso_categoria:entero?", "letra:texto",
            "svg:texto", "parametros:json", "grupo_funcion:texto?", "familia_layout:texto?", "fuente:texto",),
        pk="norma,codigo", fk="iso_categoria>cat_iso_categoria.numero;grupo_funcion>cat_grupo_funcion.id;familia_layout>cat_layout_familia.id",
    ),
    "cat_isa_senal": dict(
        columnas=("codigo:texto", "nombre:texto", "trazo:texto", "marca:texto", "fuente:texto",),
        pk="codigo",
    ),
    "cat_isa_pista": dict(
        columnas=("numero:entero", "texto:texto", "fuente:texto",),
        pk="numero",
    ),
    "cat_lazo_tipico": dict(
        columnas=("variable:texto", "letra:texto", "nombre:texto", "parametros:lista", "fuente:texto",),
        pk="variable",
    ),
    "cat_lazo_miembro": dict(
        columnas=("variable:texto", "orden:entero", "etiqueta:texto", "simbolo:texto", "rol:texto",),
        pk="variable,orden", fk="variable>cat_lazo_tipico.variable",
    ),
    "cat_costo_referencia": dict(
        columnas=("clave:texto", "nombre:texto", "consulta_web:texto", "magnitud:texto", "unidad:texto",
            "tamano_ref:real?", "costo_ref_usd:real?", "anio:entero?", "rango_min:real?", "rango_max:real?",
            "correlacion:texto", "categoria:texto", "fuente:texto", "url:texto",),
        pk="clave",
    ),
    "cat_equipo": dict(
        columnas=("tipo:texto", "nombre:texto", "rubro:texto", "rubros:lista", "clase_en_codigo:logico",
            "modulo:texto", "simbolo:texto", "iso_categoria:entero?", "iso_letra:texto", "nombre_referencia:texto",
            "unidad_capacidad:texto", "costo_clave:texto?", "variable_costo:texto", "familia_hand:texto",
            "equipo_turton:texto", "clase_costo:texto", "nota_costo:texto", "fuente:texto",),
        pk="tipo", fk="iso_categoria>cat_iso_categoria.numero;costo_clave>cat_costo_referencia.clave",
    ),
    "cat_equipo_parametro": dict(
        columnas=("tipo:texto", "clave:texto", "orden:entero", "nombre:texto", "tipo_valor:texto",
            "valor_num:real?", "valor_texto:texto?", "unidad:texto", "categoria:texto", "fuente:texto",
            "justificacion:texto", "minimo:real?", "maximo:real?",),
        pk="tipo,clave", fk="tipo>cat_equipo.tipo",
    ),
    "cat_equipo_referencia": dict(
        columnas=("id:entero!", "tipo:texto", "punto:texto", "fabricante:texto", "modelo:texto",
            "nombre_pagina:texto?", "proveedor:texto?", "capacidad:real?", "unidad:texto", "cap_original:real?",
            "unidad_original:texto", "nota_conversion:texto", "precio_texto:texto?", "precio_usd:real?",
            "moneda:texto", "precio_puntual:logico", "usar_en_ajuste:logico", "anio_precio:entero?",
            "fecha_consulta:texto", "url:texto", "potencia_kw:real?", "largo_m:real?", "ancho_m:real?",
            "alto_m:real?", "peso_kg:real?", "material:texto?", "garantia_meses:real?",
            "plazo_entrega_semanas:real?", "mtbf_h:real?", "mttr_h:real?", "confiabilidad_texto:texto?",
            "categoria:texto", "nota:texto?",),
        pk="id", fk="tipo>cat_equipo.tipo",
    ),
    "cat_tamano_comercial": dict(
        columnas=("tipo:texto", "modelo:texto", "magnitud:texto", "capacidad:real", "unidad:texto",
            "fuente_capacidad:texto", "mtbf_h:real?", "mttr_h:real?", "fuente_confiabilidad:texto",
            "precio_usd:real?", "anio_precio:entero?", "fuente_precio:texto", "largo_m:real?", "ancho_m:real?",
            "alto_m:real?", "fuente_dimensiones:texto", "categoria:texto", "url:texto",),
        pk="tipo,modelo", fk="tipo>cat_equipo.tipo",
    ),
    "cat_diametro_nominal": dict(
        columnas=("dn_mm:entero", "pulgadas:texto", "fuente:texto",),
        pk="dn_mm",
    ),
    "cat_factor_costo": dict(
        columnas=("metodo:texto", "clave:texto", "atributo:texto", "orden:entero", "tipo_valor:texto",
            "valor_num:real?", "valor_texto:texto?", "unidad:texto", "categoria:texto", "fuente:texto",),
        pk="metodo,clave,atributo",
    ),
    "cat_internacion_pais": dict(
        columnas=("pais:texto", "acuerdo:texto?", "region_flete:texto", "fuente:texto",),
        pk="pais",
    ),
    "cat_parametro_global": dict(
        columnas=("clave:texto", "grupo:texto", "nombre:texto", "tipo_valor:texto", "valor_num:real?",
            "valor_texto:texto?", "unidad:texto", "categoria:texto", "fuente:texto", "fecha:fecha?", "minimo:real?",
            "maximo:real?",),
        pk="clave",
    ),
    "cat_tipo_demanda": dict(
        columnas=("id:texto", "nombre:texto", "logica:texto", "descripcion:texto", "modulo:texto", "fuente:texto",),
        pk="id",
    ),
    "cat_tipo_planta": dict(
        columnas=("id:texto", "nombre:texto", "producto:texto", "materia_prima:texto", "unidad:texto",
            "region:texto", "rubro:texto", "escenario:texto?", "demanda_defecto:texto?", "produccion_valor:real?",
            "produccion_unidad:texto", "produccion_fuente:texto", "servicios:json", "referencias:lista",
            "equipos_servicio:lista",),
        pk="id", fk="demanda_defecto>cat_tipo_demanda.id",
    ),
    "cat_operacion_tipo": dict(
        columnas=("planta_id:texto", "orden:entero", "codigo:texto", "nombre:texto", "funcion:texto",
            "tipo_equipo:texto", "estados_entrada:lista", "estado_salida:texto", "opcional:logico", "rama:texto",
            "servicios:lista", "alternativas:lista", "equivalentes:lista", "nota:texto",),
        pk="planta_id,orden", fk="planta_id>cat_tipo_planta.id;funcion>cat_funcion_proceso.id;tipo_equipo>cat_equipo.tipo",
    ),
    "cat_compatibilidad": dict(
        columnas=("planta_id:texto", "demanda_id:texto", "nivel:entero", "justificacion:texto", "fuente:texto",),
        pk="planta_id,demanda_id", fk="planta_id>cat_tipo_planta.id;demanda_id>cat_tipo_demanda.id",
    ),
    "cat_modelo_planta": dict(
        columnas=("familia:texto", "id:texto", "orden:entero", "nombre:texto", "corto:texto", "descripcion:texto",
            "es_base:logico", "vigente:logico", "parametros:json", "fuente:texto",),
        pk="familia,id",
    ),
    "cat_tamano_planta": dict(
        columnas=("familia:texto", "id:texto", "orden:entero", "nombre:texto", "cantidad:real",
            "unidad_cantidad:texto", "dias:entero", "horas_dia:real", "media_t_h:real?", "descripcion:texto",
            "citas:lista",),
        pk="familia,id",
    ),
    "cat_estado_material": dict(
        columnas=("rubro:texto", "codigo:texto", "orden:real", "nombre:texto", "etapa:texto", "fuente:texto",),
        pk="rubro,codigo",
    ),
    "cat_precedencia": dict(
        columnas=("rubro:texto", "tipo:texto", "acepta:texto", "entrega:texto", "opcional:logico", "fuente:texto",),
        pk="rubro,tipo",
    ),
    "cat_perfil_demanda": dict(
        columnas=("id:texto", "nombre:texto", "logica:texto", "unidad:texto", "periodo:texto",
            "inventariable:logico", "descripcion:texto", "generador:texto", "fuente:texto",),
        pk="id",
    ),
    "cat_distribucion_llegada": dict(
        columnas=("id:texto", "nombre:texto", "forma:texto", "explicacion:texto", "explicacion_agar:texto",
            "densidad:texto", "fuente:texto",),
        pk="id",
    ),
    "cat_desafio": dict(
        columnas=("id:entero!", "titulo:texto", "enunciado:texto", "producto:texto", "rubro:texto", "demanda:json",
            "precios:json", "autor:texto", "fecha:fecha?", "activo:logico",),
        pk="id",
    ),
    "cat_calidad_variable": dict(
        columnas=("rubro:texto", "id:texto", "orden:entero", "nombre:texto", "unidad:texto", "lo:real?", "hi:real?",
            "limite_desde_parametro:texto", "sd:real", "media_defecto:real?", "categoria:texto",
            "fuente_espec:texto", "fuente_media:texto", "decimales:entero",),
        pk="rubro,id",
    ),
    "cat_parametro_defecto": dict(
        columnas=("ambito:texto", "dueno:texto", "clave:texto", "orden:entero", "nombre:texto", "tipo_valor:texto",
            "valor_num:real?", "valor_texto:texto?", "unidad:texto", "categoria:texto", "fuente:texto",
            "justificacion:texto", "minimo:real?", "maximo:real?", "paso:real?", "decimales:entero?",
            "opciones:lista",),
        pk="ambito,dueno,clave",
    ),
}

def _leer_columna(texto: str) -> Columna:
    """Interpreta «nombre:tipo» con los sufijos «?» (admite nulo) y «!» (identidad)."""
    identidad = texto.endswith("!")
    texto = texto.rstrip("!")
    nulo = texto.endswith("?")
    nombre, tipo = texto.rstrip("?").split(":")
    if tipo not in TIPOS_PG:
        raise ValueError(f"Tipo desconocido «{tipo}» en la columna {nombre}")
    return Columna(nombre, tipo, not nulo, identidad)


def _entrada(tabla: str) -> dict:
    """Entrada de la especificación de una tabla; error claro si no existe."""
    if tabla not in ESPECIFICACION:
        raise ValueError(f"Tabla de catálogo desconocida: {tabla!r}")
    return ESPECIFICACION[tabla]


def tablas() -> tuple[str, ...]:
    """Las 34 tablas de datos de los catálogos, en el orden de 05_catalogos.sql (sin catalogo_version)."""
    return tuple(t for t in ESPECIFICACION if t != TABLA_VERSION)


def columnas(tabla: str, con_registro: bool = True) -> tuple[Columna, ...]:
    """Columnas de la tabla en su orden; con_registro agrega actualizado y actualizado_por al final."""
    e = _entrada(tabla)
    claves = tuple(e["columnas"]) + (COLUMNAS_REGISTRO if con_registro else ())
    cols = tuple(_leer_columna(c) for c in claves)
    pk = clave_primaria(tabla)
    return tuple(c._replace(obligatoria=c.obligatoria or c.nombre in pk) for c in cols)


def nombres(tabla: str, con_registro: bool = False) -> tuple[str, ...]:
    """Nombres de las columnas de datos de la tabla (sin las de registro, salvo que se pida)."""
    return tuple(c.nombre for c in columnas(tabla, con_registro))


def clave_primaria(tabla: str) -> tuple[str, ...]:
    """Columnas de la clave primaria de la tabla."""
    return tuple(_entrada(tabla)["pk"].split(","))


def llaves_foraneas(tabla: str) -> tuple[tuple[str, str, str], ...]:
    """Llaves foráneas como (columna, tabla de destino, columna de destino)."""
    texto = _entrada(tabla).get("fk", "")
    salida = []
    for par in filter(None, texto.split(";")):
        origen, destino = par.split(">")
        salida.append((origen, *destino.split(".")))
    return tuple(salida)


def tipo_columna(tabla: str, columna: str) -> str:
    """Tipo abstracto de una columna de la tabla."""
    for c in columnas(tabla):
        if c.nombre == columna:
            return c.tipo
    raise ValueError(f"La tabla {tabla} no tiene la columna {columna!r}")


def _linea_ddl(c: Columna) -> str:
    """Línea de DDL SQLite de una columna: nombre, tipo, NOT NULL y la fecha actual por omisión en las de tipo tiempo."""
    extra = " NOT NULL" if c.obligatoria else ""
    if c.tipo == "tiempo" and c.obligatoria:
        extra += " DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))"
    return f"  {c.nombre} {TIPOS_SQLITE[c.tipo]}{extra}"


def ddl_sqlite(tabla: str) -> str:
    """CREATE TABLE IF NOT EXISTS del espejo SQLite de una tabla: mismas columnas que en Supabase, clave primaria y NOT NULL."""
    pk = clave_primaria(tabla)
    lineas = [_linea_ddl(c) for c in columnas(tabla)] + [f"  PRIMARY KEY ({', '.join(pk)})"]
    return f"CREATE TABLE IF NOT EXISTS {tabla} (\n" + ",\n".join(lineas) + "\n)"


def ddl_espejo(incluir_version: bool = True) -> list[str]:
    """Sentencias DDL de las 34 tablas del espejo y, si se pide, de cat_version_local."""
    sentencias = [ddl_sqlite(t) for t in tablas()]
    return sentencias + ([DDL_VERSION_LOCAL] if incluir_version else [])
