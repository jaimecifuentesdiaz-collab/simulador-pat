# Título: Inventario de catálogos escritos dentro del código del simulador
"""Inventario de catálogos escritos dentro del código del simulador.

Recorre con ast los módulos de un paquete Python y lista cada constante que parece un catálogo de datos:

- asignación de módulo (Assign o AnnAssign) cuyo valor es una lista, tupla, diccionario o conjunto literal (también dict(...),
  list(...) o tuple(...) con un literal dentro) con 10 o más elementos, o anidada con 10 o más valores literales;
- atributo de clase params_base (parámetros por defecto de los equipos), sumado por archivo;
- lista o tupla devuelta o asignada dentro de una función cuyos elementos son construcciones de una clase de datos
  (por ejemplo Variable(...) o Supuesto(...)) con 20 o más valores literales.

Para cada constante informa archivo, nombre, línea, tipo, cantidad de elementos, valores literales, si es anidada, cuántas veces
se usa en su propio archivo, qué otros archivos la usan (importación del módulo o del nombre, más el nombre en el texto) y
cuántos archivos importan su módulo (sirve para las constantes privadas, que se leen con funciones del mismo módulo).
La columna destino sale de la tabla CLASIFICACION: «supabase» (catálogo de datos), «codigo» (constante de cálculo o de
configuración) o «sin clasificar» (constante nueva que hay que revisar).

Uso:
    python medir_catalogos.py --paquete RUTA_A_pat_sim [--extra RUTA ...] [--salida inventario.csv] [--minimo 10]

Las rutas --extra (interfaz, pruebas, servidor) solo se usan para buscar quién usa cada constante.
"""
from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

CONTENEDORES = (ast.List, ast.Tuple, ast.Dict, ast.Set)
LLAMADAS_CONTENEDOR = {"dict", "list", "tuple", "set", "frozenset"}
COLUMNAS = ("archivo", "nombre", "linea", "ambito", "tipo", "elementos", "valores_literales", "anidada", "usos_internos",
            "n_archivos_que_usan", "archivos_que_usan", "n_importan_modulo", "destino", "tabla_propuesta", "etapa", "justificacion")

