# Título: Pruebas de la lectura de catálogos con respaldo (Supabase, espejo SQLite y código)
"""Pruebas de pat_sim/datos/catalogos.py sin red: un servidor falso de Supabase con catalogo_version y tablas cat_ (paginación con
range, caída de la red a mitad y tablas inexistentes), el cliente de nube_falsa.py sin tablas de catálogo y un espejo SQLite en
tmp_path. Cubre cada camino del respaldo, la versión fija por sesión, el refresco, las columnas faltantes, el espejo vacío, la
tabla inexistente y el informe de origen por tabla.
"""
from __future__ import annotations

import ast
import copy
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from nube_falsa import APIErrorFalso, ServidorFalso
from pat_sim.datos import catalogos as CAT
from pat_sim.datos import catalogos_carga as CC
from pat_sim.datos import catalogos_esquema as E

SENAL = "cat_isa_senal"
DN = "cat_diametro_nominal"
PISTA = "cat_isa_pista"
GLOBAL = "cat_parametro_global"
RAIZ = Path(__file__).resolve().parents[2]


class ServidorCatalogos:
    """Supabase falso con catalogo_version y tablas cat_; caer_en cuenta los pedidos después de los cuales se corta la red."""

    def __init__(self, tablas: dict):
        """tablas: {tabla: (versión, filas)}."""
        self.datos = {t: [dict(f) for f in filas] for t, (_v, filas) in tablas.items()}
        self.versiones = {t: v for t, (v, _f) in tablas.items()}
        self.llamadas: list[tuple] = []
        self.caer_en: int | None = None

    def cliente(self) -> "ClienteCatalogos":
        """Cliente que consulta este servidor."""
        return ClienteCatalogos(self)

    def publicar(self, tabla: str, filas: list[dict]) -> None:
        """Cambio del docente: reemplaza las filas y sube la versión en 1."""
        self.datos[tabla] = [dict(f) for f in filas]
        self.versiones[tabla] = self.versiones.get(tabla, 0) + 1

    def bajadas(self, tabla: str) -> int:
        """Cuántos pedidos de filas recibió una tabla."""
        return sum(1 for t, *_r in self.llamadas if t == tabla)


class _Consulta:
    """Consulta encadenada como la de supabase-py: select, order, range y execute."""

    def __init__(self, servidor: ServidorCatalogos, tabla: str):
        """Consulta sobre una tabla del servidor."""
        self.s, self.tabla, self.orden, self.desde, self.hasta = servidor, tabla, [], 0, None

    def select(self, columnas: str = "*") -> "_Consulta":
        """Columnas pedidas (el falso devuelve todas)."""
        return self

    def order(self, columna: str, desc: bool = False) -> "_Consulta":
        """Orden por una columna."""
        self.orden.append(columna)
        return self

    def range(self, desde: int, hasta: int) -> "_Consulta":
        """Tramo de filas, con los dos extremos incluidos."""
        self.desde, self.hasta = desde, hasta
        return self

    def _filas(self) -> list[dict]:
        """Filas de la tabla pedida; error 42P01 si no existe."""
        s = self.s
        if self.tabla == E.TABLA_VERSION:
            return [dict(catalogo=t, version=v, filas=len(s.datos.get(t, [])), huella="") for t, v in s.versiones.items()]
        if self.tabla not in s.datos:
            raise APIErrorFalso("42P01", f"relation public.{self.tabla} does not exist")
        return sorted(s.datos[self.tabla], key=lambda f: tuple(f[c] for c in self.orden))

    def execute(self) -> SimpleNamespace:
        """Respuesta con data; ConnectionError si la red ya se cortó."""
        s = self.s
        s.llamadas.append((self.tabla, self.desde, self.hasta))
        if s.caer_en is not None and len(s.llamadas) > s.caer_en:
            raise ConnectionError("sin red")
        filas = self._filas()
        if self.hasta is not None:
            filas = filas[self.desde:self.hasta + 1]
        return SimpleNamespace(data=copy.deepcopy(filas))


