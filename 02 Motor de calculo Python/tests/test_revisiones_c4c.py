# Título: Pruebas de las revisiones de seguridad y de duplicación aplicadas (27-11-2026)
"""Pruebas de la clave docente con PBKDF2 y sin valor por defecto, el id de equipo validado, el tope del .xlsx, el token de
SharePoint, y de las funciones comunes que reemplazan código duplicado (formato, elección, catálogos de plantas, alimentación)."""
import io
import json
import re
import zipfile
from pathlib import Path
import pytest
from pat_sim.catalogos import registro, plantas_tomate as PT, plantas_agar as PAG, plantas_comun as PC
from pat_sim.datos import clave_docente as CD, almacen as AL, mantenedor as M, genericos as GE
from pat_sim.datos.bd import BaseDatos
from pat_sim.motor import eleccion_base as EB, eleccion_viva as EV, eleccion_auxiliares as EA, equipos as EQ, formato as FM
from pat_sim.motor import libro_planta as LP, planta as PL, seleccion as SEL, mc_economico as MC

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture()
def g(tmp_path):
    return GE.BaseGenericos(BaseDatos(tmp_path / "gen.db"))


def test_hash_pbkdf2_con_sal_aleatoria_y_formato():
    h1, h2 = CD.hash_clave_docente("una-clave-larga"), CD.hash_clave_docente("una-clave-larga")
    assert h1 != h2 and "una-clave-larga" not in h1
    marca, iteraciones, sal, resumen = h1.split("$")
    assert marca == "pbkdf2_sha256" and int(iteraciones) == CD.ITERACIONES == 600_000 and len(sal) == 32 and len(resumen) == 64
    assert CD.hash_clave_docente("x", "00" * 16, 1000) == CD.hash_clave_docente("x", "00" * 16, 1000)
    with pytest.raises(ValueError):
        CD.hash_clave_docente("")


def test_verificar_clave_docente():
    h = CD.hash_clave_docente("clave-correcta", iteraciones=1000)
    assert CD.verificar_clave_docente("clave-correcta", h)
    assert not CD.verificar_clave_docente("otra", h) and not CD.verificar_clave_docente("", h) and not CD.verificar_clave_docente("x", "")
    assert not CD.verificar_clave_docente("x", "pbkdf2_sha256$no-numero$00$00") and not CD.verificar_clave_docente("x", "formato-raro")


def test_sin_secreto_el_acceso_docente_queda_cerrado():
    esperado, origen = CD.hash_esperado({}, {})
    assert (esperado, origen) == ("", CD.SIN_CLAVE) and not CD.acceso_abierto(origen)
    assert not CD.verificar_clave_docente("torres2026", esperado)
    assert CD.hash_esperado(None, {}) == ("", CD.SIN_CLAVE) and "cerrado" in CD.AVISO_SIN_CLAVE


def test_origen_del_secreto_y_compatibilidad_con_el_antiguo():
    h = CD.hash_clave_docente("nueva-clave", iteraciones=1000)
    assert CD.hash_esperado({CD.NOMBRE_SECRETO: h}, {}) == (h, "secrets")
    assert CD.hash_esperado({CD.NOMBRE_SECRETO: ""}, {CD.NOMBRE_SECRETO: h}) == (h, "entorno")
    import hashlib
    antiguo = hashlib.sha256(b"clave-vieja").hexdigest()
    esperado, origen = CD.hash_esperado({CD.NOMBRE_SECRETO_ANTIGUO: antiguo.upper()}, {})
    assert origen == "secrets_antiguo" and CD.acceso_abierto(origen) and CD.verificar_clave_docente("clave-vieja", esperado)
    assert not CD.verificar_clave_docente("otra", esperado)
    assert CD.hash_esperado({CD.NOMBRE_SECRETO: h, CD.NOMBRE_SECRETO_ANTIGUO: antiguo}, {})[1] == "secrets"

    class SinArchivo:
        def get(self, k):
            raise RuntimeError("sin secrets.toml")
    assert CD.hash_esperado(SinArchivo(), {}) == ("", CD.SIN_CLAVE)


