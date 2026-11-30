# PROJECT_SPEC: simulador pat_sim

Registro persistente del proyecto para quien programe con asistencia de IA: reúne lo que un asistente necesita saber y no debe olvidar entre una tarea y otra. Se lee completo antes de pedir o hacer un cambio y se actualiza al cerrar cada tarea que cambie la arquitectura, las reglas, las decisiones o los pendientes. Vigente al 27-11-2026.

## 1. Propósito y usuarios

pat_sim es una herramienta de aprendizaje de ingeniería de plantas de proceso. A partir de un desafío (producto, demanda y precios de venta) el usuario diseña una planta en un lienzo con símbolos ISO 10628, resuelve los balances de materia y energía por equipo, evalúa la recuperación de calor, agrega instrumentación ISA-5.1 con diagramas de lazo según la estructura de ISA-5.4, selecciona equipos comerciales, costea, dispone el *layout* y evalúa la economía con incertidumbre.

| Usuario | Qué hace en la aplicación | Fuente en el código |
|:---|:---|:---|
| Docente | Crea y edita desafíos, asigna desafíos a estudiantes, mantiene catálogos y parámetros desde el mantenedor | `ui/p_docente.py`, `ui/p_mantenedor.py`, `pat_sim/datos/mantenedor.py` |
| Estudiante | Resuelve el desafío asignado, guarda proyectos y versiones, exporta resultados | `ui/p_desafio.py`, `ui/p_proyectos.py`, `pat_sim/datos/nube.py` |
| Visita | Recorre la aplicación en modo de solo lectura | `ROLES` en `pat_sim/datos/nube.py`; prueba `test_visita_solo_lectura` en `04 Interfaz Streamlit/tests/test_nube_app.py` |

Rubros con escenario de ejemplo: pasta de tomate (escenario basado en una planta real, `pat_sim/escenarios/agrozzi.py`), pellet, chip de madera, leña y agar agar (`EJEMPLOS` en `04 Interfaz Streamlit/ui/comun.py`).

## 2. Arquitectura

| Capa | Qué hace | Archivos |
|:---|:---|:---|
| Interfaz | Streamlit con 29 pantallas en 6 grupos (Proyecto; Planta; Energía y economía; Operación; Análisis como FlexSim; Herramientas y curso). Componentes propios en JavaScript para el lienzo, el plano de *layout* y la vista isométrica | `04 Interfaz Streamlit/app.py` (lista `GRUPOS`), `ui/p_*.py`, `ui/s_*.py`, `ui/componentes/` |
| Motor | Paquete Python; `pat_sim/motor` no importa Streamlit y solo llega a la red por `pat_sim/datos` cuando hay clave de Tavily (`motor/fichas.py` y `motor/seleccion.py`). Calcula corrientes, propiedades del agua con IAPWS-IF97, equipos con parámetros con fuente, planta como grafo con orden topológico, recuperación de calor (cascada, *pinch*, bomba de calor), economía (VAN, TIR, gas desplazado, CO2), costeo con Williams y CEPCI, Montecarlo, operación por turnos y SPC | `02 Motor de calculo Python/pat_sim/motor/`, `catalogos/`, `escenarios/`, `simbolos/` |
| Datos local | SQLite: proyectos, versiones, corridas, fuentes, catálogo de parámetros, mantenedor y caché de precios. Es la base semilla del repositorio y el modo sin nube | `pat_sim/datos/bd.py`, `pat_sim/datos/almacen.py`, `03 Base de datos/esquema.sql`, `03 Base de datos/simulador_pat.db` |
| Datos nube | Supabase (PostgreSQL) con cuentas por rol, proyectos y versiones con control de versión entre sesiones, y reglas RLS. La aplicación usa solo la clave publicable; la clave secreta nunca se usa | `pat_sim/datos/nube.py`, `03 Base de datos/supabase/01_esquema.sql` a `06_catalogos_rls.sql` |
| Servicio Tavily | Búsqueda opcional de precios y fichas de equipos; sin clave se usa el catálogo marcado como Supuesto y la bibliografía | `pat_sim/datos/precios_web.py`, `pat_sim/datos/referencia_equipos.py`, `pat_sim/motor/fichas.py` |
| Servidor MCP | Expone el motor a un agente por *Model Context Protocol* (SDK `mcp`, clase `FastMCP`, transporte `stdio`) con 13 herramientas: crear planta, cambiar parámetros, resolver, recuperación de calor, economía, costeo, Montecarlo, *layout*, versiones y desafíos | `09 Servidor MCP/servidor_mcp_pat.py`; prueba `02 Motor de calculo Python/tests/test_servidor_mcp.py` |