class ClienteCatalogos:
    """Cliente falso: solo table()."""

    def __init__(self, servidor: ServidorCatalogos):
        """Cliente atado a un servidor."""
        self.servidor = servidor

    def table(self, nombre: str) -> _Consulta:
        """Consulta sobre una tabla."""
        return _Consulta(self.servidor, nombre)


def _como_nube(tabla: str, filas: list[dict]) -> list[dict]:
    """Filas como las entrega PostgREST: con las columnas de registro y los reales enteros sin decimales."""
    reales = {c.nombre for c in E.columnas(tabla) if c.tipo == "real"}
    salida = []
    for f in filas:
        g = {k: (int(v) if k in reales and isinstance(v, float) and v.is_integer() else v) for k, v in f.items()}
        salida.append(dict(g, actualizado="2026-11-27T12:00:00+00:00", actualizado_por=None))
    return salida


def _servidor(*tablas_: str, version: int = 1) -> ServidorCatalogos:
    """Servidor con las tablas pedidas, cargadas desde el código con la misma versión."""
    return ServidorCatalogos({t: (version, _como_nube(t, CC.filas(t))) for t in tablas_})


def _firmas(filas) -> list:
    """Firmas ordenadas de las filas, para comparar valor y tipo de Python."""
    return sorted(CC.firma(f) for f in filas)


@pytest.fixture()
def limpio(monkeypatch):
    """Caché vacía, sin sesión activa y sin origen forzado por el entorno."""
    monkeypatch.delenv(CAT.VARIABLE_ORIGEN, raising=False)
    CAT.invalidar()
    CAT.activar(None)
    return CAT


def test_tablas_son_las_de_la_especificacion(limpio):
    """tablas() entrega las 34 tablas de datos, con cat_simbolo y sin catalogo_version."""
    assert len(CAT.tablas()) == 34
    assert "cat_simbolo" in CAT.tablas() and SENAL in CAT.tablas()
    assert E.TABLA_VERSION not in CAT.tablas()


@pytest.mark.parametrize("texto, esperado", [("nube", "nube"), ("Espejo", "local"), (" CODIGO ", "codigo"), ("supabase", "nube"),
                                             ("sqlite", "local"), ("otro", None), (None, None)])
def test_normalizar_origen(limpio, texto, esperado):
    """Los orígenes y sus alias se leen sin importar mayúsculas ni espacios; lo demás da None."""
    assert CAT.normalizar_origen(texto) == esperado


@pytest.mark.parametrize("entorno, esperado", [({}, None), ({"PAT_SIM_CATALOGOS": "local"}, "local"),
                                               ({"PAT_SIM_CATALOGOS": "codigo"}, "codigo"), ({"PAT_SIM_CATALOGOS": "x"}, None)])
def test_origen_forzado_por_entorno(limpio, entorno, esperado):
    """PAT_SIM_CATALOGOS fija el origen; un valor inválido no fija nada."""
    assert CAT.origen_forzado(entorno) == esperado


def test_origen_forzado_lee_el_entorno_del_proceso(limpio, monkeypatch):
    """Sin argumento, origen_forzado lee os.environ."""
    assert CAT.origen_forzado() is None
    monkeypatch.setenv(CAT.VARIABLE_ORIGEN, "nube")
    assert CAT.origen_forzado() == "nube"


def test_versiones_nube_solo_catalogos_conocidos(limpio):
    """versiones_nube lee catalogo_version en una consulta e ignora las filas de tablas que no son catálogos."""
    s = _servidor(SENAL, DN)
    s.versiones["cat_otra"] = 9
    s.versiones[DN] = 4
    assert CAT.versiones_nube(s.cliente()) == {SENAL: 1, DN: 4}
    assert s.llamadas == [(E.TABLA_VERSION, 0, None)]