def test_es_docente_sin_clave_por_defecto(g):
    secretos = {CD.NOMBRE_SECRETO: CD.hash_clave_docente("clave-del-dueno", iteraciones=1000)}
    assert not CD.es_docente(g, "", "torres2026", secretos={}, entorno={})
    assert CD.es_docente(g, "", "clave-del-dueno", secretos=secretos, entorno={})
    assert not CD.es_docente(g, "", "otra", secretos=secretos, entorno={})
    g.crear_usuario("profe.prueba", "Profe", "docente", "clave-propia-1")
    assert CD.es_docente(g, "profe.prueba", "clave-propia-1", secretos={}, entorno={})
    M.mantenedor(g.bd).guardar_usuario("jefa", "profesor", "clave-jefa")
    assert CD.es_docente(g, "jefa", "clave-jefa", secretos={}, entorno={})


def test_las_claves_de_usuarios_rol_se_guardan_con_pbkdf2(g):
    man = M.mantenedor(g.bd)
    man.guardar_usuario("otra.jefa", "profesor", "clave-otra")
    assert man.rol_de("otra.jefa", "clave-otra") == "profesor" and man.rol_de("otra.jefa", "mala") is None
    with g.bd._con() as con:
        h = con.execute("SELECT clave_hash FROM usuarios_rol WHERE usuario = ?", ("otra.jefa",)).fetchone()[0]
    assert h.startswith("pbkdf2_sha256$600000$") and "clave-otra" not in h


def test_id_de_equipo_valido_y_planta_desde_dict():
    assert registro.validar_id_equipo("F1") == "F1" and registro.validar_id_equipo("E-1_a.2") == "E-1_a.2"
    for malo in ('x" onmouseover="alert(1)', "a b", "", "x" * 41, "<s>", None, 5):
        with pytest.raises(ValueError):
            registro.validar_id_equipo(malo)
    d = dict(nombre="p", rubro="general", equipos=[dict(tipo=next(iter(registro.TIPOS)), id='x" onmouseover="alert(1)')])
    with pytest.raises(ValueError):
        registro.planta_desde_dict(d)


def test_el_lienzo_escapa_el_id_en_los_atributos():
    texto = (RAIZ / "04 Interfaz Streamlit" / "ui" / "componentes" / "lienzo_planta" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'="\$\{e\.id\}"', texto) and not re.search(r'="\$\{a\.id\}"', texto) and not re.search(r'="\$\{x\.equipo\}"', texto)
    assert 'data-eq="${esc(e.id)}"' in texto and 'data-id="${esc(e.id)}"' in texto


