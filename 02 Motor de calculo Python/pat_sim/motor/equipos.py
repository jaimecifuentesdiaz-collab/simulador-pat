# Título: Clase base de los equipos
"""Clase base de los equipos: puertos, parámetros con fuente, símbolo ISO 10628 y balance."""
from __future__ import annotations
from dataclasses import dataclass, field
from .corrientes import Corriente, Residual

CATEGORIAS_PARAM = ("Agrozzi", "Fabricante", "Literatura", "Tabla", "Oficial", "Derivado", "Supuesto", "Usuario")


@dataclass
class Parametro:
    clave: str
    nombre: str
    valor: float | bool | int | str
    unidad: str = ""
    categoria: str = "Supuesto"
    fuente: str = ""
    justificacion: str = ""
    minimo: float | None = None
    maximo: float | None = None

    def a_dict(self) -> dict:
        """Copia del diccionario de atributos del parámetro."""
        return self.__dict__.copy()


@dataclass
class Puerto:
    nombre: str
    tipo: str
    descripcion: str = ""


@dataclass
class Sumidero:
    """Corriente fría que puede recibir calor recuperado."""
    nombre: str
    equipo: str
    T_in: float
    T_out: float
    CP: float

    @property
    def Q(self) -> float:
        """Calor del sumidero: CP por la diferencia entre la temperatura de salida y la de entrada."""
        return self.CP * (self.T_out - self.T_in)


@dataclass
class Resultado:
    salidas: dict[str, Corriente] = field(default_factory=dict)
    servicios: dict[str, float] = field(default_factory=dict)
    residuales: list[Residual] = field(default_factory=list)
    sumideros: list[Sumidero] = field(default_factory=list)
    energia_in: list[tuple[str, float]] = field(default_factory=list)
    energia_out: list[tuple[str, float]] = field(default_factory=list)
    detalle: dict = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)

    def cierre_energia(self) -> float:
        """Cierre del balance de energía: suma de las energías de entrada menos la suma de las de salida."""
        return sum(v for _, v in self.energia_in) - sum(v for _, v in self.energia_out)


class Equipo:
    """Clase base. Cada tipo de equipo define su símbolo, sus puertos, sus parámetros y su balance."""
    tipo = "equipo"
    nombre_tipo = "Equipo"
    rubro = "general"
    iso_categoria = 20
    iso_letra = "A"
    simbolo = "equipo_general"
    entradas: list[Puerto] = []
    salidas: list[Puerto] = []
    params_base: list[Parametro] = []
    descripcion = ""

    def __init__(self, id: str, nombre: str | None = None, x: float = 0, y: float = 0, **valores):
        """Crea el equipo con su identificador, nombre (por defecto el del tipo), posición (x, y) y una copia de los parámetros base; agrega los de restricciones si tiene capacidad y aplica los valores dados."""
        self.id = id
        self.nombre = nombre or self.nombre_tipo
        self.x, self.y = x, y
        self.params: dict[str, Parametro] = {p.clave: Parametro(**p.a_dict()) for p in self.params_base}
        if "capacidad" in self.params:
            for p in params_restricciones():
                self.params.setdefault(p.clave, p)
        for k, v in valores.items():
            self.set(k, v)
        self.resultado: Resultado | None = None

    def set(self, clave, valor, **meta):
        """Asigna valor al parámetro clave y actualiza sus metadatos con meta; levanta KeyError si el parámetro no existe."""
        if clave not in self.params:
            raise KeyError(f"{self.id}: parámetro desconocido {clave}")
        p = self.params[clave]
        p.valor = valor
        for k, v in meta.items():
            setattr(p, k, v)

    def v(self, clave):
        """Valor actual del parámetro clave."""
        return self.params[clave].valor

    @property
    def etiqueta(self) -> str:
        """Etiqueta ISO 10628 (letra código + número), por ejemplo W4."""
        return self.id

    def calcular(self, ent: dict[str, Corriente]) -> Resultado:
        """Calcula el balance del equipo a partir de las corrientes de entrada; cada tipo de equipo lo implementa (en la clase base levanta NotImplementedError)."""
        raise NotImplementedError

    def capacidad_efectiva(self) -> float | None:
        """Capacidad nominal × estado del equipo (t/h), como la capacidad efectiva del simulador del profesor."""
        if "capacidad" not in self.params or not self.params["capacidad"].valor:
            return None
        estado = self.params["estado"].valor if "estado" in self.params and self.params["estado"].valor is not None else 1.0
        return float(self.params["capacidad"].valor) * max(0.15, min(1.0, float(estado)))

    def utilizacion(self) -> float | None:
        """Utilización del equipo: carga de entrada (carga_t_h del detalle del resultado) dividida por la capacidad efectiva; None si falta alguna de las dos."""
        cap = self.capacidad_efectiva()
        if cap is None or self.resultado is None:
            return None
        carga = self.resultado.detalle.get("carga_t_h")
        if carga is None:
            return None
        return carga / cap

    def a_dict(self) -> dict:
        """Resumen del equipo como diccionario: identificador, tipo, nombre, posición y valor de sus parámetros."""
        return dict(id=self.id, tipo=self.tipo, nombre=self.nombre, x=self.x, y=self.y,
                    params={k: p.valor for k, p in self.params.items()})


