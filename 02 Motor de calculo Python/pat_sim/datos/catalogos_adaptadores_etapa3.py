# Título: Adaptadores de la etapa 3 de los catálogos: de las filas de cada tabla a la estructura que escribe el código
"""Adaptadores de la etapa 3 del plan de migración: plantas, demanda, desafíos, curso y calidad.

Cada función recibe las filas normalizadas de una tabla cat_* (las que entrega catalogos.leer) y devuelve la misma estructura, con
los mismos valores y los mismos tipos de Python, que hoy está escrita como constante en el módulo del programa. Son la inversa de
catalogos_filas_etapa3.py: los módulos las pasan a catalogos.catalogo(tabla, adaptador, respaldo) y la constante del código queda como
respaldo. Siguen el método de las etapas 1 y 2: cada adaptador tiene nombre propio (la caché de catalogos.catalogo los distingue por
nombre), deja primero las claves que conoce el código en su orden y después las nuevas, y una estructura que depende de dos o más
tablas (las plantas, los perfiles de demanda, los tamaños de planta) la une el módulo que la lee con unida(), que guarda la unión
mientras ninguna de las estructuras adaptadas cambie.

Las columnas jsonb (parámetros de los modelos, servicios de las plantas) no conservan el orden de sus claves en Postgres, así que
cada adaptador arma los diccionarios con las claves en el orden del código y con el tipo de Python que el código escribe. Lo que
ninguna columna guarda queda como en el código: la clave de método de tres perfiles de demanda, la clave de cada función generadora
y de densidad se resuelve por su nombre en motor/demanda.py (GENERADORES y DENSIDADES) y nunca con getattr.
"""
from __future__ import annotations

from typing import Callable, Mapping, Sequence

from . import catalogos_carga as CC
from .catalogos_adaptadores_etapa1 import en_orden

PREFIJO_LEGADA = "legada_"
AMBITO_PERFIL = "perfil_demanda"
AMBITO_DISTRIBUCION = "distribucion_llegada"
AMBITO_RANGO = "rango_curso"
AMBITO_CRITERIO = "criterio_operacion"
AMBITO_SINTESIS = "sintesis"
_UNIONES: dict[str, tuple] = {}


def unida(clave: str, entradas: Sequence, construir: Callable):
    """construir(*entradas) guardado por clave mientras las entradas sean los mismos objetos (la caché de catalogo() entrega siempre
    el mismo objeto de una tabla y versión); si alguna cambia, vuelve a armar la unión."""
    previo = _UNIONES.get(clave)
    if previo is not None and len(previo[0]) == len(entradas) and all(a is b for a, b in zip(previo[0], entradas)):
        return previo[1]
    resultado = construir(*entradas)
    _UNIONES[clave] = (tuple(entradas), resultado)
    return resultado


def _valor(fila: Mapping):
    """Valor de Python con su tipo exacto de una fila con tipo_valor, valor_num y valor_texto."""
    return CC.valor_de(fila["tipo_valor"], fila["valor_num"], fila["valor_texto"])


def _del_ambito(filas: Sequence[dict], ambito: str) -> list[dict]:
    """Filas de cat_parametro_defecto de un ámbito, en su orden de dueño y de parámetro."""
    return sorted((f for f in filas if f["ambito"] == ambito), key=lambda f: (f["dueno"], f["orden"], f["clave"]))


def rubros_mantenedor() -> tuple[str, ...]:
    """Rubros con estados del material en la semilla del mantenedor (los cuatro escenarios de siempre), en el orden del código."""
    from . import mantenedor
    return tuple(dict.fromkeys(e[0] for e in mantenedor._ESTADOS))


def demandas_genericas(filas: Sequence[dict]) -> dict[str, dict]:
    """DEMANDAS de catalogos/plantas_genericas desde cat_tipo_demanda: id a su diccionario (id, nombre, lógica, descripción, módulo y fuente)."""
    from ..catalogos import plantas_genericas
    d = {f["id"]: dict(id=f["id"], nombre=f["nombre"], logica=f["logica"], descripcion=f["descripcion"], modulo=f["modulo"],
                       fuente=f["fuente"]) for f in filas}
    return en_orden(d, plantas_genericas.DEMANDAS)