def test_versiones_nube_sin_cliente_o_sin_red(limpio):
    """Sin cliente, sin red o sin la tabla catalogo_version, versiones_nube lanza ErrorCatalogo e indica si fue la red."""
    with pytest.raises(CAT.ErrorCatalogo):
        CAT.versiones_nube(None)
    s = _servidor(SENAL)
    s.caer_en = 0
    with pytest.raises(CAT.ErrorCatalogo) as e:
        CAT.versiones_nube(s.cliente())
    assert e.value.red
    falso = ServidorFalso()
    falso.crear_cuenta("docente01@pat-sim.cl", "Clave-123", "docente")
    cliente = falso.cliente()
    cliente.auth.sign_in_with_password({"email": "docente01@pat-sim.cl", "password": "Clave-123"})
    with pytest.raises(CAT.ErrorCatalogo) as e:
        CAT.versiones_nube(cliente)
    assert not e.value.red and "does not exist" in str(e.value)


@pytest.mark.parametrize("nube, local, esperado", [({SENAL: 2}, {SENAL: 1}, [SENAL]), ({SENAL: 2}, {SENAL: 2}, []),
                                                    ({SENAL: 0}, {}, []), ({SENAL: 1, DN: 3}, {DN: 1}, [DN, SENAL])])
def test_desactualizadas(limpio, nube, local, esperado):
    """Se bajan solo las tablas con versión de la nube mayor que la local, en el orden de la especificación."""
    assert CAT.desactualizadas(nube, local) == [t for t in CAT.tablas() if t in esperado]


@pytest.mark.parametrize("tramo, pedidos", [(5, 4), (19, 2), (500, 1)])
def test_bajar_por_tramos(limpio, tramo, pedidos):
    """bajar pide las filas por tramos ordenados por la clave primaria hasta un tramo incompleto."""
    s = _servidor(DN)
    filas = CAT.bajar(s.cliente(), DN, tramo)
    assert [f["dn_mm"] for f in filas] == sorted(f["dn_mm"] for f in CC.filas(DN))
    assert s.bajadas(DN) == pedidos


def test_bajar_errores(limpio):
    """Tramo inválido y tabla desconocida dan ValueError; la red cortada da ErrorCatalogo con red."""
    s = _servidor(DN)
    with pytest.raises(ValueError):
        CAT.bajar(s.cliente(), DN, 0)
    with pytest.raises(ValueError):
        CAT.bajar(s.cliente(), "cat_nada")
    s.caer_en = 1
    with pytest.raises(CAT.ErrorCatalogo) as e:
        CAT.bajar(s.cliente(), DN, 5)
    assert e.value.red


def test_validar_filas_buenas_y_columnas_de_registro(limpio):
    """Las filas del código y las de la nube (con columnas de registro y reales sin decimales) pasan la validación."""
    assert CAT.validar(SENAL, CC.filas(SENAL)) == []
    assert CAT.validar(GLOBAL, _como_nube(GLOBAL, CC.filas(GLOBAL))) == []
    assert CAT.validar(SENAL, []) == []


def test_validar_detecta_errores_de_forma(limpio):
    """Columna faltante, tipo incorrecto, clave repetida y tipo_valor incoherente quedan como errores con su detalle."""
    filas = CC.filas(SENAL)
    sin_marca = [{k: v for k, v in f.items() if k != "marca"} for f in filas]
    assert "faltan las columnas marca" in CAT.validar(SENAL, sin_marca)[0]
    malo = [dict(filas[0], nombre=3)] + filas[1:]
    assert "fila 1" in CAT.validar(SENAL, malo)[0]
    assert "clave repetida" in CAT.validar(SENAL, filas + filas[:1])[-1]
    g = CC.filas(GLOBAL)
    assert CAT.validar(GLOBAL, [dict(g[0], tipo_valor="float", valor_num=None)] + g[1:])
    with pytest.raises(ValueError):
        CAT.validar("cat_nada", filas)


def test_versiones_locales(limpio, tmp_path):
    """Sin archivo o sin cat_version_local no hay versiones; después de escribir el espejo queda la versión de la nube."""
    ruta = tmp_path / "espejo.db"
    assert CAT.versiones_locales(str(ruta)) == {}
    assert not ruta.exists()
    sqlite3.connect(str(ruta)).close()
    assert CAT.versiones_locales(str(ruta)) == {}
    CAT.escribir_espejo(str(ruta), SENAL, CC.filas(SENAL), 7)
    assert CAT.versiones_locales(str(ruta)) == {SENAL: 7}