def fijar_alimentacion(eq, t_h: float) -> None:
    """Fija la materia prima de la alimentación en t/h (por temporada en el tomate, por carga en los demás). Lanza ValueError
    si el equipo no tiene una alimentación editable."""
    t_h = max(1e-6, float(t_h))
    if "temporada_t" in eq.params and hasattr(eq, "horas"):
        eq.set("temporada_t", t_h * eq.horas())
    elif "carga_t_h" in eq.params:
        eq.set("carga_t_h", t_h)
    else:
        raise ValueError(f"{eq.id} no tiene una alimentación editable")


class EquipoTemporada:
    """Mezcla para los equipos de alimentación con los parámetros «dias» y «horas_dia»: entrega las horas de operación
    al año. Va primero entre las bases, antes de la clase del equipo."""

    def horas(self):
        """Horas de operación al año: días por año multiplicados por horas por día."""
        return float(self.v("dias")) * float(self.v("horas_dia"))


def P(clave, nombre, valor, unidad="", categoria="Supuesto", fuente="", justificacion="", minimo=None, maximo=None):
    """Crea un Parametro con la clave, nombre, valor, unidad, categoría, fuente, justificación y límites dados."""
    return Parametro(clave, nombre, valor, unidad, categoria, fuente, justificacion, minimo, maximo)


def params_temporada(dias: float, justificacion: str = "") -> list:
    """Los dos parámetros de operación de una alimentación (usa EquipoTemporada): «dias» al año (valor por omisión dias, entre 1 y 366,
    con su justificación) y «horas_dia» (24 h, tres turnos)."""
    return [P("dias", "Días de operación al año", dias, "d", "Supuesto", "", justificacion, 1, 366),
            P("horas_dia", "Horas de operación por día", 24, "h/d", "Supuesto", "", "Tres turnos", 1, 24)]


SELECCION = ("unidades", "unidades_requeridas", "mtbf_h", "mttr_h")
OPCIONALES = ("capacidad", "costo", "consumo_especifico") + SELECCION


def params_restricciones() -> list[Parametro]:
    """Parámetros de restricción de los equipos con capacidad: estado (de 0,15 a 1), costo declarado y consumo eléctrico específico adicional, más los parámetros de selección."""
    return [P("estado", "Estado del equipo (disponibilidad)", 1.0, "—", "Supuesto",
              "1 = equipo en buen estado; como el estado (0 a 1) del simulador didáctico de referencia",
              "Capacidad efectiva = capacidad nominal × estado", 0.15, 1.0),
            P("costo", "Costo del equipo (inversión)", None, "$", "Usuario", "",
              "Lo declara el usuario; se suma en la inversión declarada del diseño"),
            P("consumo_especifico", "Consumo eléctrico específico adicional", None, "kWh/t", "Usuario", "",
              "Se suma a la electricidad del equipo: consumo × carga de entrada", 0, 500)] + params_seleccion()


def params_seleccion() -> list[Parametro]:
    """Lo que deja la selección de equipos comerciales. Vacíos mientras no se aplique una selección, así que no
    cambian el balance ni las cifras de los escenarios base. La capacidad instalada total queda en «capacidad»."""
    _f = "Selección de equipos (motor/seleccion.py)"
    return [P("modelo", "Modelo comercial elegido", "", "—", "Usuario", _f, "Vacío = sin selección de equipos comerciales"),
            P("unidades", "Unidades instaladas en paralelo", None, "—", "Usuario", _f,
              "Unidades del mismo modelo, con la de redundancia si se agregó", 1, 50),
            P("unidades_requeridas", "Unidades necesarias para la carga (k de n)", None, "—", "Usuario", _f,
              "Menor número de unidades cuya capacidad suma al menos la requerida", 1, 50),
            P("mtbf_h", "MTBF de una unidad", None, "h", "Usuario", _f, "Tiempo medio entre fallas del modelo elegido; lo usa la Línea"),
            P("mttr_h", "MTTR de una unidad", None, "h", "Usuario", _f, "Tiempo medio de reparación del modelo elegido; lo usa la Línea")]


def capacidad_param(valor=None, fuente="", categoria="Usuario"):
    """Parámetro de capacidad nominal (t/h) de la carga de entrada; solo alimenta el indicador de utilización y no limita el balance."""
    return P("capacidad", "Capacidad nominal (carga de entrada)", valor, "t/h", categoria, fuente,
             "Solo para el indicador de utilización; no limita el balance")
