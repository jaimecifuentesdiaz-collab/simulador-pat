# Título: Topes de guardado y de búsquedas en internet, y unificación de funciones repetidas
"""Topes de guardado en la nube (tamaño, proyectos y versiones), tope de búsquedas en internet por sesión y las funciones que se
unificaron (separar_id de plantas, parámetros de operación, horas de la temporada, elección de equipos, claves)."""
import json, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nube_falsa import ServidorFalso
from pat_sim.datos import nube as N, precios_web as PW, genericos as GE, clave_docente as CD
from pat_sim.escenarios import agrozzi

SECRETOS = dict(SUPABASE_URL="https://falso.supabase.co", SUPABASE_KEY="sb_publishable_falsa", SUPABASE_DOMINIO="pat-sim.cl")
CLAVE = "Clave-de-prueba-123"


class _Resp:
    def __init__(self, datos):
        self.datos = datos.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.datos


@pytest.fixture()
def almacen(monkeypatch):
    s = ServidorFalso()
    monkeypatch.setattr(N, "FABRICA", lambda url, key: s.cliente(url, key))
    for k in ("SUPABASE_URL", "SUPABASE_KEY", "SUPABASE_DOMINIO"):
        monkeypatch.delenv(k, raising=False)
    s.crear_cuenta("usuario01@pat-sim.cl", CLAVE, "estudiante", "Ana Pérez")
    return s, N.SesionNube.ingresar("usuario01", CLAVE, secretos=SECRETOS).almacen()


def _estado(relleno=""):
    return dict(persona_nombre="Ana Pérez", cop=2.0, relleno=relleno)


def test_un_guardado_de_mas_de_5_mb_se_rechaza_sin_enviarlo(almacen):
    servidor, a = almacen
    with pytest.raises(N.TopeGuardado) as e:
        a.guardar_proyecto_usuario(agrozzi.crear(), nombre="Enorme", estado=_estado("x" * 5_300_000))
    assert "5 MB" in str(e.value) and not servidor.proyectos


def test_la_cuenta_no_pasa_de_30_proyectos(almacen):
    _servidor, a = almacen
    pl = agrozzi.crear()
    for i in range(30):
        a.guardar_proyecto_usuario(pl, nombre=f"Proyecto {i}", estado=_estado())
    with pytest.raises(N.TopeGuardado) as e:
        a.guardar_proyecto_usuario(pl, nombre="Proyecto 31", estado=_estado())
    assert "30 proyectos" in str(e.value)


def test_un_proyecto_no_pasa_de_100_versiones(almacen):
    _servidor, a = almacen
    pl = agrozzi.crear()
    g = a.guardar_proyecto_usuario(pl, nombre="Con muchas versiones", estado=_estado())
    for _ in range(99):
        g = a.guardar_proyecto_usuario(pl, estado=_estado(), proyecto_id=g["id"])
    assert g["version"] == 100
    with pytest.raises(N.TopeGuardado) as e:
        a.guardar_proyecto_usuario(pl, estado=_estado(), proyecto_id=g["id"])
    assert "100 versiones" in str(e.value)


def test_el_sql_tiene_los_mismos_topes_que_el_cliente():
    sql = (Path(__file__).resolve().parents[2] / "03 Base de datos" / "supabase" / "02_funciones.sql").read_text(encoding="utf-8")
    assert sql.count("> 5242880") == 2 and N.TOPE_GUARDADO_BYTES == 5242880
    assert "> 20971520" in sql and ">= 30" in sql and "version >= 100" in sql and "15728640" not in sql


@pytest.fixture()
def sesion(monkeypatch):
    estado = {}
    monkeypatch.setattr(PW, "_estado_sesion", lambda: estado)
    return estado


def _abrir_falso(llamadas):
    def abrir(req, timeout=None):
        llamadas.append(req)
        return _Resp(json.dumps({"results": []}))
    return abrir


def test_la_busqueda_21_de_la_sesion_no_sale_a_internet(sesion):
    llamadas = []
    for _ in range(PW.MAX_BUSQUEDAS_SESION):
        PW.buscar_tavily("bomba", "k", _abrir=_abrir_falso(llamadas))
    assert len(llamadas) == 20 and PW.busquedas_usadas() == 20
    with pytest.raises(PW.TopeBusquedas) as e:
        PW.buscar_tavily("bomba", "k", _abrir=_abrir_falso(llamadas))
    assert len(llamadas) == 20 and PW.busquedas_usadas() == 20
    assert "20 búsquedas" in str(e.value) and "Tavily" not in str(e.value) and "sesión" in str(e.value)