def test_espejo_ida_y_vuelta(limpio, tmp_path):
    """escribir_espejo y leer_espejo devuelven las mismas filas con sus tipos; una segunda escritura reemplaza la tabla."""
    ruta = str(tmp_path / "espejo.db")
    assert CAT.leer_espejo(ruta, GLOBAL) == []
    filas = CC.filas(GLOBAL)
    assert CAT.escribir_espejo(ruta, GLOBAL, filas, 2) is None
    assert _firmas(CAT.leer_espejo(ruta, GLOBAL)) == _firmas(filas)
    CAT.escribir_espejo(ruta, GLOBAL, filas[:3], 3)
    assert len(CAT.leer_espejo(ruta, GLOBAL)) == 3
    with sqlite3.connect(ruta) as con:
        fila = con.execute("select version, filas, huella, origen from cat_version_local where catalogo = ?", (GLOBAL,)).fetchone()
    assert fila == (3, 3, CC.huella(filas[:3]), "nube")


def test_espejo_con_columnas_distintas_da_error(limpio, tmp_path):
    """Un espejo con otra forma de tabla da ErrorCatalogo, no una excepción de SQLite."""
    ruta = str(tmp_path / "espejo.db")
    with sqlite3.connect(ruta) as con:
        con.execute(f"create table {SENAL} (codigo text)")
    with pytest.raises(CAT.ErrorCatalogo):
        CAT.leer_espejo(ruta, SENAL)
    with pytest.raises(ValueError):
        CAT.leer_espejo(ruta, "cat_nada")


def test_espejo_respalda_ediciones_locales(limpio, tmp_path):
    """Con cambios locales marcados, la nube reemplaza la tabla después de guardar las filas locales en un CSV (decisión D2)."""
    ruta = str(tmp_path / "espejo.db")
    filas = CC.filas(SENAL)
    CAT.escribir_espejo(ruta, SENAL, filas, 1)
    with sqlite3.connect(ruta) as con:
        con.execute("update cat_version_local set cambios_locales = 1 where catalogo = ?", (SENAL,))
    csv_ = CAT.escribir_espejo(ruta, SENAL, filas[:2], 2)
    assert csv_ is not None and csv_.parent == tmp_path / CAT.CARPETA_RESPALDO
    assert len(csv_.read_text(encoding="utf-8-sig").strip().splitlines()) == len(filas) + 1
    with sqlite3.connect(ruta) as con:
        assert con.execute("select cambios_locales from cat_version_local").fetchone() == (0,)


def test_leer_desde_la_nube_y_reescribe_el_espejo(limpio, tmp_path):
    """Con cliente, leer baja la tabla, la normaliza (reales como float), la deja en el espejo y en la caché."""
    ruta = str(tmp_path / "espejo.db")
    s = _servidor(GLOBAL, version=3)
    lectura = CAT.leer(GLOBAL, cliente=s.cliente(), bd=ruta)
    assert (lectura.origen, lectura.version, lectura.aviso) == ("nube", 3, "")
    assert _firmas(lectura.filas) == _firmas(CC.filas(GLOBAL))
    assert CAT.versiones_locales(ruta) == {GLOBAL: 3}
    assert CAT.estado()[GLOBAL]["origen"] == "nube"


def test_leer_sin_cliente_usa_el_espejo(limpio, tmp_path):
    """Sin cliente, leer usa el espejo con su versión local."""
    ruta = str(tmp_path / "espejo.db")
    CAT.escribir_espejo(ruta, SENAL, CC.filas(SENAL), 5)
    lectura = CAT.leer(SENAL, bd=ruta)
    assert (lectura.origen, lectura.version, len(lectura.filas)) == ("local", 5, 7)
    assert CAT.leer(SENAL, bd=ruta, origen="espejo").origen == "local"