S, C = "supabase", "codigo"
CLASIFICACION: dict[tuple[str, str], tuple[str, str, str, str]] = {
    ("catalogos/agar.py", "CATALOGO"): (C, "", "", "Lista de clases de equipo con su balance: es comportamiento; sus datos salen por cat_equipo y cat_equipo_parametro"),
    ("catalogos/agar.py", "params_base"): (S, "cat_equipo_parametro", "4", "Valores por defecto con unidad, categoría, fuente, mínimo y máximo de los equipos de agar"),
    ("catalogos/biomasa.py", "CATALOGO"): (C, "", "", "Lista de clases de equipo con su balance: es comportamiento; sus datos salen por cat_equipo y cat_equipo_parametro"),
    ("catalogos/biomasa.py", "params_base"): (S, "cat_equipo_parametro", "4", "Valores por defecto con fuente de los equipos de pellet, chip y leña"),
    ("catalogos/tomate.py", "CATALOGO"): (C, "", "", "Lista de clases de equipo con su balance: es comportamiento; sus datos salen por cat_equipo y cat_equipo_parametro"),
    ("catalogos/tomate.py", "params_base"): (S, "cat_equipo_parametro", "4", "Valores por defecto con fuente de la línea de tomate; fijan las cifras de test_agrozzi.py"),
    ("catalogos/servicios.py", "params_base"): (S, "cat_equipo_parametro", "4", "Valores por defecto con fuente de la caldera a gas; entran al gas de test_agrozzi.py"),
    ("catalogos/iso_generico.py", "params_base"): (S, "cat_equipo_parametro", "4", "Valores por defecto de los equipos genéricos ISO 10628"),
    ("catalogos/iso_generico.py", "_params_linea"): (S, "cat_equipo_parametro", "4", "Largo, altura y diámetro de línea por defecto; se cargan al instanciar cada tipo"),
    ("catalogos/calidad.py", "variables_tomate"): (S, "cat_calidad_variable", "3", "Límites con fuente (Codex Alimentarius, CEE 1764/86, DIA); la media sigue calculándose en código"),
    ("catalogos/calidad.py", "variables_biomasa"): (S, "cat_calidad_variable", "3", "Límites ENplus A1 y desviaciones; las fórmulas de la media siguen en código"),
    ("catalogos/plantas_agar.py", "FUENTES"): (S, "cat_cita", "1", "Citas del agar agar por clave: texto documental"),
    ("catalogos/plantas_agar.py", "_FUENTE_DE"): (S, "cat_modelo_planta", "3", "Cita de cada valor de los modelos de agar: va dentro de los parámetros del modelo"),
    ("catalogos/plantas_agar.py", "_MODELOS"): (S, "cat_modelo_planta", "3", "10 modelos de proceso de agar con sus parámetros"),
    ("catalogos/plantas_agar.py", "_TAMANOS"): (S, "cat_tamano_planta", "3", "Tres tamaños de planta de agar con sus citas"),
    ("catalogos/plantas_agar.py", "_PARAM_EQUIPO"): (C, "", "", "Une cada clave del modelo con el parámetro del equipo que cambia: estructura del escenario"),
    ("catalogos/plantas_genericas.py", "FUNCIONES"): (S, "cat_funcion_proceso", "1", "Nombres de las funciones de proceso de las cadenas de operaciones"),
    ("catalogos/plantas_genericas.py", "SIMBOLO_PROPIO"): (S, "cat_equipo", "2", "Símbolo ISO 10628 de cada equipo propio: columna simbolo de cat_equipo"),
    ("catalogos/plantas_genericas.py", "REFERENCIAS"): (S, "cat_cita", "1", "Citas de los tipos de planta genéricos"),
    ("catalogos/plantas_genericas.py", "_PLANTAS"): (S, "cat_tipo_planta; cat_operacion_tipo", "3", "10 tipos de planta con su cadena de operaciones; espejo actual en SQLite: tipos_planta y operaciones_tipo"),
    ("catalogos/plantas_genericas.py", "_DEMANDAS"): (S, "cat_tipo_demanda", "3", "10 tipos de demanda; espejo actual en SQLite: tipos_demanda"),
    ("catalogos/plantas_genericas.py", "_COMPAT"): (S, "cat_compatibilidad", "3", "Matriz planta por demanda con nivel y justificación; espejo actual en SQLite: compatibilidad"),
    ("catalogos/plantas_tomate.py", "FUENTES"): (S, "cat_cita", "1", "Citas de los modelos y tamaños de tomate"),
    ("catalogos/plantas_tomate.py", "_MODELOS"): (S, "cat_modelo_planta", "3", "10 modelos de planta de tomate; espejo actual en SQLite: modelos_tomate"),
    ("catalogos/plantas_tomate.py", "_TAMANOS"): (S, "cat_tamano_planta", "3", "Tres tamaños de planta de tomate; espejo actual en SQLite: tamanos_tomate"),
    ("catalogos/plantas_tomate.py", "_VARIANTES"): (S, "cat_modelo_planta", "3", "10 variantes antiguas que siguen leyéndose en asignaciones guardadas (vigente = false)"),
    ("catalogos/taxonomia.py", "GRUPOS"): (S, "cat_grupo_funcion; cat_funcion_proceso", "1", "15 grupos de funciones de proceso y la función de cada uno"),
    ("catalogos/taxonomia.py", "FUNCION_SIMBOLO"): (S, "cat_simbolo", "1", "Grupo de función de los símbolos que no están en ninguna planta: columna grupo_funcion"),
    ("catalogos/taxonomia.py", "FUNCION_FAMILIA"): (S, "cat_iso_categoria", "1", "Grupo de función de cada categoría de la Tabla C.1: columna grupo_funcion"),
    ("datos/estado_sesion.py", "CLAVES"): (C, "", "", "Claves de la sesión que se guardan con el proyecto: configuración del programa"),
    ("datos/fuentes_indice.py", "EXTRAS"): (S, "cat_fuente", "1", "Fuentes que usa el simulador fuera del índice; espejo actual en SQLite: fuentes"),
    ("datos/genericos.py", "TABLAS"): (C, "", "", "Nombres de tablas SQLite: configuración del esquema"),
    ("datos/mantenedor.py", "TAMANOS_COMERCIALES"): (S, "cat_tamano_comercial", "2", "Tamaños comerciales por tipo de equipo; espejo actual en SQLite: catalogo_comercial (99 filas derivadas)"),
    ("datos/mantenedor.py", "COLUMNAS_COMERCIAL"): (C, "", "", "Nombres de columnas para importar y exportar: configuración"),
    ("datos/mantenedor.py", "AGAR_MESES"): (C, "", "", "Nombres de los meses: constante del idioma, no un dato editable"),
    ("datos/mantenedor.py", "AGAR_DEMANDA_T"): (S, "cat_desafio", "3", "Demanda mensual del desafío de agar; espejo actual en SQLite: desafios.demanda_json"),
    ("datos/mantenedor.py", "_ESTADOS"): (S, "cat_estado_material", "3", "Cadena de estados del material por rubro; espejo actual en SQLite: estados_material"),
    ("datos/mantenedor.py", "_PRECEDENCIA"): (S, "cat_precedencia", "3", "Estado que acepta y entrega cada equipo; espejo actual en SQLite: precedencia"),
    ("datos/precios_web.py", "_PATRONES"): (C, "", "", "Expresiones regulares para leer precios de páginas web: lógica de lectura"),
    ("datos/precios_web.py", "_TAMANOS"): (C, "", "", "Patrones de tamaño para leer precios web: lógica de lectura"),
    ("datos/referencia_equipos.py", "COLUMNAS"): (C, "", "", "Nombres de columnas del CSV de referencia: configuración de lectura"),
    ("datos/referencia_equipos_datos.py", "UNIDAD_TIPO"): (S, "cat_equipo", "2", "Unidad de capacidad de cada tipo de equipo de referencia: columna de cat_equipo"),
    ("datos/referencia_equipos_datos.py", "NOMBRE_TIPO"): (S, "cat_equipo", "2", "Nombre de referencia de cada tipo de equipo: columna de cat_equipo"),
    ("datos/referencia_equipos_datos.py", "CLAVE_COSTEO"): (S, "cat_equipo", "2", "Clave de costeo de cada tipo de equipo: columna de cat_equipo"),
    ("datos/referencia_equipos_datos.py", "FILAS"): (S, "cat_equipo_referencia", "2", "52 equipos reales con fabricante, precio, fecha y URL; espejo actual en SQLite: equipos_referencia"),
    ("datos/textos_neutros.py", "REEMPLAZOS"): (C, "", "", "Reemplazos que aplica un script de mantención de textos: herramienta, no dato del curso"),
    ("datos/textos_neutros.py", "CODIGOS"): (C, "", "", "Expresiones regulares de limpieza de textos: lógica"),
    ("escenarios/agar.py", "BASE"): (S, "cat_parametro_defecto", "4", "Valores de partida del escenario de agar (ámbito escenario)"),
    ("escenarios/agar.py", "PARAMS"): (S, "cat_parametro_defecto", "4", "Nombre, mínimo, máximo y paso de cada valor del escenario de agar"),
    ("escenarios/agrozzi.py", "BASE"): (S, "cat_parametro_defecto", "4", "Valores de partida de la planta basada en Agrozzi; fijan 9.073,8, 9.722,9 y 15.956,0 kW: se migra al final"),
    ("escenarios/capacidades.py", "HOLGURAS"): (S, "cat_parametro_defecto", "4", "Holgura de capacidad por equipo y rubro, Supuesto declarado en el archivo"),
    ("escenarios/chip.py", "BASE"): (S, "cat_parametro_defecto", "4", "Valores de partida del escenario de chip"),
    ("escenarios/chip.py", "PARAMS"): (S, "cat_parametro_defecto", "4", "Nombre, mínimo, máximo y paso de los valores del escenario de chip"),
    ("escenarios/lena.py", "PARAMS"): (S, "cat_parametro_defecto", "4", "Nombre, mínimo, máximo y paso de los valores del escenario de leña"),
    ("escenarios/pellet.py", "BASE"): (S, "cat_parametro_defecto", "4", "Valores de partida del escenario de pellet"),
    ("escenarios/pellet.py", "PARAMS"): (S, "cat_parametro_defecto", "4", "Nombre, mínimo, máximo y paso de los valores del escenario de pellet"),
    ("motor/ajuste.py", "SUPUESTOS"): (C, "", "", "Reglas del método de ajuste de distribuciones con su justificación: describen el método, no un dato"),
    ("motor/ajuste.py", "EJEMPLOS"): (C, "", "", "Muestras sintéticas con semilla para demostrar el ajuste: casos de demostración del método"),
    ("motor/calculadoras.py", "FUENTES"): (S, "cat_cita", "1", "Citas de las calculadoras"),
    ("motor/corrientes.py", "TIPOS"): (C, "", "", "Tipos de corriente que reconoce el motor con su color: el cálculo se ramifica por ellos"),
    ("motor/costeo.py", "REFERENCIAS"): (S, "cat_costo_referencia", "2", "Costos de referencia con tamaño, año, fuente y URL; la función de correlación queda en código y se nombra"),
    ("motor/costeo.py", "_LINEA"): (S, "cat_costo_referencia; cat_equipo", "2", "Clave de costeo, consulta web, magnitud y costo de referencia por tipo de equipo"),
    ("motor/costeo.py", "DN_PULG"): (S, "cat_diametro_nominal", "2", "Equivalencia de diámetros nominales DN a pulgadas: tabla normalizada"),
    ("motor/curso.py", "RANGOS"): (S, "cat_parametro_defecto", "3", "Rango de variación de cada parámetro por rubro en el modo curso (ámbito rango_curso)"),
    ("motor/curso.py", "COLUMNAS_CSV"): (C, "", "", "Columnas del CSV de notas: formato de salida"),
    ("motor/datos_planta.py", "SINONIMOS"): (C, "", "", "Sinónimos de encabezados para leer planillas: lógica de lectura"),
    ("motor/demanda.py", "MESES"): (C, "", "", "Nombres de los meses: constante del idioma"),
    ("motor/demanda.py", "PERFILES"): (S, "cat_perfil_demanda; cat_parametro_defecto", "3", "10 perfiles de demanda con sus parámetros y fuentes; el generador queda en código y se nombra"),
    ("motor/demanda.py", "DISTRIBUCIONES"): (S, "cat_distribucion_llegada; cat_parametro_defecto", "3", "10 distribuciones de la llegada; la densidad queda en código y se nombra; espejo actual: distribuciones_llegada"),
    ("motor/demanda.py", "EXPLICACION_AGAR"): (S, "cat_distribucion_llegada", "3", "Explicación de cada distribución para el agar: columna de texto"),
    ("motor/demanda.py", "_TEXTO_AGAR"): (C, "", "", "Reemplazos que pasan un texto del tomate al agar: lógica de redacción"),
    ("motor/dinamico.py", "SUPUESTOS"): (S, "cat_parametro_defecto", "4", "Masa de acero, residencia y ganancia por rubro con justificación (ámbito dinamico)"),
    ("motor/dinamico.py", "SUPUESTOS_CARGAS"): (S, "cat_parametro_defecto", "4", "Humedad crítica y de equilibrio del secado por cargas con su justificación"),
    ("motor/eleccion_auxiliares.py", "ESQUEMAS"): (C, "", "", "Esquemas de redundancia que evalúa el motor: estructura del cálculo"),
    ("motor/equipos.py", "params_seleccion"): (C, "", "", "Campos vacíos que llena la selección comercial: estructura, sin valores"),
    ("motor/experimentador.py", "MODELOS"): (C, "", "", "Definición de los experimentos y de las funciones del motor que corren"),
    ("motor/experimentador.py", "_LINEA"): (C, "", "", "Definición del experimento de la línea: variables y función del motor"),
    ("motor/factores_costo.py", "FUENTES_FACTORES"): (S, "cat_fuente", "1", "Referencias completas de los factores de costo con archivo, ISBN y URL"),
    ("motor/factores_costo.py", "LANG"): (S, "cat_factor_costo", "2", "Factores de Lang por tipo de planta con fuente"),
    ("motor/factores_costo.py", "HAND"): (S, "cat_factor_costo", "2", "Factores de Hand por tipo de equipo con fuente"),
    ("motor/factores_costo.py", "DESGLOSE_PTW"): (S, "cat_factor_costo", "2", "Desglose de partidas de la inversión por tipo de planta con fuente"),
    ("motor/factores_costo.py", "TURTON_BM"): (S, "cat_factor_costo", "2", "Constantes de módulo desnudo de Turton por equipo con fuente"),
    ("motor/factores_costo.py", "FAMILIAS"): (S, "cat_equipo", "2", "Familia de Hand, equipo de Turton y clase de cada tipo de equipo: columnas de cat_equipo"),
    ("motor/factores_costo.py", "OM"): (S, "cat_factor_costo", "2", "Porcentajes de operación y mantención con rango y fuente"),
    ("motor/factores_costo.py", "METODOS"): (S, "cat_factor_costo", "2", "Nombre y fuente de cada método de factores"),
    ("motor/fichas.py", "CAMPOS"): (C, "", "", "Campos de la ficha técnica: configuración de pantalla y de lectura"),
    ("motor/fichas.py", "_CAP_UNIDADES"): (C, "", "", "Expresiones regulares de unidades de capacidad: lógica de lectura"),
    ("motor/fichas.py", "_MARCAS"): (C, "", "", "Marcas que busca el lector de fichas web: diccionario de la lógica de lectura"),
    ("motor/fichas.py", "_ROT"): (C, "", "", "Rótulos de dimensiones que busca el lector de fichas: lógica de lectura"),
    ("motor/flujo.py", "ETAPAS"): (C, "", "", "Etapas del flujo de diseño y sus pestañas: navegación de la interfaz"),
    ("motor/instrumentacion.py", "TIPICOS"): (S, "cat_lazo_tipico; cat_lazo_miembro", "1", "Lazo típico ISA-5.1 por variable con sus instrumentos y parámetros que controla"),
    ("motor/internacion.py", "PAISES"): (S, "cat_internacion_pais", "2", "Acuerdo comercial y región de flete por país de origen, con fuente"),
    ("motor/internacion.py", "PARAMETROS"): (S, "cat_parametro_global", "2", "Fletes, seguros y gastos de internación con valor, unidad y fuente"),
    ("motor/internacion.py", "EQUIPO_DEF"): (C, "", "", "Valores iniciales del formulario de internación: configuración de pantalla"),
    ("motor/internacion.py", "CLASES"): (S, "cat_factor_costo", "2", "Clases de estimación de la AACE con su rango de error y fuente (método aace_clase)"),
    ("motor/internacion.py", "SUMAS"): (C, "", "", "Orden de las partidas que se suman en la internación: estructura del cálculo"),
    ("motor/isometrico.py", "COLOR_FAMILIA"): (C, "", "", "Colores del dibujo: configuración visual"),
    ("motor/lamina.py", "CAMPOS_CAJETIN"): (C, "", "", "Campos del cajetín del plano: configuración de dibujo"),
    ("motor/lamina.py", "CAPAS"): (C, "", "", "Capas del plano con color y grosor: configuración de dibujo"),
    ("motor/lamina.py", "TIPOS_LINEA"): (C, "", "", "Tipos de línea del dibujo: configuración de dibujo"),
    ("motor/lamina.py", "_FILAS_CAJETIN"): (C, "", "", "Filas y anchos del cajetín: configuración de dibujo"),
    ("motor/lamina.py", "_COLS"): (C, "", "", "Columnas de la lista de equipos del plano: configuración de dibujo"),
    ("motor/lamina.py", "_TL"): (C, "", "", "Tabla interna de tipos de línea del dibujo"),
    ("motor/layout.py", "FAMILIAS"): (S, "cat_layout_familia", "4", "Dimensiones de referencia y escalamiento por familia de equipo con justificación"),
    ("motor/layout.py", "_POR_SIMBOLO"): (S, "cat_simbolo", "4", "Familia de layout de cada símbolo: columna familia_layout"),
    ("motor/layout.py", "SECCIONES"): (C, "", "", "Secciones del layout y su orden: estructura del dibujo"),
    ("motor/layout.py", "_COLOR"): (C, "", "", "Colores del dibujo: configuración visual"),
    ("motor/libro_planta.py", "COLS_PARAM"): (C, "", "", "Columnas del libro Excel exportado: formato de salida"),
    ("motor/libro_planta.py", "COLS_CAP"): (C, "", "", "Columnas del libro Excel exportado: formato de salida"),
    ("motor/libro_planta.py", "COLS_TEM"): (C, "", "", "Columnas del libro Excel exportado: formato de salida"),
    ("motor/libro_planta.py", "COLS_ECO"): (C, "", "", "Columnas del libro Excel exportado: formato de salida"),
    ("motor/libro_planta.py", "TEMPORADA"): (C, "", "", "Filas de la plantilla de temporada del libro Excel: formato; sus valores repiten supuestos de motor/temporada.py"),
    ("motor/libro_planta.py", "ECONOMIA"): (S, "cat_parametro_global", "2", "Gas, dólar y tasa con fuente y fecha: repite henry_hub y dolar del mantenedor; debe leer cat_parametro_global"),
    ("motor/lienzo.py", "_ETIQUETAS"): (C, "", "", "Etiquetas del lienzo: textos de pantalla"),
    ("motor/lienzo.py", "EVENTOS_LAZOS"): (C, "", "", "Eventos del lienzo: protocolo con el componente"),
    ("motor/linea_fluida.py", "CATEGORIAS"): (C, "", "", "Clasifica los tipos de equipo para elegir su MTBF: lógica"),
    ("motor/operacion.py", "CRITERIOS"): (S, "cat_parametro_defecto", "3", "Criterios y pesos de la evaluación de la operación (ámbito criterio_operacion)"),
    ("motor/optimizacion.py", "GLOBALES"): (C, "", "", "Variables globales del optimizador y sus rangos: configuración del cálculo"),
    ("motor/plano_detalle.py", "SERVICIOS"): (C, "", "", "Color y abreviatura de cada servicio en el plano: configuración de dibujo"),
    ("motor/plano_detalle.py", "_SRV_TIPO"): (C, "", "", "Tipo de servicio por clave: estructura del dibujo"),
    ("motor/plano_detalle.py", "CAPAS"): (C, "", "", "Capas del plano: configuración de dibujo"),
    ("motor/plano_detalle.py", "GRUPOS"): (C, "", "", "Grupos de capas del plano: configuración de dibujo"),
    ("motor/plano_detalle.py", "_PX"): (C, "", "", "Medidas del dibujo en píxeles: configuración visual"),
    ("motor/plano_detalle.py", "_TRAZO_PLANO"): (C, "", "", "Trazo por capa: configuración visual"),
    ("motor/plano_detalle.py", "_TRAZO_COLOR"): (C, "", "", "Color por capa: configuración visual"),
    ("motor/plano_detalle.py", "_RELLENO_COLOR"): (C, "", "", "Relleno por capa: configuración visual"),
    ("motor/propiedades.py", "_CP_CO"): (C, "", "", "Coeficientes de la ecuación de cp de Choi y Okos (1986): son parte de la fórmula"),
    ("motor/propiedades.py", "_RHO_CO"): (C, "", "", "Coeficientes de la ecuación de densidad de Choi y Okos (1986): son parte de la fórmula"),
    ("motor/sintesis.py", "SIMPLE"): (S, "cat_parametro_defecto", "3", "Sólidos y fracciones por tipo de planta del balance simplificado, con nota de fuente"),
    ("motor/sintesis.py", "_NO_COPIAR"): (C, "", "", "Claves que no se copian al sintetizar: lógica"),
    ("motor/tablero.py", "ESTADOS"): (C, "", "", "Estados de los equipos con su color: configuración visual"),
    ("motor/tablero.py", "ESTADOS_LINEA"): (C, "", "", "Estados de la línea con su color: configuración visual"),
    ("motor/tablero.py", "CATALOGO"): (C, "", "", "Biblioteca de gráficos del tablero: cada pieza tiene su función de dibujo, es interfaz"),
    ("motor/tablero.py", "NOMBRE_FORMA"): (C, "", "", "Nombre de cada forma de dibujo: configuración visual"),
    ("motor/tablero.py", "FICHA"): (C, "", "", "Ayuda de cada gráfico del tablero: texto de interfaz ligado a su función de dibujo"),
    ("motor/tablero.py", "PLANTILLAS"): (C, "", "", "Tableros armados de partida: configuración de interfaz"),
    ("motor/temporada.py", "SUPUESTOS"): (S, "cat_parametro_defecto", "4", "Supuestos de la temporada por rubro con justificación (ámbito temporada)"),
    ("motor/temporada.py", "TIPOS"): (C, "", "", "Tipos de tramo del programa con su color: configuración visual"),
    ("motor/temporada.py", "_biomasa"): (S, "cat_parametro_defecto", "4", "Supuestos de la temporada de biomasa con justificación (ámbito temporada)"),
    ("motor/validador.py", "ANTERIORES"): (C, "", "", "Orden de las etapas que revisa el validador: lógica"),
    ("motor/validador.py", "REGLAS"): (C, "", "", "34 reglas con su función de revisión: lógica; sus textos se pueden mover después"),
    ("motor/validador.py", "ISA_GENERAL"): (S, "cat_isa_pista", "1", "Pistas generales de ISA-5.1 con su página"),
    ("datos/catalogos_carga.py", "ETAPA_TABLA"): (C, "", "", "Etapa de cada tabla cat_: estructura de la carga de catálogos"),
    ("datos/catalogos_esquema.py", "TIPOS_PG"): (C, "", "", "Tipos de Postgres por tipo de columna: configuración del esquema de catálogos"),
    ("datos/catalogos_esquema.py", "ESPECIFICACION"): (C, "", "", "Columnas y claves de las 34 tablas cat_: define el esquema, no es un dato editable"),
    ("datos/catalogos_filas_etapa1.py", "GENERADORES"): (C, "", "", "Funciones que generan las filas de las tablas de la etapa 1: lógica de carga"),
    ("datos/catalogos_filas_etapa3.py", "GENERADORES"): (C, "", "", "Funciones que generan las filas de las tablas de la etapa 3: lógica de carga"),
    ("datos/mantenedor_catalogos.py", "NOMBRES"): (C, "", "", "Nombres para mostrar de las tablas en el mantenedor: textos de pantalla"),
    ("datos/mantenedor_catalogos.py", "FILTROS"): (C, "", "", "Columna de filtro de cada tabla en el mantenedor: configuración de pantalla"),
    ("datos/mantenedor_catalogos.py", "REGLAS"): (C, "", "", "Restricciones check que valida el mantenedor antes de guardar: lógica de validación"),
    ("motor/lienzo.py", "_EVENTOS"): (C, "", "", "Eventos del lienzo con su función: protocolo con el componente"),
    ("motor/plano_detalle.py", "_SIMBOLOS"): (C, "", "", "Función de dibujo de cada símbolo del plano: configuración de dibujo"),
    ("motor/tablero.py", "_GRAFICOS"): (C, "", "", "Función de dibujo de cada gráfico del tablero: interfaz ligada a su función"),
    ("motor/validador.py", "_PISTAS_AVISO"): (C, "", "", "Pistas de los avisos del validador: textos de la lógica de revisión"),
    ("motor/validador.py", "_DIAGNOSTICO"): (C, "", "", "Función de diagnóstico de cada regla del validador: lógica"),
    ("simbolos/isa51.py", "PRIMERA_LETRA"): (S, "cat_norma_letra", "1", "Primera letra ISA-5.1, Carballo y Romero (2011), Tabla 3"),
    ("simbolos/isa51.py", "LETRAS_SUCESIVAS"): (S, "cat_norma_letra", "1", "Letras sucesivas ISA-5.1, Carballo y Romero (2011), Tabla 3"),
    ("simbolos/isa51.py", "SENALES"): (S, "cat_isa_senal", "1", "Líneas de señal ISA-5.1 con su trazo, Carballo y Romero (2011), Tabla 15"),
    ("simbolos/iso10628.py", "LETRAS_EQUIPO"): (S, "cat_norma_letra", "1", "Letras código del Anexo D.2 de la ISO 10628"),
    ("simbolos/iso10628.py", "CATEGORIAS"): (S, "cat_iso_categoria", "1", "Categorías de la Tabla C.1 de la ISO 10628"),
    ("simbolos/iso10628.py", "SIMBOLOS"): (S, "cat_simbolo", "1", "76 símbolos SVG con categoría y letra; espejo actual en SQLite: simbolos"),
}


