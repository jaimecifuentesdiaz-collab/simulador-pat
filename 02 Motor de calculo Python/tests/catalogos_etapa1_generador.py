# Título: Generador de la referencia de la etapa 1 de los catálogos (SVG, mensajes del validador y textos)
"""Genera el diccionario de referencia de la etapa 1: el SVG de cada símbolo, los textos de instrumentación, los mensajes y las
pistas del validador, la taxonomía, las citas y el CSV de fuentes. Solo usa los nombres públicos que existían antes de la etapa,
para que se pueda correr contra el código original.

La referencia (tests/referencia/catalogos_etapa1.json) se generó con el código de antes de la etapa 1 (28-11-2026), cuando los módulos
leían sus constantes; test_catalogos_etapa1.py compara contra ella lo que entregan los módulos en los tres orígenes de los catálogos.
Para regenerarla a propósito (solo si cambia a propósito algún texto del programa): python3 catalogos_etapa1_generador.py --guardar"""
import copy
import hashlib
import json
import tempfile
from pathlib import Path

from pat_sim.catalogos import plantas_agar as PA, plantas_genericas as PG, plantas_tomate as PT, taxonomia as TX
from pat_sim.datos import fuentes_indice as FI
from pat_sim.escenarios import agrozzi, chip, lena, pellet
from pat_sim.motor import instrumentacion as IN, precedencia as PR, validador as V
from pat_sim.motor.planta import Instrumento
from pat_sim.simbolos import iso10628 as ISO, isa51 as ISA

MODS = {"agrozzi": agrozzi, "pellet": pellet, "chip": chip, "lena": lena}
EQUIPO = {"agrozzi": "W1", "pellet": "T1", "chip": "T1", "lena": "T1"}
LETRAS_PRUEBA = ["TIC", "FQI", "TDAH", "PDT", "LAH", "ZZ", "A", "T", "QQQ", "TIQ", "FFIC", "XY", "1A", "TICSA6"]


