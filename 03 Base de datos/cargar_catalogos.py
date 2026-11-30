# Título: Carga de los catálogos: SQL por etapa para Supabase, espejo SQLite, comparación y resumen
"""Carga de los catálogos del simulador desde las constantes actuales del código.

Usa pat_sim.datos.catalogos_carga.filas(tabla), así que el SQL de Supabase, el espejo SQLite y el respaldo salen de la misma función.

Uso (desde cualquier carpeta):
    python cargar_catalogos.py --sql supabase                 escribe supabase/07_carga_catalogos_etapa1.sql … etapa4.sql
    python cargar_catalogos.py --etapa 2 --sql supabase       solo la etapa 2
    python cargar_catalogos.py --sqlite espejo.db             llena las tablas cat_ de esa base SQLite y compara
    python cargar_catalogos.py --comparar nube.json           compara el código con la exportación de la nube
    python cargar_catalogos.py --resumen resumen.csv          tabla, etapa, filas, huella sha256 y avisos

Opciones: --tablas lista separada por comas, --etapa 1 a 4 (sin ella, todas), --modo agregar (no pisa lo que el docente editó:
on conflict do nothing) o reemplazar (on conflict do update). Cada archivo SQL es una transacción con las tablas en el orden de
sus llaves foráneas y las filas ordenadas por clave primaria: dos corridas dan el mismo archivo. Las etapas se ejecutan en orden
en el SQL Editor de Supabase, con 97_verificacion_catalogos.sql antes y después.

Código de salida: 0 sin diferencias, 1 con diferencias en --comparar o en el espejo, 2 por un error de uso o de datos.
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "02 Motor de calculo Python"))

from pat_sim.datos import catalogos_carga as CC, catalogos_esquema as ES

LOTE = 100
MODOS = ("agregar", "reemplazar")
NOMBRE_ARCHIVO = "07_carga_catalogos_etapa{}.sql"
AVISOS_TABLA = {
    "cat_tamano_comercial": "Filas derivadas: el precio ya viene escalado con Williams; editar el costo de referencia no las recalcula",
    "cat_diametro_nominal": "La equivalencia DN a pulgadas no trae fuente: se carga como Supuesto para que el docente la complete",
    "cat_cita": "Las citas se cargan sin enlace a cat_fuente (fuente_clave nulo)",
    "cat_equipo": "Los tipos sin clase (referencia comercial y claves de costeo) se cargan con clase_en_codigo falso",
    "cat_parametro_global": "Los valores repetidos de ECONOMIA del libro de Excel se comparan con estos y la carga se detiene si difieren",
}


def literal_texto(valor: str) -> str:
    """Texto SQL estándar entre comillas simples (la comilla se duplica); el carácter nulo no cabe en un texto de PostgreSQL."""
    if "\x00" in valor:
        raise ValueError("Un texto con el carácter nulo no se puede cargar a PostgreSQL")
    return "'" + valor.replace("'", "''") + "'"


def literal(valor, tipo: str) -> str:
    """Literal SQL de un valor ya normalizado según el tipo abstracto de su columna."""
    if valor is None:
        return "null"
    if tipo == "texto":
        return literal_texto(valor)
    if tipo == "real":
        return repr(float(valor))
    if tipo == "entero":
        return str(int(valor))
    if tipo == "logico":
        return "true" if valor else "false"
    if tipo == "fecha":
        return f"{literal_texto(valor)}::date"
    if tipo == "json":
        return f"{literal_texto(json.dumps(valor, ensure_ascii=False, allow_nan=False))}::jsonb"
    if tipo == "lista":
        return "array[" + ", ".join(literal_texto(x) for x in valor) + "]::text[]" if valor else "'{}'::text[]"
    raise ValueError(f"Tipo sin literal SQL: {tipo}")


def _tipos(tabla: str) -> list[tuple[str, str]]:
    """(nombre, tipo abstracto) de las columnas de datos de una tabla."""
    return [(c.nombre, c.tipo) for c in ES.columnas(tabla, con_registro=False)]


def ordenar(tabla: str, filas: list[dict]) -> list[dict]:
    """Filas ordenadas por clave primaria, para que dos corridas den el mismo archivo."""
    return sorted(filas, key=lambda f: CC.clave(tabla, f))


def _clausula_conflicto(tabla: str, modo: str) -> str:
    """on conflict do nothing (agregar) u on conflict (clave) do update (reemplazar)."""
    if modo == "agregar":
        return "on conflict do nothing"
    pk = set(ES.clave_primaria(tabla))
    cambios = [n for n, _t in _tipos(tabla) if n not in pk]
    destino = ", ".join(ES.clave_primaria(tabla))
    return f"on conflict ({destino}) do update set " + ", ".join(f"{n} = excluded.{n}" for n in cambios)


def sentencias_insertar(tabla: str, filas: list[dict], modo: str) -> list[str]:
    """Sentencias insert de una tabla en lotes de LOTE filas; las identidades se cargan con overriding system value."""
    if modo not in MODOS:
        raise ValueError(f"Modo desconocido {modo!r}: use agregar o reemplazar")
    tipos = _tipos(tabla)
    identidad = any(c.identidad for c in ES.columnas(tabla))
    cabeza = f"insert into public.{tabla} ({', '.join(n for n, _t in tipos)})" + (" overriding system value" if identidad else "")
    salida = []
    for i in range(0, len(filas), LOTE):
        valores = ",\n".join("(" + ", ".join(literal(f[n], t) for n, t in tipos) + ")" for f in filas[i:i + LOTE])
        salida.append(f"{cabeza} values\n{valores}\n{_clausula_conflicto(tabla, modo)};")
    return salida


def sentencia_secuencia(tabla: str) -> str:
    """Deja la secuencia de la identidad en el mayor id cargado, para que las filas nuevas no choquen."""
    return (f"select setval(pg_get_serial_sequence('public.{tabla}', 'id'), (select coalesce(max(id), 1) from public.{tabla}));")


def _filas_a_cargar(tablas: list[str], etapa: int | None) -> dict[str, list[dict]]:
    """Filas ordenadas por clave de cada tabla; con etapa, solo las que se cargan en esa etapa."""
    return {t: ordenar(t, CC.filas(t, etapa)) for t in tablas}


def sql_etapa(etapa: int, modo: str = "agregar", tablas: list[str] | None = None) -> str:
    """Texto del SQL de una etapa: una transacción con las tablas en orden de llaves foráneas."""
    elegidas = [t for t in CC.tablas_de_etapa(etapa) if tablas is None or t in tablas]
    datos = _filas_a_cargar(elegidas, etapa)
    total = sum(len(f) for f in datos.values())
    lineas = [f"-- Título: Carga de los catálogos desde el código, etapa {etapa} ({modo})",
              f"-- {len(datos)} tablas y {total} filas; ejecutar después de las etapas anteriores y de 05 y 06", "begin;", ""]
    for t, filas in datos.items():
        lineas.append(f"-- {t}: {len(filas)} filas")
        lineas += sentencias_insertar(t, filas, modo) if filas else []
        if any(c.identidad for c in ES.columnas(t)) and filas:
            lineas.append(sentencia_secuencia(t))
        lineas.append("")
    return "\n".join(lineas + ["commit;", ""])


def escribir_sql(directorio: Path, etapas: list[int], modo: str, tablas: list[str] | None) -> list[Path]:
    """Escribe un archivo SQL por etapa en el directorio y devuelve sus rutas."""
    directorio.mkdir(parents=True, exist_ok=True)
    rutas = []
    for e in etapas:
        ruta = directorio / NOMBRE_ARCHIVO.format(e)
        ruta.write_text(sql_etapa(e, modo, tablas), encoding="utf-8", newline="\n")
        rutas.append(ruta)
    return rutas


def valor_sqlite(valor, tipo: str):
    """Valor de una columna para SQLite: JSON y listas como texto JSON, lógicos como 0 o 1."""
    if valor is None:
        return None
    if tipo in ("json", "lista"):
        return json.dumps(valor, ensure_ascii=False, allow_nan=False)
    return int(valor) if tipo == "logico" else valor


def valor_de_sqlite(valor, tipo: str):
    """Inversa de valor_sqlite: devuelve el valor con el tipo de Python de la fila normalizada."""
    if valor is None:
        return None
    if tipo in ("json", "lista"):
        return json.loads(valor)
    return bool(valor) if tipo == "logico" else float(valor) if tipo == "real" else valor


def ahora_iso() -> str:
    """Fecha y hora UTC en ISO 8601, como las del espejo."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def escribir_tabla_espejo(con: sqlite3.Connection, tabla: str, filas: list[dict], modo: str, ahora: str) -> None:
    """Inserta las filas de una tabla en el espejo: insert or ignore (agregar) o insert or replace (reemplazar)."""
    tipos = _tipos(tabla)
    verbo = "insert or ignore" if modo == "agregar" else "insert or replace"
    nombres = [n for n, _t in tipos] + ["actualizado"]
    sql = f"{verbo} into {tabla} ({', '.join(nombres)}) values ({', '.join('?' * len(nombres))})"
    con.executemany(sql, [[valor_sqlite(f[n], t) for n, t in tipos] + [ahora] for f in filas])


