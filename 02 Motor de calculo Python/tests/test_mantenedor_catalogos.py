# Título: Pruebas de la edición de los catálogos cat_ por el docente (mantenedor), en la copia local y en Supabase falso
"""Pruebas de pat_sim/datos/mantenedor_catalogos.py y de lo que cambió con él: reglas iguales a 05_catalogos.sql, conversión del editor,
validación de tipo, rango y claves, guardado en la copia local SQLite y en un Supabase falso con RLS de docente, versión de la sesión
(decisiones D2 y D3), edición que cambia el cálculo y vuelta a la referencia, retiro de parametros_catalogo (D5), ediciones de la
versión anterior del mantenedor, pendientes de seguridad (SVG, iteraciones y migración de claves) y la pantalla Mantenedor.
"""
from __future__ import annotations

import copy
import itertools
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from nube_falsa import APIErrorFalso
from pat_sim.datos import bd as BD
from pat_sim.datos import catalogos as CAT
from pat_sim.datos import catalogos_carga as CC
from pat_sim.datos import catalogos_esquema as E
from pat_sim.datos import mantenedor as M
from pat_sim.datos import mantenedor_catalogos as MC

RAIZ = Path(__file__).resolve().parents[2]
SQL = RAIZ / "03 Base de datos" / "supabase" / "05_catalogos.sql"
EP = "cat_equipo_parametro"
PD = "cat_parametro_defecto"
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture()
def limpio(monkeypatch):
    """Cachés de catálogos propias de la prueba y sin sesión activa; al terminar, monkeypatch devuelve las del proceso, así las
    ediciones de esta prueba no llegan a las demás (también con el banco sin internet, que no corre el final de los fixtures)."""
    monkeypatch.delenv(CAT.VARIABLE_ORIGEN, raising=False)
    for nombre in ("_CACHE", "_ADAPTADAS", "_ULTIMA"):
        monkeypatch.setattr(CAT, nombre, {})
    monkeypatch.setattr(CAT._HILO, "versiones", None, raising=False)
    return CAT


@pytest.fixture()
def base(tmp_path, limpio):
    """Base SQLite nueva en tmp_path."""
    return BD.BaseDatos(tmp_path / "m.db")


def _editar(tabla: str, filas: list, cambio) -> list:
    """Copia de las filas con cambio(fila) aplicado a cada una (cambio devuelve la fila o None para dejarla igual)."""
    salida = []
    for f in filas:
        g = cambio(dict(f))
        salida.append(g if g is not None else dict(f))
    return salida


def _param(tipo: str, clave: str, valor: float, fuente: str = "Prueba docente (2026)"):
    """Cambio de un parámetro de equipo a un valor float con su fuente."""
    def cambio(f):
        if (f["tipo"], f["clave"]) == (tipo, clave):
            return dict(f, tipo_valor="float", valor_num=float(valor), valor_texto=None, fuente=fuente)
        return None
    return cambio


# ----------------------------------------------------------------------------------------------- reglas y conversión del editor


def _reglas_del_sql() -> dict[str, set]:
    """Restricciones check de 05_catalogos.sql en la forma de MC.REGLAS (sin las de tipo_valor, que revisa el código)."""
    texto = SQL.read_text(encoding="utf-8")
    salida: dict[str, set] = {}
    for m in re.finditer(r"create table if not exists public\.(cat_\w+) \((.*?)\n\);", texto, re.S):
        cuerpo = re.sub(r"\n\s{20,}", " ", m.group(2))
        reglas = set()
        for linea in cuerpo.split("\n"):
            for c, ops in re.findall(r"check \((\w+) in \(([^)]*)\)\)", linea):
                if c != "tipo_valor":
                    reglas.add(f"{c}:en=" + "|".join(x.strip().strip("'") for x in ops.split(",")))
            for c, op, n in re.findall(r"(\w+) (>=|>|<=) (\d+)(?=\)| and)", linea):
                if not linea.strip().startswith("check (tipo_valor"):
                    reglas.add(f"{c}:{op}{n}")
            reglas |= {f"{c}:entre={a},{b}" for c, a, b in re.findall(r"(\w+) between (\d+) and (\d+)", linea)}
            reglas |= {f"{c}:patron={p}" for c, p in re.findall(r"(\w+) ~ '([^']*)'", linea)}
            reglas |= {f"{c}:no_vacio" for c in re.findall(r"length\(btrim\((\w+)\)\) > 0", linea)}
            reglas |= {f"{c}:{'objeto' if t == 'object' else 'arreglo'}" for c, t in re.findall(r"jsonb_typeof\((\w+)\) = '(\w+)'", linea)}
            reglas |= {f"{a}<={b}" for a, b, _a in re.findall(r"(\w+) is null or (\w+) is null or (\w+) <=", linea)}
        if reglas:
            salida[m.group(1)] = reglas
    return salida