def test_cada_sesion_cuenta_sus_busquedas(monkeypatch):
    a, b = {}, {}
    actual = [a]
    monkeypatch.setattr(PW, "_estado_sesion", lambda: actual[0])
    for _ in range(20):
        PW.contar_busqueda()
    actual[0] = b
    assert PW.contar_busqueda() == 1 and PW.busquedas_usadas() == 1


def test_fuera_de_la_aplicacion_no_hay_tope():
    llamadas = []
    for _ in range(25):
        PW.buscar_tavily("bomba", "k", _abrir=_abrir_falso(llamadas))
    assert len(llamadas) == 25 and PW.busquedas_usadas() == 0


def test_con_el_tope_el_precio_y_las_fichas_usan_el_respaldo_con_aviso(sesion):
    from pat_sim.motor import fichas as FI
    sesion[PW.CLAVE_BUSQUEDAS] = PW.MAX_BUSQUEDAS_SESION
    llamadas = []
    r = PW.obtener_precio("bomba", "bomba precio", "kW", 5.0, 990.0, 1050.0, clave="k", buscar=True, _abrir=_abrir_falso(llamadas),
                          respaldo=lambda: dict(precio_usd=1000.0, nota=""))
    assert not llamadas and r["origen"] == "bibliografía" and "20 búsquedas" in r["nota"]
    f = FI.buscar_fichas("pelletizadora", 5, "t/h", "k", _abrir=_abrir_falso(llamadas))
    assert not llamadas and f["fichas"] == [] and "20 búsquedas" in f["avisos"][0] and "catálogo" in f["avisos"][0]


def test_separar_id_comun_de_tomate_y_agar():
    from pat_sim.catalogos import plantas_tomate as T, plantas_agar as A
    assert T.separar_id(None) == ("agrozzi", "mediana") and T.separar_id("agrozzi|chica") == ("agrozzi", "chica")
    assert T.separar_id("agrozzi", "grande") == ("agrozzi", "grande")
    vieja = next(iter(T.legadas()))
    assert T.separar_id(vieja) == T.legadas()[vieja] and T.separar_id(vieja, "grande")[1] == "grande"
    with pytest.raises(KeyError, match="No existe el tipo de planta de tomate"):
        T.separar_id("no_existe")
    assert A.separar_id(None) == ("base", "mediana") and A.separar_id("base|chica") == ("base", "chica")
    with pytest.raises(KeyError):
        A.separar_id("no_existe")
    assert A.es_variante("base") and not A.es_variante("no_existe")


def test_params_temporada_en_las_tres_alimentaciones():
    from pat_sim.motor.equipos import params_temporada
    dias, horas = params_temporada(330, "justificación")
    assert (dias.clave, dias.valor, dias.minimo, dias.maximo, dias.justificacion) == ("dias", 330, 1, 366, "justificación")
    assert (horas.clave, horas.valor, horas.minimo, horas.maximo) == ("horas_dia", 24, 1, 24)
    from pat_sim.catalogos import agar, biomasa, iso_generico
    for mod, clase, d in ((agar, "RecepcionAlga", 330), (biomasa, "AlimentacionBiomasa", 330), (iso_generico, "AlimentacionGenerica", 300)):
        c = {p.clave: p for p in getattr(mod, clase).params_base}
        assert (c["dias"].valor, c["dias"].minimo, c["dias"].maximo, c["horas_dia"].valor) == (d, 1, 366, 24)


def test_horas_de_resumen_son_las_de_la_planta():
    from pat_sim.motor import resumen as RES, planta as PL
    pl = agrozzi.crear()
    assert RES._horas is PL.horas_temporada and RES._horas(pl) == PL.horas_temporada(pl) and RES._horas(pl) > 0


def test_formatos_de_agar_y_diagrama_son_los_de_formato():
    from pat_sim.motor import formato as F, diagrama as DG
    from pat_sim.catalogos import agar, plantas_agar
    assert agar._f is F.cifra and DG._fmt is F.cifra and plantas_agar._num is F.escribir
    assert agar._f(12345.678) == "12.345,7" and plantas_agar._num(0.035 * 100, 1) == "3,5"