@dataclass
class Hallazgo:
    archivo: str
    nombre: str
    linea: int
    ambito: str
    tipo: str
    elementos: int
    valores: int
    anidada: bool
    usos_internos: int = 0
    usuarios: list[str] = field(default_factory=list)
    importadores: list[str] = field(default_factory=list)


def valores_literales(nodo: ast.AST) -> int:
    """Cuenta las constantes literales (números, textos, booleanos y None) dentro de un nodo."""
    return sum(1 for x in ast.walk(nodo) if isinstance(x, ast.Constant))


def contenedor(valor: ast.AST) -> ast.AST | None:
    """Devuelve el literal contenedor de un valor, también dentro de dict(...), list(...) o tuple(...)."""
    if isinstance(valor, CONTENEDORES):
        return valor
    if isinstance(valor, ast.Call) and isinstance(valor.func, ast.Name) and valor.func.id in LLAMADAS_CONTENEDOR:
        if valor.args and isinstance(valor.args[0], CONTENEDORES):
            return valor.args[0]
        if valor.keywords and not valor.args:
            return ast.Dict(keys=[ast.Constant(k.arg) for k in valor.keywords], values=[k.value for k in valor.keywords])
    return None


def elementos(c: ast.AST) -> list[ast.AST]:
    return list(c.values) if isinstance(c, ast.Dict) else list(c.elts)


