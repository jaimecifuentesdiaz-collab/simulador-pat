# Título: Pruebas de la especificación de columnas de los catálogos contra 05_catalogos.sql
"""Compara pat_sim/datos/catalogos_esquema.py con las tablas de supabase/05_catalogos.sql: mismas tablas, columnas, tipos
equivalentes, obligatoriedad, claves primarias y llaves foráneas; y revisa que el DDL del espejo SQLite sea válido."""
import re
import sqlite3
from pathlib import Path

import pytest

from pat_sim.datos import catalogos_esquema as E

RUTA_SQL = Path(E.__file__).resolve().parents[3] / "03 Base de datos" / "supabase" / "05_catalogos.sql"
TIPOS_SQL = r"double precision|text\[\]|text|smallint|integer|bigint|boolean|date|timestamptz|uuid|jsonb"


def _partes(cuerpo: str) -> list[str]:
    """Parte el cuerpo de un create table por las comas que no están dentro de paréntesis."""
    partes, nivel, actual = [], 0, ""
    for ch in cuerpo:
        nivel += (ch == "(") - (ch == ")")
        if ch == "," and nivel == 0:
            partes.append(actual)
            actual = ""
        else:
            actual += ch
    return partes + [actual]


def _leer_tabla(cuerpo: str) -> dict:
    """Columnas, clave primaria y llaves foráneas de un create table, leídas del texto del SQL."""
    cols, pk, fks = {}, [], []
    for p in (" ".join(x.split()) for x in _partes(cuerpo)):
        if p.startswith("primary key"):
            pk = [c.strip() for c in re.search(r"\((.*)\)", p).group(1).split(",")]
        elif not p.startswith(("check", "unique", "constraint")):
            nombre, tipo, resto = re.match(rf"(\w+) ({TIPOS_SQL})(.*)", p).groups()
            if "primary key" in resto:
                pk = [nombre]
            ref = re.search(r"references public\.(\w+) \((\w+)\)", resto)
            fks += [(nombre, ref.group(1), ref.group(2))] if ref else []
            cols[nombre] = dict(tipo="timestamp with time zone" if tipo == "timestamptz" else tipo, nn="not null" in resto,
                                ident="generated always as identity" in resto)
    return dict(cols=cols, pk=pk, fks=fks)


@pytest.fixture(scope="module")
def sql() -> dict:
    """Tablas de 05_catalogos.sql leídas del archivo."""
    texto = RUTA_SQL.read_text(encoding="utf-8")
    patron = r"create table if not exists public\.(\w+) \(\n(.*?)\n\);"
    return {m.group(1): _leer_tabla(m.group(2)) for m in re.finditer(patron, texto, re.S)}


def test_mismas_tablas_que_el_sql(sql):
    assert set(sql) == set(E.tablas()) | {E.TABLA_VERSION}
    assert len(E.tablas()) == 34 and E.TABLA_VERSION not in E.tablas()


def test_mismas_columnas_en_el_mismo_orden(sql):
    for t in sql:
        assert [c.nombre for c in E.columnas(t)] == list(sql[t]["cols"]), t


def test_tipos_equivalentes(sql):
    for t in sql:
        for c in E.columnas(t):
            assert sql[t]["cols"][c.nombre]["tipo"] in E.TIPOS_PG[c.tipo], (t, c.nombre)


def test_obligatoriedad_y_identidad(sql):
    for t, d in sql.items():
        for c in E.columnas(t):
            esperado = d["cols"][c.nombre]["nn"] or c.nombre in d["pk"]
            assert c.obligatoria == esperado, (t, c.nombre)
            assert c.identidad == d["cols"][c.nombre]["ident"], (t, c.nombre)


def test_claves_primarias_y_llaves_foraneas(sql):
    for t, d in sql.items():
        assert list(E.clave_primaria(t)) == d["pk"], t
        assert sorted(E.llaves_foraneas(t)) == sorted(d["fks"]), t


def test_registro_en_todas_las_tablas():
    for t in E.tablas() + (E.TABLA_VERSION,):
        assert E.nombres(t, con_registro=True)[-2:] == ("actualizado", "actualizado_por")
        assert "actualizado" not in E.nombres(t)


def test_ddl_sqlite_valido_y_con_las_mismas_columnas():
    con = sqlite3.connect(":memory:")
    for s in E.ddl_espejo():
        con.execute(s)
    for t in E.tablas():
        info = con.execute(f"pragma table_info({t})").fetchall()
        assert [f[1] for f in info] == list(E.nombres(t, con_registro=True)), t
        assert [f[1] for f in info if f[5]] and {f[1] for f in info if f[5]} == set(E.clave_primaria(t)), t
        tipos = {f[1]: f[2] for f in info}
        assert all(tipos[c.nombre] == E.TIPOS_SQLITE[c.tipo] for c in E.columnas(t)), t


def test_ddl_se_puede_ejecutar_dos_veces_y_guarda_filas():
    con = sqlite3.connect(":memory:")
    for _ in range(2):
        for s in E.ddl_espejo():
            con.execute(s)
    con.execute("insert into cat_diametro_nominal (dn_mm, pulgadas, fuente) values (15, '1/2', '')")
    assert con.execute("select count(*), min(actualizado) > '2000' from cat_diametro_nominal").fetchone() == (1, 1)


def test_espejo_con_tabla_de_version_local():
    con = sqlite3.connect(":memory:")
    for s in E.ddl_espejo():
        con.execute(s)
    nombres = [f[1] for f in con.execute("pragma table_info(cat_version_local)")]
    assert nombres == ["catalogo", "version", "filas", "huella", "sincronizado", "origen", "cambios_locales"]
    assert len(E.ddl_espejo(incluir_version=False)) == 34


def test_tabla_desconocida_y_tipo_erroneo():
    with pytest.raises(ValueError):
        E.columnas("cat_no_existe")
    with pytest.raises(ValueError):
        E.ddl_sqlite("usuarios")
    with pytest.raises(ValueError):
        E._leer_columna("campo:cadena")
    with pytest.raises(ValueError):
        E.tipo_columna("cat_cita", "no_existe")


def test_lectura_de_sufijos_de_columna():
    assert E._leer_columna("id:entero!") == E.Columna("id", "entero", True, True)
    assert E._leer_columna("nota:texto?") == E.Columna("nota", "texto", False, False)
    assert E.tipo_columna("cat_parametro_defecto", "opciones") == "lista"
    assert E.tipo_columna("cat_simbolo", "parametros") == "json"


def test_tablas_con_sql_vacio_no_pasan_inadvertidas():
    assert _partes("") == [""]
    assert _leer_tabla("  id text primary key,\n  n smallint not null")["pk"] == ["id"]