*Layout*: la propuesta automática usa solo el algoritmo propio de intercambio por pares tipo CRAFT (Armour y Buffa, 1963), sin modelo de lenguaje. Fuente: `craft` y `FUENTE_CRAFT` en `pat_sim/motor/layout.py`; pruebas `test_proponer_layout_usa_solo_el_algoritmo_propio` y `test_proponer_layout_ya_no_acepta_clave_ni_modelo` en `tests/test_layout.py`. Tavily solo puede aportar dimensiones con su enlace (`buscar_dimensiones_web`).

Flujo de una sesión: la interfaz crea o carga una planta del motor, el motor la resuelve, la interfaz muestra resultados y el almacenamiento (SQLite o Supabase) guarda la planta como JSON con sus versiones.

## 3. Estructura del repositorio

La arma `08 Publicacion GitHub/armar_repositorio.py`: copia las carpetas 02, 03, 04 y 09 con su estructura, todos los archivos de `raiz/` a la raíz y la configuración de Streamlit; excluye `secrets.toml`, cachés, `_to_delete`, `.venv`, `_tmp` y archivos `.pyc`, `.log`, `-journal`, `.db-wal` y `.db-shm`.

```
repo_pat_sim/
  streamlit_app.py            punto de entrada en Streamlit Community Cloud; ejecuta 04 Interfaz Streamlit/app.py
  requirements.txt            dependencias de la aplicación publicada
  runtime.txt                 versión de Python
  .gitignore
  README.md
  PROJECT_SPEC.md             este archivo
  .streamlit/
    config.toml
    secrets.toml.ejemplo      nombres de las claves, sin valores
  02 Motor de calculo Python/
    pat_sim/
      catalogos/              equipos por rubro, registro de tipos, calidad, taxonomía y plantas genéricas
      datos/                  SQLite, Supabase, almacenamiento, mantenedor, Tavily, índices de fuentes (CSV)
      escenarios/             plantas de ejemplo por rubro y capacidades
      motor/                  cálculo: balances, recuperación, economía, costeo, layout, operación y demás
      simbolos/               iso10628.py, isa51.py, isa54.py
    tests/                    pruebas del motor; referencia/ con results.json y fuel.json
    requirements.txt
    LEEME.md
  03 Base de datos/
    construir_bd.py, esquema.sql, simulador_pat.db, equipos_referencia.csv, LEEME_BD.md
    supabase/                 01 a 06 (esquema, funciones, disparadores, RLS, catálogos), 97 a 99 (verificación y pruebas)
  04 Interfaz Streamlit/
    app.py
    ui/                       una pantalla por archivo p_*.py, secciones s_*.py, componentes/
    tests/                    pruebas de la interfaz con el probador de Streamlit (`AppTest`)
    .streamlit/config.toml
  09 Servidor MCP/
    servidor_mcp_pat.py, requirements.txt, README.md
```

## 4. Convenciones del código

| Convención | Detalle |
|:---|:---|
| Primera línea | `# Título: <qué hace el archivo>` en todo archivo Python |
| Comentarios | Sin comentarios internos: lo que haya que explicar va en el *docstring* del módulo o de la función |
| *Docstring* | Uno en cada función, en español, con qué recibe, qué devuelve y la fuente de sus cifras |
| Funciones cortas | Una responsabilidad por función; se apunta a 15 a 20 líneas y se divide la que crece |
| Textos | Español técnico en código, interfaz y mensajes; sin modismos; sin códigos internos a la vista del usuario (prueba `tests/test_textos_sin_codigos.py`) |
| Cifras | Cada parámetro guarda valor, unidad, categoría (Literatura, Fabricante, Oficial, Derivado, Supuesto o Usuario), fuente y justificación. Un Supuesto lleva su justificación escrita; ninguna cifra queda sin origen |
| Datos y código | Catálogos, simbología, precios y desafíos se leen de la base; el código no agrega listas nuevas de datos (ver la decisión 7.1) |
| Pruebas | Cada cambio del motor trae su prueba en `02 Motor de calculo Python/tests`; cada cambio de pantalla, en `04 Interfaz Streamlit/tests`. Se prueban también las entradas incorrectas (vacías, negativas, fuera de rango) |
| Interfaz y motor | `pat_sim/motor` no importa Streamlit; las llamadas a Supabase y a Tavily viven en `pat_sim/datos`, leen las claves de `st.secrets` o del entorno y aceptan un cliente simulado para las pruebas |