def tipos_de_planta(filas: Sequence[dict]) -> dict[str, dict]:
    """Datos propios de cada tipo de planta desde cat_tipo_planta: id a su diccionario sin la cadena de operaciones ni los estados, que
    traen cat_operacion_tipo y cat_estado_material y los une plantas_genericas.plantas."""
    from ..catalogos import plantas_genericas
    d = {f["id"]: dict(id=f["id"], nombre=f["nombre"], producto=f["producto"], materia_prima=f["materia_prima"], unidad=f["unidad"],
                       region=f["region"], rubro=f["rubro"], escenario=f["escenario"], demanda_defecto=f["demanda_defecto"],
                       produccion=dict(valor=f["produccion_valor"], unidad=f["produccion_unidad"], fuente=f["produccion_fuente"]),
                       servicios=f["servicios"], referencias=tuple(f["referencias"]), equipos_servicio=tuple(f["equipos_servicio"]))
         for f in filas}
    return en_orden(d, plantas_genericas.PLANTAS)


def _operacion(f: Mapping) -> dict:
    """Operación de una cadena (las claves de _op de plantas_genericas, en su orden) desde una fila de cat_operacion_tipo."""
    return dict(codigo=f["codigo"], nombre=f["nombre"], funcion=f["funcion"], tipo_equipo=f["tipo_equipo"], entrada=tuple(f["estados_entrada"]),
                salida=f["estado_salida"], opcional=f["opcional"], servicios=tuple(f["servicios"]), nota=f["nota"],
                alternativas=tuple(f["alternativas"]), rama=f["rama"], equivalentes=tuple(f["equivalentes"]))


def operaciones_de_planta(filas: Sequence[dict]) -> dict[str, list[dict]]:
    """Cadena de operaciones de cada tipo de planta desde cat_operacion_tipo: planta a lista de operaciones, por su orden."""
    from ..catalogos import plantas_genericas
    por: dict[str, list[dict]] = {}
    for f in sorted(filas, key=lambda f: (f["planta_id"], f["orden"])):
        por.setdefault(f["planta_id"], []).append(_operacion(f))
    return en_orden(por, plantas_genericas.PLANTAS)


def estados_de_rubro(filas: Sequence[dict]) -> dict[str, list[tuple]]:
    """Estados del material de cada rubro desde cat_estado_material: rubro a lista de (código, nombre, etapa), por su orden. Los usan los
    tipos de planta cuyo rubro no está en la semilla del mantenedor."""
    por: dict[str, list[tuple]] = {}
    for f in sorted(filas, key=lambda f: (f["rubro"], f["orden"], f["codigo"])):
        por.setdefault(f["rubro"], []).append((f["codigo"], f["nombre"], f["etapa"]))
    return por


def compatibilidades(filas: Sequence[dict]) -> dict[tuple[str, str], tuple[int, str]]:
    """Compatibilidad de cada combinación desde cat_compatibilidad: (planta, demanda) a (nivel, justificación), como la da compatibilidad()."""
    return {(f["planta_id"], f["demanda_id"]): (f["nivel"], f["justificacion"]) for f in sorted(filas, key=lambda f: (f["planta_id"], f["demanda_id"]))}


def simbolos_propios(filas: Sequence[dict]) -> dict[str, str]:
    """SIMBOLO_PROPIO de catalogos/plantas_genericas desde cat_equipo: tipo de equipo con clase propia a su símbolo ISO 10628; no entran
    los iso_, las versiones simples ni la alimentación genérica."""
    from ..catalogos import plantas_genericas
    d = {f["tipo"]: f["simbolo"] for f in filas
         if f["clase_en_codigo"] and not f["tipo"].startswith(("iso_", "simple_")) and f["tipo"] != "alimentacion_generica"}
    return en_orden(d, plantas_genericas.SIMBOLO_PROPIO)