def test_reglas_iguales_a_las_restricciones_del_sql():
    """MC.REGLAS dice lo mismo que las restricciones check de supabase/05_catalogos.sql, tabla por tabla."""
    del_sql = _reglas_del_sql()
    propias = {t: set(r) for t, r in MC.REGLAS.items()}
    assert set(del_sql) == set(propias)
    for t in del_sql:
        assert del_sql[t] == propias[t], t


def test_las_filas_del_programa_cumplen_las_reglas_y_vuelven_sin_cambios(limpio):
    """En las 34 tablas: las filas del programa cumplen las reglas (como filas nuevas, salvo la fuente que el código aún no trae) y
    pasar por el editor y volver no cambia ninguna fila ni su tipo de Python."""
    assert len(MC.tablas_editables()) == 34 and set(MC.NOMBRES) == set(MC.tablas_editables())
    for t in MC.tablas_editables():
        filas = CC.filas(t)
        _n, _c, errores = MC.validar(t, filas, antes=[])
        assert all("falta la fuente" in e for e in errores), (t, errores[:3])
        vuelta, err = MC.desde_editor(t, MC.a_editor(t, filas), filas)
        assert not err and MC.validar(t, vuelta, antes=filas)[1].vacios(), t


@pytest.mark.parametrize("texto, esperado", [("0,85", 0.85), ("1.234,5", 1234.5), ("1.500", 1500.0), ("1.5", 1.5), ("-3", -3.0),
                                              (" 450000 ", 450000.0), (7, 7.0)])
def test_leer_numero(texto, esperado):
    """Números con coma decimal, punto de miles o punto decimal."""
    assert MC.leer_numero(texto) == esperado


@pytest.mark.parametrize("x", [0.85, 450000.0, 1e-07, 2.0 / 3.0, 12345.678901234567, -0.1])
def test_texto_numero_vuelve_al_mismo_float(x):
    """El texto del editor vuelve al mismo float (repr), así una fila sin tocar no cambia."""
    assert MC.leer_numero(MC.texto_numero(x)) == x


def test_leer_valor_por_tipo():
    """La columna «valor» se lee según tipo_valor y rechaza lo que no corresponde."""
    assert MC.leer_valor("float", "0,9") == (0.9, None) and MC.leer_valor("int", "76") == (76.0, None)
    assert MC.leer_valor("bool", "sí") == (1.0, None) and MC.leer_valor("bool", "no") == (0.0, None)
    assert MC.leer_valor("texto", "Condensado") == (None, "Condensado") and MC.leer_valor("nulo", "") == (None, None)
    for tv, t in (("int", "7,5"), ("float", "abc"), ("bool", "tal vez"), ("float", ""), ("nulo", "3"), ("float", "inf")):
        with pytest.raises(ValueError):
            MC.leer_valor(tv, t)


def test_desde_editor_informa_la_fila_y_la_columna(limpio):
    """Un número malo, un entero con decimales y un JSON malo dan error con su fila; las filas vacías se ignoran."""
    filas = CC.filas("cat_lazo_tipico")[:1] + CC.filas("cat_lazo_tipico")[1:2]
    ed = MC.a_editor("cat_lazo_tipico", filas)
    ed[0]["parametros"] = "[no es json"
    ed.append({c: None for c in ed[0]})
    _f, err = MC.desde_editor("cat_lazo_tipico", ed)
    assert len(err) == 1 and err[0].startswith("fila 1: parametros")
    ed2 = MC.a_editor("cat_lazo_miembro", CC.filas("cat_lazo_miembro")[:1])
    ed2[0]["orden"] = 1.5
    assert "no es un número entero" in MC.desde_editor("cat_lazo_miembro", ed2)[1][0]


# ------------------------------------------------------------------------------------------------------------- validación


def _errores(tabla: str, cambio, filas=None) -> list[str]:
    """Errores de validar la tabla del programa con un cambio."""
    antes = filas if filas is not None else CC.filas(tabla)
    return MC.validar(tabla, _editar(tabla, antes, cambio), antes=antes)[2]


