# Título: Filas de los catálogos generadas desde las constantes actuales del código
"""Filas de las 34 tablas de catálogo (prefijo cat_), generadas desde las constantes que hoy están escritas en el código.

Es la única función que transforma las constantes en filas: la carga a Supabase, el espejo SQLite y el respaldo de la aplicación
salen de aquí. No cambia ninguna constante ni ningún módulo: solo las lee.

- filas(tabla): filas normalizadas de una tabla, con exactamente las columnas de datos de catalogos_esquema (sin las de registro).
- orden_carga(): tablas en el orden de sus llaves foráneas.
- normalizar(fila, tabla): valida y deja la fila con los tipos de Python que devuelven Supabase y SQLite.
- huella(filas): sha256 del contenido, con el tipo de Python de cada valor, independiente del orden de las filas.

Cada etapa del plan de migración tiene su módulo de generadores (catalogos_filas_etapa1.py a catalogos_filas_etapa4.py).
"""
from __future__ import annotations

import datetime
import hashlib
import importlib
import json
import math
import numbers
from typing import Callable

from . import catalogos_esquema as E

MODULOS_ETAPA = {1: "catalogos_filas_etapa1", 2: "catalogos_filas_etapa2", 3: "catalogos_filas_etapa3", 4: "catalogos_filas_etapa4"}
ETAPA_TABLA = {
    "cat_fuente": 1, "cat_cita": 1, "cat_grupo_funcion": 1, "cat_funcion_proceso": 1, "cat_iso_categoria": 1, "cat_norma_letra": 1,
    "cat_layout_familia": 1, "cat_simbolo": 1, "cat_isa_senal": 1, "cat_isa_pista": 1, "cat_lazo_tipico": 1, "cat_lazo_miembro": 1,
    "cat_costo_referencia": 2, "cat_equipo": 2, "cat_equipo_referencia": 2, "cat_tamano_comercial": 2, "cat_diametro_nominal": 2,
    "cat_factor_costo": 2, "cat_internacion_pais": 2, "cat_parametro_global": 2,
    "cat_tipo_demanda": 3, "cat_tipo_planta": 3, "cat_operacion_tipo": 3, "cat_compatibilidad": 3, "cat_modelo_planta": 3,
    "cat_tamano_planta": 3, "cat_estado_material": 3, "cat_precedencia": 3, "cat_perfil_demanda": 3, "cat_distribucion_llegada": 3,
    "cat_desafio": 3, "cat_calidad_variable": 3, "cat_equipo_parametro": 4,
}
AMBITOS_ETAPA3 = ("perfil_demanda", "distribucion_llegada", "rango_curso", "criterio_operacion", "sintesis")
AMBITOS_ETAPA4 = ("escenario", "temporada", "dinamico", "holgura_capacidad")
TABLA_PARTIDA = "cat_parametro_defecto"


def etapas() -> tuple[int, ...]:
    """Números de las etapas del plan de migración."""
    return tuple(MODULOS_ETAPA)


def _generadores() -> dict[str, Callable[[], list[dict]]]:
    """Funciones generadoras de filas de todas las etapas, importadas al usarse para no cargar el motor al importar el módulo."""
    g: dict[str, Callable[[], list[dict]]] = {}
    for modulo in MODULOS_ETAPA.values():
        try:
            g.update(importlib.import_module(f"{__package__}.{modulo}").GENERADORES)
        except ModuleNotFoundError as e:
            if e.name != f"{__package__}.{modulo}":
                raise
    return g


def tablas_con_filas() -> tuple[str, ...]:
    """Tablas que ya tienen generador de filas, en el orden de carga."""
    g = _generadores()
    return tuple(t for t in orden_carga() if t in g)


def tablas_pendientes() -> tuple[str, ...]:
    """Tablas de catálogo que todavía no tienen generador de filas."""
    con = set(tablas_con_filas())
    return tuple(t for t in orden_carga() if t not in con)


def orden_carga() -> list[str]:
    """Las 34 tablas ordenadas para que cada tabla vaya después de las que sus llaves foráneas referencian."""
    pendientes, listas = list(E.tablas()), []
    while pendientes:
        for t in pendientes:
            destinos = {d for _c, d, _k in E.llaves_foraneas(t) if d != t}
            if destinos <= set(listas):
                listas.append(t)
                pendientes.remove(t)
                break
        else:
            raise ValueError(f"Ciclo de llaves foráneas entre: {pendientes}")
    return listas