## 5. Cómo correr y probar

Versión de Python: 3.12 (`runtime.txt`). Paquetes: `requirements.txt` (Streamlit 1.65.0, iapws 1.5.4, numpy, pandas, ezdxf, reportlab, supabase).

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Pruebas (pytest viene en `02 Motor de calculo Python/requirements.txt`):

```
pip install -r "02 Motor de calculo Python/requirements.txt"
cd "02 Motor de calculo Python" && python -m pytest -q tests
cd "04 Interfaz Streamlit" && python -m pytest -q tests
```

Las pruebas de la interfaz nunca leen el `secrets.toml` real (`04 Interfaz Streamlit/tests/conftest.py`); las que necesitan claves las simulan con variables de entorno. Las pruebas de Supabase usan un servidor simulado (`tests/nube_falsa.py`) y las de Tavily, respuestas guardadas (`tests/referencia/tavily_respuesta_fichas_ejemplo.json`).

Servidor MCP:

```
pip install -r "09 Servidor MCP/requirements.txt"
python "09 Servidor MCP/servidor_mcp_pat.py"
```

Base local: `python "03 Base de datos/construir_bd.py"` la reconstruye y deja antes un respaldo con fecha; la interfaz la crea sola si no existe.

## 6. Reglas que no se rompen

| Regla | Cómo se verifica |
|:---|:---|
| La planta de tomate de ejemplo reproduce 9.073,8 kW de cascada, 9.722,9 kW de objetivo *pinch* y 15.956,0 kW de *hot break* | `tests/test_agrozzi.py` contra `tests/referencia/results.json` (tolerancia relativa 1e-6, 18 sensibilidades y 2 aproximaciones mínimas) y las tres cifras en `tests/test_tomate_modelos_tamanos.py`, `tests/test_validador.py` y `tests/test_proyectos_usuario.py`. Un cambio que mueva estas cifras se rechaza |
| Las claves viven solo en *secrets* | `.streamlit/secrets.toml` local o *Secrets* de Streamlit Community Cloud; `.gitignore` excluye `secrets.toml`; `armar_repositorio.py` no lo copia; en el repositorio solo va `secrets.toml.ejemplo` sin valores. En Supabase solo la clave publicable (`test_clave_secreta_no_se_usa` en `tests/test_nube.py`) |
| Nada se publica sin revisión humana | Ningún cambio llega a GitHub, a Streamlit Community Cloud ni a Supabase sin que una persona revise el cambio y apruebe la publicación de forma explícita. La IA prepara; la persona publica |
| La aplicación no se cae por falta de servicios | Sin claves, sin red o sin el paquete `supabase` queda en modo local (`test_sin_claves_sigue_en_modo_local` en `04 Interfaz Streamlit/tests/test_nube_app.py`); sin clave de Tavily usa el catálogo Supuesto (`tests/test_costeo.py`) |
| Cada cifra tiene fuente | Categoría y fuente en cada parámetro (`tests/test_biomasa.py`, `tests/test_agar.py`); las cifras nuevas entran con su fuente o con su supuesto justificado |

## 7. Decisiones vigentes

### 7.1 Catálogos a Supabase

Los catálogos que hoy están escritos en el código (simbología ISO 10628 e ISA-5.1, taxonomía de equipos, factores de costo, plantas genéricas, calidad, parámetros de partida) pasan a 34 tablas `cat_` más la tabla de control `catalogo_version` (`03 Base de datos/supabase/05_catalogos.sql`), con escritura solo del docente (`06_catalogos_rls.sql`) y controles de solo lectura en `97_verificacion_catalogos.sql`.