def test_validacion_de_tipo_rango_y_claves(limpio):
    """Categoría fuera de la lista, mínimo mayor que máximo, valor fuera de rango, sin fuente, tipo_valor incoherente, patrón y JSON."""
    def ep(**kw):
        return lambda f: dict(f, **kw) if (f["tipo"], f["clave"]) == ("hot_break", "T_salida") else None
    assert any("categoria debe ser uno de" in e for e in _errores(EP, ep(categoria="Inventada")))
    assert any("minimo debe ser menor o igual que maximo" in e for e in _errores(EP, ep(minimo=200.0, maximo=100.0)))
    assert any("fuera del rango" in e for e in _errores(EP, ep(valor_num=150.0)))
    assert any("falta la fuente" in e for e in _errores(EP, ep(valor_num=91.0, fuente="", justificacion="")))
    assert any("necesita número" in e for e in _errores(EP, ep(valor_num=None)))
    assert any("no es un int" in e for e in _errores(EP, lambda f: dict(f, valor_num=76.5) if f["tipo_valor"] == "int" else None))
    assert any("letra no tiene la forma" in e for e in _errores("cat_lazo_tipico", lambda f: dict(f, letra="ab")))
    assert any("debe ser un JSON" in e for e in _errores("cat_simbolo", lambda f: dict(f, parametros=[]) if f["codigo"] == "bomba" else None))
    assert _errores(EP, ep(valor_num=91.0)) == []


def test_validacion_de_llaves_y_claves_repetidas(limpio):
    """Una llave foránea que no existe, una clave repetida y quitar una fila que otra tabla usa no se guardan."""
    nueva = dict(CC.filas(EP)[0], tipo="no_existe", clave="x", fuente="Prueba")
    err = MC.validar(EP, CC.filas(EP) + [nueva], antes=CC.filas(EP))[2]
    assert any("tipo «no_existe» no existe" in e for e in err)
    err = MC.validar(EP, CC.filas(EP) + [CC.filas(EP)[0]], antes=CC.filas(EP))[2]
    assert any("clave repetida" in e for e in err)
    equipos = CC.filas("cat_equipo")
    err = MC.validar("cat_equipo", [f for f in equipos if f["tipo"] != "hot_break"], antes=equipos)[2]
    assert any("hot_break no se puede quitar: la usa cat_equipo_parametro.tipo" in e for e in err)


def test_svg_inseguro_no_se_guarda(limpio, base):
    """El SVG de un símbolo no puede traer código ni enlaces externos, ni en cat_simbolo ni en la tabla del mantenedor."""
    for malo in ('<circle onload="x()"/>', '<a href="javascript:alert(1)"/>', "<foreignObject/>", "<iframe/>",
                 '<image xlink:href="https://otro.cl/a.png"/>', "<script>x</script>"):
        with pytest.raises(ValueError):
            MC.revisar_svg(malo)
        assert any("SVG" in e for e in _errores("cat_simbolo", lambda f: dict(f, svg=malo) if f["codigo"] == "bomba" else None))
        with pytest.raises(ValueError):
            M.mantenedor(base).guardar_simbolo("ISO 10628", "bomba", "Bomba", "", "P", malo, {}, "Prueba")
    MC.revisar_svg('<use href="#marca"/><circle cx="30" cy="30" r="9"/>')
    for f in CC.filas("cat_simbolo"):
        MC.revisar_svg(f["svg"])


# ----------------------------------------------------------------------------------------- guardado local y cálculo


def test_edicion_local_cambia_el_calculo_y_volver_deja_la_referencia(base):
    """Editar la energía específica de la pelletizadora cambia el balance de pellet; volver al valor original lo deja igual que la
    referencia de la etapa 4a (tests/referencia/catalogos_etapa4a.json). La copia local queda con versión negativa y cambios locales."""
    import catalogos_etapa4a_generador as G
    ref = G.referencia()["balances"]["pellet"]
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param("pelletizadora", "energia_especifica", 60.0)), bd=base)
    assert r.ok and r.destino == "local" and r.cambios.texto() == "1 fila cambiada" and r.version == -1
    assert MC.ediciones_locales(base) == {EP: -1} and CAT.lectura_vigente(EP).origen == "local"
    from pat_sim.escenarios import pellet
    assert pellet.crear().equipos["A1"].v("energia_especifica") == 60.0
    assert json.loads(json.dumps(G.balances(), sort_keys=True))["pellet"] != ref
    assert base.parametros_catalogo("pelletizadora")[0]["valor_defecto"] == 60.0
    r2 = MC.guardar(EP, CC.filas(EP), bd=base)
    assert r2.ok and r2.version == -2 and json.loads(json.dumps(G.balances(), sort_keys=True))["pellet"] == ref
    assert MC.guardar(EP, CC.filas(EP), bd=base).cambios.vacios()