def test_evento_elegir_comun():
    from pat_sim.motor import eleccion_base as EB
    c = dict(id="c1", equipo="E1")
    d = dict(candidato="c1")
    directo = lambda x: dict(ok=True, directo=x["id"])
    destino = lambda x, dest: dict(ok=True, destino=dest)
    assert EB.evento_elegir(d, None, "equipo", lambda x: "otro", destino, directo)["mensaje"].startswith("El candidato ya no está")
    assert EB.evento_elegir(dict(objetivo="E2"), c, "equipo", lambda x: "es para otra", destino, directo)["mensaje"] == "es para otra"
    assert EB.evento_elegir(dict(destino="E3"), c, "equipo", lambda x: "", destino, directo) == dict(ok=True, destino="E3")
    assert EB.evento_elegir(dict(destino="E1"), c, "equipo", lambda x: "", destino, directo) == dict(ok=True, directo="c1")
    r = EB.aplicado_en_destino(dict(ok=True, mensaje="Listo."), "falta 10 %", "E3", "la carga")
    assert r == dict(ok=True, mensaje="Listo. No calza: falta 10 %; la advertencia lo marca si no alcanza la carga.", recalcular=False, id="E3")
    assert EB.aplicado_en_destino(dict(ok=True, mensaje="Listo."), "", "E3", "la carga")["mensaje"] == "Listo."


def test_las_claves_comparten_la_misma_derivacion():
    from pat_sim.motor import curso as CU
    assert CD.ITERACIONES is GE.ITERACIONES and not hasattr(CU, "ITERACIONES_CLAVE")
    h = CD.hash_clave_docente("clave-uno", "ab" * 16)
    assert h == GE.hash_clave("clave-uno", "ab" * 16) and CD.verificar_clave_docente("clave-uno", h)
    assert not CD.verificar_clave_docente("otra", h)
    assert CU.hash_clave("clave-uno", "cd" * 16) == GE.hash_clave("clave-uno", "cd" * 16) and CU.verificar_clave("clave-uno", CU.hash_clave("clave-uno"))
    with pytest.raises(ValueError):
        CD.hash_clave_docente("", None)
    with pytest.raises(ValueError):
        CD.hash_clave_docente("x", None, 0)


def _punto_de_entrada(tmp_path, raiz_del_repo: bool):
    """Árbol de prueba con streamlit_app.py y una interfaz falsa que deja una marca; devuelve (streamlit_app.py, marca)."""
    origen = Path(__file__).resolve().parents[2] / "08 Publicacion GitHub" / "raiz" / "streamlit_app.py"
    base = tmp_path / "repo"
    interfaz = base / "04 Interfaz Streamlit"
    interfaz.mkdir(parents=True)
    marca = tmp_path / "marca.txt"
    (interfaz / "app.py").write_text(f"open({str(marca)!r}, 'w').write('abierta')\n", encoding="utf-8")
    sitio = base if raiz_del_repo else base / "08 Publicacion GitHub" / "raiz"
    sitio.mkdir(parents=True, exist_ok=True)
    (sitio / "streamlit_app.py").write_text(origen.read_text(encoding="utf-8"), encoding="utf-8")
    return sitio / "streamlit_app.py", marca


@pytest.mark.parametrize("raiz_del_repo", [True, False])
def test_streamlit_app_encuentra_la_interfaz_en_el_repositorio_y_en_el_arbol_de_trabajo(tmp_path, monkeypatch, raiz_del_repo):
    import runpy
    punto, marca = _punto_de_entrada(tmp_path, raiz_del_repo)
    monkeypatch.chdir(tmp_path / "repo" if raiz_del_repo else tmp_path)
    runpy.run_path(str(punto), run_name="__main__")
    assert marca.read_text() == "abierta"


def test_streamlit_app_sin_interfaz_avisa_que_carpeta_falta(tmp_path, monkeypatch):
    import runpy
    punto, _marca = _punto_de_entrada(tmp_path, True)
    (tmp_path / "repo" / "04 Interfaz Streamlit" / "app.py").unlink()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="04 Interfaz Streamlit"):
        runpy.run_path(str(punto), run_name="__main__")
