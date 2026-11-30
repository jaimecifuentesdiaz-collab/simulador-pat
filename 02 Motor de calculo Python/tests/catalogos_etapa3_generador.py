# Título: Generador de la referencia de la etapa 3 de los catálogos (plantas, demanda, desafíos, curso y calidad)
"""Genera el diccionario de referencia de la etapa 3: tipos de planta y de demanda con su compatibilidad, estados y precedencia, modelos
y tamaños de las plantas de tomate y de agar, series de demanda de los diez perfiles y de las diez distribuciones de llegada, desafíos
de la semilla, asignaciones de un curso, variantes del modo curso, criterios de evaluación, variables de calidad y control estadístico
de la operación, y la planta automática de un tipo con balance simplificado. Solo usa los nombres públicos que existían antes de la
etapa, para que se pueda correr contra el código original.

La referencia (tests/referencia/catalogos_etapa3.json) se generó con el código de antes de la etapa 3 (27-11-2026), cuando los módulos
leían sus constantes; test_catalogos_etapa3.py compara contra ella lo que entregan los módulos en los tres orígenes de los catálogos.
Para regenerarla a propósito (solo si cambia a propósito una cifra del programa): python3 catalogos_etapa3_generador.py --guardar"""
import hashlib
import json
import tempfile
from pathlib import Path

from catalogos_etapa2_generador import diferencias, redondear

RUTA_REFERENCIA = Path(__file__).resolve().parent / "referencia" / "catalogos_etapa3.json"
IDENTIFICADORES = ("ana.perez", "Luis Soto", "est001", "est002", "maria", "curso-demo-7")
CURSO = "Curso de prueba 2026"