def test_sesion_pasa_a_la_version_nueva_y_las_demas_siguen(base):
    """La sesión que guarda calcula con lo editado; otra sesión fijada en la versión anterior sigue igual (decisión D3)."""
    from pat_sim.catalogos.servicios import CalderaGas
    MC.guardar(EP, _editar(EP, CC.filas(EP), _param("caldera_gas", "eta_pci", 0.86)), bd=base)
    otra, docente = {}, {}
    CAT.fijar_sesion(otra, CAT.versiones_de(CAT.sincronizar(None, base)))
    CAT.fijar_sesion(docente, CAT.versiones_de(CAT.sincronizar(None, base)))
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param("caldera_gas", "eta_pci", 0.9)), bd=base, estado=docente)
    assert r.ok and CAT.versiones_sesion(docente)[EP] == -2 and CAT.versiones_sesion(otra)[EP] == -1
    CAT.activar(docente)
    assert CalderaGas("D9", "Caldera").v("eta_pci") == 0.9
    CAT.activar(otra)
    assert CalderaGas("D9", "Caldera").v("eta_pci") == 0.86


def test_error_de_validacion_no_escribe_nada(base):
    """Con un error no se escribe la copia local ni cambia el cálculo."""
    malo = _editar(EP, CC.filas(EP), lambda f: dict(f, categoria="Otra") if f["tipo"] == "hot_break" else None)
    r = MC.guardar(EP, malo, bd=base)
    assert not r.ok and r.errores and MC.ediciones_locales(base) == {}


@pytest.mark.parametrize("rubro, tipo, clave", [("tomate", "hot_break", "T_salida"), ("pellet", "pelletizadora", "T_salida"),
                                                ("chip", "astilladora", "energia_especifica"), ("lena", "sierra_lena", "energia_especifica")])
def test_edicion_en_los_cuatro_rubros_y_planta_vacia(base, rubro, tipo, clave):
    """En los cuatro rubros una edición llega a un equipo nuevo de su tipo y la planta vacía sigue resolviendo."""
    from pat_sim.catalogos.registro import TIPOS
    from pat_sim.motor import desafio as D
    original = TIPOS[tipo](f"X{rubro}").v(clave)
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param(tipo, clave, float(original) * 0.99)), bd=base)
    assert r.ok, r.errores
    assert TIPOS[tipo](f"X{rubro}").v(clave) == pytest.approx(float(original) * 0.99)
    pl = D.planta_vacia(dict(titulo="V", enunciado="diseñar", producto="X", rubro=rubro,
                             demanda=dict(periodo="mes", unidad="t", valores=[1.0], fuente="Supuesto"), precios=[]))
    assert pl.resuelta and not pl.equipos


def test_edicion_de_la_partida_de_agrozzi_avisa_y_vuelve_a_las_tres_cifras(base):
    """Cambiar la aproximación mínima de temperatura de la partida cambia la cascada y deja el aviso de la decisión D4; volver al valor
    original deja otra vez las tres cifras de referencia (cascada 9.073,8 kW, pinch 9.722,9 kW y hot break 15.956,0 kW)."""
    from pat_sim.escenarios import agrozzi
    from pat_sim.motor.resumen import resumen_planta
    ref = json.loads((Path(__file__).resolve().parent / "referencia" / "results.json").read_text(encoding="utf-8"))

    def dt(v):
        return lambda f: (dict(f, valor_num=v, fuente="Prueba docente") if (f["ambito"], f["dueno"], f["clave"]) == ("escenario", "agrozzi", "dT")
                          else None)
    r = MC.guardar(PD, _editar(PD, CC.filas(PD), dt(8.0)), bd=base)
    assert r.ok, r.errores
    assert agrozzi.base()["dT"] == 8.0 and "dT" in agrozzi.aviso_validacion()
    assert resumen_planta(agrozzi.crear())["cascada"] != pytest.approx(ref["casc"], rel=1e-6)
    assert MC.guardar(PD, CC.filas(PD), bd=base).ok and agrozzi.aviso_validacion() == ""
    rp = resumen_planta(agrozzi.crear())
    assert rp["cascada"] == pytest.approx(ref["casc"], rel=1e-6) and rp["pinch"] == pytest.approx(ref["pinch"][0], rel=1e-6)
    assert agrozzi.resumen(agrozzi.crear())["Qhb"] == pytest.approx(ref["base"]["Qhb"], rel=1e-6)


