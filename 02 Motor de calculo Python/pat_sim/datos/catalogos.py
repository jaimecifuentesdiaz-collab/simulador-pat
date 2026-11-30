# Título: Lectura de los catálogos con respaldo: Supabase, espejo SQLite y código
"""Lectura de las tablas de catálogo (prefijo cat_) con respaldo en tres orígenes, en este orden:

1. nube: Supabase, con la clave publicable (la lectura de los catálogos es anónima, decisión D1). Se baja una tabla solo si su
   versión en catalogo_version es mayor que la del espejo; una tabla válida reescribe el espejo (Supabase manda, decisión D2).
2. local: el espejo SQLite (tablas cat_ y cat_version_local de simulador_pat.db).
3. codigo: las filas que catalogos_carga genera desde las constantes del programa.

Cada lectura pasa por validar (columnas de catalogos_esquema, tipos, tipo_valor y claves repetidas); si falla, se pasa al origen
siguiente y el aviso queda en la Lectura. La caché es del proceso, por (tabla, versión); la sesión guarda solo las versiones con
que partió (fijar_sesion) y las deja activas en el hilo de cada ejecución (activar), así un cambio del docente vale para las
sesiones nuevas o al pedir «Actualizar catálogos» (decisión D3). La variable de entorno PAT_SIM_CATALOGOS (nube, local o codigo)
fija el origen. El motor todavía lee sus constantes del código: catalogo() queda listo para las etapas de migración.
"""
from __future__ import annotations

import contextlib
import csv
import json
import os
import sqlite3
import tempfile
import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, MutableMapping, Sequence, TypeVar

from . import catalogos_carga as CC
from . import catalogos_esquema as E

T = TypeVar("T")
ORIGENES = ("nube", "local", "codigo")
NOMBRE_ORIGEN = {"nube": "Supabase", "local": "copia local SQLite", "codigo": "valores del programa"}
ALIAS_ORIGEN = {"supabase": "nube", "espejo": "local", "sqlite": "local", "código": "codigo"}
VARIABLE_ORIGEN = "PAT_SIM_CATALOGOS"
CLAVE_SESION = "catalogos"
TRAMO = 500
MAX_TRAMOS = 2000
MAX_ERRORES = 3
CARPETA_RESPALDO = "catalogos_locales_respaldados"
_NOMBRES_RED = ("ConnectError", "ConnectTimeout", "ReadTimeout", "NetworkError", "RemoteProtocolError", "TimeoutException")

_CANDADO = threading.RLock()
_HILO = threading.local()
_CACHE: dict[tuple[str, int], "Lectura"] = {}
_ADAPTADAS: dict[tuple, object] = {}
_ULTIMA: dict[str, "Lectura"] = {}


class ErrorCatalogo(Exception):
    """Un origen no pudo entregar una tabla de catálogo; red indica si la causa fue la conexión."""

    def __init__(self, mensaje: str, red: bool = False):
        """Mensaje para mostrar y si el fallo fue de red."""
        super().__init__(mensaje)
        self.red = red


@dataclass(frozen=True)
class Lectura:
    """Filas normalizadas de una tabla, su origen (nube, local o codigo), la versión y los avisos de los orígenes que fallaron."""
    tabla: str
    filas: tuple
    origen: str
    version: int | None
    aviso: str = ""


def tablas() -> tuple[str, ...]:
    """Las 34 tablas de catálogo, en el orden de catalogos_esquema."""
    return E.tablas()


def normalizar_origen(texto: str | None) -> str | None:
    """Origen canónico (nube, local o codigo) de un texto; acepta supabase, espejo y sqlite. None si no corresponde."""
    t = (texto or "").strip().lower()
    t = ALIAS_ORIGEN.get(t, t)
    return t if t in ORIGENES else None


def origen_forzado(entorno: Mapping[str, str] | None = None) -> str | None:
    """Origen fijado por la variable PAT_SIM_CATALOGOS, o None si no está o no es válido."""
    entorno = os.environ if entorno is None else entorno
    return normalizar_origen(entorno.get(VARIABLE_ORIGEN))


