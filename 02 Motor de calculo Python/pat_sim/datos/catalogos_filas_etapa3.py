# Título: Filas de la etapa 3 de los catálogos: plantas, demanda, desafíos, curso y calidad
"""Generadores de filas de la etapa 3 del plan de migración: tipos de demanda y de planta con su cadena de operaciones,
compatibilidad, modelos y tamaños de tomate y agar, estados del material y precedencia, perfiles y distribuciones de demanda,
desafíos, variables de calidad y los parámetros de partida de los rangos del modo curso, los criterios de operación y la síntesis.

Los parámetros de perfiles y distribuciones se guardan en cat_parametro_defecto: en las distribuciones la columna categoria
guarda el significado del parámetro (posición, dispersión, forma). Las variantes antiguas de las plantas de tomate llevan el
prefijo «legada_» en su id para no chocar con los modelos vigentes."""
from __future__ import annotations

from .catalogos_carga import fila_parametro

LIMITE_DESDE_PARAMETRO = {("biomasa", "humedad"): "despacho.humedad_max", ("biomasa", "pci"): "despacho.PCI_min",
                          ("agar", "humedad"): "envasado_agar.humedad_max"}
PREFIJO_LEGADA = "legada_"


def tipos_demanda() -> list[dict]:
    """cat_tipo_demanda: los 10 tipos de demanda de la herramienta docente."""
    from ..catalogos import plantas_genericas as PG
    return [dict(id=d["id"], nombre=d["nombre"], logica=d["logica"], descripcion=d["descripcion"], modulo=d["modulo"],
                 fuente=d["fuente"]) for d in PG._DEMANDAS]


def tipos_planta() -> list[dict]:
    """cat_tipo_planta: los 10 tipos de planta con su demanda por defecto, su producción y sus servicios."""
    from ..catalogos import plantas_genericas as PG
    salida = []
    for p in PG._PLANTAS:
        prod = p.get("produccion") or {}
        salida.append(dict(id=p["id"], nombre=p["nombre"], producto=p["producto"], materia_prima=p["materia_prima"],
                           unidad=p["unidad"], region=p["region"], rubro=p["rubro"], escenario=p["escenario"],
                           demanda_defecto=p["demanda_defecto"], produccion_valor=prod.get("valor"),
                           produccion_unidad=prod.get("unidad", ""), produccion_fuente=prod.get("fuente", ""),
                           servicios=p["servicios"], referencias=list(p["referencias"]),
                           equipos_servicio=list(p.get("equipos_servicio") or ())))
    return salida


def operaciones_tipo() -> list[dict]:
    """cat_operacion_tipo: cadena de operaciones unitarias de cada tipo de planta, en orden."""
    from ..catalogos import plantas_genericas as PG
    return [dict(planta_id=p["id"], orden=i, codigo=o["codigo"], nombre=o["nombre"], funcion=o["funcion"],
                 tipo_equipo=o["tipo_equipo"], estados_entrada=list(o["entrada"]), estado_salida=o["salida"],
                 opcional=o["opcional"], rama=o["rama"], servicios=list(o["servicios"]), alternativas=list(o["alternativas"]),
                 equivalentes=list(o["equivalentes"]), nota=o["nota"])
            for p in PG._PLANTAS for i, o in enumerate(p["operaciones"], 1)]


def compatibilidades() -> list[dict]:
    """cat_compatibilidad: nivel y justificación de las 100 combinaciones planta y demanda, como las da compatibilidad()."""
    from ..catalogos import plantas_genericas as PG
    fuente = PG.REFERENCIAS["sup_compat"]
    return [dict(planta_id=p, demanda_id=d, nivel=PG.compatibilidad(p, d)[0], justificacion=PG.compatibilidad(p, d)[1], fuente=fuente)
            for p in PG.IDS_PLANTAS for d in PG.IDS_DEMANDAS]


def _claves_de_cita(fuentes: dict, citas: dict) -> dict:
    """Clave de cita de cada texto de fuentes; error si un texto no está en el catálogo de citas o está repetido."""
    por_texto: dict[str, list[str]] = {}
    for k, t in citas.items():
        por_texto.setdefault(t, []).append(k)
    salida = {}
    for param, texto in fuentes.items():
        claves = por_texto.get(texto, [])
        if len(claves) != 1:
            raise ValueError(f"La fuente de {param} no corresponde a una sola clave de cita: {claves}")
        salida[param] = claves[0]
    return salida