# --------------------------------------------------------------------------------------------------- Supabase falso


class NubeEscritura:
    """Supabase falso con catalogo_version, lectura por tramos y escritura (upsert, insert, update y delete) solo para docente, con la
    versión que sube solo si cambia la huella, como el disparador de 05_catalogos.sql."""

    def __init__(self, tablas: dict, rol: str = "docente"):
        """tablas: {tabla: (versión, filas)}."""
        self.datos = {t: [dict(f) for f in filas] for t, (_v, filas) in tablas.items()}
        self.versiones = {t: v for t, (v, _f) in tablas.items()}
        self.rol, self.escrituras = rol, []
        self.ids = itertools.count(1000)

    def cliente(self):
        """Cliente de supabase-py falso."""
        return SimpleNamespace(table=lambda t: _Consulta(self, t))

    def tocar(self, tabla: str, antes: str) -> None:
        """Sube la versión si el contenido cambió."""
        if CC.huella([{k: v for k, v in f.items() if k in E.nombres(tabla)} for f in self.datos[tabla]]) != antes:
            self.versiones[tabla] = self.versiones.get(tabla, 0) + 1


class _Consulta:
    """Consulta encadenada: select, order, range, eq, upsert, insert, update, delete y execute."""

    def __init__(self, s: NubeEscritura, tabla: str):
        """Consulta sobre una tabla."""
        self.s, self.t, self.orden, self.rango, self.filtros, self.op = s, tabla, [], None, [], ("select", None)

    def select(self, *_a):
        """Lectura."""
        return self

    def order(self, c, desc=False):
        """Orden."""
        self.orden.append(c); return self

    def range(self, a, b):
        """Tramo."""
        self.rango = (a, b); return self

    def eq(self, c, v):
        """Filtro de igualdad."""
        self.filtros.append((c, v)); return self

    def upsert(self, filas, on_conflict=""):
        """Insertar o reemplazar por la clave primaria."""
        self.op = ("upsert", copy.deepcopy(filas)); return self

    def insert(self, filas):
        """Insertar."""
        self.op = ("insert", copy.deepcopy(filas)); return self

    def update(self, fila):
        """Cambiar las filas del filtro."""
        self.op = ("update", copy.deepcopy(fila)); return self

    def delete(self):
        """Quitar las filas del filtro."""
        self.op = ("delete", None); return self

    def _escribir(self):
        """Aplica la escritura con la regla de docente de 06_catalogos_rls.sql."""
        s, t, (op, dato) = self.s, self.t, self.op
        if s.rol != "docente":
            raise APIErrorFalso("42501", f"new row violates row-level security policy for table {t}")
        antes = CC.huella([{k: v for k, v in f.items() if k in E.nombres(t)} for f in s.datos[t]])
        pk = E.clave_primaria(t)
        cumple = lambda f: all(f.get(c) == v for c, v in self.filtros)
        if op == "upsert":
            for f in dato:
                s.datos[t] = [g for g in s.datos[t] if tuple(g[c] for c in pk) != tuple(f[c] for c in pk)] + [dict(f, actualizado="x")]
        elif op == "insert":
            s.datos[t] += [dict(f, id=next(s.ids), actualizado="x") for f in dato]
        elif op == "update":
            s.datos[t] = [dict(g, **dato) if cumple(g) else g for g in s.datos[t]]
        else:
            s.datos[t] = [g for g in s.datos[t] if not cumple(g)]
        s.escrituras.append((op, t))
        s.tocar(t, antes)
        return SimpleNamespace(data=[])

    def execute(self):
        """Respuesta con data."""
        if self.op[0] != "select":
            return self._escribir()
        if self.t == E.TABLA_VERSION:
            return SimpleNamespace(data=[dict(catalogo=t, version=v) for t, v in self.s.versiones.items()])
        filas = sorted(self.s.datos[self.t], key=lambda f: tuple(f[c] for c in self.orden))
        if self.rango:
            filas = filas[self.rango[0]:self.rango[1] + 1]
        return SimpleNamespace(data=copy.deepcopy(filas))