def _hash(t) -> str:
    """sha256 de un texto o, si es otra cosa, de su JSON ordenado (para estructuras grandes que se comparan por huella)."""
    if not isinstance(t, str):
        t = json.dumps(redondear(t), ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _limpio(filas) -> list:
    """Filas de la base sin los campos que cambian en cada corrida (id, fecha y modificado)."""
    return [{k: v for k, v in f.items() if k not in ("id", "fecha", "modificado")} for f in filas]


def _plantas() -> dict:
    """Tipos de planta y de demanda, compatibilidad, estados, precedencia y símbolo de cada equipo de las cadenas de operaciones."""
    from pat_sim.catalogos import plantas_genericas as PG
    from pat_sim.motor import precedencia as PR
    ids, tipos = list(PG.IDS_PLANTAS), sorted({o["tipo_equipo"] for p in PG.PLANTAS.values() for o in p["operaciones"]})
    return dict(
        plantas={p: _hash(PG.planta(p)) for p in ids}, demandas={d: _hash(PG.demanda(d)) for d in PG.IDS_DEMANDAS},
        ids=[ids, list(PG.IDS_DEMANDAS), list(PG.EXISTENTES)],
        compatibilidad={f"{p}|{d}": list(PG.compatibilidad(p, d)) for p in ids for d in PG.IDS_DEMANDAS},
        matriz=_hash(PG.matriz_compatibilidad()), combinaciones={str(n): PG.combinaciones(n) for n in (0, 1, 2)},
        estados={p: _hash(PG.estados_material(p)) for p in ids}, precedencia={p: _hash(PG.precedencia(p)) for p in ids},
        tabla={p: _hash(PG.tabla_precedencia(p)) for p in ids}, tabla_plantas=_hash(PR.tabla_plantas()),
        cobertura=_hash(PR.cobertura()), simbolos={t: [PG.simbolo_de(t), list(PG.familia_de(t))] for t in tipos},
        referencias=_hash(PG.REFERENCIAS))


def _planta_equipos(pl) -> str:
    """Huella de los parámetros de una planta (valor, fuente y justificación de cada parámetro de cada equipo) y de sus nombres."""
    return _hash({k: [e.tipo, e.nombre, {c: [p.valor, p.fuente, p.justificacion] for c, p in e.params.items()}] for k, e in pl.equipos.items()})


def _tomate() -> dict:
    """Modelos, tamaños y variantes de las plantas de tomate: las 10 ids viejas y las 30 compuestas."""
    from pat_sim.catalogos import plantas_tomate as PT
    ids = list(PT.IDS) + PT.combinaciones() + list(PT.IDS_MODELOS)
    return dict(
        variantes={i: _hash([PT.variante(i), PT.fuentes(i), PT.kw_escenario(i), PT.capacidad_media_t_h(i), PT.es_base(i), PT.separar_id(i),
                             PT.traducir(i)]) for i in ids},
        tablas=_hash([PT.tabla(), PT.tabla_modelos(), PT.tabla_tamanos()]), combinaciones=PT.combinaciones(),
        ids=[list(PT.IDS), list(PT.IDS_MODELOS), list(PT.IDS_TAMANOS)], viejas={i: [PT.es_legada(i), PT.es_solo_legada(i)] for i in ids},
        id_compuesta={f"{m}|{t}": PT.id_compuesta(m, t) for m in PT.IDS_MODELOS for t in PT.IDS_TAMANOS},
        escenarios={i: _planta_equipos(PT.crear_escenario(i, capacidades=False)) for i in ("cold36_tvr4|grande", "hot28_me3|chica", "grande_36cb")},
        citas=_hash(PT.FUENTES), pertenece={i: i in PT.VARIANTES for i in ["agrozzi", "agrozzi|chica", "no_existe", "pequena_28"]})


def _agar() -> dict:
    """Modelos, tamaños y variantes de las plantas de agar con su alga por año y los parámetros que el modelo cambia."""
    from pat_sim.catalogos import plantas_agar as PA
    ids = PA.combinaciones() + list(PA.IDS_MODELOS)
    return dict(
        variantes={i: _hash([PA.variante(i), PA.fuentes(i), PA.kw_escenario(i), PA.es_base(i), PA.separar_id(i), PA.es_variante(i)]) for i in ids},
        tablas=_hash([PA.tabla_modelos(), PA.tabla_tamanos()]), combinaciones=PA.combinaciones(),
        ids=[list(PA.IDS_MODELOS), list(PA.IDS_TAMANOS)],
        alga={m: PA.alga_por_agar(m) for m in PA.IDS_MODELOS},
        escenarios={i: _planta_equipos(PA.crear_escenario(i, capacidades=False)) for i in ("alcali_fuerte|chica", "intensivo|grande", "base|mediana")},
        citas=_hash(PA.FUENTES))


def _calidad() -> dict:
    """Variables de calidad y acciones correctivas de cada rubro con sus medias, límites, desviaciones y fuentes."""
    from pat_sim.catalogos import calidad as Q
    from pat_sim.escenarios import agar, agrozzi, chip, lena, pellet
    salida = {}
    for nombre, mod in dict(agrozzi=agrozzi, pellet=pellet, chip=chip, lena=lena, agar=agar).items():
        pl = mod.crear()
        salida[nombre] = dict(variables=[v.a_dict() for v in Q.variables(pl)], acciones=_hash(Q.acciones(pl)),
                              espec=[v.especificacion() for v in Q.variables(pl)])
    return salida


def _demanda() -> dict:
    """Series de los diez perfiles de demanda y de las diez distribuciones de llegada de tomate y de agar."""
    from pat_sim.motor import demanda as DM
    perfiles = {k: _hash(DM.generar(k)) for k in DM.PERFILES}
    dist = {d: _hash([DM.parametros_distribucion(d), DM.pesos_distribucion(76, d), DM.nombre_distribucion(d), DM.nombre_distribucion(d, "agar"),
                      DM.DISTRIBUCIONES[d]["nombre"], DM.DISTRIBUCIONES[d]["explicacion"], DM.EXPLICACION_AGAR[d]]) for d in DM.IDS_DISTRIBUCIONES}
    tomate = {d: _hash(DM.llegada_tomate("agrozzi", d, semilla=5, perdida_1pct=False)) for d in DM.IDS_DISTRIBUCIONES}
    agar = {d: _hash(DM.llegada_agar("base", d, semilla=5)) for d in DM.IDS_DISTRIBUCIONES}
    return dict(perfiles=perfiles, distribuciones=dist, tomate=tomate, agar=agar, listar=_hash(DM.listar_perfiles()),
                defecto={k: DM.parametros_defecto(k) for k in DM.PERFILES}, ids=list(DM.IDS_DISTRIBUCIONES),
                agar_chica=_hash(DM.llegada("agar", "alcali_suave|chica", "weibull", semilla=3)),
                tomate_chica=_hash(DM.llegada("tomate", "hot28_me3|chica", "bimodal", semilla=3)))


def _desafios() -> dict:
    """Desafíos de la semilla, los que arma la demanda, y su siembra y lectura desde la base."""
    from pat_sim.datos import mantenedor as M
    from pat_sim.datos.bd import BaseDatos
    from pat_sim.motor import demanda as DM
    with tempfile.TemporaryDirectory() as td:
        bd = BaseDatos(Path(td) / "d.db")
        sembrado = M.sembrar(bd)
        filas = _limpio(M.mantenedor(bd).listar_desafios())
        obtenido = {t: M.obtener("desafio", t, bd=None) for t in ("Planta basada en Agrozzi: pasta de tomate", "Secado de agar agar (desafío en blanco)")}
    res = DM.llegada_tomate("agrozzi", "normal", semilla=2, perdida_1pct=False)
    return dict(semilla=_hash(M.semilla_desafios()), sembrado=sembrado, filas=_hash(filas), obtenido=_hash(obtenido),
                tomate=_hash(DM.desafio_tomate(res, "Ana")), agar=_hash(DM.desafio_agar(DM.llegada_agar("base", "uniforme", semilla=2), "Luis")),
                agar_mensual=_hash(DM.generar("mercado_agar")["serie"]))


def _asignaciones() -> dict:
    """Compatibilidad de la base, combinaciones por familia y el reparto al azar y manual de un curso de 12 estudiantes."""
    from pat_sim.datos import genericos as GE
    from pat_sim.datos.bd import BaseDatos
    with tempfile.TemporaryDirectory() as td:
        g = GE.BaseGenericos(BaseDatos(Path(td) / "g.db"))
        cid = g.crear_curso(CURSO)
        g.cargar_estudiantes(cid, "\n".join(f"est{i:03d};Estudiante {i}" for i in range(12)))
        salida = dict(contar=g.contar(), compat=_hash(_limpio(g.compatibilidad())), combos={f: _hash(g.combinaciones(1, f)) for f in GE.FAMILIAS},
                      tomate=_hash(_limpio(g.compatibilidad_tomate())), agar=_hash(_limpio(g.compatibilidad_agar())))
        for familia in GE.FAMILIAS:
            r = g.asignar_al_azar(cid, semilla=11, familia=familia)
            salida[f"azar_{familia}"] = _hash(_limpio(r["asignaciones"]))
            salida[f"avisos_{familia}"] = [r["avisos"], r["combinaciones"], r["repetidas"]]
        a = g.asignar(cid, "est000", "tomate", "agricola_tomate")
        salida["manual"] = _hash(_limpio([a["asignacion"]]))
        salida["detalle"] = _hash(_limpio(g.asignaciones(cid)))
    return salida


def _curso_y_operacion() -> dict:
    """Variantes del modo curso de cada rubro, criterios de la evaluación y la operación por turnos con su laboratorio y puntaje."""
    from pat_sim.escenarios import agrozzi, pellet
    from pat_sim.motor import curso as CU, operacion as OP
    from pat_sim.motor.resumen import resumen_planta
    variantes = {f"{r}|{i}": CU.variante(i, r, CURSO) for r in CU.RANGOS for i in IDENTIFICADORES}
    salida = dict(variantes=_hash(variantes), rubros=list(CU.RANGOS), criterios=[list(c) for c in OP.CRITERIOS],
                  rangos={r: [[x.clave, x.etiqueta, x.minimo, x.maximo, x.paso, x.destino, x.fuente] for x in v] for r, v in CU.RANGOS.items()})
    for nombre, mod in dict(tomate=agrozzi, pellet=pellet).items():
        pl = mod.crear()
        r, op = resumen_planta(pl), OP.Operacion(rubro=pl.rubro, semilla=OP.semilla_texto("ana"))
        for _ in range(8):
            OP.tomar_muestra(op, pl)
            OP.correr_turno(op, pl, 0.9, None, "ninguno", r)
        salida[nombre] = dict(turnos=_hash(op.turnos), lab=_hash(op.lab), puntaje=_hash(OP.finalizar(op, pl)))
    return salida


def _sintesis() -> dict:
    """Planta automática de un tipo con balance simplificado y de uno con equipos propios: decisiones, supuestos y cierre del balance."""
    from pat_sim.motor import sintesis as SI
    salida = {}
    for pid in ("jugo_manzana", "pellet"):
        pl = SI.armar_planta(pid, alternativas=False)
        inf = SI.informe(pl)
        salida[pid] = dict(informe=_hash(inf), equipos=_planta_equipos(pl), producto=SI.producto_final(pl), cierres=_hash(pl.cierres()))
    return salida


def generar() -> dict:
    """Todo lo que la etapa 3 debe dejar igual, como un diccionario que se puede guardar en JSON."""
    ref = dict(plantas=_plantas(), tomate=_tomate(), agar=_agar(), calidad=_calidad(), demanda=_demanda(), desafios=_desafios(),
               asignaciones=_asignaciones(), curso=_curso_y_operacion(), sintesis=_sintesis())
    return json.loads(json.dumps(ref, ensure_ascii=False, sort_keys=True, default=str))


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