def test_leer_espejo_vacio_usa_el_codigo(limpio, tmp_path):
    """Con el espejo vacío (sin archivo o sin la tabla), leer cae a los valores del programa y lo avisa."""
    lectura = CAT.leer(SENAL, bd=str(tmp_path / "no_existe.db"))
    assert (lectura.origen, lectura.version) == ("codigo", None)
    assert "la copia local no tiene filas" in lectura.aviso
    ruta = str(tmp_path / "espejo.db")
    CAT.escribir_espejo(ruta, DN, CC.filas(DN), 1)
    assert CAT.leer(SENAL, bd=ruta).origen == "codigo"


def test_columnas_faltantes_en_la_nube_cae_al_siguiente_origen(limpio, tmp_path):
    """Una tabla de la nube sin una columna cae al espejo, o al código si el espejo está vacío, con el aviso de la columna."""
    ruta = str(tmp_path / "espejo.db")
    s = _servidor(SENAL, version=2)
    s.datos[SENAL] = [{k: v for k, v in f.items() if k != "marca"} for f in s.datos[SENAL]]
    lectura = CAT.leer(SENAL, cliente=s.cliente(), bd=ruta)
    assert lectura.origen == "codigo" and "faltan las columnas marca" in lectura.aviso
    CAT.escribir_espejo(ruta, SENAL, CC.filas(SENAL), 1)
    lectura = CAT.leer(SENAL, cliente=s.cliente(), bd=ruta)
    assert (lectura.origen, lectura.version) == ("local", 1)
    assert CAT.versiones_locales(ruta) == {SENAL: 1}


def test_tabla_inexistente(limpio, tmp_path):
    """Una tabla que no es catálogo da ValueError; una tabla que falta en Supabase cae al espejo o al código con aviso."""
    with pytest.raises(ValueError):
        CAT.leer("cat_nada")
    s = _servidor(SENAL)
    s.versiones[DN] = 2
    lectura = CAT.leer(DN, cliente=s.cliente(), bd=str(tmp_path / "e.db"))
    assert lectura.origen == "codigo" and "does not exist" in lectura.aviso
    with pytest.raises(ValueError):
        CAT.leer(SENAL, origen="ftp")


def test_tabla_vacia_en_la_nube_no_reemplaza_al_espejo(limpio, tmp_path):
    """Una tabla con 0 filas o versión 0 en la nube se trata como sin datos y no toca el espejo."""
    ruta = str(tmp_path / "espejo.db")
    CAT.escribir_espejo(ruta, SENAL, CC.filas(SENAL), 1)
    s = ServidorCatalogos({SENAL: (4, [])})
    assert CAT.leer(SENAL, cliente=s.cliente(), bd=ruta).origen == "local"
    s = ServidorCatalogos({SENAL: (0, _como_nube(SENAL, CC.filas(SENAL)))})
    assert CAT.leer(SENAL, cliente=s.cliente(), bd=ruta).origen == "local"
    assert CAT.versiones_locales(ruta) == {SENAL: 1}


def test_origen_forzado_salta_la_nube(limpio, tmp_path, monkeypatch):
    """origen=codigo no consulta la nube; PAT_SIM_CATALOGOS=local tampoco; origen=nube sin cliente cae con aviso."""
    s = _servidor(SENAL)
    assert CAT.leer(SENAL, cliente=s.cliente(), bd=str(tmp_path / "e.db"), origen="codigo").origen == "codigo"
    monkeypatch.setenv(CAT.VARIABLE_ORIGEN, "local")
    assert CAT.leer(SENAL, cliente=s.cliente(), bd=str(tmp_path / "e.db")).origen == "codigo"
    assert s.llamadas == []
    monkeypatch.delenv(CAT.VARIABLE_ORIGEN)
    assert "No hay conexión a Supabase" in CAT.leer(SENAL, origen="nube", bd=str(tmp_path / "e.db")).aviso