def estados_del_mantenedor(filas: Sequence[dict]) -> list[dict]:
    """Resultado de mantenedor.semilla_estados desde cat_estado_material: las filas de los rubros de la semilla, en el orden del código,
    con el orden como entero cuando lo es."""
    rubros = rubros_mantenedor()
    propias = [f for f in filas if f["rubro"] in rubros]
    propias.sort(key=lambda f: (rubros.index(f["rubro"]), f["orden"], f["codigo"]))
    return [dict(rubro=f["rubro"], orden=int(f["orden"]) if float(f["orden"]).is_integer() else f["orden"], codigo=f["codigo"], nombre=f["nombre"],
                 etapa=f["etapa"], fuente=f["fuente"]) for f in propias]


def precedencias_del_mantenedor(filas: Sequence[dict]) -> list[dict]:
    """Resultado de mantenedor.semilla_precedencia desde cat_precedencia: las filas en el orden del código y las nuevas al final."""
    from . import mantenedor
    orden = {(f["rubro"], f["tipo"]): i for i, f in enumerate(mantenedor.semilla_precedencia())}
    ordenadas = sorted(filas, key=lambda f: (orden.get((f["rubro"], f["tipo"]), len(orden)), f["rubro"], f["tipo"]))
    return [dict(rubro=f["rubro"], tipo=f["tipo"], acepta=f["acepta"], entrega=f["entrega"], opcional=f["opcional"], fuente=f["fuente"])
            for f in ordenadas]


def desafios_del_mantenedor(filas: Sequence[dict]) -> list[dict]:
    """Resultado de mantenedor.semilla_desafios desde cat_desafio: los desafíos por su id, con las claves de la semilla."""
    return [dict(titulo=f["titulo"], producto=f["producto"], rubro=f["rubro"], enunciado=f["enunciado"], autor=f["autor"], activo=f["activo"],
                 demanda=f["demanda"], precios=f["precios"]) for f in sorted(filas, key=lambda f: f["id"])]


def demanda_mensual_agar(filas: Sequence[dict]) -> tuple[float, ...]:
    """AGAR_DEMANDA_T del mantenedor desde cat_desafio: la demanda mensual de agar del desafío en blanco (doce valores)."""
    from . import mantenedor
    f = next((f for f in filas if f["titulo"] == mantenedor.TITULO_DESAFIO_AGAR), None)
    valores = tuple(float(v) for v in f["demanda"]["valores"]) if f else mantenedor.AGAR_DEMANDA_T
    if len(valores) != len(mantenedor.AGAR_DEMANDA_T):
        raise ValueError(f"La demanda mensual de agar debe tener {len(mantenedor.AGAR_DEMANDA_T)} valores y trae {len(valores)}")
    return valores


def perfiles_demanda(filas: Sequence[dict]) -> dict[str, dict]:
    """Datos propios de cada perfil de demanda desde cat_perfil_demanda: id a nombre, lógica, unidad, período, si es inventariable, descripción
    y función generadora (por su nombre en motor/demanda.GENERADORES), más la clave de método de los tres perfiles de mercado que la tienen
    en el código. Los parámetros los trae cat_parametro_defecto (parametros_de_perfil) y los une motor/demanda.perfiles."""
    from ..motor import demanda
    d = {}
    for f in filas:
        if f["generador"] not in demanda.GENERADORES:
            raise ValueError(f"El generador {f['generador']!r} del perfil {f['id']} no existe en motor/demanda.py")
        e = dict(nombre=f["nombre"], logica=f["logica"], unidad=f["unidad"], periodo=f["periodo"], inventariable=f["inventariable"],
                 descripcion=f["descripcion"], generador=demanda.GENERADORES[f["generador"]])
        if "metodo" in demanda.PERFILES.get(f["id"], {}):
            e["metodo"] = demanda.PERFILES[f["id"]]["metodo"]
        d[f["id"]] = e
    return en_orden(d, demanda.PERFILES)