def _modelo_tomate(m: dict, orden: int, legada: bool) -> dict:
    """Fila de cat_modelo_planta de un modelo vigente de tomate o de una variante antigua."""
    from ..catalogos import plantas_tomate as PT
    resto = {k: v for k, v in m.items() if k not in ("id", "nombre", "corto", "descripcion")}
    fuentes = PT.fuentes(m["id"]) if legada else PT.fuentes_modelo(m["id"])
    resto["citas"] = _claves_de_cita(fuentes, PT.FUENTES)
    return dict(familia="tomate", id=(PREFIJO_LEGADA if legada else "") + m["id"], orden=orden, nombre=m["nombre"], corto=m["corto"],
                descripcion=m["descripcion"], es_base=not legada and m["id"] == PT.MODELO_BASE, vigente=not legada,
                parametros=resto, fuente="")


def _modelo_agar(m: dict, orden: int) -> dict:
    """Fila de cat_modelo_planta de un modelo de agar, con las claves de cita de cada valor."""
    from ..catalogos import plantas_agar as PA
    resto = {k: v for k, v in m.items() if k not in ("id", "nombre", "corto", "descripcion")}
    resto["citas"] = _claves_de_cita(PA.fuentes_modelo(m["id"]), PA.FUENTES)
    return dict(familia="agar", id=m["id"], orden=orden, nombre=m["nombre"], corto=m["corto"], descripcion=m["descripcion"],
                es_base=m["id"] == PA.MODELO_BASE, vigente=True, parametros=resto, fuente="")


def modelos_planta() -> list[dict]:
    """cat_modelo_planta: 10 modelos de tomate, 10 variantes antiguas de tomate y 10 modelos de agar."""
    from ..catalogos import plantas_agar as PA, plantas_tomate as PT
    salida = [_modelo_tomate(m, i, False) for i, m in enumerate(PT._MODELOS, 1)]
    salida += [_modelo_tomate(m, i, True) for i, m in enumerate(PT._VARIANTES, 1)]
    return salida + [_modelo_agar(m, i) for i, m in enumerate(PA._MODELOS, 1)]


def _tamano(familia: str, t: dict, orden: int, cantidad: str, unidad: str, citas: dict) -> dict:
    """Fila de cat_tamano_planta con las claves de cita de la cantidad, los días y las horas por día."""
    return dict(familia=familia, id=t["id"], orden=orden, nombre=t["nombre"], cantidad=t[cantidad], unidad_cantidad=unidad,
                dias=t["dias"], horas_dia=t["horas_dia"], media_t_h=t.get("media_t_h"), descripcion=t["descripcion"],
                citas=[_claves_de_cita(t["fuentes"], citas)[k] for k in (cantidad, "dias", "horas_dia")])


def tamanos_planta() -> list[dict]:
    """cat_tamano_planta: tamaños chica, mediana y grande de las plantas de tomate y de agar."""
    from ..catalogos import plantas_agar as PA, plantas_tomate as PT
    filas = [_tamano("tomate", t, i, "temporada_t", "t de tomate fresco por temporada", PT.FUENTES) for i, t in enumerate(PT._TAMANOS, 1)]
    return filas + [_tamano("agar", t, i, "agar_t_ano", "t de agar por año", PA.FUENTES) for i, t in enumerate(PA._TAMANOS, 1)]


def estados_material() -> list[dict]:
    """cat_estado_material: cadena de estados del material de cada tipo de planta, como la da estados_material()."""
    from ..catalogos import plantas_genericas as PG
    return [dict(e) for pid in PG.IDS_PLANTAS for e in PG.estados_material(pid)]


def precedencias() -> list[dict]:
    """cat_precedencia: estado que acepta y que entrega cada tipo de equipo de los rubros del mantenedor."""
    from . import mantenedor as M
    return [dict(f) for f in M.semilla_precedencia()]


def perfiles_demanda() -> list[dict]:
    """cat_perfil_demanda: perfiles de demanda; generador es el nombre de la función del motor que arma la serie."""
    from ..motor import demanda as D
    return [dict(id=k, nombre=v["nombre"], logica=v["logica"], unidad=v["unidad"], periodo=v["periodo"],
                 inventariable=v["inventariable"], descripcion=v["descripcion"], generador=v["generador"].__name__, fuente="")
            for k, v in D.PERFILES.items()]


def distribuciones_llegada() -> list[dict]:
    """cat_distribucion_llegada: distribuciones de la llegada de materia prima; densidad es el nombre de la función del motor."""
    from ..motor import demanda as D
    return [dict(id=k, nombre=v["nombre"], forma=v["forma"], explicacion=v["explicacion"], explicacion_agar=D.EXPLICACION_AGAR[k],
                 densidad=v["densidad"].__name__, fuente=D._SUP_D) for k, v in D.DISTRIBUCIONES.items()]