def _exigir_tabla(tabla: str) -> None:
    """ValueError si la tabla no es un catálogo de la especificación."""
    if tabla not in E.tablas():
        raise ValueError(f"Tabla de catálogo desconocida: {tabla!r}")


def _mensaje(e: Exception) -> str:
    """Texto corto de una excepción de la nube o de SQLite."""
    m = getattr(e, "message", None) or (e.args[0].get("message") if e.args and isinstance(e.args[0], dict) else None)
    return (str(m) if m else str(e) or type(e).__name__)[:160]


def _es_red(e: Exception) -> bool:
    """True si la excepción es de conexión (sin red, tiempo agotado)."""
    nombre = type(e).__name__
    return isinstance(e, (ConnectionError, TimeoutError, OSError)) or any(n in nombre for n in _NOMBRES_RED)


def _datos(respuesta) -> list:
    """Filas de una respuesta de supabase-py (atributo data) o la respuesta misma."""
    return list(getattr(respuesta, "data", respuesta) or [])


def versiones_nube(cliente) -> dict[str, int]:
    """Versión de cada catálogo en catalogo_version de Supabase (una consulta). ErrorCatalogo si no se puede leer."""
    if cliente is None:
        raise ErrorCatalogo("No hay conexión a Supabase en esta sesión")
    try:
        filas = _datos(cliente.table(E.TABLA_VERSION).select("catalogo,version").execute())
        conocidas = set(E.tablas())
        return {str(f["catalogo"]): int(f["version"] or 0) for f in filas if f.get("catalogo") in conocidas}
    except Exception as e:
        raise ErrorCatalogo(f"Supabase no entregó las versiones de los catálogos ({_mensaje(e)})", _es_red(e)) from None


def desactualizadas(nube: Mapping[str, int], local: Mapping[str, int]) -> list[str]:
    """Tablas cuya versión en la nube es mayor que la del espejo (una versión 0 en la nube es una tabla sin datos)."""
    return [t for t in E.tablas() if int(nube.get(t) or 0) > int(local.get(t) or 0)]


def bajar(cliente, tabla: str, tramo: int = TRAMO) -> list[dict]:
    """Filas de una tabla de Supabase por tramos ordenados por la clave primaria. ErrorCatalogo si la nube falla."""
    _exigir_tabla(tabla)
    if tramo < 1:
        raise ValueError("El tramo debe ser de al menos una fila")
    filas: list = []
    for _ in range(MAX_TRAMOS):
        consulta = cliente.table(tabla).select("*")
        for c in E.clave_primaria(tabla):
            consulta = consulta.order(c)
        try:
            parte = _datos(consulta.range(len(filas), len(filas) + tramo - 1).execute())
        except Exception as e:
            raise ErrorCatalogo(f"No se pudo bajar {tabla} de Supabase ({_mensaje(e)})", _es_red(e)) from None
        filas.extend(parte)
        if len(parte) != tramo:
            return filas
    raise ErrorCatalogo(f"{tabla} en Supabase supera {MAX_TRAMOS * tramo} filas: la descarga se detuvo")


def _columnas_faltantes(tabla: str, filas: Sequence) -> list[str]:
    """Columnas de la especificación que falta en alguna fila."""
    nombres = E.nombres(tabla)
    return [n for n in nombres if any(not isinstance(f, Mapping) or n not in f for f in filas)]


def _revisar_fila(tabla: str, fila: Mapping) -> dict:
    """Fila normalizada con solo las columnas de datos; ValueError si un tipo o el tipo_valor no corresponden."""
    salida = CC.normalizar({n: fila[n] for n in E.nombres(tabla)}, tabla)
    if "tipo_valor" in salida:
        CC.valor_de(salida["tipo_valor"], salida.get("valor_num"), salida.get("valor_texto"))
    return salida