def etapa_de(tabla: str, fila: dict | None = None) -> int:
    """Etapa de una tabla; para cat_parametro_defecto depende del ámbito de la fila."""
    if tabla == TABLA_PARTIDA:
        if fila is None:
            raise ValueError("cat_parametro_defecto se reparte en dos etapas: indique la fila")
        return 3 if fila["ambito"] in AMBITOS_ETAPA3 else 4
    if tabla not in ETAPA_TABLA:
        raise ValueError(f"Tabla de catálogo desconocida: {tabla!r}")
    return ETAPA_TABLA[tabla]


def tablas_de_etapa(etapa: int) -> list[str]:
    """Tablas que se cargan en una etapa, en el orden de carga; cat_parametro_defecto está en las etapas 3 y 4."""
    if etapa not in MODULOS_ETAPA:
        raise ValueError(f"Etapa desconocida: {etapa!r} (de 1 a 4)")
    return [t for t in orden_carga() if t == TABLA_PARTIDA or ETAPA_TABLA[t] == etapa]


def _canonico(v, donde: str):
    """Valor canónico de un contenido JSON: las tuplas pasan a listas y los números deben ser finitos."""
    if v is None or isinstance(v, (str, bool)):
        return v
    if isinstance(v, numbers.Integral):
        return int(v)
    if isinstance(v, numbers.Real):
        if not math.isfinite(v):
            raise ValueError(f"{donde}: número no finito ({v!r})")
        return float(v)
    if isinstance(v, (list, tuple)):
        return [_canonico(x, donde) for x in v]
    if isinstance(v, dict) and all(isinstance(k, str) for k in v):
        return {k: _canonico(x, donde) for k, x in v.items()}
    raise ValueError(f"{donde}: tipo no admitido ({type(v).__name__})")


def _convertir(tipo: str, v, donde: str):
    """Valor de una columna con el tipo de Python de su tipo abstracto; ValueError si no corresponde."""
    mal = ValueError(f"{donde}: se esperaba {tipo} y llegó {type(v).__name__} ({v!r})")
    if tipo == "texto" and isinstance(v, str):
        return v
    if tipo == "real" and isinstance(v, numbers.Real) and not isinstance(v, bool):
        return _canonico(float(v), donde)
    if tipo == "entero" and isinstance(v, numbers.Integral) and not isinstance(v, bool):
        return int(v)
    if tipo == "logico" and (isinstance(v, bool) or isinstance(v, numbers.Integral) and v in (0, 1)):
        return bool(v)
    if tipo == "fecha" and isinstance(v, (str, datetime.date)):
        return datetime.date.fromisoformat(v if isinstance(v, str) else v.isoformat()).isoformat()
    if tipo == "json" and isinstance(v, (dict, list, tuple)):
        return _canonico(v, donde)
    if tipo == "lista" and isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v):
        return list(v)
    raise mal


def normalizar(fila: dict, tabla: str) -> dict:
    """Fila con exactamente las columnas de datos de la tabla, en su orden y con el tipo de Python de cada columna.

    Los reales pasan a float, las listas de códigos a list, los 0 y 1 de las columnas lógicas a bool y los None solo se admiten en
    las columnas que aceptan nulo. Una columna que falta, que sobra o de otro tipo, y un número no finito, dan ValueError.
    """
    cols = [c for c in E.columnas(tabla, con_registro=False)]
    nombres = {c.nombre for c in cols}
    if set(fila) != nombres:
        raise ValueError(f"{tabla}: columnas distintas de la especificación (faltan {sorted(nombres - set(fila))}, "
                         f"sobran {sorted(set(fila) - nombres)})")
    salida = {}
    for c in cols:
        v, donde = fila[c.nombre], f"{tabla}.{c.nombre}"
        if v is None and c.obligatoria:
            raise ValueError(f"{donde}: no admite nulo")
        salida[c.nombre] = None if v is None else _convertir(c.tipo, v, donde)
    return salida


def firma(fila: dict) -> list:
    """Contenido de una fila con el nombre del tipo de Python de cada valor, para comparar valor y tipo a la vez."""
    return [[k, type(v).__name__, _firma_valor(v)] for k, v in sorted(fila.items())]