def _nube(*tablas, version: int = 1, rol: str = "docente") -> NubeEscritura:
    """Supabase falso con las tablas cargadas desde el código."""
    return NubeEscritura({t: (version, [dict(f, actualizado="x", actualizado_por=None) for f in CC.filas(t)]) for t in tablas}, rol)


def _sesion_nube(nube: NubeEscritura, bd) -> dict:
    """Estado de sesión fijado en las versiones de la nube, como al ingresar."""
    estado = {}
    CAT.fijar_sesion(estado, CAT.versiones_de(CAT.sincronizar(nube.cliente(), bd)))
    return estado


def test_docente_escribe_en_la_nube_y_la_sesion_toma_la_version_nueva(base):
    """Con la cuenta docente se escriben solo las filas cambiadas, la versión sube, la copia local queda al día y el cálculo cambia."""
    from pat_sim.catalogos.servicios import CalderaGas
    nube = _nube(EP, version=3)
    estado = _sesion_nube(nube, base)
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param("caldera_gas", "eta_pci", 0.9)), bd=base, cliente=nube.cliente(), estado=estado)
    assert r.ok and r.destino == "nube" and r.version == 4 and nube.escrituras == [("upsert", EP)]
    assert CAT.versiones_sesion(estado)[EP] == 4 and CAT.versiones_locales(base)[EP] == 4
    assert CalderaGas("D9", "Caldera").v("eta_pci") == 0.9


def test_sin_rol_docente_o_con_version_vieja_la_nube_no_cambia(base):
    """Una cuenta sin rol docente recibe el rechazo de la RLS; una sesión con una versión vieja o una tabla sin cargar no escriben."""
    nube = _nube(EP, rol="estudiante")
    estado = _sesion_nube(nube, base)
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param("hot_break", "T_salida", 91.0)), bd=base, cliente=nube.cliente(), estado=estado)
    assert not r.ok and nube.versiones[EP] == 1 and "row-level security" in r.errores[0]
    nube.rol = "docente"
    nube.versiones[EP] = 2
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param("hot_break", "T_salida", 91.0)), bd=base, cliente=nube.cliente(), estado=estado)
    assert not r.ok and "Actualizar catálogos" in r.errores[0] and not nube.escrituras
    vacia = NubeEscritura({EP: (0, [])})
    r = MC.guardar(EP, _editar(EP, CC.filas(EP), _param("hot_break", "T_salida", 91.0)), bd=base, cliente=vacia.cliente())
    assert not r.ok and "todavía no está cargada" in r.errores[0]


def test_tabla_con_identidad_en_la_nube(base):
    """En cat_desafio (id generada) una fila cambiada va por update con su id y una nueva por insert sin id."""
    nube = _nube("cat_desafio")
    estado = _sesion_nube(nube, base)
    filas = CC.filas("cat_desafio")
    nueva = dict(filas[1], id=None, titulo="Desafío de prueba")
    editadas = _editar("cat_desafio", filas, lambda f: dict(f, activo=False) if f["id"] == filas[0]["id"] else None) + [nueva]
    r = MC.guardar("cat_desafio", editadas, bd=base, cliente=nube.cliente(), estado=estado)
    assert r.ok, r.errores
    assert nube.escrituras == [("update", "cat_desafio"), ("insert", "cat_desafio")]
    assert {f["titulo"] for f in nube.datos["cat_desafio"]} >= {"Desafío de prueba"}
    assert not next(f for f in nube.datos["cat_desafio"] if f["id"] == filas[0]["id"])["activo"]


def test_edicion_local_cede_ante_la_nube_con_respaldo(base):
    """Una edición local sin nube queda con versión negativa: al conectarse, la nube la reemplaza y la edición queda en un CSV (D2)."""
    MC.guardar(EP, _editar(EP, CC.filas(EP), _param("hot_break", "T_salida", 91.0)), bd=base)
    lecturas = CAT.sincronizar(_nube(EP).cliente(), base, [EP])
    assert lecturas[EP].origen == "nube" and "se guardaron en" in lecturas[EP].aviso
    assert MC.ediciones_locales(base) == {}
    assert list((Path(base.ruta).parent / CAT.CARPETA_RESPALDO).glob(f"{EP}_*.csv"))


# ------------------------------------------------------------------------- tabla antigua y ediciones de la versión anterior