def _normalizar(tabla: str, filas: Sequence) -> tuple[list[dict], list[str]]:
    """Filas normalizadas y la lista de errores de forma (columnas, tipos y claves repetidas)."""
    faltan = _columnas_faltantes(tabla, filas)
    if faltan:
        return [], [f"{tabla}: faltan las columnas {', '.join(faltan)}"]
    salida, errores = [], []
    for i, f in enumerate(filas, 1):
        try:
            salida.append(_revisar_fila(tabla, f))
        except ValueError as e:
            errores.append(f"fila {i}: {e}")
    try:
        CC._revisar_claves(tabla, salida)
    except ValueError as e:
        errores.append(str(e))
    return salida, errores


def validar(tabla: str, filas: Sequence[dict]) -> list[str]:
    """Errores de forma de las filas de una tabla (vacía si están bien); las columnas de registro y las sobrantes se ignoran."""
    _exigir_tabla(tabla)
    return _normalizar(tabla, filas)[1]


def _resumir(errores: list[str]) -> str:
    """Los primeros errores y cuántos más hay."""
    extra = len(errores) - MAX_ERRORES
    return "; ".join(errores[:MAX_ERRORES]) + (f"; y {extra} más" if extra > 0 else "")


def _ruta(bd) -> str:
    """Ruta del archivo SQLite: la de un BaseDatos, un texto o la predeterminada (PAT_SIM_DB o simulador_pat.db)."""
    if bd is None:
        from .bd import RUTA_PREDETERMINADA
        return str(os.environ.get("PAT_SIM_DB") or RUTA_PREDETERMINADA)
    return str(getattr(bd, "ruta", bd))


@contextlib.contextmanager
def _conectar(bd, escribir: bool = False):
    """Conexión al espejo; usa la de un BaseDatos si la tiene. Para leer, un archivo inexistente da FileNotFoundError."""
    if hasattr(bd, "_con"):
        with bd._con() as con:
            yield con
        return
    ruta = _ruta(bd)
    if not escribir and ruta != ":memory:" and not Path(ruta).exists():
        raise FileNotFoundError(ruta)
    con = sqlite3.connect(ruta, timeout=15)
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _existe(con, tabla: str) -> bool:
    """True si la tabla existe en la base SQLite."""
    return con.execute("select 1 from sqlite_master where type = 'table' and name = ?", (tabla,)).fetchone() is not None


def versiones_locales(bd=None) -> dict[str, int]:
    """Versión de cada catálogo en cat_version_local del espejo; vacío si no hay espejo."""
    try:
        with _conectar(bd) as con:
            if not _existe(con, E.TABLA_VERSION_LOCAL):
                return {}
            filas = con.execute(f"select catalogo, version from {E.TABLA_VERSION_LOCAL}").fetchall()
    except (sqlite3.Error, OSError):
        return {}
    return {str(f[0]): int(f[1] or 0) for f in filas if f[0] in E.tablas()}


def _a_sqlite(valor, tipo: str):
    """Valor para SQLite: JSON y listas como texto JSON, lógicos como 0 o 1 (mismo formato que cargar_catalogos.py)."""
    if valor is None:
        return None
    if tipo in ("json", "lista"):
        return json.dumps(valor, ensure_ascii=False, allow_nan=False)
    return int(valor) if tipo == "logico" else valor


def _de_sqlite(valor, tipo: str):
    """Inversa de _a_sqlite: el tipo de Python de la fila normalizada."""
    if valor is None:
        return None
    if tipo in ("json", "lista"):
        return json.loads(valor)
    return bool(valor) if tipo == "logico" else float(valor) if tipo == "real" else valor


def _tipos(tabla: str) -> list[tuple[str, str]]:
    """(nombre, tipo abstracto) de las columnas de datos de la tabla."""
    return [(c.nombre, c.tipo) for c in E.columnas(tabla, con_registro=False)]