def es_anidada(c: ast.AST) -> bool:
    return any(isinstance(x, CONTENEDORES + (ast.Call,)) for x in elementos(c))


def nombre_tipo(c: ast.AST) -> str:
    return {ast.List: "list", ast.Tuple: "tuple", ast.Dict: "dict", ast.Set: "set"}[type(c)]


def es_grande(c: ast.AST, minimo: int) -> bool:
    return len(elementos(c)) >= minimo or (es_anidada(c) and valores_literales(c) >= minimo)


def objetivo(n: ast.AST) -> tuple[str | None, ast.AST | None]:
    if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
        return n.targets[0].id, n.value
    if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
        return n.target.id, n.value
    return None, None


def de_modulo(arbol: ast.Module, rel: str, minimo: int) -> list[Hallazgo]:
    out = []
    for n in arbol.body:
        nombre, valor = objetivo(n)
        c = contenedor(valor) if valor is not None else None
        if c is not None and es_grande(c, minimo):
            out.append(Hallazgo(rel, nombre, n.lineno, "modulo", nombre_tipo(c), len(elementos(c)), valores_literales(c), es_anidada(c)))
    return out


def de_clases(arbol: ast.Module, rel: str) -> list[Hallazgo]:
    clases, total, valores, linea = 0, 0, 0, 0
    for n in arbol.body:
        if not isinstance(n, ast.ClassDef):
            continue
        for m in n.body:
            nombre, valor = objetivo(m)
            if nombre == "params_base" and isinstance(valor, (ast.List, ast.Tuple)):
                clases += 1; total += len(valor.elts); valores += valores_literales(valor); linea = linea or m.lineno
    if not clases or not total:
        return []
    return [Hallazgo(rel, "params_base", linea, f"clase ({clases} clases)", "list", total, valores, True)]


