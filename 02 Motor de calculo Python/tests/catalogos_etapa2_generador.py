# Título: Generador de la referencia de la etapa 2 de los catálogos (costos, inversión, VAN y selección de equipos)
"""Genera el diccionario de referencia de la etapa 2: costeo de los cuatro rubros con los cinco métodos de costeo, internación y
flujo de caja con impuestos (inversión, VAN y TIR), factores de Turton, países de internación, catálogo comercial, selección de
equipos, ajuste de Williams con equipos reales y pregunta a la economía del libro de Excel. Solo usa los nombres públicos que existían
antes de la etapa, para que se pueda correr contra el código original.

La referencia (tests/referencia/catalogos_etapa2.json) se generó con el código de antes de la etapa 2 (27-11-2026), cuando los
módulos leían sus constantes; test_catalogos_etapa2.py compara contra ella lo que entregan los módulos en los tres orígenes de los
catálogos. Para regenerarla a propósito (solo si cambia a propósito una cifra del programa): python3 catalogos_etapa2_generador.py --guardar
El libro de Excel se genera con FECHA_REFERENCIA, la fecha de la referencia, porque escribe la fecha en la hoja Leame y sin
fijarla la huella cambiaría cada día.
"""
import hashlib
import json
import math
import re
import tempfile
from pathlib import Path

from pat_sim.datos import mantenedor as M, referencia_equipos as RE
from pat_sim.datos.bd import BaseDatos
from pat_sim.escenarios import agrozzi, chip, lena, pellet
from pat_sim.motor import costeo as CO, factores_costo as FC, internacion as INT, libro_planta as LP, seleccion as SE
from pat_sim.motor import fichas as FI

MODS = {"agrozzi": agrozzi, "pellet": pellet, "chip": chip, "lena": lena}
TAMANOS = (None, 0.0, 0.5, 5.0, 50.0, 500.0, 5e4, 1e7)
VARIANTES = {
    "factor_unico|defecto": ("factor_unico", {}), "lang|defecto": ("lang", {}), "hand|defecto": ("hand", {}),
    "lang|ptw": ("lang", dict(opciones_metodo=dict(lang_fuente="ptw_capital_total"))),
    "modulo_desnudo|defecto": ("modulo_desnudo", {}),
    "modulo_desnudo|carbono": ("modulo_desnudo", dict(opciones_metodo=dict(material="carbono", precio_en_material=False, ampliacion=True))),
    "modulo_desnudo|presion": ("modulo_desnudo", dict(opciones_metodo=dict(material="inoxidable", P_barg=20.0))),
    "desglose|defecto": ("desglose", {}), "desglose|sin_terreno": ("desglose", dict(opciones_metodo=dict(incluir_terreno=False))),
    "desglose|entrega": ("desglose", dict(opciones_metodo=dict(entrega_pct=5.0, tipo="fluidos"))),
}
CFG_PAISES = {"China": dict(incoterm="EXW", carga="20'", n_cont=2, gastos_origen_usd=3000.0), "Alemania": dict(incoterm="CIF", prueba_origen=False),
              "EE. UU.": dict(usado=True, bien_capital=False), "Italia": dict(carga="break bulk", peso_t=90.0),
              "Otro país sin tratado": dict(incoterm="FCA", flete_usd=7000.0, usado=True), "Brasil": dict(bien_capital=True)}


FECHA_REFERENCIA = "27-11-2026"


CIFRAS_HUELLA = 10
DECIMAL_EN_TEXTO = re.compile(r"-?\d+\.\d+(e[-+]?\d+)?|-?\d+e[-+]?\d+")
TOL_REL = 1e-9