def leer_espejo(bd, tabla: str) -> list[dict]:
    """Filas de una tabla del espejo con los tipos de Python normalizados; vacía si no hay espejo o tabla. ErrorCatalogo si el
    espejo tiene otras columnas."""
    _exigir_tabla(tabla)
    tipos = _tipos(tabla)
    try:
        with _conectar(bd) as con:
            if not _existe(con, tabla):
                return []
            cursor = con.execute(f"select {', '.join(n for n, _t in tipos)} from {tabla}")
            return [{n: _de_sqlite(v, t) for (n, t), v in zip(tipos, tuple(f))} for f in cursor]
    except FileNotFoundError:
        return []
    except (sqlite3.Error, ValueError) as e:
        raise ErrorCatalogo(f"La copia local de {tabla} no tiene la forma esperada ({_mensaje(e)})") from None


def _ahora() -> str:
    """Fecha y hora UTC en ISO 8601, como las del espejo."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _carpeta_respaldo(bd) -> Path:
    """Carpeta de los CSV de ediciones locales: junto a la base, o la carpeta temporal si la base está en memoria."""
    ruta = _ruta(bd)
    base = Path(tempfile.gettempdir()) if ruta == ":memory:" else Path(ruta).resolve().parent
    return base / CARPETA_RESPALDO


def _respaldar_locales(con, bd, tabla: str) -> Path | None:
    """Si la tabla tiene cambios locales, escribe sus filas en un CSV antes de que la nube las reemplace (decisión D2)."""
    fila = con.execute(f"select cambios_locales from {E.TABLA_VERSION_LOCAL} where catalogo = ?", (tabla,)).fetchone()
    if not fila or not fila[0]:
        return None
    tipos = _tipos(tabla)
    filas = con.execute(f"select {', '.join(n for n, _t in tipos)} from {tabla}").fetchall()
    carpeta = _carpeta_respaldo(bd)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{tabla}_{_ahora().replace(':', '')}.csv"
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([n for n, _t in tipos])
        w.writerows([list(x) for x in filas])
    return ruta


def _reemplazar_filas(con, tabla: str, filas: Sequence[dict], ahora: str) -> None:
    """Borra la tabla del espejo y escribe las filas de la nube."""
    tipos = _tipos(tabla)
    nombres = [n for n, _t in tipos] + ["actualizado"]
    con.execute(f"delete from {tabla}")
    sql = f"insert into {tabla} ({', '.join(nombres)}) values ({', '.join('?' * len(nombres))})"
    con.executemany(sql, [[_a_sqlite(f[n], t) for n, t in tipos] + [ahora] for f in filas])


def escribir_espejo(bd, tabla: str, filas: Sequence[dict], version: int) -> Path | None:
    """Reescribe una tabla del espejo con filas ya validadas de la nube y anota su versión con origen nube. Devuelve la ruta del CSV
    con las ediciones locales respaldadas, si las había."""
    _exigir_tabla(tabla)
    ahora = _ahora()
    with _conectar(bd, escribir=True) as con:
        con.execute(E.ddl_sqlite(tabla))
        con.execute(E.DDL_VERSION_LOCAL)
        respaldo = _respaldar_locales(con, bd, tabla)
        _reemplazar_filas(con, tabla, filas, ahora)
        con.execute(f"insert into {E.TABLA_VERSION_LOCAL} (catalogo, version, filas, huella, sincronizado, origen, cambios_locales) "
                    "values (?, ?, ?, ?, ?, 'nube', 0) on conflict (catalogo) do update set version = excluded.version, "
                    "filas = excluded.filas, huella = excluded.huella, sincronizado = excluded.sincronizado, origen = 'nube', "
                    "cambios_locales = 0", (tabla, int(version), len(filas), CC.huella(list(filas)), ahora))
    return respaldo


def _validadas(tabla: str, filas: list, donde: str) -> tuple:
    """Filas normalizadas; ErrorCatalogo si no hay filas o no pasan la validación."""
    if not filas:
        raise ErrorCatalogo(f"{donde} no tiene filas de {tabla}")
    normalizadas, errores = _normalizar(tabla, filas)
    if errores:
        raise ErrorCatalogo(f"{tabla} en {donde} no pasó la validación: {_resumir(errores)}")
    return tuple(normalizadas)


def _leer_nube(tabla: str, cliente, bd, versiones: Mapping[str, int] | None) -> Lectura:
    """Lectura desde Supabase; la tabla válida reescribe el espejo (un fallo del espejo queda como aviso)."""
    if cliente is None:
        raise ErrorCatalogo("No hay conexión a Supabase en esta sesión")
    version = int((versiones if versiones is not None else versiones_nube(cliente)).get(tabla) or 0)
    if version < 1:
        raise ErrorCatalogo(f"Supabase no tiene una versión cargada de {tabla}")
    filas = _validadas(tabla, bajar(cliente, tabla), "Supabase")
    try:
        respaldo = escribir_espejo(bd, tabla, filas, version)
        aviso = f"Las ediciones locales de {tabla} se guardaron en {respaldo} antes de reemplazarlas" if respaldo else ""
    except (sqlite3.Error, OSError) as e:
        aviso = f"No se pudo actualizar la copia local de {tabla} ({_mensaje(e)})"
    return Lectura(tabla, filas, "nube", version, aviso)


def _leer_local(tabla: str, bd) -> Lectura:
    """Lectura desde el espejo SQLite con su versión local."""
    filas = _validadas(tabla, leer_espejo(bd, tabla), "la copia local")
    return Lectura(tabla, filas, "local", int(versiones_locales(bd).get(tabla) or 0))


def _leer_codigo(tabla: str) -> Lectura:
    """Lectura desde las constantes del programa (catalogos_carga)."""
    try:
        filas = CC.filas(tabla)
    except Exception as e:
        raise ErrorCatalogo(f"El programa no pudo generar {tabla} ({_mensaje(e)})") from None
    return Lectura(tabla, tuple(filas), "codigo", None)


def _orden(origen: str | None, cliente) -> tuple[str, ...]:
    """Orígenes a probar: desde el pedido o el forzado por el entorno; sin ellos, desde la nube si hay cliente."""
    pedido = normalizar_origen(origen) if origen is not None else origen_forzado()
    if origen is not None and pedido is None:
        raise ValueError(f"Origen desconocido {origen!r}: use nube, local o codigo")
    if pedido is not None:
        return ORIGENES[ORIGENES.index(pedido):]
    return ORIGENES if cliente is not None else ORIGENES[1:]


def _unir(*avisos: str) -> str:
    """Avisos no vacíos y sin repetir, separados por punto y coma."""
    vistos: list[str] = []
    for a in avisos:
        for parte in filter(None, (a or "").split("; ")):
            if parte not in vistos:
                vistos.append(parte)
    return "; ".join(vistos)


def _guardar(lectura: Lectura) -> Lectura:
    """Guarda la lectura en la caché del proceso por (tabla, versión); una lectura sin filas no se guarda."""
    with _CANDADO:
        _ULTIMA[lectura.tabla] = lectura
        if lectura.filas:
            _CACHE[(lectura.tabla, int(lectura.version or 0))] = lectura
    return lectura


def _leer_tabla(tabla: str, cliente, bd, orden: Sequence[str], versiones) -> tuple[Lectura, bool]:
    """Prueba los orígenes en orden; devuelve la lectura y si la nube falló por la conexión."""
    avisos, red = [], False
    for o in orden:
        try:
            if o == "nube":
                lectura = _leer_nube(tabla, cliente, bd, versiones)
            else:
                lectura = _leer_local(tabla, bd) if o == "local" else _leer_codigo(tabla)
        except ErrorCatalogo as e:
            avisos.append(str(e))
            red = red or (o == "nube" and e.red)
            continue
        return _guardar(replace(lectura, aviso=_unir(*avisos, lectura.aviso))), red
    return _guardar(Lectura(tabla, (), orden[-1], None, _unir(*avisos))), red


def leer(tabla: str, *, cliente=None, bd=None, origen: str | None = None) -> Lectura:
    """Lee una tabla con respaldo: nube (si hay cliente), espejo y código; origen fija desde dónde empezar. La lectura queda en la
    caché del proceso. ValueError si la tabla o el origen no existen."""
    _exigir_tabla(tabla)
    return _leer_tabla(tabla, cliente, bd, _orden(origen, cliente), None)[0]


def _elegir(tablas_: Iterable[str] | None) -> list[str]:
    """Tablas pedidas (todas si es None), revisadas contra la especificación."""
    elegidas = list(E.tablas() if tablas_ is None else tablas_)
    for t in elegidas:
        _exigir_tabla(t)
    return elegidas


def _en_cache(tabla: str, version: int) -> Lectura | None:
    """Lectura de la caché del proceso para (tabla, versión), o None."""
    with _CANDADO:
        return _CACHE.get((tabla, int(version or 0)))


def _versiones_o_aviso(cliente) -> tuple[dict[str, int] | None, str]:
    """Versiones de la nube, o None y el aviso si no hay cliente o la nube no responde."""
    if cliente is None:
        return None, ""
    try:
        return versiones_nube(cliente), ""
    except ErrorCatalogo as e:
        return None, f"{e}: se usa la copia local o los valores del programa"


def _sin_nube(tabla: str, bd, local: Mapping[str, int], aviso: str) -> Lectura:
    """Lectura de una tabla sin bajarla: la caché de su versión local o el espejo y el código."""
    lectura = _en_cache(tabla, local.get(tabla, 0)) or _leer_tabla(tabla, None, bd, ORIGENES[1:], None)[0]
    return replace(lectura, aviso=_unir(aviso, lectura.aviso)) if aviso else lectura


def sincronizar(cliente, bd=None, tablas: Iterable[str] | None = None) -> dict[str, Lectura]:
    """Revisa las versiones de la nube (una consulta), baja las tablas que cambiaron, reescribe el espejo y deja cada tabla en la
    caché. Si la nube se cae a mitad, las tablas que faltan salen del espejo o del código con aviso."""
    elegidas = _elegir(tablas)
    nube, aviso = _versiones_o_aviso(cliente)
    local = versiones_locales(bd)
    nuevas = set(desactualizadas(nube, local)) if nube else set()
    salida: dict[str, Lectura] = {}
    caida = ""
    for t in elegidas:
        if t in nuevas and not caida:
            salida[t], red = _leer_tabla(t, cliente, bd, ORIGENES, nube)
            caida = "Supabase dejó de responder: las tablas que faltaban salen de la copia local o del programa" if red else ""
        else:
            salida[t] = _sin_nube(t, bd, local, caida if t in nuevas else aviso)
    return salida


def versiones_de(lecturas: Mapping[str, Lectura]) -> dict[str, int]:
    """Versión de cada tabla leída con filas (0 para las del programa), para fijarla en la sesión."""
    return {t: int(l.version or 0) for t, l in lecturas.items() if l.filas}


def fijar_sesion(estado: MutableMapping, versiones: Mapping[str, int]) -> None:
    """Guarda en el estado de la sesión (st.session_state) solo las versiones de los catálogos y las deja activas en el hilo."""
    conocidas = set(E.tablas())
    estado[CLAVE_SESION] = {t: int(v or 0) for t, v in versiones.items() if t in conocidas}
    activar(estado)


def versiones_sesion(estado: Mapping) -> dict[str, int] | None:
    """Versiones fijadas en la sesión, o None si la sesión todavía no las fijó."""
    v = estado.get(CLAVE_SESION)
    return dict(v) if isinstance(v, Mapping) else None


def activar(estado: Mapping | None) -> None:
    """Deja activas en el hilo de esta ejecución las versiones de la sesión (None las desactiva)."""
    _HILO.versiones = versiones_sesion(estado) if estado is not None else None


def lectura_vigente(tabla: str) -> Lectura | None:
    """Lectura de la caché para la versión de la sesión activa en el hilo; sin sesión activa, la última leída."""
    _exigir_tabla(tabla)
    versiones = getattr(_HILO, "versiones", None)
    if versiones is None:
        with _CANDADO:
            return _ULTIMA.get(tabla)
    return _en_cache(tabla, versiones[tabla]) if tabla in versiones else None


def _clave_adaptada(lectura: Lectura, adaptador: Callable) -> tuple:
    """Clave de la caché de estructuras adaptadas: tabla, versión, origen y nombre del adaptador."""
    nombre = f"{getattr(adaptador, '__module__', '')}.{getattr(adaptador, '__qualname__', repr(adaptador))}"
    return lectura.tabla, int(lectura.version or 0), lectura.origen, nombre


def catalogo(tabla: str, adaptador: Callable[[Sequence[dict]], T], respaldo: Callable[[], T]) -> T:
    """Estructura de un catálogo para el motor: el adaptador aplicado a la lectura vigente de la sesión, o respaldo() si no hay
    lectura de la nube o del espejo, si el origen forzado es codigo o si el adaptador falla. Nunca usa la red."""
    lectura = lectura_vigente(tabla)
    if origen_forzado() == "codigo" or lectura is None or not lectura.filas or lectura.origen == "codigo":
        return respaldo()
    clave = _clave_adaptada(lectura, adaptador)
    with _CANDADO:
        if clave in _ADAPTADAS:
            return _ADAPTADAS[clave]
    try:
        valor = adaptador(lectura.filas)
    except Exception as e:
        _guardar(replace(lectura, aviso=_unir(lectura.aviso, f"El adaptador de {tabla} falló ({_mensaje(e)}): se usan los valores del programa")))
        return respaldo()
    with _CANDADO:
        _ADAPTADAS[clave] = valor
    return valor


def invalidar(tabla: str | None = None) -> None:
    """Borra de la caché del proceso una tabla (por ejemplo después de que el docente la cambia) o todas."""
    if tabla is not None:
        _exigir_tabla(tabla)
    with _CANDADO:
        for d in (_CACHE, _ADAPTADAS):
            for k in [k for k in d if tabla is None or k[0] == tabla]:
                del d[k]
        for k in [k for k in _ULTIMA if tabla is None or k == tabla]:
            del _ULTIMA[k]


def estado(versiones: Mapping[str, int] | None = None) -> dict[str, dict]:
    """Informe por tabla: origen, nombre del origen, versión, filas y aviso. Con versiones (o una sesión activa en el hilo),
    solo las lecturas de esas versiones; sin ellas, la última lectura de cada tabla."""
    versiones = versiones if versiones is not None else getattr(_HILO, "versiones", None)
    salida = {}
    for t in E.tablas():
        with _CANDADO:
            lectura = _ULTIMA.get(t) if versiones is None else _CACHE.get((t, int(versiones.get(t, -1))))
        if lectura is not None:
            salida[t] = dict(origen=lectura.origen, nombre_origen=NOMBRE_ORIGEN[lectura.origen], version=lectura.version,
                             filas=len(lectura.filas), aviso=lectura.aviso)
    return salida


def avisos(lecturas: Mapping[str, Lectura]) -> list[str]:
    """Avisos de las lecturas, sin repetir, en el orden de las tablas."""
    return [a for a in _unir(*(l.aviso for l in lecturas.values())).split("; ") if a]


def resumen(lecturas: Mapping[str, Lectura]) -> str:
    """Una línea con cuántas tablas salieron de cada origen, por ejemplo «34 tablas de catálogos: 3 desde Supabase y 31 desde la
    copia local SQLite»."""
    if not lecturas:
        return "No se leyó ninguna tabla de catálogos"
    cuenta = [(o, sum(1 for l in lecturas.values() if l.origen == o and l.filas)) for o in ORIGENES]
    partes = [f"{n} desde {'los ' if o == 'codigo' else 'la ' if o == 'local' else ''}{NOMBRE_ORIGEN[o]}" for o, n in cuenta if n]
    sin = sum(1 for l in lecturas.values() if not l.filas)
    partes += [f"{sin} sin datos"] if sin else []
    texto = ", ".join(partes[:-1]) + (" y " if len(partes) > 1 else "") + partes[-1]
    return f"{len(lecturas)} {'tabla' if len(lecturas) == 1 else 'tablas'} de catálogos: {texto}"