def es_construccion(x: ast.AST) -> bool:
    return isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id[:1].isupper()


def de_funciones(arbol: ast.Module, rel: str, minimo_valores: int = 20) -> list[Hallazgo]:
    out = []
    for f in arbol.body:
        if not isinstance(f, ast.FunctionDef):
            continue
        for n in ast.walk(f):
            v = n.value if isinstance(n, (ast.Return, ast.Assign)) else None
            if isinstance(v, (ast.List, ast.Tuple)) and v.elts and sum(es_construccion(x) for x in v.elts) >= max(2, len(v.elts) // 2):
                if valores_literales(v) >= minimo_valores:
                    out.append(Hallazgo(rel, f.name, n.lineno, "funcion", nombre_tipo(v), len(v.elts), valores_literales(v), True))
                    break
    return out


def modulo_de(rel: str) -> str:
    return Path(rel).with_suffix("").name


def contar_usos(hallazgos: list[Hallazgo], textos: dict[str, str]) -> None:
    """Cuenta usos internos y busca los archivos que importan el módulo (o el nombre) y nombran la constante."""
    for h in hallazgos:
        rx = re.compile(r"\b" + re.escape(h.nombre) + r"\b")
        mod = modulo_de(h.archivo)
        propio = textos.get(h.archivo, "")
        h.usos_internos = max(0, len(rx.findall(propio)) - 1)
        imp = re.compile(r"(?:from\s+\S*\b" + re.escape(mod) + r"\b\s+import|import\s+[^\n]*\b" + re.escape(mod) + r"\b|from\s+\S+\s+import\s+[^\n]*\b"
                         + re.escape(mod) + r"\b)")
        for ruta, texto in textos.items():
            if ruta == h.archivo:
                continue
            if imp.search(texto):
                h.importadores.append(ruta)
                if rx.search(texto):
                    h.usuarios.append(ruta)


def recorrer(paquete: Path, minimo: int) -> tuple[list[Hallazgo], dict[str, str]]:
    hallazgos, textos = [], {}
    for p in sorted(paquete.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        rel = p.relative_to(paquete).as_posix()
        texto = p.read_text(encoding="utf-8")
        textos[rel] = texto
        arbol = ast.parse(texto)
        hallazgos += de_modulo(arbol, rel, minimo) + de_clases(arbol, rel) + de_funciones(arbol, rel)
    return hallazgos, textos


def textos_extra(rutas: list[Path]) -> dict[str, str]:
    out = {}
    for r in rutas:
        for p in sorted(r.rglob("*.py")):
            if "__pycache__" not in p.parts:
                out[f"{r.name}/{p.relative_to(r).as_posix()}"] = p.read_text(encoding="utf-8", errors="replace")
    return out


def fila(h: Hallazgo) -> dict:
    destino, tabla, etapa, just = CLASIFICACION.get((h.archivo, h.nombre), ("sin clasificar", "", "", "Revisar"))
    return {"archivo": h.archivo, "nombre": h.nombre, "linea": h.linea, "ambito": h.ambito, "tipo": h.tipo,
            "elementos": h.elementos, "valores_literales": h.valores, "anidada": "si" if h.anidada else "no",
            "usos_internos": h.usos_internos, "n_archivos_que_usan": len(h.usuarios), "archivos_que_usan": "; ".join(h.usuarios),
            "n_importan_modulo": len(h.importadores),
            "destino": destino, "tabla_propuesta": tabla, "etapa": etapa, "justificacion": just}


def medir(paquete: Path, extra: list[Path] | None = None, minimo: int = 10) -> tuple[list[dict], list[tuple[str, str]]]:
    """Mide el paquete y devuelve las filas del inventario (como en el CSV) y las constantes clasificadas que ya no aparecen."""
    hallazgos, textos = recorrer(Path(paquete), minimo)
    todos = dict(textos)
    todos.update(textos_extra([Path(x) for x in (extra or [])]))
    contar_usos(hallazgos, todos)
    sobrantes = sorted(set(CLASIFICACION) - {(h.archivo, h.nombre) for h in hallazgos})
    return [fila(h) for h in hallazgos], sobrantes


def resumir(filas: list[dict]) -> str:
    """Texto de una línea con el total de constantes, los archivos y el conteo por destino."""
    resumen: dict[str, int] = {}
    for r in filas:
        resumen[r["destino"]] = resumen.get(r["destino"], 0) + 1
    archivos = {r["archivo"] for r in filas if r["destino"] == S}
    return (f"Constantes: {len(filas)} en {len({r['archivo'] for r in filas})} archivos; " +
            ", ".join(f"{k}: {v}" for k, v in sorted(resumen.items())) + f"; archivos con catálogos para Supabase: {len(archivos)}")


def tablas_de(filas: list[dict]) -> set[str]:
    """Tablas cat_ nombradas en la columna tabla_propuesta de las filas con destino supabase (separadas por punto y coma)."""
    return {t.strip() for r in filas if r["destino"] == S for t in r["tabla_propuesta"].split(";") if t.strip()}


COLUMNAS_COMPARADAS = ("archivo", "nombre", "ambito", "tipo", "elementos", "destino", "tabla_propuesta", "etapa")


def leer_inventario(ruta: Path) -> list[dict]:
    """Lee el CSV del inventario (separado por punto y coma, con BOM)."""
    with open(ruta, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=";"))


def diferencias_con_inventario(filas: list[dict], inventario: list[dict]) -> list[str]:
    """Compara la medición con el inventario por (archivo, nombre) en las columnas de COLUMNAS_COMPARADAS; devuelve las diferencias en texto."""
    medidas = {(r["archivo"], r["nombre"]): r for r in filas}
    guardadas = {(r["archivo"], r["nombre"]): r for r in inventario}
    out = [f"Falta en el inventario: {k[0]} {k[1]}" for k in sorted(set(medidas) - set(guardadas))]
    out += [f"Sobra en el inventario: {k[0]} {k[1]}" for k in sorted(set(guardadas) - set(medidas))]
    for k in sorted(set(medidas) & set(guardadas)):
        for c in COLUMNAS_COMPARADAS:
            if str(medidas[k][c]) != str(guardadas[k][c]):
                out.append(f"{k[0]} {k[1]}: {c} medido {medidas[k][c]!r}, inventario {guardadas[k][c]!r}")
    return out


def main(argv: list[str] | None = None) -> int:
    """Mide el paquete, escribe el CSV e imprime el resumen."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--paquete", required=True)
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--salida", default="B_inventario_catalogos.csv")
    ap.add_argument("--minimo", type=int, default=10)
    a = ap.parse_args(argv)
    filas, sobrantes = medir(Path(a.paquete), [Path(x) for x in a.extra], a.minimo)
    with open(a.salida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, delimiter=";")
        w.writeheader(); w.writerows(filas)
    print(resumir(filas))
    if sobrantes:
        print("Clasificadas que ya no aparecen:", sobrantes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