| Decisión | Detalle |
|:---|:---|
| Migración en etapas | Etapa 1 fuentes, citas, taxonomía, simbología ISO 10628 e ISA-5.1 y lazos típicos; etapa 2 equipos, costeo, internación y parámetros globales; etapa 3 plantas genéricas, demanda, desafíos y calidad; etapa 4 parámetros de equipos, parámetros de partida y familias de *layout*. Una constante sale del código solo cuando las tres formas de leer dan lo mismo y la etapa completa pasa sus pruebas |
| Orden de lectura | Primero la nube (si hay cliente y su versión es mayor que la local), después el espejo SQLite y al final las constantes del código como respaldo de la transición |
| Espejo SQLite | Mismas tablas y columnas dentro de `simulador_pat.db`, con `cat_version_local` para saber qué bajar |
| Validación al leer | Una fila inválida o una tabla vacía no reemplaza al origen siguiente y no detiene la aplicación |
| Motor sin red | El motor lee una caché del proceso; la sincronización la hace la interfaz |
| Origen forzado | Variable de entorno `PAT_SIM_CATALOGOS` (codigo, local o nube); las pruebas corren con codigo |

Estado al 27-11-2026: implementada. Las 34 tablas se leen por `pat_sim/datos/catalogos.py` en los tres orígenes (etapas 1 a 4b), con resultados idénticos bit a bit a los del código, incluidas las cifras de la planta basada en Agrozzi (`tests/test_agrozzi.py`). El docente edita las 34 tablas desde el Mantenedor (`pat_sim/datos/mantenedor_catalogos.py`): valida tipo, nulos, reglas *check*, rango, fuente y llaves, escribe en Supabase con cuenta docente o en la copia local (versión negativa: la nube manda al conectarse) y vacía la caché para que el cálculo tome lo editado. La tabla antigua `parametros_catalogo` se retiró. `tests/test_control_catalogos.py` controla en forma permanente que cada tabla, adaptador y función de acceso exista y que el inventario coincida. Los SQL 02, 04, 05 a 08 y 96 a 99 de `03 Base de datos/supabase` no se han corrido todavía contra el proyecto real de Supabase.

### 7.2 Otras decisiones

| Decisión | Detalle |
|:---|:---|
| *Layout* sin modelo de lenguaje | Solo el algoritmo propio tipo CRAFT (sección 2) |
| Tavily opcional | Cada precio se guarda en la base con fecha y solo se busca de nuevo cuando se pide (`pat_sim/datos/precios_web.py`) |
| Proyectos en la nube con control de versión | Un guardado se rechaza si otra sesión guardó antes (`ConflictoVersion`; `test_conflicto_de_version_entre_dos_sesiones` en `tests/test_nube.py`) |
| Clave docente | Hash PBKDF2-SHA256 (600.000 iteraciones, sal aleatoria) en el secreto `PROFESOR_CLAVE_HASH`; sin valor por defecto en el código: sin secreto el acceso docente queda cerrado (`pat_sim/datos/clave_docente.py`; el hash se genera con `07 Instaladores y entorno/generar_clave_docente.py`, fuera del repositorio) |
| SharePoint | `AlmacenSharePoint` en `pat_sim/datos/almacen.py` probado solo con un cliente simulado (`tests/test_almacen.py`); queda como extensión |

## 8. Estado y pendientes

Medición del 27-11-2026 con `ast` sobre `pat_sim`, `ui`, `app.py` y `servidor_mcp_pat.py`: 162 archivos, 2.904 funciones, 2.824 con *docstring* (97 %), 455 de más de 20 líneas y ninguna de más de 100. Pruebas: 1.240 funciones de prueba en `02 Motor de calculo Python/tests` y 81 en `04 Interfaz Streamlit/tests` (conteo de `def test`, sin la parametrización); el banco sin internet da 2.137 casos que pasan y 0 que fallan, y 1.908 con la copia local y con Supabase simulado.

| Pendiente | Detalle |
|:---|:---|
| SQL en Supabase | Correr en el SQL Editor los SQL cambiados y nuevos de `03 Base de datos/supabase` y cargar los catálogos; desactivar el registro público |
| Secretos | Fijar `PROFESOR_CLAVE_HASH` en los secretos locales y de Streamlit Community Cloud |
| Código duplicado | Unificaciones D4, D6, D7, D8, D9 y D13 de la revisión del 27-11-2026 quedaron parciales |
| Comentarios por justificar | 3 de las 18 marcas por justificar siguen sin comentario |
| Topes | Decidir topes de guardado y de búsquedas (hallazgos 11 y 18 de la revisión de seguridad) |
| Versiones | Fijar versiones en los `requirements` |
| Revisión de seguridad | Dejar registrada la revisión humana de seguridad antes de cada publicación |