def redondear(x, cifras: int = CIFRAS_HUELLA):
    """Copia de x con cada decimal redondeado a `cifras` cifras significativas (diccionarios, listas y tuplas anidados, y
    los decimales guardados como texto con repr).

    Tolerancia numérica: el último bit de una suma cambia entre versiones de Python y NumPy (Windows 3.12, nube 3.13, banco
    3.10). Las huellas se calculan con los decimales redondeados y los valores se comparan con TOL_REL."""
    if isinstance(x, float):
        return float(f"{x:.{cifras}g}") if math.isfinite(x) else x
    if isinstance(x, str) and DECIMAL_EN_TEXTO.fullmatch(x):
        return repr(float(f"{float(x):.{cifras}g}"))
    if isinstance(x, dict):
        return {k: redondear(v, cifras) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [redondear(v, cifras) for v in x]
    return x


def _hash(t) -> str:
    """sha256 de un texto o, si es otra cosa, de su JSON ordenado con los decimales redondeados (estructuras grandes)."""
    if not isinstance(t, str):
        t = json.dumps(redondear(t), ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _planta(rubro: str):
    """Planta calculada del rubro."""
    return MODS[rubro].crear().resolver()


def _totales(res: dict) -> dict:
    """Totales del costeo y la huella de todo el resultado."""
    return dict(totales=res["totales"], huella=_hash(res), n=len(res["filas"]), avisos=res["avisos"])


def _costeos(rubro: str) -> dict:
    """Costeo del rubro con cada método y variante, la internación sobre cada uno y la comparación de métodos."""
    pl = _planta(rubro)
    salida = dict(lista=_hash(CO.lista_equipos(pl)))
    for nombre, (metodo, kw) in VARIANTES.items():
        salida[nombre] = _totales(CO.costear(pl, metodo=metodo, mantencion_pct=4.0, **kw))
    base = CO.costear(pl)
    equipos = {r["equipo"]: dict(CFG_PAISES[p], pais=p) for r, p in zip(base["filas"], list(CFG_PAISES) * 20)}
    for sumar in (False, True):
        agregado = INT.agregar(base, dict(activa=True, sumar_montaje=sumar, equipos=equipos, parametros=dict(flete_china_40=6000.0, arancel=0.07)), pl)
        salida[f"internacion|{sumar}"] = dict(totales=agregado["totales"], huella=_hash(agregado["internacion"]), resumen=INT.resumen_llevar(agregado))
    salida["internacion|defecto"] = _hash(INT.agregar(base, dict(activa=True), pl)["internacion"])
    salida["comparar"] = _hash(CO.comparar_metodos(pl, mantencion_pct=5.0))
    return salida


def _costeo_general() -> dict:
    """Precio de bibliografía de cada clave con varios tamaños, exponentes y diámetros nominales."""
    claves = list(CO.REFERENCIAS) + ["no_existe"]
    precios = {f"{k}|{t}": _hash(CO.precio_bibliografia(k, t)) if k in CO.REFERENCIAS else _hash(CO.precio_bibliografia("generico", t))
               for k in claves for t in TAMANOS}
    return dict(precios=precios, exponentes={k: CO.exponente(k) for k in claves}, diametros={d: [CO.diametro_nominal(d), CO.pulgadas(CO.diametro_nominal(d))]
                                                                                           for d in (1, 14, 15, 15.5, 50, 99, 150, 230, 301, 600, 601, 700, 1234)},
                pulgadas={d: CO.pulgadas(d) for d in list(range(10, 700, 5)) + [601, 777]},
                ficha={t: FI.consulta_tavily(t, 12.5) for t in list(CO._LINEA) + ["bomba_calor", "cable_electrico", "generico", "no_existe"]},
                lineas=_hash([CO.REFERENCIAS[k]["nombre"] for k in CO.REFERENCIAS]))


def _factores() -> dict:
    """Familias de costeo, factores de Turton, tipo de planta y operación fija con varias inversiones y porcentajes."""
    fam = {k: FC.familia(k) for k in list(FC.FAMILIAS) + ["no_existe"]}
    bm = {f"{f}|{m}|{p}|{e}": FC.f_bm(f, m, p, e) for f in list(FC.TURTON_BM) + ["no_existe"] for m in ("carbono", "inoxidable", "titanio")
          for p in (0.0, 3.0, 40.0, 500.0) for e in (True, False)}
    om = {f"{i}|{m}": FC.operacion_fija(i, m) for i in (0.0, 1.0e5, 2.5e6) for m in (None, 3.0, 12.0)}
    om["completa"] = FC.operacion_fija(1e6, 2.0, 12.0, 0.5, 5.0)
    return dict(familia=fam, f_bm=bm, operacion=om, presion={f"{k}|{p}": FC.factor_presion(k, p) for k in FC.TURTON_BM for p in (0, 4, 10, 80, 200)},
                metodos={k: v for k, v in FC.METODOS.items()}, mantencion=FC.MANTENCION_PCT)


def _internacion() -> dict:
    """Costo puesto en planta con cada país, carga e incoterm, aranceles, fletes, bandas de error y flujo de caja con impuestos."""
    costos = {f"{p}|{c}|{i}|{u}": INT.costo_equipo(250000.0, dict(pais=p, carga=c, incoterm=i, usado=u, prueba_origen=not u), None, 0.2)
              for p in INT.PAISES for c in INT.CARGAS for i in INT.INCOTERMS for u in (False, True)}
    aranceles = {f"{p}|{o}|{b}": INT.tasa_arancel(p, o, b, INT.parametros()) for p in INT.PAISES for o in (True, False) for b in (True, False)}
    fletes = {f"{p}|{c}": INT.flete_tabla(p, c, INT.parametros()) for p in INT.PAISES for c in INT.CARGAS}
    bandas = {k: INT.banda(1.0e6, k) for k in list(INT.CLASES) + ["no_existe"]}
    flujos = {f"{r}|{c}|{o}": INT.flujo_caja(900.0, 250.0, 40.0, 20, 0.1, 100.0, regimen_dep=r, caso_iva=c, otras_utilidades=o, internacion_m=50.0)
              for r in ("acelerada", "normal") for c in ("A", "B") for o in (True, False)}
    flujos["desde_economia"] = INT.flujo_desde_economia(dict(tasa=0.1, anios=20, costo_anual=30.0, inv_auto=True), 900.0, 250.0)
    return dict(costos=_hash(costos), costo_muestra=costos["China|40'|FOB|False"], aranceles=aranceles, fletes=fletes, bandas=bandas, flujos=_hash(flujos),
                van={k: [v["VAN"], v["TIR"]] for k, v in flujos.items() if k != "desde_economia"}, parametros=INT.parametros(),
                parametros_cambiados=INT.parametros(dict(arancel="0.08", tc=1000, iva=None, no_existe=3)), clases=INT.CLASES,
                renta={a: INT.tasa_renta(a) for a in range(2026, 2034)}, defecto=_hash([INT.config_por_defecto(dict(clave=k, unidades=2)) for k in CO.REFERENCIAS]))


def _comercial() -> dict:
    """Catálogo comercial (semilla y desde la base), parámetros de la semilla del mantenedor y economía del libro de Excel."""
    with tempfile.TemporaryDirectory() as td:
        bd = BaseDatos(Path(td) / "m.db")
        M.sembrar(bd, desafios=False)
        base = M.catalogo_comercial(bd)
        parametros = {p["clave"]: M.parametro(p["clave"], bd=bd) for p in M.semilla_parametros()}
        sin_base = {c: M.obtener("parametro", c, bd=None, fila=True) for c in ("cepci", "dolar", "tasa_descuento", "anios_evaluacion", "no_existe")}
    return dict(semilla=_hash(M.semilla_catalogo_comercial()), filas=_hash([{k: v for k, v in f.items() if k != "modificado"} for f in base]), n=len(base),
                parametros=parametros, semilla_parametros=_hash(M.semilla_parametros()), sin_base=_hash(sin_base), economia=LP.economia_base(),
                tamanos={t: list(v) for t, v in M.TAMANOS_COMERCIALES.items()})


def _seleccion(rubro: str) -> dict:
    """Requerimientos y selección de equipos comerciales de una planta con el catálogo comercial."""
    pl = _planta(rubro)
    with tempfile.TemporaryDirectory() as td:
        bd = BaseDatos(Path(td) / "s.db")
        M.sembrar(bd, desafios=False)
        res = SE.seleccionar(pl, bd=bd)
    return dict(requerimientos=_hash(SE.requerimientos(pl)), seleccion=_hash(res), parametros=_hash(SE.parametros(pl)),
                web={t: _hash(SE.tamanos_web(t, None)) for t in ("hot_break", "no_existe")})


def _referencias_reales() -> dict:
    """Equipos reales sembrados en una base, ajuste de Williams y precio por tipo y candidatos sin red."""
    with tempfile.TemporaryDirectory() as td:
        bd = BaseDatos(Path(td) / "r.db")
        n = RE.sembrar(bd)
        tipos = RE.tipos(bd)
        ajustes = {t: _hash(RE.ajustar_williams(t, bd)) for t in tipos}
        precios = {f"{t}|{c}": _hash(RE.precio_williams(t, c, bd)) for t in tipos for c in (0.5, 5.0, 50.0, 500.0, 5000.0)}
        cand = {t: _hash(RE.candidatos(t, 20.0, en_linea=False, bd=bd)) for t in tipos}
        filas = _hash([{k: v for k, v in f.items() if k not in ("id", "modificado")} for t in tipos for f in RE.referencias(t, bd)])
    return dict(n=n, tipos=tipos, ajustes=ajustes, precios=precios, candidatos=cand, filas=filas)


def _libro() -> dict:
    """Parámetros de la hoja Economía del libro de Excel y su lectura de vuelta, con una economía de la sesión distinta."""
    pl = _planta("agrozzi")
    base = LP.leer_xlsx(LP.plantilla_xlsx(pl, fecha=FECHA_REFERENCIA))
    otra = LP.leer_xlsx(LP.plantilla_xlsx(pl, economia=dict(LP.economia_base(), dolar=1000.0, anios=25), fecha=FECHA_REFERENCIA))
    return dict(economia=LP.economia_base(), base=_hash(base), otra=_hash(otra))


def generar() -> dict:
    """Todo lo que la etapa 2 debe dejar igual, como un diccionario que se puede guardar en JSON."""
    ref = dict(costeo={r: _costeos(r) for r in MODS}, general=_costeo_general(), factores=_factores(), internacion=_internacion(),
               comercial=_comercial(), seleccion={r: _seleccion(r) for r in MODS}, reales=_referencias_reales(), libro=_libro())
    return json.loads(json.dumps(ref, ensure_ascii=False, sort_keys=True, default=str))


RUTA_REFERENCIA = Path(__file__).resolve().parent / "referencia" / "catalogos_etapa2.json"


def _comparar(x, y, ruta: str, salida: list[str], limite: int) -> None:
    """Agrega a salida las diferencias entre dos estructuras JSON, hasta el límite."""
    if len(salida) >= limite:
        return
    if type(x) is not type(y):
        salida.append(f"{ruta}: tipo {type(x).__name__} frente a {type(y).__name__}")
    elif isinstance(x, dict):
        for k in sorted(set(x) | set(y), key=str):
            if k in x and k in y:
                _comparar(x[k], y[k], f"{ruta}/{k}", salida, limite)
            else:
                salida.append(f"{ruta}/{k}: solo está en {'el primero' if k in x else 'el segundo'}")
    elif isinstance(x, list) and len(x) != len(y):
        salida.append(f"{ruta}: largo {len(x)} frente a {len(y)}")
    elif isinstance(x, list):
        for i, (u, v) in enumerate(zip(x, y)):
            _comparar(u, v, f"{ruta}[{i}]", salida, limite)
    elif isinstance(x, str) and x != y and DECIMAL_EN_TEXTO.fullmatch(x) and DECIMAL_EN_TEXTO.fullmatch(y):
        _comparar(float(x), float(y), ruta, salida, limite)
    elif isinstance(x, float) and math.isfinite(x) and math.isfinite(y):
        if not math.isclose(x, y, rel_tol=TOL_REL, abs_tol=1e-12):
            salida.append(f"{ruta}: {x!r} frente a {y!r}")
    elif x != y:
        salida.append(f"{ruta}: {str(x)[:80]!r} frente a {str(y)[:80]!r}")


def diferencias(a, b, ruta: str = "", limite: int = 8) -> list[str]:
    """Primeras diferencias entre dos estructuras JSON (clave que falta, largo, tipo o valor), con su ruta."""
    salida: list[str] = []
    _comparar(a, b, ruta, salida, limite)
    return salida


def referencia() -> dict:
    """La referencia guardada, leída del JSON."""
    return json.loads(RUTA_REFERENCIA.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import sys
    if "--guardar" in sys.argv:
        RUTA_REFERENCIA.write_text(json.dumps(generar(), ensure_ascii=False, sort_keys=True, indent=0) + "\n", encoding="utf-8")
        print("Referencia guardada en", RUTA_REFERENCIA)
    else:
        malas = diferencias(generar(), referencia())
        print("Sin diferencias con la referencia" if not malas else "\n".join(malas))