def _zip_con(partes: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in partes.items():
            z.writestr(k, v)
    return b.getvalue()


def test_xlsx_con_bomba_de_compresion_se_rechaza_sin_descomprimir():
    chico = _zip_con({"xl/workbook.xml": "x" * 1000})
    LP.validar_tamano_xlsx(zipfile.ZipFile(io.BytesIO(chico)))
    bomba = _zip_con({"xl/relleno.xml": "0" * (LP.MAX_BYTES_XLSX + 1)})
    assert len(bomba) < 200_000
    with pytest.raises(ValueError, match="50 MB"):
        LP.leer_xlsx(bomba)
    muchas = _zip_con({f"p{i}.xml": "" for i in range(LP.MAX_PARTES_XLSX + 1)})
    with pytest.raises(ValueError, match="partes"):
        LP.leer_xlsx(muchas)


def test_el_token_de_sharepoint_solo_viene_del_entorno(tmp_path, monkeypatch):
    ruta = tmp_path / "cfg.json"
    ruta.write_text('{"sitio": "s,1,2", "token": "token-en-el-archivo"}', encoding="utf-8")
    monkeypatch.delenv("PAT_SP_TOKEN", raising=False)
    assert AL.leer_config(ruta)["token"] == ""
    monkeypatch.setenv("PAT_SP_TOKEN", "desde-el-entorno")
    assert AL.leer_config(ruta)["token"] == "desde-el-entorno"
    ejemplo = json.loads((RAIZ / "02 Motor de calculo Python" / "pat_sim" / "datos" / "config_sharepoint.json").read_text(encoding="utf-8"))
    assert "token" not in ejemplo


def test_configuracion_publicada_con_tope_de_subida_y_sin_detalle_de_errores():
    cfg = (RAIZ / "04 Interfaz Streamlit" / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert re.search(r"^maxUploadSize = 20$", cfg, re.M) and re.search(r'^showErrorDetails = "none"$', cfg, re.M)


def test_numero_finito_y_esc_xml():
    assert FM.numero_finito("3,5") is None and FM.numero_finito("3.5") == 3.5 and FM.numero_finito(float("inf")) is None
    assert FM.numero_finito(None) is None and FM.numero_finito(float("nan")) is None
    assert FM.esc_xml('a&b<c>"d"') == "a&amp;b&lt;c&gt;&quot;d&quot;" and FM.esc_xml(5) == "5"
    assert FM.cifra(1234.56) == "1.234,6" and FM.cifra(1234.56, 2) == "1.234,56" and FM.cifra(3) == "3,0"
    assert MC.disponibilidad is SEL.disponibilidad and MC._num is FM.numero_finito


def test_horas_temporada_y_fijar_alimentacion():
    class Eq:
        def horas(self):
            return 100.0
    class P:
        equipos = {"a": Eq()}; globales = {"horas_temporada": 7}
    assert PL.horas_temporada(P()) == 100.0 and PL.horas_temporada(P(), {"horas": 5}) == 5.0
    P.equipos = {}
    assert PL.horas_temporada(P()) == 7.0
    P.globales = {}
    assert PL.horas_temporada(P()) is None
    from pat_sim.catalogos.biomasa import AlimentacionBiomasa
    a = AlimentacionBiomasa("A1")
    assert isinstance(a, EQ.EquipoTemporada) and a.horas() == float(a.v("dias")) * float(a.v("horas_dia"))
    EQ.fijar_alimentacion(a, 3.0)
    assert a.v("carga_t_h") == 3.0
    class Sin:
        id = "S"; params = {}
    with pytest.raises(ValueError):
        EQ.fijar_alimentacion(Sin(), 1.0)


def test_eleccion_base_funciones_comunes():
    assert EB.posicion({"x": -3, "y": 5}) == (0.0, 5.0) and EB.posicion({"x": -3, "y": 5}, None) == (-3.0, 5.0)
    assert EB.posicion({"x": "a", "y": 1}) is None and EB.posicion(None) is None
    assert EB.calza(100, 110)[0] and not EB.calza(50, 100)[0] and "le falta" in EB.calza(50, 100)[1]
    assert "sobredimensionado" in EB.calza(200, 100)[1] and EB.calza(None, 5)[0] is False
    assert EB.buscar_en_listas([[{"id": "a"}], None, [{"id": "b"}]], "b") == {"id": "b"} and EB.buscar_en_listas([[]], "z") is None
    assert EV.buscar_candidato({"e": [{"id": "q"}]}, "q") == {"id": "q"} and EA.buscar_candidato([{"candidatos": [{"id": "w"}]}], "w") == {"id": "w"}
    assert EV.calza is EB.calza and EA.calza is EB.calza and EV.CALZA == EB.CALZA == 0.20
    assert EB.resultado_evento({"ok": True, "mensaje": "m", "otro": 1}) == dict(ok=True, mensaje="m", recalcular=False)


def test_eleccion_base_generar_y_quitar_con_historial():
    class Pl:
        pass
    r = EB.generar_con_historial(Pl(), None, {}, "x", lambda p: 0, dict(vacio="nada", ok="{n} hechos", igual="igual"))
    assert r == dict(ok=False, cambio=False, n=0, mensaje="nada")
    assert EV.generar_automaticamente(Pl(), None, {})["mensaje"].startswith("No hay candidatos")
    assert EA.generar_automaticamente(Pl(), None, [])["mensaje"] == "No hay equipos auxiliares con candidatos."


def test_plantas_comun_ids_y_combinaciones():
    for mod, n in ((PT, 30), (PAG, 30)):
        c = mod.combinaciones()
        assert len(c) == len(mod.ids_modelos()) * len(mod.ids_tamanos()) and c[0] == mod.id_compuesta(mod.ids_modelos()[0], mod.ids_tamanos()[0])
        assert PC.combinaciones(mod) == c and mod.separar_id(c[-1]) == (mod.ids_modelos()[-1], mod.ids_tamanos()[-1])
    with pytest.raises(KeyError, match="el modelo de planta de agar"):
        PAG.modelo("no existe")
    with pytest.raises(KeyError, match="el tamaño de planta de tomate"):
        PT.tamano("no existe")
    assert PAG.modelo(None)["id"] == PAG.MODELO_BASE and PT.tamano(None)["id"] == PT.TAMANO_BASE
    with pytest.raises(KeyError):
        PC.buscar_por_id({"a": {}}, "a", "b", "algo")


def test_nombrar_si_no_es_base():
    class P:
        nombre = "escenario"
    p = P(); PC.nombrar_si_no_es_base(p, {"nombre": "otra"}, True); assert p.nombre == "escenario"
    PC.nombrar_si_no_es_base(p, {"nombre": "otra"}, False); assert p.nombre == "otra"


def _cargar_servidor_mcp(monkeypatch, bd_ruta):
    """Importa el servidor MCP con un FastMCP falso (el paquete mcp no hace falta) y la base apuntada a bd_ruta."""
    import importlib.util
    import sys
    import types
    class FastMCPFalso:
        def __init__(self, *a, **k):
            pass
        def tool(self):
            return lambda f: f
        def run(self):
            pass
    for nombre in ("mcp", "mcp.server", "mcp.server.fastmcp"):
        monkeypatch.setitem(sys.modules, nombre, types.ModuleType(nombre))
    sys.modules["mcp.server.fastmcp"].FastMCP = FastMCPFalso
    monkeypatch.setenv("PAT_SIM_DB", str(bd_ruta))
    spec = importlib.util.spec_from_file_location("servidor_mcp_prueba", RAIZ / "09 Servidor MCP" / "servidor_mcp_pat.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_servidor_mcp_tope_de_plantas_y_listar_desafios_no_escribe(tmp_path, monkeypatch):
    import shutil
    bd = tmp_path / "t.db"
    shutil.copyfile(RAIZ / "03 Base de datos" / "simulador_pat.db", bd)
    S = _cargar_servidor_mcp(monkeypatch, bd)
    S._PLANTAS.clear()
    ids = [S._registrar(object()) for _ in range(S.MAX_PLANTAS + 5)]
    assert len(S._PLANTAS) == S.MAX_PLANTAS == 50 and ids[0] not in S._PLANTAS and ids[-1] in S._PLANTAS
    antes = bd.read_bytes()
    S.listar_desafios()
    S.listar_desafios(True)
    assert bd.read_bytes() == antes


def test_clave_antigua_de_curso_se_migra_a_pbkdf2_al_ingresar(tmp_path):
    from pat_sim.motor import curso as CU
    bd = BaseDatos(tmp_path / "c.db")
    c = CU.configurar(bd, "Curso migrado", "tomate", "clave-curso-1")
    assert c["clave_hash"].startswith("pbkdf2_sha256$600000$")
    bd.actualizar_curso(c["id"], clave_hash=CU.hash_clave_antiguo("clave-curso-1"))
    antiguo = bd.obtener_curso(c["id"])
    assert antiguo["clave_hash"].startswith("sha256$")
    with pytest.raises(PermissionError):
        CU.tabla_profesor(bd, antiguo, "mala")
    assert bd.obtener_curso(c["id"])["clave_hash"].startswith("sha256$")
    CU.tabla_profesor(bd, antiguo, "clave-curso-1")
    nuevo = bd.obtener_curso(c["id"])["clave_hash"]
    assert nuevo.startswith("pbkdf2_sha256$600000$") and CU.verificar_clave("clave-curso-1", nuevo)


def test_mantenedor_con_nube_manda_el_rol_de_la_cuenta_y_sin_secreto_queda_cerrado(monkeypatch):
    import sys
    ui = str(RAIZ / "04 Interfaz Streamlit")
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from ui import p_mantenedor as PM, nube_ui as NU

    class Sesion:
        def __init__(self, rol):
            self.rol = rol
        def es_docente(self):
            return self.rol == "docente"
    monkeypatch.setattr(NU, "sesion", lambda: Sesion("estudiante"))
    assert PM._acceso() is False
    monkeypatch.setattr(NU, "sesion", lambda: Sesion("docente"))
    assert PM._acceso() is True
    monkeypatch.setattr(NU, "sesion", lambda: None)
    monkeypatch.delenv(CD.NOMBRE_SECRETO, raising=False)
    monkeypatch.delenv(CD.NOMBRE_SECRETO_ANTIGUO, raising=False)
    assert PM._acceso() is False


def test_html_de_la_interfaz_escapa_variables_y_enlaces():
    ui = RAIZ / "04 Interfaz Streamlit" / "ui"
    operacion = (ui / "p_operacion.py").read_text(encoding="utf-8")
    assert "html.escape(str(v.nombre))" in operacion and "html.escape(str(v.unidad))" in operacion
    comun = (ui / "eleccion_comun.py").read_text(encoding="utf-8")
    assert 'startswith(("https://", "http://"))' in comun