def _hash(t) -> str:
    """sha256 de un texto o, si es otra cosa, de su JSON ordenado (para estructuras grandes que se comparan por huella)."""
    if not isinstance(t, str):
        t = json.dumps(t, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _planta(rubro: str):
    """Planta calculada del rubro con la precedencia del mantenedor."""
    pl = MODS[rubro].crear()
    pl.precedencia = PR.tabla_plantas(None)
    pl.resolver()
    return pl


def _mensajes(res) -> dict:
    """Mensajes de una revisión (regla, nivel, objeto y texto) y la huella de todo el resultado, con las pistas y las fuentes."""
    filas = res["errores"] + res["avisos"] if isinstance(res, dict) else res
    return dict(mensajes=[[r.get("regla"), r.get("nivel"), r.get("objeto"), r.get("mensaje")] for r in filas], huella=_hash(res))


def _error(f, *a, **k):
    """Resultado de f o, si lanza ValueError, su texto."""
    try:
        return f(*a, **k)
    except ValueError as e:
        return "ValueError: " + str(e)


def _simbolos_iso() -> dict:
    """SVG de cada símbolo ISO 10628 en las cuatro formas de pedirlo, más el símbolo que no existe y las láminas."""
    s = {k: [ISO.svg(k), ISO.svg(k, 10, 20, 30, 40), ISO.svg_suelto(k), ISO.svg_suelto(k, 90)] for k in ISO.SIMBOLOS}
    s["_no_existe"] = [ISO.svg("no_existe"), ISO.svg_suelto("no_existe")]
    return dict(simbolos=s, lamina=[_hash(ISO.lamina()), _hash(ISO.lamina(3))], claves=list(ISO.SIMBOLOS))


def _simbolos_isa() -> dict:
    """SVG de cada elemento ISA-5.1 y burbuja, líneas de señal, interpretación de letras y validación de códigos."""
    el = {k: [ISA.simbolo_svg(e["simbolo"], e["letras"], "101", 30, 30, e["ubicacion"]), ISA.simbolo_svg(e["simbolo"], e["letras"], "", 0, 0, e["ubicacion"]),
              ISA.simbolo_svg(e["simbolo"], e["letras"], "7B", 15, 25, "campo", 20)] for k, e in ISA.ELEMENTOS.items()}
    bur = {f"{f}|{u}": ISA.burbuja("TIC", "101", 30, 30, u, 16, f) for f in (None,) + tuple(ISA.FUNCIONES) for u in list(ISA.UBICACIONES) + ["luna"]}
    lin = {k: ISA.linea(0, 0, 60, 30, k) for k in list(ISA.SENALES) + ["no_existe"]}
    inter = {t: _error(ISA.interpretar, t) for t in LETRAS_PRUEBA}
    val = {f"{s}|{t}": _error(ISA.validar_codigo, s, t) for s in ("", "discreto", "caja_conexiones", "tarjeta_ai", "valvula_motor") for t in ("tic", "JB", "xy1", "TICSA6", "ñ")}
    es = {s: ISA.valida_isa51(s) for s in list(ISA.NOMBRE_SIMBOLO) + ["no_existe"]}
    return dict(elementos=el, burbujas=bur, lineas=lin, interpretar=inter, validar=val, valida_isa51=es, claves=list(ISA.ELEMENTOS))


def _con_lazos(rubro: str):
    """Planta del rubro con un lazo típico de cada variable, sus resultados y el equipo donde se agregaron."""
    pl = _planta(rubro)
    eq = EQUIPO[rubro]
    return pl, eq, {v: IN.agregar_lazo(pl, v, eq) for v in IN.TIPICOS}


def _lazos_sanos(rubro: str) -> dict:
    """Textos de instrumentación y mensajes del validador de una planta con los cinco lazos típicos."""
    pl, eq, agregados = _con_lazos(rubro)
    for k in ISA.ELEMENTOS:
        _error(IN.agregar, pl, k, 40.0, 40.0)
    return dict(agregados=[agregados[v]["mensaje"] for v in agregados], agregados_huella=_hash(agregados), datos_huella=_hash(IN.datos(pl)),
                lazos_huella=_hash(IN.lazos(pl)), revisar_lazos=_mensajes(IN.revisar_lazos(pl)),
                lecturas=[IN.lectura(i) for i in pl.instrumentos], validar=_mensajes(V.revisar(pl, "lazos", precedencia=pl.precedencia)),
                revisar=_mensajes(V.revisar_lazos(pl)), errores_texto=_textos_de_error(pl, eq))


def _danar(malo, eq: str, numero: str, tic: str) -> None:
    """Agrega a la planta los instrumentos con letras, ubicación, equipo, señal y mediciones que el validador debe reprochar."""
    malo.instrumentos.append(Instrumento("QQQ", "900", eq))
    malo.instrumentos.append(copy.deepcopy(malo.instrumentos[0]))
    malo.instrumentos.append(Instrumento("TI", "901", eq, ubicacion="luna"))
    malo.instrumentos.append(Instrumento("TI", "902", "ZZ9"))
    malo.instrumentos.append(Instrumento("TI", "903", eq, conexiones=[dict(senal="telepatia", tipo="equipo", destino=eq, parametro=None)]))
    malo.instrumentos.append(Instrumento("TX", "950", eq))
    t2 = Instrumento("TIT", numero, eq)
    t2.conexiones.append(dict(senal="electrica", tipo="instrumento", destino=tic, parametro=None))
    malo.instrumentos.append(t2)


def _lazos_danados(rubro: str) -> dict:
    """Mensajes y pistas del validador de una planta con un lazo sin señales y con instrumentos mal declarados."""
    malo = _planta(rubro)
    eq = EQUIPO[rubro]
    r = IN.agregar_lazo(malo, "temperatura", eq)
    tic = r["controlador"]
    for s in list(IN.buscar(malo, tic).conexiones):
        IN.quitar_senal(malo, IN.clave_senal(tic, s))
    IN.agregar_lazo(malo, "presion", eq)
    _danar(malo, eq, r["numero"], tic)
    return dict(malo_validar=_mensajes(V.revisar(malo, "lazos", precedencia=malo.precedencia)),
                malo_revisar_lazos=_mensajes(IN.revisar_lazos(malo)), malo_datos_huella=_hash(IN.datos(malo)))


def _textos_de_error(pl, eq: str) -> dict:
    """Textos de los errores que lanza instrumentación con una señal, un lazo, un símbolo, unas letras y una ubicación inexistentes."""
    primero = IN.ident(pl.instrumentos[0])
    return {"senal": _error(IN.conectar, pl, primero, "equipo", eq, "telepatia"), "tipico": _error(IN.agregar_lazo, pl, "humedad", eq),
            "clave": _error(IN.agregar, pl, "no_existe", 0.0, 0.0), "editar": _error(IN.editar, pl, primero, dict(letras="QQ1")),
            "ubicacion": _error(IN.editar, pl, primero, dict(ubicacion="luna"))}


def _lazos() -> dict:
    """Textos de instrumentación y mensajes del validador en los cuatro rubros, con lazos sanos y con lazos dañados."""
    salida = {rubro: dict(_lazos_sanos(rubro), **_lazos_danados(rubro)) for rubro in MODS}
    salida["catalogo"] = [[c["clave"], c["nombre"], c["grupo"], c["letras"], c["fuente"], _hash(c["svg"])] for c in IN.catalogo()]
    salida["catalogo_tipicos"] = [[c["variable"], c["nombre"], c["letras"], c["controlador"], _hash(c["svg"])] for c in IN.catalogo_tipicos()]
    salida["nombre_tipico"] = IN.NOMBRE_TIPICO
    return salida


def _taxonomia() -> dict:
    """Fichas, árbol y búsquedas de la taxonomía de equipos."""
    return dict(fichas_huella=_hash(TX.fichas()), fichas=[[f["tipo"], f["familia"], f["familia_nombre"], f["letra"], f["simbolo_nombre"], f["funciones"]] for f in TX.fichas()],
                arbol_huella=_hash(TX.arbol()), buscar=[[f["tipo"] for f in TX.buscar(t)] for t in ("bomba", "secado", "isa", "ISO 10628 filtro", "")],
                grupos=[list(g) for g in TX.GRUPOS], nombres=TX.NOMBRES)


def _citas() -> dict:
    """Fuentes de las plantas de tomate y de agar, referencias de las plantas genéricas y su matriz de compatibilidad."""
    return dict(tomate={i: _hash(PT.fuentes(i)) for i in PT.IDS}, tomate_modelos={i: _hash(PT.fuentes(i)) for i in PT.IDS_MODELOS},
                tomate_base=PT.fuentes("agrozzi"), agar={f"{m}|{t}": _hash(PA.fuentes(f"{m}|{t}")) for m in PA.IDS_MODELOS for t in PA.IDS_TAMANOS},
                agar_base=PA.fuentes("base|mediana"), genericas={i: _hash(PG.planta(i)["referencias_texto"]) for i in PG.IDS_PLANTAS},
                compatibilidad_huella=_hash(PG.matriz_compatibilidad()), compatibilidad_ejemplo=PG.matriz_compatibilidad()[:3])


def _indice() -> dict:
    """CSV que arma fuentes_indice a partir de un índice pequeño, y las fuentes adicionales."""
    with tempfile.TemporaryDirectory() as td:
        md = Path(td) / "00_INDICE_FUENTES_v3.md"
        md.write_text("| `A_2020.pdf` | x | Autor (2020). Título. https://doi.org/10.1000/abc. | nota uno | `abc123` |\n"
                      "| `B_2021.pdf` | x | Otro (2021). Otro título. https://ejemplo.org/b | nota dos | `def456` |\n", encoding="utf-8")
        destino = Path(td) / "salida.csv"
        n = FI.armar_csv(md, destino)
        return dict(filas=n, csv=destino.read_text(encoding="utf-8"), extras=[list(e) for e in FI.EXTRAS])


def generar() -> dict:
    """Todo lo que la etapa 1 debe dejar igual, como un diccionario que se puede guardar en JSON."""
    ref = dict(iso=_simbolos_iso(), isa=_simbolos_isa(), lazos=_lazos(), taxonomia=_taxonomia(), citas=_citas(), indice=_indice())
    return json.loads(json.dumps(ref, ensure_ascii=False, sort_keys=True, default=str))


RUTA_REFERENCIA = Path(__file__).resolve().parent / "referencia" / "catalogos_etapa1.json"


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