def _base_antigua(ruta: Path, cambio: dict | None = None) -> None:
    """Base con la tabla antigua parametros_catalogo llena como la dejaba sembrar_catalogo (y un valor cambiado si se pide)."""
    from pat_sim.catalogos.registro import TIPOS
    con = sqlite3.connect(ruta)
    con.execute("CREATE TABLE parametros_catalogo (tipo_equipo TEXT NOT NULL, clave TEXT NOT NULL, nombre TEXT NOT NULL, "
                "valor_defecto TEXT, unidad TEXT NOT NULL DEFAULT '', categoria TEXT NOT NULL DEFAULT '', fuente TEXT NOT NULL DEFAULT '', "
                "justificacion TEXT NOT NULL DEFAULT '', minimo REAL, maximo REAL, PRIMARY KEY (tipo_equipo, clave))")
    for tipo, cls in TIPOS.items():
        for p in cls.params_base:
            v = (cambio or {}).get((tipo, p.clave), p.valor)
            con.execute("INSERT INTO parametros_catalogo VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (tipo, p.clave, p.nombre, json.dumps(v), p.unidad, p.categoria, p.fuente, p.justificacion, p.minimo, p.maximo))
    con.commit(); con.close()


def test_retiro_de_parametros_catalogo(tmp_path, limpio):
    """Al abrir una base antigua se elimina parametros_catalogo; si una fila difería del programa queda en un CSV. Idempotente."""
    igual, distinta = tmp_path / "igual" / "a.db", tmp_path / "distinta" / "b.db"
    igual.parent.mkdir(); distinta.parent.mkdir()
    _base_antigua(igual)
    b = BD.BaseDatos(igual)
    assert b.migracion_parametros == dict(retirada=True, filas=366, distintas=0, respaldo="")
    assert not (igual.parent / CAT.CARPETA_RESPALDO).exists()
    _base_antigua(distinta, {("hot_break", "T_salida"): 93.0})
    b2 = BD.BaseDatos(distinta)
    assert b2.migracion_parametros["distintas"] == 1 and Path(b2.migracion_parametros["respaldo"]).exists()
    assert "93.0" in Path(b2.migracion_parametros["respaldo"]).read_text(encoding="utf-8-sig")
    assert BD.BaseDatos(distinta).migracion_parametros["retirada"] is False
    con = sqlite3.connect(distinta)
    assert con.execute("select count(*) from sqlite_master where name = 'parametros_catalogo'").fetchone()[0] == 0
    con.close()
    assert b2.sembrar_catalogo() == 366 and b2.parametros_catalogo("hot_break")[0]["valor_defecto"] == 90.0


def test_ediciones_de_la_version_anterior_pasan_al_catalogo(base):
    """Un cambio guardado en catalogo_equipos se lista, se pasa a cat_equipo_parametro y deja de aplicarse por aplicar_defectos."""
    from pat_sim.catalogos.servicios import CalderaGas
    m = M.mantenedor(base)
    m.sembrar(desafios=False)
    e = m.obtener_equipo("caldera_gas")
    e["parametros"] = [dict(p, valor=0.9, fuente="Docente, 04-11-2026") if p["clave"] == "eta_pci" else p for p in e["parametros"]]
    m.guardar_equipo(**{k: e[k] for k in ("tipo", "rubro", "nombre", "simbolo", "parametros", "fuente", "rubros", "iso_categoria", "iso_letra")})
    antiguas = MC.ediciones_antiguas(base)
    assert [(a["tipo"], a["clave"], a["valor"], a["valor_programa"]) for a in antiguas] == [("caldera_gas", "eta_pci", 0.9, 0.85)]
    r = MC.pasar_ediciones_antiguas(base)
    assert r.ok and r.cambios.texto() == "1 fila cambiada" and MC.ediciones_antiguas(base) == []
    eq = CalderaGas("D9", "Caldera")
    assert eq.v("eta_pci") == 0.9 and "Docente" in eq.params["eta_pci"].fuente
    assert M.aplicar_defectos(eq, bd=m) == 0 and eq.v("eta_pci") == 0.9
    assert MC.pasar_ediciones_antiguas(base).aviso.startswith("No hay")


# ------------------------------------------------------------------------------------------------------ seguridad


def test_iteraciones_y_migracion_de_claves(base):
    """Las claves nuevas usan 600.000 iteraciones; una cuenta con 120.000 o con el formato antiguo queda migrada al ingresar bien."""
    from pat_sim.datos import genericos as GE
    from pat_sim.motor import curso as CU
    assert GE.ITERACIONES == 600_000 and GE.hash_clave("x").split("$")[1] == "600000"
    assert GE.necesita_rehash(GE.hash_clave("x", iteraciones=120_000)) and GE.necesita_rehash(CU.hash_clave_antiguo("x"))
    assert not GE.necesita_rehash(GE.hash_clave("x")) and not GE.necesita_rehash("")
    g = GE.BaseGenericos(base, sembrar=False)
    g.crear_usuario("ana", rol="estudiante")
    with g._con() as con:
        con.execute("UPDATE usuarios SET clave_hash = ? WHERE nombre_usuario = 'ana'", (GE.hash_clave("clave-ana", iteraciones=120_000),))
    assert g.autenticar("ana", "mala") is None and g.obtener_usuario("ana")["clave_hash"].split("$")[1] == "120000"
    assert g.autenticar("ana", "clave-ana") and g.obtener_usuario("ana")["clave_hash"].split("$")[1] == "600000"
    m = M.mantenedor(base)
    with m._con() as con:
        con.execute("INSERT INTO usuarios_rol (usuario, rol, clave_hash, creado) VALUES ('jefa', 'profesor', ?, '2026-11-27')",
                    (CU.hash_clave_antiguo("clave-jefa"),))
    assert m.rol_de("jefa", "clave-jefa") == "profesor"
    with m._con() as con:
        assert con.execute("SELECT clave_hash FROM usuarios_rol WHERE usuario = 'jefa'").fetchone()[0].startswith("pbkdf2_sha256$600000$")
    assert not g.es_docente("", "clave-jefa", secretos={}, entorno={}) and g.es_docente("jefa", "clave-jefa", secretos={}, entorno={})


def test_desafio_de_tomate_usa_la_partida_del_catalogo(base):
    """El desafío de tomate del mantenedor toma la temporada de agrozzi.base() y la forma de la curva de supuestos_por_rubro()."""
    def season(f):
        return dict(f, valor_num=500000.0, fuente="Prueba") if (f["ambito"], f["dueno"], f["clave"]) == ("escenario", "agrozzi", "season") else None
    assert MC.guardar(PD, _editar(PD, CC.filas(PD), season), bd=base).ok
    assert "500.000 t de tomate" in M.desafio_agrozzi()["enunciado"]


# ------------------------------------------------------------------------------------------------- pantalla Mantenedor


def test_pantalla_mantenedor_guarda_con_acceso_docente(base, monkeypatch):
    """Con el secreto PBKDF2 y la clave correcta, la pestaña Catálogos guarda un cambio y la de Catálogo de equipos muestra el origen."""
    import streamlit as st
    if not hasattr(st, "REG"):
        pytest.skip("necesita el Streamlit simulado del banco de pruebas sin internet")
    sys.path.insert(0, str(RAIZ / "04 Interfaz Streamlit"))
    from pat_sim.datos import clave_docente as CD
    from ui import comun as C, p_mantenedor as PM
    monkeypatch.setenv(CD.NOMBRE_SECRETO, CD.hash_clave_docente("clave-de-prueba", "11" * 16, 1000))
    monkeypatch.setattr(C, "obtener_bd", lambda: base)
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    for k in st.REG:
        st.REG[k] = {} if k == "metric" else []
    st.OVERRIDE.clear(); st.PRESS.clear()
    st.OVERRIDE.update(man_clave="clave-de-prueba", man_catx_tabla=EP, **{f"man_catx_filtro_{EP}": "hot_break"})
    original = PM._editor

    def editor(filas, columnas, key, *a, **k):
        """El editor devuelve la temperatura del hot break cambiada."""
        salida = original(filas, columnas, key, *a, **k)
        if key.startswith("man_catx_ed_"):
            salida = [dict(r, valor="92", fuente="Prueba docente") if r.get("clave") == "T_salida" else r for r in salida]
        return salida
    monkeypatch.setattr(PM, "_editor", editor)
    st.PRESS.add(f"man_catx_guardar_{EP}")
    try:
        PM.mostrar()
    finally:
        st.PRESS.clear(); st.OVERRIDE.clear()
    assert not st.REG["error"] and any("1 fila cambiada" in x for x in st.REG["success"]), (st.REG["error"], st.REG["success"])
    from pat_sim.catalogos.registro import TIPOS
    assert TIPOS["hot_break"]("H9").v("T_salida") == 92.0 and MC.ediciones_locales(base) == {EP: -1}
