# Título: Adaptadores de la etapa 2 de los catálogos: de las filas de cada tabla a la estructura que escribe el código
"""Adaptadores de la etapa 2 del plan de migración: equipos, tamaños comerciales, referencias de mercado, costeo e internación.

Cada función recibe las filas normalizadas de una tabla cat_* (las que entrega catalogos.leer) y devuelve la misma estructura, con
los mismos valores y los mismos tipos de Python, que hoy está escrita como constante en el módulo del programa. Son la inversa de
catalogos_filas_etapa2.py: los módulos las pasan a catalogos.catalogo(tabla, adaptador, respaldo) y la constante del código queda como
respaldo. Siguen el método de catalogos_adaptadores_etapa1.py: cada adaptador tiene nombre propio (la caché de catalogos.catalogo los
distingue por nombre), deja primero las claves que conoce el código en su orden y después las nuevas, y una estructura que depende de
dos tablas (la línea de costeo) la une el módulo que la lee.

Hay datos del código que ninguna columna guarda: el costo por metro y el índice de costos propio de dos referencias de costeo, la
consulta propia de tres líneas de la planta de agar y la clave de costeo de dos tipos sin referencia de precio. Los adaptadores
conservan esos datos desde el código y solo cambian lo que la tabla trae, de modo que una edición del docente en una columna llega
al programa y lo demás queda como está.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from . import catalogos_carga as CC
from .catalogos_adaptadores_etapa1 import en_orden

GRUPO_MANTENEDOR = "mantenedor"
GRUPO_INTERNACION = "internacion"


def _valor(fila: Mapping):
    """Valor de Python con su tipo exacto de una fila con tipo_valor, valor_num y valor_texto."""
    return CC.valor_de(fila["tipo_valor"], fila["valor_num"], fila["valor_texto"])


def _como(referencia, nuevo):
    """Número con el mismo tipo de Python que el de referencia (entero si la referencia lo es y el valor es entero); None queda None."""
    if nuevo is None:
        return None
    if isinstance(referencia, int) and not isinstance(referencia, bool) and float(nuevo).is_integer():
        return int(nuevo)
    return float(nuevo)


def _limite(referencia, nuevo):
    """Límite de un parámetro con el tipo de Python del código; si la tabla no trae el límite, queda el del código."""
    return referencia if nuevo is None else _como(referencia, nuevo)


def _referencia_de_fila(f: Mapping, codigo: Mapping | None, correlaciones: Mapping) -> dict:
    """Entrada de costeo.REFERENCIAS desde una fila de cat_costo_referencia, sobre la entrada del código (si existe) para conservar el
    costo por metro y el índice de costos propio; la función de correlación sale de su nombre."""
    d = dict(codigo or {})
    d.update(nombre=f["nombre"], consulta=f["consulta_web"], magnitud=f["magnitud"], unidad=f["unidad"], S=f["tamano_ref"],
             C=f["costo_ref_usd"], anio=f["anio"], categoria=f["categoria"], fuente=f["fuente"])
    if f["url"]:
        d["url"] = f["url"]
    elif d.get("url"):
        d.pop("url")
    if f["correlacion"]:
        if f["correlacion"] not in correlaciones:
            raise ValueError(f"La correlación {f['correlacion']!r} de {f['clave']} no existe en motor/costeo.py")
        d["correlacion"] = correlaciones[f["correlacion"]]
    elif "correlacion" in d:
        d["correlacion"] = None
    if f["rango_min"] is not None and f["rango_max"] is not None:
        d["rango"] = (f["rango_min"], f["rango_max"])
    else:
        d.pop("rango", None)
    return d


def referencias_costeo(filas: Sequence[dict]) -> dict[str, dict]:
    """REFERENCIAS de motor/costeo desde cat_costo_referencia: clave de costeo a su referencia de precio. Una clave que el código usa
    por su nombre (cable, intercambiador, genérica) y que la tabla no trae conserva la del código."""
    from ..motor import costeo
    d = {f["clave"]: _referencia_de_fila(f, costeo.REFERENCIAS.get(f["clave"]), costeo.CORRELACIONES) for f in filas}
    for clave, r in costeo.REFERENCIAS.items():
        d.setdefault(clave, r)
    return en_orden(d, costeo.REFERENCIAS)


def lineas_de_equipo(filas: Sequence[dict]) -> dict[str, tuple[str, str]]:
    """Clave de costeo y variable de cada tipo de equipo con línea de costeo, desde cat_equipo, en el orden de costeo._LINEA. Los
    datos de la referencia los trae cat_costo_referencia y los une motor/costeo.linea."""
    from ..motor import costeo
    d = {f["tipo"]: (f["costo_clave"], f["variable_costo"]) for f in filas if f["variable_costo"] and f["costo_clave"]}
    return en_orden(d, costeo._LINEA)


def unir_linea(equipos: Mapping[str, tuple[str, str]], referencias: Mapping[str, dict]) -> dict[str, tuple]:
    """_LINEA de motor/costeo: tipo a (clave, nombre, consulta, magnitud, unidad, variable, tamaño, costo) con los datos de la
    referencia de su clave. La consulta propia de una línea del código se conserva mientras la de su referencia no se haya editado."""
    from ..motor import costeo
    salida = {}
    for tipo, (clave, variable) in equipos.items():
        r = referencias.get(clave)
        if r is None:
            continue
        propia = costeo._LINEA.get(tipo)
        sin_editar = propia is not None and propia[0] == clave and r["consulta"] == costeo.REFERENCIAS[clave]["consulta"]
        salida[tipo] = (clave, r["nombre"], propia[2] if sin_editar else r["consulta"], r["magnitud"], r["unidad"], variable, r["S"], r["C"])
    return en_orden(salida, costeo._LINEA)


def diametros_nominales(filas: Sequence[dict]) -> dict[int, str]:
    """DN_PULG de motor/costeo desde cat_diametro_nominal: diámetro nominal en mm a su medida en pulgadas."""
    from ..motor import costeo
    return en_orden({f["dn_mm"]: f["pulgadas"] for f in filas}, costeo.DN_PULG)


def familias_costo(filas: Sequence[dict]) -> dict[str, tuple]:
    """FAMILIAS de motor/factores_costo desde cat_equipo: clave de costeo a (familia de Hand, equipo de Turton, clase, nota)."""
    from ..motor import factores_costo
    d: dict = {}
    for e in sorted(filas, key=lambda e: (e["tipo"] != e["costo_clave"], e["tipo"])):
        fam = (e["familia_hand"] or None, e["equipo_turton"] or None, e["clase_costo"], e["nota_costo"])
        if e["costo_clave"] and any(fam[:3]):
            d.setdefault(e["costo_clave"], fam)
    return en_orden(d, factores_costo.FAMILIAS)


def _con_referencia(filas: Sequence[dict]) -> list[dict]:
    """Filas de cat_equipo de los tipos que tienen un nombre de equipo real de referencia."""
    return [e for e in filas if e["nombre_referencia"]]


def nombre_tipo_referencia(filas: Sequence[dict]) -> dict[str, str]:
    """NOMBRE_TIPO de datos/referencia_equipos_datos desde cat_equipo: tipo a nombre del equipo de referencia."""
    from . import referencia_equipos_datos as datos
    return en_orden({e["tipo"]: e["nombre_referencia"] for e in _con_referencia(filas)}, datos.NOMBRE_TIPO)


def unidad_tipo_referencia(filas: Sequence[dict]) -> dict[str, str]:
    """UNIDAD_TIPO de datos/referencia_equipos_datos desde cat_equipo: tipo a unidad de trabajo de su capacidad."""
    from . import referencia_equipos_datos as datos
    return en_orden({e["tipo"]: e["unidad_capacidad"] for e in _con_referencia(filas)}, datos.UNIDAD_TIPO)


def clave_costeo_referencia(filas: Sequence[dict]) -> dict[str, str]:
    """CLAVE_COSTEO de datos/referencia_equipos_datos desde cat_equipo: tipo a clave de costeo. Un tipo sin referencia de precio
    (estanque pulmón, torre de enfriamiento) no trae clave en la tabla y conserva la del código."""
    from . import referencia_equipos_datos as datos
    d = {e["tipo"]: e["costo_clave"] or datos.CLAVE_COSTEO.get(e["tipo"]) for e in _con_referencia(filas)}
    return en_orden({t: c for t, c in d.items() if c}, datos.CLAVE_COSTEO)


def _enteras(capacidad: float):
    """Capacidad como entero si no tiene decimales, como lo escribe el código en TAMANOS_COMERCIALES."""
    return int(capacidad) if float(capacidad).is_integer() else capacidad


def tamanos_comerciales(filas: Sequence[dict]) -> dict[str, tuple]:
    """TAMANOS_COMERCIALES de datos/mantenedor desde cat_tamano_comercial: tipo a sus capacidades, de menor a mayor."""
    from . import mantenedor
    d: dict = {}
    for f in sorted(filas, key=lambda f: (f["tipo"], f["capacidad"])):
        d.setdefault(f["tipo"], []).append(_enteras(f["capacidad"]))
    return en_orden({t: tuple(c) for t, c in d.items()}, mantenedor.TAMANOS_COMERCIALES)


def filas_comerciales(filas: Sequence[dict]) -> list[dict]:
    """Resultado de mantenedor.semilla_catalogo_comercial desde cat_tamano_comercial: una fila por modelo, en el orden de la semilla
    y con los modelos nuevos al final, por tipo, capacidad y modelo."""
    from . import mantenedor
    por_clave = {(f["tipo"], f["modelo"]): {c: f[c] for c in mantenedor.COLUMNAS_COMERCIAL} for f in filas}
    referencia = [(f["tipo"], f["modelo"]) for f in mantenedor.semilla_catalogo_comercial()]
    conocidas = [k for k in referencia if k in por_clave]
    nuevas = sorted((k for k in por_clave if k not in set(referencia)), key=lambda k: (k[0], por_clave[k]["capacidad"], k[1]))
    return [por_clave[k] for k in conocidas + nuevas]


def datos_referencia(filas: Sequence[dict]) -> list[dict]:
    """FILAS de datos/referencia_equipos_datos desde cat_equipo_referencia: los equipos reales con las columnas que trae el código
    (sin la capacidad pasada a la unidad de trabajo) y los dos indicadores como 0 o 1."""
    ocultas = ("id", "capacidad", "unidad", "nota_conversion")
    banderas = ("precio_puntual", "usar_en_ajuste")
    return [{k: (int(v) if k in banderas else v) for k, v in f.items() if k not in ocultas} for f in sorted(filas, key=lambda f: f["id"])]


def semilla_referencia(filas: Sequence[dict]) -> list[dict]:
    """Resultado de datos/referencia_equipos._filas_semilla desde cat_equipo_referencia: las columnas de la tabla equipos_referencia,
    con la capacidad ya en la unidad de trabajo y los dos indicadores como 0 o 1."""
    from . import referencia_equipos
    banderas = ("precio_puntual", "usar_en_ajuste")
    return [{k: (int(f[k]) if k in banderas else f[k]) for k in referencia_equipos.COLUMNAS} for f in sorted(filas, key=lambda f: f["id"])]


def _hojas(filas: Sequence[dict], metodo: str) -> dict[str, dict]:
    """Filas de un método de cat_factor_costo agrupadas por clave y atributo: (valor, categoría, fuente), en el orden de la columna orden."""
    salida: dict = {}
    for f in sorted((f for f in filas if f["metodo"] == metodo), key=lambda f: (f["orden"], f["clave"], f["atributo"])):
        salida.setdefault(f["clave"], {})[f["atributo"]] = (_valor(f), f["categoria"], f["fuente"])
    return salida


def factores_lang(filas: Sequence[dict]) -> dict[str, dict]:
    """LANG de motor/factores_costo desde cat_factor_costo: factores de Lang por tipo de planta, con su fuente."""
    from ..motor import factores_costo
    d = {k: dict(nombre=h["nombre"][0], solidos=h["solidos"][0], mixta=h["mixta"][0], fluidos=h["fluidos"][0], categoria=h["nombre"][1],
                 fuente=h["nombre"][2]) for k, h in _hojas(filas, "lang").items()}
    return en_orden(d, factores_costo.LANG)


def factores_hand(filas: Sequence[dict]) -> dict[str, tuple]:
    """HAND de motor/factores_costo desde cat_factor_costo: clave a (factor, nombre, fuente, categoría)."""
    from ..motor import factores_costo
    d = {k: (h["factor"][0], h["nombre"][0], h["nombre"][2], h["nombre"][1]) for k, h in _hojas(filas, "hand").items()}
    return en_orden(d, factores_costo.HAND)


def factores_desglose(filas: Sequence[dict]) -> list[tuple]:
    """DESGLOSE_PTW de motor/factores_costo desde cat_factor_costo: (clave, nombre, sólidos, mixta, fluidos, grupo) en su orden."""
    return [(k, h["nombre"][0], h["solidos"][0], h["mixta"][0], h["fluidos"][0], h["grupo"][0]) for k, h in _hojas(filas, "desglose_ptw").items()]


def factores_turton(filas: Sequence[dict]) -> dict[str, dict]:
    """TURTON_BM de motor/factores_costo desde cat_factor_costo: B1, B2, factores de material y constantes de presión por equipo."""
    from ..motor import factores_costo
    d = {}
    for k, h in _hojas(filas, "turton_bm").items():
        indices = sorted(int(a.split(".", 1)[1]) for a in h if a.startswith("fp."))
        fp = tuple(h[f"fp.{i}"][0] for i in indices) if indices else None
        d[k] = dict(nombre=h["nombre"][0], B1=h["B1"][0], B2=h["B2"][0], FM={a.split(".", 1)[1]: v[0] for a, v in h.items() if a.startswith("FM.")},
                    fp=fp, categoria=h["nombre"][1], fuente=h["nombre"][2])
    return en_orden(d, factores_costo.TURTON_BM)


def factores_operacion(filas: Sequence[dict]) -> dict[str, tuple]:
    """OM de motor/factores_costo desde cat_factor_costo: clave a (valor, (mínimo, máximo), base, fuente, categoría) en % anual."""
    from ..motor import factores_costo
    d = {k: (h["valor"][0], (h["minimo"][0], h["maximo"][0]), h["base"][0], h["valor"][2], h["valor"][1]) for k, h in _hojas(filas, "om").items()}
    return en_orden(d, factores_costo.OM)


def factores_metodos(filas: Sequence[dict]) -> dict[str, dict]:
    """METODOS de motor/factores_costo desde cat_factor_costo: nombre, fuente y categoría de cada sistema de costeo."""
    from ..motor import factores_costo
    d = {k: dict(nombre=h["nombre"][0], fuente=h["nombre"][2], categoria=h["nombre"][1]) for k, h in _hojas(filas, "metodos").items()}
    return en_orden(d, factores_costo.METODOS)


def clases_aace(filas: Sequence[dict]) -> dict[str, tuple]:
    """CLASES de motor/internacion desde cat_factor_costo: clase de estimación a (nombre, error mínimo, error máximo)."""
    from ..motor import internacion
    d = {k: (h["nombre"][0], h["minimo"][0], h["maximo"][0]) for k, h in _hojas(filas, "aace_clase").items()}
    return en_orden(d, internacion.CLASES)


def paises_internacion(filas: Sequence[dict]) -> dict[str, tuple]:
    """PAISES de motor/internacion desde cat_internacion_pais: país a (acuerdo comercial o None, región de flete)."""
    from ..motor import internacion
    return en_orden({f["pais"]: (f["acuerdo"], f["region_flete"]) for f in filas}, internacion.PAISES)


def parametros_internacion(filas: Sequence[dict]) -> dict[str, dict]:
    """PARAMETROS de motor/internacion desde cat_parametro_global (grupo internacion): valor, fuente, estado, nombre y unidad."""
    from ..motor import internacion
    d = {f["clave"]: dict(valor=_valor(f), fuente=f["fuente"], estado=f["categoria"], nombre=f["nombre"], unidad=f["unidad"])
         for f in filas if f["grupo"] == GRUPO_INTERNACION}
    return en_orden(d, internacion.PARAMETROS)


def semilla_parametros(filas: Sequence[dict]) -> list[dict]:
    """Resultado de mantenedor.semilla_parametros desde cat_parametro_global (grupo mantenedor), en el orden de la semilla y con los
    parámetros nuevos al final, ordenados por su clave."""
    from . import mantenedor
    d = {f["clave"]: dict(clave=f["clave"], nombre=f["nombre"], valor=_valor(f), unidad=f["unidad"], categoria=f["categoria"],
                          fuente=f["fuente"], fecha=f["fecha"]) for f in filas if f["grupo"] == GRUPO_MANTENEDOR}
    return list(en_orden(d, [p["clave"] for p in mantenedor.semilla_parametros()]).values())


def economia_libro(filas: Sequence[dict]) -> list[tuple]:
    """ECONOMIA de motor/libro_planta desde cat_parametro_global: valor y límites de los cinco parámetros que la tabla trae; el
    nombre, la unidad y la fuente de cada fila del libro, y los dos parámetros que declara el usuario, quedan como en el código."""
    from ..motor import libro_planta
    from .catalogos_filas_etapa2 import EQUIVALENTE_ECONOMIA
    por_clave = {f["clave"]: f for f in filas if f["grupo"] == GRUPO_MANTENEDOR}
    salida = []
    for clave, nombre, unidad, valor, fuente, minimo, maximo, entero in libro_planta.ECONOMIA:
        f = por_clave.get(EQUIVALENTE_ECONOMIA.get(clave))
        if f is not None:
            valor, minimo, maximo = _como(valor, _valor(f)), _limite(minimo, f["minimo"]), _limite(maximo, f["maximo"])
        salida.append((clave, nombre, unidad, valor, fuente, minimo, maximo, entero))
    return salida