def parametros_de_perfil(filas: Sequence[dict]) -> dict[str, dict[str, dict]]:
    """Parámetros de cada perfil de demanda desde cat_parametro_defecto (ámbito perfil_demanda): perfil a clave a valor, unidad, fuente,
    nombre y opciones (tupla o None)."""
    from ..motor import demanda
    d: dict[str, dict] = {}
    for f in _del_ambito(filas, AMBITO_PERFIL):
        d.setdefault(f["dueno"], {})[f["clave"]] = dict(valor=_valor(f), unidad=f["unidad"], fuente=f["fuente"], nombre=f["nombre"],
                                                         opciones=tuple(f["opciones"]) if f["opciones"] else None)
    return en_orden(d, demanda.PERFILES)


def distribuciones_de_llegada(filas: Sequence[dict]) -> dict[str, dict]:
    """Datos propios de cada distribución de llegada desde cat_distribucion_llegada: id a nombre, función de densidad (por su nombre en
    motor/demanda.DENSIDADES), forma y explicación. Los parámetros los trae cat_parametro_defecto (parametros_de_distribucion)."""
    from ..motor import demanda
    d = {}
    for f in filas:
        if f["densidad"] not in demanda.DENSIDADES:
            raise ValueError(f"La densidad {f['densidad']!r} de la distribución {f['id']} no existe en motor/demanda.py")
        d[f["id"]] = dict(nombre=f["nombre"], densidad=demanda.DENSIDADES[f["densidad"]], forma=f["forma"], explicacion=f["explicacion"])
    return en_orden(d, demanda.DISTRIBUCIONES)


def explicaciones_de_agar(filas: Sequence[dict]) -> dict[str, str]:
    """EXPLICACION_AGAR de motor/demanda desde cat_distribucion_llegada: id de la distribución a su explicación dicha para el alga seca."""
    from ..motor import demanda
    return en_orden({f["id"]: f["explicacion_agar"] for f in filas}, demanda.EXPLICACION_AGAR)


def parametros_de_distribucion(filas: Sequence[dict]) -> dict[str, dict[str, dict]]:
    """Parámetros de cada distribución desde cat_parametro_defecto (ámbito distribucion_llegada): distribución a clave a valor, nombre,
    significado (la columna categoria), unidad y fuente."""
    from ..motor import demanda
    d: dict[str, dict] = {}
    for f in _del_ambito(filas, AMBITO_DISTRIBUCION):
        d.setdefault(f["dueno"], {})[f["clave"]] = dict(valor=_valor(f), nombre=f["nombre"], significado=f["categoria"], unidad=f["unidad"],
                                                         fuente=f["fuente"])
    return en_orden(d, demanda.DISTRIBUCIONES)


def rangos_del_curso(filas: Sequence[dict]) -> dict[str, list]:
    """RANGOS de motor/curso desde cat_parametro_defecto (ámbito rango_curso): rubro a lista de Rango. El mínimo, el máximo y el paso son
    enteros si la columna decimales es 0 y reales en otro caso."""
    from ..motor import curso
    d: dict[str, list] = {}
    for f in _del_ambito(filas, AMBITO_RANGO):
        conv = int if f["decimales"] == 0 else float
        d.setdefault(f["dueno"], []).append(curso.Rango(f["clave"], f["nombre"], conv(f["minimo"]), conv(f["maximo"]), conv(f["paso"]),
                                                       f["categoria"], f["fuente"]))
    return en_orden(d, curso.RANGOS)


def criterios_de_operacion(filas: Sequence[dict]) -> list[tuple]:
    """CRITERIOS de motor/operacion desde cat_parametro_defecto (ámbito criterio_operacion): lista de (clave, nombre, peso), por su orden."""
    return [(f["clave"], f["nombre"], _valor(f)) for f in _del_ambito(filas, AMBITO_CRITERIO)]


def sintesis_simple(filas: Sequence[dict]) -> dict[str, dict]:
    """SIMPLE de motor/sintesis desde cat_parametro_defecto (ámbito sintesis): tipo de planta a sólidos, humedad por proceso (x) y nota."""
    from ..motor import sintesis
    d: dict[str, dict] = {}
    for f in _del_ambito(filas, AMBITO_SINTESIS):
        p = d.setdefault(f["dueno"], dict(solidos=None, x={}, nota=""))
        if f["clave"].startswith("x."):
            p["x"][f["clave"][2:]] = _valor(f)
        else:
            p[f["clave"]] = _valor(f)
    return en_orden(d, sintesis.SIMPLE)