def leer_espejo(con: sqlite3.Connection, tabla: str) -> list[dict]:
    """Filas de una tabla del espejo con los tipos de Python de las filas normalizadas."""
    tipos = _tipos(tabla)
    cursor = con.execute(f"select {', '.join(n for n, _t in tipos)} from {tabla}")
    return [{n: valor_de_sqlite(v, t) for (n, t), v in zip(tipos, fila)} for fila in cursor]


def anotar_version_local(con: sqlite3.Connection, tabla: str, ahora: str) -> None:
    """Deja en cat_version_local las filas y la huella del contenido del espejo, con origen codigo."""
    filas = leer_espejo(con, tabla)
    con.execute("insert into cat_version_local (catalogo, filas, huella, sincronizado, origen) values (?, ?, ?, ?, 'codigo') "
                "on conflict (catalogo) do update set filas = excluded.filas, huella = excluded.huella, "
                "sincronizado = excluded.sincronizado, origen = 'codigo'", (tabla, len(filas), CC.huella(filas), ahora))


def llenar_espejo(ruta: Path, tablas: list[str], etapa: int | None, modo: str, ahora: str | None = None) -> dict[str, dict]:
    """Crea las tablas cat_ del espejo en una base SQLite, las llena y devuelve por tabla las filas escritas y si el espejo
    quedó igual al código (en modo reemplazar o con una base vacía)."""
    ahora = ahora or ahora_iso()
    datos = _filas_a_cargar(tablas, etapa)
    con = sqlite3.connect(str(ruta))
    try:
        for s in ES.ddl_espejo():
            con.execute(s)
        for t, filas in datos.items():
            escribir_tabla_espejo(con, t, filas, modo, ahora)
            anotar_version_local(con, t, ahora)
        con.commit()
        return {t: dict(filas=len(f), igual=_espejo_igual(con, t, f)) for t, f in datos.items()}
    finally:
        con.close()


