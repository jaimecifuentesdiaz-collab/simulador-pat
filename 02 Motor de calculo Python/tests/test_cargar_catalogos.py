# Título: Pruebas de la herramienta de línea de comandos que carga los catálogos
"""Pruebas de 03 Base de datos/cargar_catalogos.py: literales SQL, sentencias por etapa, espejo SQLite, comparación con la nube,
resumen y códigos de salida. Todo se escribe en carpetas temporales; nunca se toca simulador_pat.db."""
import contextlib
import importlib.util
import io
import json
import math
import sqlite3
from pathlib import Path

import pytest

from pat_sim.datos import bd, catalogos_carga as CC, catalogos_esquema as ES

RUTA = Path(__file__).resolve().parents[2] / "03 Base de datos" / "cargar_catalogos.py"


def _cargar_modulo():
    """Importa cargar_catalogos.py por su ruta, porque su carpeta no es un paquete."""
    spec = importlib.util.spec_from_file_location("cargar_catalogos", RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


CG = _cargar_modulo()


def _ejecutar(*argv):
    """Corre main con los argumentos y devuelve (código de salida, texto de salida, texto de error)."""
    salida, error = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(error):
        codigo = CG.main(list(argv))
    return codigo, salida.getvalue(), error.getvalue()


@pytest.fixture(scope="module")
def datos():
    """Filas de las 34 tablas, generadas una sola vez."""
    return {t: CC.filas(t) for t in CC.orden_carga()}


@pytest.fixture(scope="module")
def exportacion(datos):
    """Lo que devolvería la nube si tuviera lo mismo que el código: filas con columnas de registro y listas como JSON."""
    return {t: [dict(f, actualizado="2026-01-01T00:00:00Z", actualizado_por=None) for f in filas] for t, filas in datos.items()}


def test_literales_por_tipo_y_nulo():
    assert CG.literal(None, "texto") == CG.literal(None, "json") == "null"
    assert CG.literal("hola", "texto") == "'hola'" and CG.literal("", "texto") == "''"
    assert CG.literal(3.0, "real") == "3.0" and CG.literal(2, "entero") == "2"
    assert CG.literal(True, "logico") == "true" and CG.literal(False, "logico") == "false"
    assert CG.literal("2026-01-31", "fecha") == "'2026-01-31'::date"
    assert CG.literal({"a": [1, 2.5, None]}, "json") == "'{\"a\": [1, 2.5, null]}'::jsonb"
    assert CG.literal(["a", "b"], "lista") == "array['a', 'b']::text[]" and CG.literal([], "lista") == "'{}'::text[]"


def test_comilla_se_duplica_y_nulo_de_texto_se_rechaza():
    assert CG.literal_texto("O'Brien") == "'O''Brien'"
    assert CG.literal("a'b", "json") == "'\"a''b\"'::jsonb"
    with pytest.raises(ValueError):
        CG.literal_texto("a\x00b")
    with pytest.raises(ValueError):
        CG.literal("x", "color")


def test_json_con_no_finitos_no_se_escribe():
    with pytest.raises(ValueError):
        CG.literal({"a": math.nan}, "json")
    with pytest.raises(ValueError):
        CG.literal({"a": math.inf}, "json")


def test_real_conserva_el_decimal_exacto():
    for v in (0.1, 450000.0, 1e-9, 1.5e22, 202.324):
        assert float(CG.literal(v, "real")) == v


def test_sentencias_en_lotes_y_clausulas_de_conflicto(datos):
    filas = CG.ordenar("cat_diametro_nominal", datos["cat_diametro_nominal"])
    sentencias = CG.sentencias_insertar("cat_diametro_nominal", filas, "agregar")
    assert len(sentencias) == math.ceil(len(filas) / CG.LOTE) == 1
    assert sentencias[0].startswith("insert into public.cat_diametro_nominal (dn_mm, pulgadas, fuente) values")
    assert sentencias[0].endswith("on conflict do nothing;") and "overriding" not in sentencias[0]
    reemplazo = CG.sentencias_insertar("cat_diametro_nominal", filas, "reemplazar")[0]
    assert reemplazo.endswith("on conflict (dn_mm) do update set pulgadas = excluded.pulgadas, fuente = excluded.fuente;")
    grande = CG.sentencias_insertar("cat_factor_costo", CG.ordenar("cat_factor_costo", datos["cat_factor_costo"]), "agregar")
    assert len(grande) == math.ceil(len(datos["cat_factor_costo"]) / CG.LOTE) == 2


def test_tabla_vacia_no_genera_sentencias_y_el_modo_erroneo_da_error():
    assert CG.sentencias_insertar("cat_diametro_nominal", [], "agregar") == []
    with pytest.raises(ValueError):
        CG.sentencias_insertar("cat_diametro_nominal", [], "borrar")


def test_identidad_se_carga_con_overriding_y_ajusta_la_secuencia(datos):
    filas = CG.ordenar("cat_equipo_referencia", datos["cat_equipo_referencia"])
    primera = CG.sentencias_insertar("cat_equipo_referencia", filas, "agregar")[0]
    assert "overriding system value" in primera.splitlines()[0]
    assert "setval(pg_get_serial_sequence('public.cat_equipo_referencia', 'id')" in CG.sentencia_secuencia("cat_equipo_referencia")
    assert "(select coalesce(max(id), 1) from public.cat_equipo_referencia)" in CG.sentencia_secuencia("cat_equipo_referencia")


def test_sql_de_cada_etapa_es_una_transaccion_en_orden_de_llaves():
    for etapa in CC.etapas():
        sql = CG.sql_etapa(etapa)
        assert sql.startswith("-- Título:") and "\nbegin;\n" in sql and sql.rstrip().endswith("commit;")
        posiciones = [sql.index(f"-- {t}: ") for t in CC.tablas_de_etapa(etapa)]
        assert posiciones == sorted(posiciones)
        assert sql.count("insert into public.") == sum(len(CG.sentencias_insertar(t, CG.ordenar(t, CC.filas(t, etapa)), "agregar"))
                                                       for t in CC.tablas_de_etapa(etapa))


def test_sql_es_identico_en_dos_corridas_y_cambia_con_el_modo():
    assert CG.sql_etapa(2) == CG.sql_etapa(2)
    assert CG.sql_etapa(1, "agregar") != CG.sql_etapa(1, "reemplazar")
    assert "on conflict do nothing" not in CG.sql_etapa(1, "reemplazar")
    with pytest.raises(ValueError):
        CG.sql_etapa(5)


def test_sql_con_tablas_elegidas_solo_trae_esas(tmp_path):
    sql = CG.sql_etapa(1, tablas=["cat_fuente", "cat_simbolo"])
    assert "-- cat_fuente: 103 filas" in sql and "-- cat_simbolo:" in sql and "cat_cita" not in sql


def test_parametro_defecto_se_reparte_en_dos_archivos_sin_repetir_filas():
    e3, e4 = CG.sql_etapa(3, tablas=["cat_parametro_defecto"]), CG.sql_etapa(4, tablas=["cat_parametro_defecto"])
    assert "-- cat_parametro_defecto: 0 filas" not in e3 + e4
    n3, n4 = len(CC.filas("cat_parametro_defecto", 3)), len(CC.filas("cat_parametro_defecto", 4))
    assert f"-- cat_parametro_defecto: {n3} filas" in e3 and f"-- cat_parametro_defecto: {n4} filas" in e4 and n3 + n4 == 317


def test_escribir_sql_crea_un_archivo_por_etapa_en_la_carpeta(tmp_path):
    rutas = CG.escribir_sql(tmp_path / "nueva" / "sub", [1, 3], "agregar", None)
    assert [r.name for r in rutas] == ["07_carga_catalogos_etapa1.sql", "07_carga_catalogos_etapa3.sql"]
    assert all(r.parent == tmp_path / "nueva" / "sub" and r.stat().st_size > 1000 for r in rutas)
    assert rutas[0].read_text(encoding="utf-8") == CG.sql_etapa(1)
    assert b"\r\n" not in rutas[0].read_bytes()


def test_espejo_sqlite_queda_igual_al_codigo_en_las_34_tablas(tmp_path, datos):
    ruta = tmp_path / "espejo.db"
    res = CG.llenar_espejo(ruta, CC.orden_carga(), None, "agregar")
    assert set(res) == set(datos) and all(r["igual"] for r in res.values())
    assert {t: r["filas"] for t, r in res.items()} == {t: len(f) for t, f in datos.items()}
    con = sqlite3.connect(str(ruta))
    try:
        for t, filas in datos.items():
            leidas = CG.leer_espejo(con, t)
            assert {CC.clave(t, f): CC.firma(f) for f in leidas} == {CC.clave(t, f): CC.firma(f) for f in filas}, t
    finally:
        con.close()


def test_espejo_guarda_version_local_con_huella_y_origen(tmp_path, datos):
    ruta = tmp_path / "espejo.db"
    CG.llenar_espejo(ruta, ["cat_diametro_nominal", "cat_fuente"], None, "agregar", ahora="2026-01-01T00:00:00Z")
    con = sqlite3.connect(str(ruta))
    try:
        filas = con.execute("select catalogo, filas, huella, sincronizado, origen from cat_version_local order by catalogo").fetchall()
    finally:
        con.close()
    assert filas == [("cat_diametro_nominal", 19, CC.huella(datos["cat_diametro_nominal"]), "2026-01-01T00:00:00Z", "codigo"),
                     ("cat_fuente", 103, CC.huella(datos["cat_fuente"]), "2026-01-01T00:00:00Z", "codigo")]


def test_agregar_no_pisa_lo_editado_y_reemplazar_lo_restituye(tmp_path):
    ruta = tmp_path / "espejo.db"
    CG.llenar_espejo(ruta, ["cat_diametro_nominal"], None, "agregar")
    con = sqlite3.connect(str(ruta))
    con.execute("update cat_diametro_nominal set pulgadas = 'EDITADO' where dn_mm = 15")
    con.commit()
    con.close()
    res = CG.llenar_espejo(ruta, ["cat_diametro_nominal"], None, "agregar")
    assert res["cat_diametro_nominal"]["igual"] is False
    res = CG.llenar_espejo(ruta, ["cat_diametro_nominal"], None, "reemplazar")
    assert res["cat_diametro_nominal"]["igual"] is True


def test_espejo_acepta_tabla_vacia_y_una_sola_etapa(tmp_path):
    ruta = tmp_path / "espejo.db"
    res = CG.llenar_espejo(ruta, [], None, "agregar")
    assert res == {}
    res = CG.llenar_espejo(ruta, CG.elegir_tablas(None, 1), 1, "agregar")
    assert set(res) == set(CC.tablas_de_etapa(1)) and all(r["igual"] for r in res.values())


def test_columna_actualizado_del_espejo_toma_la_hora_dada(tmp_path):
    ruta = tmp_path / "espejo.db"
    CG.llenar_espejo(ruta, ["cat_diametro_nominal"], None, "agregar", ahora="2030-05-06T07:08:09Z")
    con = sqlite3.connect(str(ruta))
    try:
        assert {r[0] for r in con.execute("select actualizado from cat_diametro_nominal")} == {"2030-05-06T07:08:09Z"}
    finally:
        con.close()
    assert CG.ahora_iso().endswith("Z") and len(CG.ahora_iso()) == 20


def test_valor_sqlite_y_su_inversa_conservan_tipos():
    casos = [(True, "logico"), (False, "logico"), (3.0, "real"), (7, "entero"), ("x", "texto"), ({"a": [1, 2.5]}, "json"), (["a"], "lista"), (None, "real")]
    for v, tipo in casos:
        volvio = CG.valor_de_sqlite(CG.valor_sqlite(v, tipo), tipo)
        assert volvio == v and type(volvio) is type(v)
    assert CG.valor_de_sqlite(2, "real") == 2.0 and isinstance(CG.valor_de_sqlite(2, "real"), float)


def test_comparar_con_exportacion_igual_no_da_diferencias(datos, exportacion):
    resultado = CG.comparar(datos, exportacion)
    assert not CG.hay_diferencias(resultado) and set(resultado) == set(datos)


def test_comparar_detecta_filas_que_faltan_sobran_y_difieren(datos, exportacion):
    tabla = "cat_diametro_nominal"
    nube = [dict(f) for f in exportacion[tabla]]
    faltante = nube.pop(0)
    nube[0]["pulgadas"] = "OTRA"
    nube.append(dict(dn_mm=9999, pulgadas="x", fuente="", actualizado=None, actualizado_por=None))
    res = CG.comparar_tabla(tabla, datos[tabla], nube)
    assert res["faltan"] == [(faltante["dn_mm"],)] and res["sobran"] == [(9999,)]
    assert list(res["difieren"].values()) == [{"pulgadas": (datos[tabla][1]["pulgadas"], "OTRA")}] and res["invalidas"] == []


def test_comparar_distingue_tipos_y_marca_filas_no_validas(datos, exportacion):
    tabla = "cat_diametro_nominal"
    nube = [dict(f) for f in exportacion[tabla]]
    nube[0]["dn_mm"] = "15"
    nube[1]["pulgadas"] = None
    res = CG.comparar_tabla(tabla, datos[tabla], nube)
    assert len(res["invalidas"]) == 2 and len(res["faltan"]) == 2


def test_tabla_ausente_o_vacia_en_la_nube_cuenta_como_que_falta_todo(datos):
    res = CG.comparar({"cat_diametro_nominal": datos["cat_diametro_nominal"]}, {})
    assert len(res["cat_diametro_nominal"]["faltan"]) == 19 and CG.hay_diferencias(res)
    assert CG.comparar({"cat_diametro_nominal": []}, {"cat_diametro_nominal": []})["cat_diametro_nominal"]["faltan"] == []


def test_leer_exportacion_acepta_json_valido_y_rechaza_el_resto(tmp_path):
    bueno = tmp_path / "ok.json"
    bueno.write_text(json.dumps({"cat_fuente": []}), encoding="utf-8")
    assert CG.leer_exportacion(bueno) == {"cat_fuente": []}
    for nombre, contenido in (("roto.json", "{"), ("lista.json", "[1]"), ("mal.json", '{"t": 5}')):
        ruta = tmp_path / nombre
        ruta.write_text(contenido, encoding="utf-8")
        with pytest.raises(ValueError):
            CG.leer_exportacion(ruta)
    with pytest.raises(ValueError):
        CG.leer_exportacion(tmp_path / "no_existe.json")


def test_resumen_trae_una_fila_por_tabla_con_huella_y_avisos(datos, tmp_path):
    filas = CG.resumen(datos)
    assert [f["tabla"] for f in filas] == list(datos) and sum(f["filas"] for f in filas) == 2081
    assert all(len(f["huella"]) == 64 for f in filas)
    por_tabla = {f["tabla"]: f for f in filas}
    assert por_tabla["cat_parametro_defecto"]["etapa"] == "3 y 4" and por_tabla["cat_fuente"]["etapa"] == "1"
    assert "8 parámetros sin fuente ni justificación" in por_tabla["cat_equipo_parametro"]["avisos"]
    assert "Supuesto" in por_tabla["cat_diametro_nominal"]["avisos"]
    ruta = tmp_path / "resumen.csv"
    CG.escribir_resumen(ruta, filas)
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    assert lineas[0] == "tabla,etapa,filas,huella,avisos" and len(lineas) == 35


def test_resumen_de_tabla_vacia_usa_la_etapa_del_plan():
    filas = CG.resumen({"cat_fuente": [], "cat_desafio": []})
    assert [(f["etapa"], f["filas"]) for f in filas] == [("1", 0), ("3", 0)] and filas[0]["huella"] == CC.huella([])


def test_elegir_tablas_respeta_etapa_orden_y_errores():
    assert CG.elegir_tablas(None, None) == CC.orden_carga()
    assert CG.elegir_tablas("cat_simbolo,cat_fuente", None) == [t for t in CC.orden_carga() if t in ("cat_simbolo", "cat_fuente")]
    assert set(CG.elegir_tablas(None, 2)) == set(CC.tablas_de_etapa(2))
    assert CG.elegir_tablas("cat_simbolo,cat_equipo", 1) == ["cat_simbolo"]
    for malo in ("cat_inventada", "", " , "):
        with pytest.raises(ValueError):
            CG.elegir_tablas(malo, None)


def test_main_escribe_sql_y_resumen_y_devuelve_cero(tmp_path):
    codigo, salida, error = _ejecutar("--sql", str(tmp_path / "sql"), "--etapa", "2", "--resumen", str(tmp_path / "r.csv"))
    assert codigo == 0 and error == "" and "07_carga_catalogos_etapa2.sql" in salida
    assert [p.name for p in (tmp_path / "sql").iterdir()] == ["07_carga_catalogos_etapa2.sql"]
    filas = sum(len(CC.filas(t, 2)) for t in CC.tablas_de_etapa(2))
    assert f"Resumen: {len(CC.tablas_de_etapa(2))} tablas, {filas} filas" in salida and "ninguna" in salida and (tmp_path / "r.csv").exists()


def test_main_llena_el_espejo_y_compara(tmp_path, exportacion):
    nube = tmp_path / "nube.json"
    nube.write_text(json.dumps(exportacion), encoding="utf-8")
    codigo, salida, _ = _ejecutar("--sqlite", str(tmp_path / "e.db"), "--comparar", str(nube))
    assert codigo == 0 and "Espejo SQLite: 2081 filas en 34 tablas" in salida
    assert salida.count(": igual (") == 34 and "DIFIERE" not in salida


def test_main_devuelve_uno_si_la_nube_difiere(tmp_path, exportacion):
    cambiada = dict(exportacion, cat_diametro_nominal=exportacion["cat_diametro_nominal"][1:])
    nube = tmp_path / "nube.json"
    nube.write_text(json.dumps(cambiada), encoding="utf-8")
    codigo, salida, _ = _ejecutar("--comparar", str(nube), "--tablas", "cat_diametro_nominal")
    assert codigo == 1 and "cat_diametro_nominal: DIFIERE (faltan 1, sobran 0, difieren 0, no válidas 0)" in salida


def test_main_devuelve_dos_por_errores_de_uso_o_de_datos(tmp_path):
    for argv in (["--tablas", "cat_inventada"], ["--comparar", str(tmp_path / "no_existe.json")], ["--sqlite", str(tmp_path)]):
        codigo, _, error = _ejecutar(*argv)
        assert codigo == 2 and error.startswith("Error:")
    with pytest.raises(SystemExit):
        with contextlib.redirect_stderr(io.StringIO()):
            CG.main(["--etapa", "9"])
    with pytest.raises(SystemExit):
        with contextlib.redirect_stderr(io.StringIO()):
            CG.main(["--modo", "borrar"])


def test_main_sin_opciones_solo_resume_y_no_escribe_nada(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    codigo, salida, _ = _ejecutar()
    assert codigo == 0 and "Resumen: 34 tablas, 2081 filas" in salida and list(tmp_path.iterdir()) == []


def test_las_pruebas_no_tocan_la_base_de_la_aplicacion(tmp_path):
    real = Path(bd.RUTA_PREDETERMINADA)
    antes = (real.stat().st_mtime_ns, real.stat().st_size) if real.exists() else None
    _ejecutar("--sqlite", str(tmp_path / "otra.db"), "--etapa", "1")
    despues = (real.stat().st_mtime_ns, real.stat().st_size) if real.exists() else None
    assert antes == despues and (tmp_path / "otra.db").exists()


def test_tablas_del_espejo_coinciden_con_el_esquema(tmp_path):
    ruta = tmp_path / "espejo.db"
    CG.llenar_espejo(ruta, ["cat_equipo"], None, "agregar")
    con = sqlite3.connect(str(ruta))
    try:
        columnas = [r[1] for r in con.execute("pragma table_info(cat_equipo)")]
    finally:
        con.close()
    assert columnas == list(ES.nombres("cat_equipo")) + ["actualizado", "actualizado_por"]