def desafios() -> list[dict]:
    """cat_desafio: los dos desafíos de la semilla del mantenedor, con id correlativa."""
    from . import mantenedor as M
    return [dict(id=i, titulo=d["titulo"], enunciado=d["enunciado"], producto=d["producto"], rubro=d["rubro"],
                 demanda=d["demanda"], precios=d["precios"], autor=d["autor"], fecha=None, activo=d["activo"])
            for i, d in enumerate(M.semilla_desafios(), 1)]


def _variable_calidad(rubro: str, orden: int, v) -> dict:
    """Fila de cat_calidad_variable desde una variable de la planta base; la media es la de esa planta."""
    return dict(rubro=rubro, id=v.id, orden=orden, nombre=v.nombre, unidad=v.unidad, lo=v.lo, hi=v.hi,
                limite_desde_parametro=LIMITE_DESDE_PARAMETRO.get((rubro, v.id), ""), sd=v.sd, media_defecto=v.media,
                categoria=v.categoria, fuente_espec=v.fuente_espec, fuente_media=v.fuente_media, decimales=v.decimales)


def variables_calidad() -> list[dict]:
    """cat_calidad_variable: variables de tomate, biomasa (y las de ENplus) y agar, leídas de sus plantas base sin banda de guarda."""
    from ..catalogos import calidad as CQ
    from ..escenarios import agar, agrozzi, pellet
    biomasa = CQ.variables_biomasa(pellet.crear())
    grupos = (("tomate", CQ.variables_tomate(agrozzi.crear())), ("biomasa", biomasa[:2]), ("enplus", biomasa[2:]),
              ("agar", CQ.variables_agar(agar.crear())))
    return [_variable_calidad(r, i, v) for r, vs in grupos for i, v in enumerate(vs, 1)]


def _parametros_perfiles() -> list[dict]:
    """Parámetros de partida de los perfiles de demanda y de las distribuciones de llegada."""
    from ..motor import demanda as D
    f = []
    for k, v in D.PERFILES.items():
        f += [fila_parametro("perfil_demanda", k, c, i, p["valor"], nombre=p["nombre"], unidad=p["unidad"], fuente=p["fuente"],
                             opciones=p["opciones"] or ()) for i, (c, p) in enumerate(v["parametros"].items(), 1)]
    for k, v in D.DISTRIBUCIONES.items():
        f += [fila_parametro("distribucion_llegada", k, c, i, p["valor"], nombre=p["nombre"], unidad=p["unidad"],
                             categoria=p["significado"], fuente=p["fuente"]) for i, (c, p) in enumerate(v["parametros"].items(), 1)]
    return f


def _parametros_curso_y_operacion() -> list[dict]:
    """Parámetros de partida de los rangos del modo curso (sin valor: solo mínimo, máximo y paso) y de los criterios de operación."""
    from ..motor import curso, operacion as OP
    f = []
    for rubro, rangos in curso.RANGOS.items():
        for i, r in enumerate(rangos, 1):
            entero = isinstance(r.minimo, int)
            f.append(fila_parametro("rango_curso", rubro, r.clave, i, None, nombre=r.etiqueta, categoria=r.destino, fuente=r.fuente,
                                    minimo=r.minimo, maximo=r.maximo, paso=r.paso, decimales=0 if entero else None))
    f += [fila_parametro("criterio_operacion", "operacion", k, i, peso, nombre=n, categoria="Supuesto")
          for i, (k, n, peso) in enumerate(OP.CRITERIOS, 1)]
    return f


def _parametros_sintesis() -> list[dict]:
    """Parámetros de partida de la síntesis simple de cada tipo de planta: sólidos, humedad por proceso y nota."""
    from ..motor import sintesis as SI
    f = []
    for planta, d in SI.SIMPLE.items():
        hojas = [("solidos", d["solidos"])] + [(f"x.{p}", v) for p, v in d["x"].items()] + [("nota", d["nota"])]
        f += [fila_parametro("sintesis", planta, c, i, v, categoria="Supuesto") for i, (c, v) in enumerate(hojas, 1)]
    return f


def parametros_defecto_etapa3() -> list[dict]:
    """Filas de cat_parametro_defecto de los ámbitos de la etapa 3."""
    return _parametros_perfiles() + _parametros_curso_y_operacion() + _parametros_sintesis()


GENERADORES = {
    "cat_tipo_demanda": tipos_demanda, "cat_tipo_planta": tipos_planta, "cat_operacion_tipo": operaciones_tipo,
    "cat_compatibilidad": compatibilidades, "cat_modelo_planta": modelos_planta, "cat_tamano_planta": tamanos_planta,
    "cat_estado_material": estados_material, "cat_precedencia": precedencias, "cat_perfil_demanda": perfiles_demanda,
    "cat_distribucion_llegada": distribuciones_llegada, "cat_desafio": desafios, "cat_calidad_variable": variables_calidad,
}