def _espejo_igual(con: sqlite3.Connection, tabla: str, filas: list[dict]) -> bool:
    """True si las filas del código están todas en el espejo con el mismo contenido y tipos."""
    en_espejo = {CC.clave(tabla, f): CC.firma(f) for f in leer_espejo(con, tabla)}
    return all(en_espejo.get(CC.clave(tabla, f)) == CC.firma(f) for f in filas)


def leer_exportacion(ruta: Path) -> dict[str, list[dict]]:
    """Exportación de la nube: un JSON {tabla: [filas]}; ValueError si el archivo no tiene esa forma."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"No se pudo leer la exportación {ruta}: {e}") from None
    if not isinstance(datos, dict) or not all(isinstance(v, list) for v in datos.values()):
        raise ValueError("La exportación debe ser un objeto JSON con una lista de filas por tabla")
    return datos


def _sin_registro(tabla: str, fila: dict) -> dict:
    """Fila de la nube sin las columnas de registro (actualizado y actualizado_por)."""
    return {k: v for k, v in fila.items() if k in ES.nombres(tabla)}


def comparar_tabla(tabla: str, filas_codigo: list[dict], filas_nube: list[dict]) -> dict:
    """Filas que faltan en la nube, que sobran y que difieren columna por columna; filas de la nube no válidas aparte."""
    codigo = {CC.clave(tabla, f): f for f in filas_codigo}
    nube, invalidas = {}, []
    for f in filas_nube:
        try:
            n = CC.normalizar(_sin_registro(tabla, f), tabla)
            nube[CC.clave(tabla, n)] = n
        except ValueError as e:
            invalidas.append(str(e))
    difieren = {k: {c: (codigo[k][c], nube[k][c]) for c in codigo[k] if codigo[k][c] != nube[k][c]} for k in codigo.keys() & nube.keys()}
    return dict(faltan=sorted(codigo.keys() - nube.keys()), sobran=sorted(nube.keys() - codigo.keys()),
                difieren={k: d for k, d in difieren.items() if d}, invalidas=invalidas)


def comparar(datos: dict[str, list[dict]], exportacion: dict[str, list[dict]]) -> dict[str, dict]:
    """Compara cada tabla del código con la misma tabla exportada; una tabla ausente de la exportación cuenta como vacía."""
    return {t: comparar_tabla(t, f, exportacion.get(t, [])) for t, f in datos.items()}


def hay_diferencias(resultado: dict[str, dict]) -> bool:
    """True si alguna tabla tiene filas que faltan, que sobran, que difieren o no válidas."""
    return any(d["faltan"] or d["sobran"] or d["difieren"] or d["invalidas"] for d in resultado.values())


def avisos_de(tabla: str, filas: list[dict]) -> list[str]:
    """Avisos de datos de una tabla: lo que se carga con una salvedad y los parámetros sin fuente ni justificación."""
    avisos = [AVISOS_TABLA[tabla]] if tabla in AVISOS_TABLA else []
    if tabla == "cat_equipo_parametro":
        n = sum(1 for f in filas if f["categoria"] != "Usuario" and not f["fuente"].strip() and not f["justificacion"].strip())
        avisos += [f"{n} parámetros sin fuente ni justificación"] if n else []
    return avisos


def resumen(datos: dict[str, list[dict]]) -> list[dict]:
    """Una fila por tabla: etapa, cantidad de filas, huella sha256 de las filas normalizadas y avisos."""
    salida = []
    for t, filas in datos.items():
        etapas = sorted({CC.etapa_de(t, f) for f in filas}) if filas else [CC.ETAPA_TABLA.get(t, 3)]
        salida.append(dict(tabla=t, etapa=" y ".join(map(str, etapas)), filas=len(filas), huella=CC.huella(filas),
                           avisos="; ".join(avisos_de(t, filas))))
    return salida


def escribir_resumen(ruta: Path, filas: list[dict]) -> None:
    """CSV con tabla, etapa, filas, huella y avisos (UTF-8, coma como separador)."""
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["tabla", "etapa", "filas", "huella", "avisos"])
        w.writeheader()
        w.writerows(filas)


def elegir_tablas(texto: str | None, etapa: int | None) -> list[str]:
    """Tablas elegidas por --tablas y --etapa, en orden de carga; ValueError si algo no existe o la lista queda vacía."""
    todas = CC.orden_carga()
    if etapa is not None:
        todas = [t for t in todas if t in CC.tablas_de_etapa(etapa)]
    if texto is None:
        return todas
    pedidas = [t.strip() for t in texto.split(",") if t.strip()]
    desconocidas = [t for t in pedidas if t not in CC.orden_carga()]
    if not pedidas or desconocidas:
        raise ValueError(f"Tablas desconocidas o lista vacía: {desconocidas or texto!r}")
    return [t for t in todas if t in pedidas]


def _parser() -> argparse.ArgumentParser:
    """Argumentos de la línea de comandos."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sql", help="carpeta donde escribir 07_carga_catalogos_etapaN.sql")
    ap.add_argument("--sqlite", help="base SQLite donde llenar el espejo (nunca simulador_pat.db sin avisar)")
    ap.add_argument("--tablas", help="lista de tablas separadas por comas")
    ap.add_argument("--etapa", type=int, choices=CC.etapas(), help="etapa del plan de migración (1 a 4)")
    ap.add_argument("--modo", choices=MODOS, default="agregar")
    ap.add_argument("--comparar", help="exportación JSON de la nube con una lista de filas por tabla")
    ap.add_argument("--resumen", help="ruta del CSV de resumen")
    return ap