def test_sincronizar_baja_solo_lo_que_cambio(limpio, tmp_path):
    """sincronizar consulta las versiones una vez, baja solo las tablas nuevas y deja las demás desde el espejo o el código."""
    ruta = str(tmp_path / "espejo.db")
    CAT.escribir_espejo(ruta, DN, CC.filas(DN), 1)
    s = _servidor(SENAL, DN, version=1)
    r = CAT.sincronizar(s.cliente(), ruta, [SENAL, DN, PISTA])
    assert {t: l.origen for t, l in r.items()} == {SENAL: "nube", DN: "local", PISTA: "codigo"}
    assert s.bajadas(E.TABLA_VERSION) == 1 and s.bajadas(SENAL) == 1 and s.bajadas(DN) == 0
    assert CAT.versiones_de(r) == {SENAL: 1, DN: 1, PISTA: 0}


def test_sincronizar_con_la_nube_caida_a_mitad(limpio, tmp_path):
    """Si la red se corta después de la primera tabla, las demás salen del espejo o del código sin más pedidos a la nube."""
    ruta = str(tmp_path / "espejo.db")
    CAT.escribir_espejo(ruta, PISTA, CC.filas(PISTA), 1)
    s = _servidor(SENAL, DN, PISTA, version=2)
    s.caer_en = 2
    r = CAT.sincronizar(s.cliente(), ruta, [SENAL, DN, PISTA])
    assert {t: l.origen for t, l in r.items()} == {SENAL: "nube", DN: "codigo", PISTA: "local"}
    assert "dejó de responder" in r[PISTA].aviso and "dejó de responder" not in r[SENAL].aviso
    assert len(s.llamadas) == 3


def test_sincronizar_sin_versiones_de_la_nube(limpio, tmp_path):
    """Si catalogo_version no responde, todo sale del espejo o del código con el aviso; sin cliente, sin aviso de la nube."""
    ruta = str(tmp_path / "espejo.db")
    s = _servidor(SENAL)
    s.caer_en = 0
    r = CAT.sincronizar(s.cliente(), ruta, [SENAL, DN])
    assert all(l.origen == "codigo" and "versiones de los catálogos" in l.aviso for l in r.values())
    r = CAT.sincronizar(None, ruta, [SENAL])
    assert "Supabase" not in r[SENAL].aviso
    with pytest.raises(ValueError):
        CAT.sincronizar(None, ruta, ["cat_nada"])


def _codigos(filas) -> tuple:
    """Adaptador de prueba: los códigos de las señales ISA."""
    return tuple(sorted(f["codigo"] for f in filas))


def _respaldo() -> str:
    """Respaldo de prueba: lo que el motor tiene escrito en el código."""
    return "constante del código"


def test_version_fija_por_sesion_y_refresco(limpio, tmp_path):
    """Una sesión sigue con la versión con que partió aunque otra sesión baje una nueva; al refrescar pasa a la nueva."""
    ruta = str(tmp_path / "espejo.db")
    s = _servidor(SENAL, version=1)
    sesion_a: dict = {}
    CAT.fijar_sesion(sesion_a, CAT.versiones_de(CAT.sincronizar(s.cliente(), ruta, [SENAL])))
    antes = CAT.catalogo(SENAL, _codigos, _respaldo)
    s.publicar(SENAL, s.datos[SENAL][:3])
    sesion_b: dict = {}
    CAT.fijar_sesion(sesion_b, CAT.versiones_de(CAT.sincronizar(s.cliente(), ruta, [SENAL])))
    assert len(CAT.catalogo(SENAL, _codigos, _respaldo)) == 3
    CAT.activar(sesion_a)
    assert CAT.catalogo(SENAL, _codigos, _respaldo) == antes and len(antes) == 7
    CAT.fijar_sesion(sesion_a, CAT.versiones_de(CAT.sincronizar(s.cliente(), ruta, [SENAL])))
    assert CAT.versiones_sesion(sesion_a) == {SENAL: 2} and len(CAT.catalogo(SENAL, _codigos, _respaldo)) == 3


def test_refresco_sin_cambios_no_baja_nada(limpio, tmp_path):
    """Un refresco sin versiones nuevas hace solo la consulta de versiones y deja la sesión igual."""
    ruta = str(tmp_path / "espejo.db")
    s = _servidor(SENAL, DN, version=1)
    sesion: dict = {}
    CAT.fijar_sesion(sesion, CAT.versiones_de(CAT.sincronizar(s.cliente(), ruta, [SENAL, DN])))
    s.llamadas.clear()
    r = CAT.sincronizar(s.cliente(), ruta, [SENAL, DN])
    assert s.llamadas == [(E.TABLA_VERSION, 0, None)]
    assert CAT.versiones_de(r) == CAT.versiones_sesion(sesion) == {SENAL: 1, DN: 1}