def _modelos_de(filas: Sequence[dict], familia: str, vigente: bool) -> list[dict]:
    """Filas de cat_modelo_planta de una familia, vigentes o antiguas, por su orden."""
    return sorted((f for f in filas if f["familia"] == familia and f["vigente"] == vigente), key=lambda f: f["orden"])


def _ficha_tomate(f: Mapping, campos: Sequence[tuple]) -> dict:
    """Diccionario de un modelo o variante de tomate con sus claves en el orden del código y el tipo de Python de cada valor."""
    p = f["parametros"]
    d = dict(id=f["id"].removeprefix(PREFIJO_LEGADA), nombre=f["nombre"], corto=f["corto"])
    d.update({c: tipo(p[c]) for c, tipo in campos})
    d["descripcion"] = f["descripcion"]
    return d


CAMPOS_MODELO_TOMATE = (("brix", float), ("quiebre", str), ("T_quiebre", float), ("evaporador", str), ("tvr", bool), ("N", int))
CAMPOS_VARIANTE_TOMATE = (("temporada_t", float), ("dias", int), ("horas_dia", float)) + CAMPOS_MODELO_TOMATE
CAMPOS_MODELO_AGAR = (("naoh", float), ("Tbano", float), ("Text", float), ("cext", float), ("xgel", float), ("rend", float))


def modelos_tomate(filas: Sequence[dict]) -> dict[str, dict]:
    """MODELOS de catalogos/plantas_tomate desde cat_modelo_planta: los 10 modelos vigentes de tomate, id a diccionario."""
    from ..catalogos import plantas_tomate
    d = {f["id"]: _ficha_tomate(f, CAMPOS_MODELO_TOMATE) for f in _modelos_de(filas, "tomate", True)}
    return en_orden(d, plantas_tomate.MODELOS)


def variantes_tomate(filas: Sequence[dict]) -> dict[str, dict]:
    """_LEGADAS de catalogos/plantas_tomate desde cat_modelo_planta: las 10 variantes antiguas de tomate (el id sin el prefijo legada_)."""
    from ..catalogos import plantas_tomate
    d = {f["id"].removeprefix(PREFIJO_LEGADA): _ficha_tomate(f, CAMPOS_VARIANTE_TOMATE) for f in _modelos_de(filas, "tomate", False)}
    return en_orden(d, plantas_tomate._LEGADAS)


def modelos_agar(filas: Sequence[dict]) -> dict[str, dict]:
    """MODELOS de catalogos/plantas_agar desde cat_modelo_planta: los 10 modelos de agar, id a diccionario con la tupla de cambios."""
    from ..catalogos import plantas_agar
    d = {}
    for f in _modelos_de(filas, "agar", True):
        p = f["parametros"]
        e = dict(id=f["id"], nombre=f["nombre"], corto=f["corto"], etiqueta=p["etiqueta"], descripcion=f["descripcion"], cambios=tuple(p["cambios"]))
        e.update({c: tipo(p[c]) for c, tipo in CAMPOS_MODELO_AGAR})
        d[f["id"]] = e
    return en_orden(d, plantas_agar.MODELOS)


def _citas_de(filas: Sequence[dict], familia: str, vigente: bool, referencia: Mapping) -> dict[str, dict[str, str]]:
    """Claves de cita de cada valor de los modelos de una familia: id del modelo a parámetro a clave de cat_cita."""
    d = {f["id"].removeprefix(PREFIJO_LEGADA): {k: str(v) for k, v in f["parametros"]["citas"].items()} for f in _modelos_de(filas, familia, vigente)}
    return en_orden(d, referencia)