def _firma_valor(v):
    """Valor con el tipo de Python de cada elemento anidado."""
    if isinstance(v, list):
        return [[type(x).__name__, _firma_valor(x)] for x in v]
    if isinstance(v, dict):
        return {k: [type(x).__name__, _firma_valor(x)] for k, x in sorted(v.items())}
    return v


def huella(filas: list[dict]) -> str:
    """sha256 del contenido de las filas con sus tipos; no depende del orden de las filas."""
    lineas = sorted(json.dumps(firma(f), ensure_ascii=False, sort_keys=True, separators=(",", ":")) for f in filas)
    return hashlib.sha256("\n".join(lineas).encode("utf-8")).hexdigest()


def filas(tabla: str, etapa: int | None = None) -> list[dict]:
    """Filas normalizadas de una tabla, en el orden del código; con etapa, solo las que se cargan en esa etapa.

    Una tabla sin generador, o con claves repetidas, da ValueError. El orden de las filas conserva el del código cuando ese orden
    importa (por ejemplo los miembros de un lazo); la carga a SQL las ordena por clave primaria.
    """
    E.columnas(tabla)
    generador = _generadores().get(tabla)
    if generador is None:
        raise ValueError(f"La tabla {tabla} todavía no tiene generador de filas")
    salida = [normalizar(f, tabla) for f in generador()]
    _revisar_claves(tabla, salida)
    if etapa is not None:
        salida = [f for f in salida if etapa_de(tabla, f) == etapa]
    return salida


def _revisar_claves(tabla: str, filas_: list[dict]) -> None:
    """Error si dos filas tienen la misma clave primaria."""
    vistas: set = set()
    for f in filas_:
        k = clave(tabla, f)
        if k in vistas:
            raise ValueError(f"{tabla}: clave repetida {k!r}")
        vistas.add(k)


def clave(tabla: str, fila: dict) -> tuple:
    """Valor de la clave primaria de una fila (para ordenar y comparar)."""
    return tuple(fila[c] for c in E.clave_primaria(tabla))


def filas_de_etapa(etapa: int) -> dict[str, list[dict]]:
    """Filas de todas las tablas con generador que se cargan en la etapa, en el orden de carga."""
    con = set(tablas_con_filas())
    return {t: filas(t, etapa) for t in tablas_de_etapa(etapa) if t in con}


def parametro_tipado(valor) -> tuple[str, float | None, str | None]:
    """(tipo_valor, valor_num, valor_texto) de un valor de Python: float, int, bool, texto o nulo, para volver al mismo tipo."""
    if valor is None:
        return "nulo", None, None
    if isinstance(valor, bool):
        return "bool", float(valor), None
    if isinstance(valor, int):
        return "int", float(valor), None
    if isinstance(valor, float):
        return "float", valor, None
    if isinstance(valor, str):
        return "texto", None, valor
    raise ValueError(f"Valor de parámetro con tipo no admitido: {type(valor).__name__} ({valor!r})")


def valor_de(tipo_valor: str, valor_num, valor_texto):
    """Inversa de parametro_tipado: reconstruye el valor de Python con su tipo exacto."""
    if tipo_valor == "nulo":
        return None
    if tipo_valor == "texto":
        return valor_texto
    if tipo_valor not in ("float", "int", "bool") or valor_num is None:
        raise ValueError(f"tipo_valor no válido o sin número: {tipo_valor!r}")
    return {"float": float, "int": int, "bool": bool}[tipo_valor](valor_num)


def fila_parametro(ambito: str, dueno: str, clave: str, orden: int, valor, *, nombre: str = "", unidad: str = "",
                   categoria: str = "", fuente: str = "", justificacion: str = "", minimo=None, maximo=None, paso=None,
                   decimales: int | None = None, opciones=()) -> dict:
    """Fila de cat_parametro_defecto con el valor guardado según su tipo exacto de Python (tipo_valor, valor_num y valor_texto)."""
    tipo, num, texto = parametro_tipado(valor)
    return dict(ambito=ambito, dueno=dueno, clave=clave, orden=orden, nombre=nombre, tipo_valor=tipo, valor_num=num,
                valor_texto=texto, unidad=unidad, categoria=categoria, fuente=fuente, justificacion=justificacion, minimo=minimo,
                maximo=maximo, paso=paso, decimales=decimales, opciones=list(opciones))