def test_catalogo_usa_el_respaldo_cuando_corresponde(limpio, tmp_path, monkeypatch):
    """catalogo da el respaldo sin lectura, con lectura del código o con el origen forzado codigo; si no, el adaptador."""
    assert CAT.catalogo(SENAL, _codigos, _respaldo) == "constante del código"
    CAT.leer(SENAL, bd=str(tmp_path / "e.db"))
    assert CAT.catalogo(SENAL, _codigos, _respaldo) == "constante del código"
    CAT.leer(SENAL, cliente=_servidor(SENAL).cliente(), bd=str(tmp_path / "e.db"))
    assert CAT.catalogo(SENAL, _codigos, _respaldo) == _codigos(CC.filas(SENAL))
    monkeypatch.setenv(CAT.VARIABLE_ORIGEN, "codigo")
    assert CAT.catalogo(SENAL, _codigos, _respaldo) == "constante del código"


def test_catalogo_guarda_lo_adaptado_y_tolera_un_adaptador_malo(limpio, tmp_path):
    """El adaptador corre una vez por versión; si falla, se usa el respaldo y el aviso queda en el informe."""
    llamadas = []

    def contar(filas):
        """Adaptador que cuenta sus llamadas."""
        llamadas.append(1)
        return len(filas)

    def roto(filas):
        """Adaptador que falla."""
        raise KeyError("columna")

    CAT.leer(SENAL, cliente=_servidor(SENAL).cliente(), bd=str(tmp_path / "e.db"))
    assert CAT.catalogo(SENAL, contar, _respaldo) == CAT.catalogo(SENAL, contar, _respaldo) == 7
    assert len(llamadas) == 1
    assert CAT.catalogo(SENAL, roto, _respaldo) == "constante del código"
    assert "El adaptador de cat_isa_senal falló" in CAT.estado()[SENAL]["aviso"]


def test_lectura_vigente(limpio, tmp_path):
    """Sin sesión activa da la última lectura; con sesión, la de su versión; una tabla no fijada en la sesión da None."""
    ruta = str(tmp_path / "e.db")
    assert CAT.lectura_vigente(SENAL) is None
    CAT.leer(SENAL, bd=ruta)
    assert CAT.lectura_vigente(SENAL).origen == "codigo"
    sesion: dict = {}
    CAT.fijar_sesion(sesion, {DN: 0})
    assert CAT.lectura_vigente(SENAL) is None
    with pytest.raises(ValueError):
        CAT.lectura_vigente("cat_nada")


def test_invalidar(limpio, tmp_path):
    """invalidar(tabla) borra solo esa tabla de la caché, invalidar() todas, y una tabla desconocida da ValueError."""
    ruta = str(tmp_path / "e.db")
    CAT.leer(SENAL, bd=ruta)
    CAT.leer(DN, bd=ruta)
    CAT.invalidar(SENAL)
    assert set(CAT.estado()) == {DN}
    CAT.invalidar()
    assert CAT.estado() == {}
    with pytest.raises(ValueError):
        CAT.invalidar("cat_nada")


def test_estado_informa_el_origen_por_tabla(limpio, tmp_path):
    """estado informa origen, nombre del origen, versión y filas; con versiones, solo las lecturas de esas versiones."""
    ruta = str(tmp_path / "e.db")
    CAT.leer(SENAL, cliente=_servidor(SENAL, version=2).cliente(), bd=ruta)
    CAT.leer(DN, bd=ruta)
    e = CAT.estado()
    assert e[SENAL] == dict(origen="nube", nombre_origen="Supabase", version=2, filas=7, aviso="")
    assert e[DN]["nombre_origen"] == "valores del programa" and e[DN]["filas"] == 19
    assert set(CAT.estado({SENAL: 2, DN: 5})) == {SENAL}