def citas_de_modelos_tomate(filas: Sequence[dict]) -> dict[str, dict[str, str]]:
    """Clave de cita de los °Brix, el quiebre y el evaporador de cada modelo vigente de tomate, desde cat_modelo_planta."""
    from ..catalogos import plantas_tomate
    return _citas_de(filas, "tomate", True, plantas_tomate.MODELOS)


def citas_de_variantes_tomate(filas: Sequence[dict]) -> dict[str, dict[str, str]]:
    """Clave de cita de los seis valores de cada variante antigua de tomate, desde cat_modelo_planta."""
    from ..catalogos import plantas_tomate
    return _citas_de(filas, "tomate", False, plantas_tomate._LEGADAS)


def citas_de_modelos_agar(filas: Sequence[dict]) -> dict[str, dict[str, str]]:
    """Clave de cita de cada valor de los modelos de agar (y de su combinación), desde cat_modelo_planta."""
    from ..catalogos import plantas_agar
    return _citas_de(filas, "agar", True, plantas_agar.MODELOS)


def _tamano(f: Mapping, cantidad: str) -> dict:
    """Tamaño de planta sin las fuentes: id, nombre, cantidad, días, horas por día y descripción, más la media horaria si es de tomate y
    las tres claves de cita (cantidad, días y horas), que une plantas_tomate.tamanos o plantas_agar.tamanos con cat_cita."""
    d = dict(id=f["id"], nombre=f["nombre"])
    d.update({cantidad: float(f["cantidad"]), "dias": int(f["dias"]), "horas_dia": float(f["horas_dia"]), "descripcion": f["descripcion"]})
    if f["media_t_h"] is not None:
        d["media_t_h"] = float(f["cantidad"]) / (int(f["dias"]) * float(f["horas_dia"]))
    d["citas"] = tuple(f["citas"])
    return d


def tamanos_tomate(filas: Sequence[dict]) -> dict[str, dict]:
    """Tamaños de planta de tomate desde cat_tamano_planta, sin las fuentes (llevan sus claves de cita): id a diccionario, por su orden."""
    return {f["id"]: _tamano(f, "temporada_t") for f in sorted(filas, key=lambda f: f["orden"]) if f["familia"] == "tomate"}


def tamanos_agar(filas: Sequence[dict]) -> dict[str, dict]:
    """Tamaños de planta de agar desde cat_tamano_planta, sin las fuentes (llevan sus claves de cita): id a diccionario, por su orden."""
    return {f["id"]: _tamano(f, "agar_t_ano") for f in sorted(filas, key=lambda f: f["orden"]) if f["familia"] == "agar"}


def con_fuentes(tamanos: Mapping[str, dict], citas: Mapping[str, str], cantidad: str) -> dict[str, dict]:
    """Tamaños de planta con el texto de la fuente de la cantidad, los días y las horas por día, tomado de las citas por sus tres claves."""
    salida = {}
    for k, t in tamanos.items():
        d = {c: v for c, v in t.items() if c != "citas"}
        d["fuentes"] = dict(zip((cantidad, "dias", "horas_dia"), (citas[c] for c in t["citas"])))
        salida[k] = d
    return salida


def _clave_calidad(f: Mapping) -> tuple[str, str]:
    """Clave de una variable de calidad: (rubro de la tabla, id)."""
    return f["rubro"], f["id"]


def especificaciones_calidad(filas: Sequence[dict]) -> dict[tuple[str, str], dict]:
    """Datos fijos de cada variable de calidad desde cat_calidad_variable: (rubro de la tabla, id) a nombre, unidad, límites, desviación,
    categoría, fuentes, decimales y el parámetro del que sale el límite (vacío si el límite es fijo). La media sale del balance de la planta."""
    return {_clave_calidad(f): dict(nombre=f["nombre"], unidad=f["unidad"], lo=f["lo"], hi=f["hi"], sd=f["sd"], categoria=f["categoria"],
                                    fuente_espec=f["fuente_espec"], fuente_media=f["fuente_media"], decimales=f["decimales"],
                                    limite_desde_parametro=f["limite_desde_parametro"]) for f in sorted(filas, key=lambda f: (f["rubro"], f["orden"]))}