def _informar_comparacion(resultado: dict[str, dict]) -> None:
    """Imprime por tabla cuántas filas faltan, sobran, difieren o no son válidas."""
    for t, d in resultado.items():
        marca = "igual" if not (d["faltan"] or d["sobran"] or d["difieren"] or d["invalidas"]) else "DIFIERE"
        print(f"{t}: {marca} (faltan {len(d['faltan'])}, sobran {len(d['sobran'])}, difieren {len(d['difieren'])}, "
              f"no válidas {len(d['invalidas'])})")


def ejecutar(a: argparse.Namespace) -> int:
    """Hace lo que piden los argumentos y devuelve el código de salida."""
    tablas = elegir_tablas(a.tablas, a.etapa)
    datos = {t: CC.filas(t, a.etapa) for t in tablas}
    etapas = [a.etapa] if a.etapa else list(CC.etapas())
    codigo = 0
    if a.sql:
        for ruta in escribir_sql(Path(a.sql), etapas, a.modo, tablas):
            print(f"SQL escrito: {ruta}")
    if a.sqlite:
        res = llenar_espejo(Path(a.sqlite), tablas, a.etapa, a.modo)
        print(f"Espejo SQLite: {sum(r['filas'] for r in res.values())} filas en {len(res)} tablas ({a.sqlite})")
        codigo = 1 if not all(r["igual"] for r in res.values()) else codigo
    if a.comparar:
        resultado = comparar(datos, leer_exportacion(Path(a.comparar)))
        _informar_comparacion(resultado)
        codigo = 1 if hay_diferencias(resultado) else codigo
    filas_resumen = resumen(datos)
    if a.resumen:
        escribir_resumen(Path(a.resumen), filas_resumen)
    print(f"Resumen: {len(datos)} tablas, {sum(r['filas'] for r in filas_resumen)} filas; tablas sin generador: "
          f"{', '.join(CC.tablas_pendientes()) or 'ninguna'}")
    return codigo


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada: 0 sin diferencias, 1 con diferencias, 2 por error de uso o de datos."""
    a = _parser().parse_args(argv)
    try:
        return ejecutar(a)
    except (ValueError, OSError, sqlite3.Error) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