@pytest.mark.parametrize("versiones, esperado", [({SENAL: 3}, {SENAL: 3}), ({SENAL: None, "cat_nada": 2}, {SENAL: 0}), ({}, {})])
def test_fijar_sesion_y_versiones_sesion(limpio, versiones, esperado):
    """fijar_sesion guarda solo versiones enteras de tablas conocidas en la clave de la sesión; versiones_sesion las devuelve."""
    sesion: dict = {}
    assert CAT.versiones_sesion(sesion) is None
    CAT.fijar_sesion(sesion, versiones)
    assert sesion[CAT.CLAVE_SESION] == esperado == CAT.versiones_sesion(sesion)


def test_activar_y_versiones_de(limpio):
    """activar cambia la sesión del hilo; versiones_de omite las lecturas sin filas y da 0 a las del programa."""
    CAT.activar({CAT.CLAVE_SESION: {SENAL: 1}})
    assert CAT.estado() == {}
    CAT.activar(None)
    lecturas = {SENAL: CAT.Lectura(SENAL, ({"a": 1},), "nube", 4), DN: CAT.Lectura(DN, ({"a": 1},), "codigo", None),
                PISTA: CAT.Lectura(PISTA, (), "codigo", None, "sin datos")}
    assert CAT.versiones_de(lecturas) == {SENAL: 4, DN: 0}
    assert CAT.versiones_de({}) == {}


def test_resumen_y_avisos(limpio):
    """resumen cuenta las tablas por origen en una línea; avisos los junta sin repetir."""
    lecturas = {SENAL: CAT.Lectura(SENAL, ({"a": 1},), "nube", 4), DN: CAT.Lectura(DN, ({"a": 1},), "local", 1, "x; y"),
                PISTA: CAT.Lectura(PISTA, ({"a": 1},), "local", 1, "y")}
    assert CAT.resumen(lecturas) == "3 tablas de catálogos: 1 desde Supabase y 2 desde la copia local SQLite"
    assert CAT.resumen({PISTA: CAT.Lectura(PISTA, (), "codigo", None)}) == "1 tabla de catálogos: 1 sin datos"
    assert CAT.resumen({}) == "No se leyó ninguna tabla de catálogos"
    assert CAT.avisos(lecturas) == ["x", "y"] and CAT.avisos({}) == []


def test_baseDatos_como_espejo(limpio, tmp_path):
    """El espejo acepta un BaseDatos (usa su conexión) además de una ruta."""
    from pat_sim.datos.bd import BaseDatos
    bd = BaseDatos(str(tmp_path / "bd.db"))
    CAT.escribir_espejo(bd, SENAL, CC.filas(SENAL), 3)
    assert CAT.versiones_locales(bd) == {SENAL: 3}
    assert CAT.leer(SENAL, bd=bd).origen == "local"


def _funciones_largas(arbol) -> list[str]:
    """Funciones de 30 líneas o más en un árbol de sintaxis."""
    return [n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.end_lineno - n.lineno + 1 >= 30]


@pytest.mark.parametrize("relativa", ["02 Motor de calculo Python/pat_sim/datos/catalogos.py",
                                      "02 Motor de calculo Python/tests/test_catalogos_lectura.py"])
def test_reglas_del_codigo(relativa):
    """Sintaxis de Python 3.10, título en la primera línea, sin comentarios internos y funciones de menos de 30 líneas."""
    texto = (RAIZ / relativa).read_text(encoding="utf-8")
    arbol = ast.parse(texto, feature_version=(3, 10))
    assert texto.startswith("# Título: ")
    assert not [l for l in texto.splitlines()[1:] if l.lstrip().startswith("#")]
    assert _funciones_largas(arbol) == []
    assert all(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef))


def test_zz_deja_la_cache_vacia_para_las_pruebas_siguientes(limpio):
    """Los módulos de la etapa 1 leen sus catálogos por la caché del proceso: la última prueba la deja vacía y sin sesión activa."""
    assert CAT.estado() == {}
    assert CAT.lectura_vigente(SENAL) is None
