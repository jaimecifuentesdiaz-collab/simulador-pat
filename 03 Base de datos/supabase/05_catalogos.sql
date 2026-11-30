-- Título: Catálogos del simulador en Supabase: tablas, índices y versión de cada catálogo

create schema if not exists privado;

create table if not exists public.catalogo_version (
  catalogo        text primary key check (catalogo like 'cat\_%'),
  version         bigint not null default 0 check (version >= 0),
  filas           integer not null default 0 check (filas >= 0),
  huella          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.catalogo_version is 'Una fila por tabla de catálogo: la versión sube solo cuando cambia el contenido (huella md5 de las filas); la aplicación la compara con la versión de su copia local';

create table if not exists public.cat_fuente (
  clave           text primary key check (length(btrim(clave)) > 0),
  cita            text not null,
  archivo         text not null default '',
  doi             text not null default '',
  isbn            text not null default '',
  url             text not null default '',
  fecha_consulta  text not null default '',
  nota            text not null default '',
  sha1            text not null default '',
  verificado      text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_fuente is 'Registro bibliográfico: fuentes del índice, las que usa el simulador fuera del índice y las de los factores de costo';
create unique index if not exists cat_fuente_archivo_key on public.cat_fuente (archivo) where archivo <> '';

create table if not exists public.cat_cita (
  ambito          text not null check (ambito in ('plantas_tomate', 'plantas_agar', 'plantas_genericas', 'calculadoras')),
  clave           text not null,
  texto           text not null,
  fuente_clave    text references public.cat_fuente (clave) on update cascade on delete set null,
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (ambito, clave)
);
comment on table public.cat_cita is 'Cita corta por clave (autor, año, página o Supuesto con su justificación), como la usan los parámetros de los modelos';
create index if not exists cat_cita_fuente_idx on public.cat_cita (fuente_clave);

create table if not exists public.cat_grupo_funcion (
  id              text primary key,
  nombre          text not null,
  orden           smallint not null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_grupo_funcion is 'Grupos de funciones de proceso de la taxonomía del catálogo de equipos';

create table if not exists public.cat_funcion_proceso (
  id              text primary key,
  nombre          text not null,
  grupo_id        text not null references public.cat_grupo_funcion (id) on update cascade,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_funcion_proceso is 'Funciones de proceso de las cadenas de operaciones de los tipos de planta';
create index if not exists cat_funcion_proceso_grupo_idx on public.cat_funcion_proceso (grupo_id);

create table if not exists public.cat_iso_categoria (
  numero          smallint primary key check (numero between 1 and 99),
  nombre          text not null,
  grupo_funcion   text references public.cat_grupo_funcion (id) on update cascade on delete set null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_iso_categoria is 'Categorías de la Tabla C.1 de la UNE-EN ISO 10628:2001 y el grupo de función que se deduce de cada una';
create index if not exists cat_iso_categoria_grupo_idx on public.cat_iso_categoria (grupo_funcion);

create table if not exists public.cat_norma_letra (
  norma           text not null check (norma in ('ISO 10628 equipo', 'ISO 10628 valvula', 'ISA-5.1 primera letra',
                                                 'ISA-5.1 letra sucesiva', 'ISA-5.1 modificador')),
  letra           text not null check (letra ~ '^[A-Z]$'),
  significado     text not null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (norma, letra)
);
comment on table public.cat_norma_letra is 'Letras código del Anexo D de la ISO 10628 y letras de identificación de ISA-5.1';

create table if not exists public.cat_layout_familia (
  id              text primary key,
  variable        text not null,
  referencia      double precision not null check (referencia > 0),
  largo_m         double precision not null check (largo_m > 0),
  ancho_m         double precision not null check (ancho_m > 0),
  alto_m          double precision not null check (alto_m > 0),
  exp_largo       double precision not null check (exp_largo >= 0),
  exp_ancho       double precision not null check (exp_ancho >= 0),
  exp_alto        double precision not null check (exp_alto >= 0),
  justificacion   text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_layout_familia is 'Dimensiones de referencia de cada familia de equipo y exponentes con que escalan con la variable de tamaño';

create table if not exists public.cat_simbolo (
  norma           text not null check (norma in ('ISO 10628', 'ISA-5.1', 'ISO-ISOMETRICO')),
  codigo          text not null,
  nombre          text not null default '',
  iso_categoria   smallint references public.cat_iso_categoria (numero) on update cascade on delete set null,
  letra           text not null default '',
  svg             text not null default '',
  parametros      jsonb not null default '{}'::jsonb check (jsonb_typeof(parametros) = 'object'),
  grupo_funcion   text references public.cat_grupo_funcion (id) on update cascade on delete set null,
  familia_layout  text references public.cat_layout_familia (id) on update cascade on delete set null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (norma, codigo)
);
comment on table public.cat_simbolo is 'Símbolos SVG de equipos (ISO 10628), elementos de instrumentación (ISA-5.1 e ISA-5.4) y figuras isométricas';
comment on column public.cat_simbolo.parametros is 'Datos de dibujo que cambian según la norma (caja, módulo, ubicación, si se valida con ISA-5.1)';
create index if not exists cat_simbolo_categoria_idx on public.cat_simbolo (iso_categoria);
create index if not exists cat_simbolo_grupo_idx on public.cat_simbolo (grupo_funcion);
create index if not exists cat_simbolo_layout_idx on public.cat_simbolo (familia_layout);

create table if not exists public.cat_isa_senal (
  codigo          text primary key,
  nombre          text not null,
  trazo           text not null default '',
  marca           text not null default '',
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_isa_senal is 'Líneas de señal de ISA-5.1 con su trazo y su marca';

create table if not exists public.cat_isa_pista (
  numero          smallint primary key check (numero > 0),
  texto           text not null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_isa_pista is 'Pistas generales de ISA-5.1 que muestra el validador de lazos';

create table if not exists public.cat_lazo_tipico (
  variable        text primary key,
  letra           text not null check (letra ~ '^[A-Z]$'),
  nombre          text not null,
  parametros      text[] not null default '{}',
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_lazo_tipico is 'Lazo típico de ISA-5.1 por variable medida y los parámetros de equipo que puede controlar';

create table if not exists public.cat_lazo_miembro (
  variable        text not null references public.cat_lazo_tipico (variable) on update cascade on delete cascade,
  orden           smallint not null check (orden >= 1),
  etiqueta        text not null check (etiqueta ~ '^[A-Z]{2,4}$'),
  simbolo         text not null,
  rol             text not null,
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (variable, orden)
);
comment on table public.cat_lazo_miembro is 'Instrumentos de cada lazo típico, en orden, con su símbolo y su rol en el lazo';

create table if not exists public.cat_costo_referencia (
  clave           text primary key,
  nombre          text not null,
  consulta_web    text not null default '',
  magnitud        text not null default '',
  unidad          text not null default '',
  tamano_ref      double precision check (tamano_ref is null or tamano_ref > 0),
  costo_ref_usd   double precision check (costo_ref_usd is null or costo_ref_usd >= 0),
  anio            smallint check (anio is null or anio between 1900 and 2100),
  rango_min       double precision,
  rango_max       double precision,
  correlacion     text not null default '',
  categoria       text not null default 'Supuesto',
  fuente          text not null default '',
  url             text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  check (rango_min is null or rango_max is null or rango_min <= rango_max)
);
comment on table public.cat_costo_referencia is 'Costo de referencia por clave de costeo: tamaño, costo, año y fuente; la correlación, si existe, es una función del motor y aquí solo va su nombre';

create table if not exists public.cat_equipo (
  tipo              text primary key,
  nombre            text not null default '',
  rubro             text not null default 'general',
  rubros            text[] not null default '{}',
  clase_en_codigo   boolean not null default true,
  modulo            text not null default '',
  simbolo           text not null default '',
  iso_categoria     smallint references public.cat_iso_categoria (numero) on update cascade on delete set null,
  iso_letra         text not null default '',
  nombre_referencia text not null default '',
  unidad_capacidad  text not null default '',
  costo_clave       text references public.cat_costo_referencia (clave) on update cascade on delete set null,
  variable_costo    text not null default '',
  familia_hand      text not null default '',
  equipo_turton     text not null default '',
  clase_costo       text not null default '',
  nota_costo        text not null default '',
  fuente            text not null default '',
  actualizado       timestamptz not null default now(),
  actualizado_por   uuid
);
comment on table public.cat_equipo is 'Tipos de equipo: los que tienen clase con su balance en el motor (clase_en_codigo) y los que solo existen como referencia comercial';
create index if not exists cat_equipo_categoria_idx on public.cat_equipo (iso_categoria);
create index if not exists cat_equipo_costo_idx on public.cat_equipo (costo_clave);

create table if not exists public.cat_equipo_parametro (
  tipo            text not null references public.cat_equipo (tipo) on update cascade on delete cascade,
  clave           text not null,
  orden           smallint not null default 0,
  nombre          text not null,
  tipo_valor      text not null check (tipo_valor in ('float', 'int', 'bool', 'texto', 'nulo')),
  valor_num       double precision,
  valor_texto     text,
  unidad          text not null default '',
  categoria       text not null default 'Supuesto' check (categoria in ('Agrozzi', 'Derivado', 'Supuesto', 'Literatura', 'Fabricante',
                                                                         'Oficial', 'Usuario', 'Tabla', 'Internet')),
  fuente          text not null default '',
  justificacion   text not null default '',
  minimo          double precision,
  maximo          double precision,
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (tipo, clave),
  check (minimo is null or maximo is null or minimo <= maximo),
  check ((tipo_valor in ('float', 'int', 'bool') and valor_num is not null and valor_texto is null)
         or (tipo_valor = 'texto' and valor_num is null and valor_texto is not null)
         or (tipo_valor = 'nulo' and valor_num is null and valor_texto is null)),
  check (tipo_valor <> 'int' or valor_num = trunc(valor_num)),
  check (tipo_valor <> 'bool' or valor_num in (0, 1))
);
comment on table public.cat_equipo_parametro is 'Parámetros por defecto de cada tipo de equipo; tipo_valor devuelve el tipo exacto de Python (float, int, bool, texto o None)';

create table if not exists public.cat_equipo_referencia (
  id                    bigint generated always as identity primary key,
  tipo                  text not null references public.cat_equipo (tipo) on update cascade,
  punto                 text not null check (punto in ('minimo', 'medio', 'maximo', 'adicional')),
  fabricante            text not null default '',
  modelo                text not null,
  nombre_pagina         text,
  proveedor             text,
  capacidad             double precision,
  unidad                text not null default '',
  cap_original          double precision,
  unidad_original       text not null default '',
  nota_conversion       text not null default '',
  precio_texto          text,
  precio_usd            double precision check (precio_usd is null or precio_usd >= 0),
  moneda                text not null default 'US$',
  precio_puntual        boolean not null default false,
  usar_en_ajuste        boolean not null default false,
  anio_precio           smallint,
  fecha_consulta        text not null default '',
  url                   text not null default '',
  potencia_kw           double precision,
  largo_m               double precision,
  ancho_m               double precision,
  alto_m                double precision,
  peso_kg               double precision,
  material              text,
  garantia_meses        double precision,
  plazo_entrega_semanas double precision,
  mtbf_h                double precision check (mtbf_h is null or mtbf_h > 0),
  mttr_h                double precision check (mttr_h is null or mttr_h >= 0),
  confiabilidad_texto   text,
  categoria             text not null default 'Internet',
  nota                  text,
  actualizado           timestamptz not null default now(),
  actualizado_por       uuid,
  unique (tipo, fabricante, modelo)
);
comment on table public.cat_equipo_referencia is 'Equipos reales consultados en internet: fabricante, modelo, capacidad, precio con fecha y URL, dimensiones y confiabilidad';
create index if not exists cat_equipo_referencia_tipo_idx on public.cat_equipo_referencia (tipo);

create table if not exists public.cat_tamano_comercial (
  tipo                 text not null references public.cat_equipo (tipo) on update cascade on delete cascade,
  modelo               text not null,
  magnitud             text not null default '',
  capacidad            double precision not null check (capacidad > 0),
  unidad               text not null default '',
  fuente_capacidad     text not null default '',
  mtbf_h               double precision check (mtbf_h is null or mtbf_h > 0),
  mttr_h               double precision check (mttr_h is null or mttr_h >= 0),
  fuente_confiabilidad text not null default '',
  precio_usd           double precision check (precio_usd is null or precio_usd >= 0),
  anio_precio          smallint,
  fuente_precio        text not null default '',
  largo_m              double precision,
  ancho_m              double precision,
  alto_m               double precision,
  fuente_dimensiones   text not null default '',
  categoria            text not null default 'Supuesto',
  url                  text not null default '',
  actualizado          timestamptz not null default now(),
  actualizado_por      uuid,
  primary key (tipo, modelo)
);
comment on table public.cat_tamano_comercial is 'Tamaños comerciales discretos de cada tipo de equipo, con capacidad, MTBF, MTTR, precio y dimensiones, cada cifra con su fuente';
create index if not exists cat_tamano_comercial_capacidad_idx on public.cat_tamano_comercial (tipo, capacidad);

create table if not exists public.cat_diametro_nominal (
  dn_mm           smallint primary key check (dn_mm > 0),
  pulgadas        text not null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_diametro_nominal is 'Equivalencia entre diámetro nominal DN en mm y su medida en pulgadas';

create table if not exists public.cat_factor_costo (
  metodo          text not null check (metodo in ('lang', 'hand', 'turton_bm', 'desglose_ptw', 'om', 'metodos', 'aace_clase')),
  clave           text not null,
  atributo        text not null,
  orden           smallint not null default 0,
  tipo_valor      text not null check (tipo_valor in ('float', 'int', 'bool', 'texto', 'nulo')),
  valor_num       double precision,
  valor_texto     text,
  unidad          text not null default '',
  categoria       text not null default '',
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (metodo, clave, atributo),
  check ((tipo_valor in ('float', 'int', 'bool') and valor_num is not null and valor_texto is null)
         or (tipo_valor = 'texto' and valor_num is null and valor_texto is not null)
         or (tipo_valor = 'nulo' and valor_num is null and valor_texto is null))
);
comment on table public.cat_factor_costo is 'Factores de costo en formato largo: un valor por método, clave y atributo (Lang, Hand, Turton, desglose de Peters y Timmerhaus, operación y mantención, clases AACE)';

create table if not exists public.cat_internacion_pais (
  pais            text primary key,
  acuerdo         text,
  region_flete    text not null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_internacion_pais is 'País de origen de un equipo importado: acuerdo comercial con Chile y región de flete';

create table if not exists public.cat_parametro_global (
  clave           text primary key,
  grupo           text not null check (grupo in ('economia', 'energia', 'internacion', 'mantenedor')),
  nombre          text not null default '',
  tipo_valor      text not null default 'float' check (tipo_valor in ('float', 'int', 'bool', 'texto', 'nulo')),
  valor_num       double precision,
  valor_texto     text,
  unidad          text not null default '',
  categoria       text not null default '',
  fuente          text not null default '',
  fecha           date,
  minimo          double precision,
  maximo          double precision,
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  check (minimo is null or maximo is null or minimo <= maximo)
);
comment on table public.cat_parametro_global is 'Parámetros con fecha que no pertenecen a un equipo: CEPCI, dólar, Henry Hub, precios de energía, fletes y gastos de internación';

create table if not exists public.cat_tipo_demanda (
  id              text primary key,
  nombre          text not null,
  logica          text not null check (logica in ('agricola', 'mercado', 'mixta')),
  descripcion     text not null default '',
  modulo          text not null default '',
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_tipo_demanda is 'Tipos de demanda de la herramienta docente';

create table if not exists public.cat_tipo_planta (
  id                text primary key,
  nombre            text not null,
  producto          text not null default '',
  materia_prima     text not null default '',
  unidad            text not null default '',
  region            text not null default '',
  rubro             text not null default '',
  escenario         text,
  demanda_defecto   text references public.cat_tipo_demanda (id) on update cascade on delete set null,
  produccion_valor  double precision,
  produccion_unidad text not null default '',
  produccion_fuente text not null default '',
  servicios         jsonb not null default '{}'::jsonb check (jsonb_typeof(servicios) = 'object'),
  referencias       text[] not null default '{}',
  equipos_servicio  text[] not null default '{}',
  actualizado       timestamptz not null default now(),
  actualizado_por   uuid
);
comment on table public.cat_tipo_planta is 'Tipos de planta de la herramienta docente';
comment on column public.cat_tipo_planta.servicios is 'Uso de cada servicio (vapor, agua, aire, electricidad) en texto: las claves cambian según la planta';
create index if not exists cat_tipo_planta_demanda_idx on public.cat_tipo_planta (demanda_defecto);

create table if not exists public.cat_operacion_tipo (
  planta_id       text not null references public.cat_tipo_planta (id) on update cascade on delete cascade,
  orden           smallint not null check (orden >= 1),
  codigo          text not null,
  nombre          text not null,
  funcion         text not null references public.cat_funcion_proceso (id) on update cascade,
  tipo_equipo     text not null references public.cat_equipo (tipo) on update cascade,
  estados_entrada text[] not null default '{}',
  estado_salida   text not null default '',
  opcional        boolean not null default false,
  rama            text not null default '',
  servicios       text[] not null default '{}',
  alternativas    text[] not null default '{}',
  equivalentes    text[] not null default '{}',
  nota            text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (planta_id, orden),
  unique (planta_id, codigo)
);
comment on table public.cat_operacion_tipo is 'Cadena de operaciones unitarias de cada tipo de planta, en orden';
create index if not exists cat_operacion_tipo_funcion_idx on public.cat_operacion_tipo (funcion);
create index if not exists cat_operacion_tipo_equipo_idx on public.cat_operacion_tipo (tipo_equipo);

create table if not exists public.cat_compatibilidad (
  planta_id       text not null references public.cat_tipo_planta (id) on update cascade on delete cascade,
  demanda_id      text not null references public.cat_tipo_demanda (id) on update cascade on delete cascade,
  nivel           smallint not null check (nivel in (0, 1, 2)),
  justificacion   text not null default '',
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (planta_id, demanda_id)
);
comment on table public.cat_compatibilidad is 'Nivel de cada combinación planta y demanda: 2 natural, 1 adaptable, 0 sin sentido';
create index if not exists cat_compatibilidad_demanda_idx on public.cat_compatibilidad (demanda_id);

create table if not exists public.cat_modelo_planta (
  familia         text not null check (familia in ('tomate', 'agar')),
  id              text not null,
  orden           smallint not null default 0,
  nombre          text not null,
  corto           text not null default '',
  descripcion     text not null default '',
  es_base         boolean not null default false,
  vigente         boolean not null default true,
  parametros      jsonb not null default '{}'::jsonb check (jsonb_typeof(parametros) = 'object'),
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (familia, id)
);
comment on table public.cat_modelo_planta is 'Modelos de proceso de los desafíos de tomate y de agar; vigente = false para las variantes antiguas que solo se leen';
comment on column public.cat_modelo_planta.parametros is 'Valores que el modelo cambia sobre el escenario base, con la clave de su cita: las claves cambian según la familia';
create unique index if not exists cat_modelo_planta_base_key on public.cat_modelo_planta (familia) where es_base;

create table if not exists public.cat_tamano_planta (
  familia         text not null check (familia in ('tomate', 'agar')),
  id              text not null,
  orden           smallint not null default 0,
  nombre          text not null,
  cantidad        double precision not null check (cantidad > 0),
  unidad_cantidad text not null,
  dias            smallint not null check (dias between 1 and 366),
  horas_dia       double precision not null check (horas_dia > 0 and horas_dia <= 24),
  media_t_h       double precision,
  descripcion     text not null default '',
  citas           text[] not null default '{}',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (familia, id)
);
comment on table public.cat_tamano_planta is 'Tamaños chica, mediana y grande de las plantas de tomate y de agar, con las claves de sus citas';

create table if not exists public.cat_estado_material (
  rubro           text not null,
  codigo          text not null,
  orden           double precision not null default 0,
  nombre          text not null default '',
  etapa           text not null default '',
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (rubro, codigo)
);
comment on table public.cat_estado_material is 'Cadena ordenada de estados del material por rubro';

create table if not exists public.cat_precedencia (
  rubro           text not null,
  tipo            text not null,
  acepta          text not null default '',
  entrega         text not null default '',
  opcional        boolean not null default false,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (rubro, tipo)
);
comment on table public.cat_precedencia is 'Estados que acepta (lista separada por comas, vacío o * = cualquiera) y estado que entrega cada tipo de equipo por rubro';

create table if not exists public.cat_perfil_demanda (
  id              text primary key,
  nombre          text not null,
  logica          text not null check (logica in ('agricola', 'mercado', 'mixta')),
  unidad          text not null default '',
  periodo         text not null default '',
  inventariable   boolean not null default false,
  descripcion     text not null default '',
  generador       text not null,
  fuente          text not null default '',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_perfil_demanda is 'Perfiles de demanda; generador es el nombre de la función del motor que arma la serie';

create table if not exists public.cat_distribucion_llegada (
  id               text primary key,
  nombre           text not null,
  forma            text not null default '',
  explicacion      text not null default '',
  explicacion_agar text not null default '',
  densidad         text not null,
  fuente           text not null default '',
  actualizado      timestamptz not null default now(),
  actualizado_por  uuid
);
comment on table public.cat_distribucion_llegada is 'Distribuciones de la llegada de materia prima; densidad es el nombre de la función del motor';

create table if not exists public.cat_desafio (
  id              bigint generated always as identity primary key,
  titulo          text not null unique,
  enunciado       text not null default '',
  producto        text not null default '',
  rubro           text not null default 'general',
  demanda         jsonb not null default '{}'::jsonb check (jsonb_typeof(demanda) = 'object'),
  precios         jsonb not null default '[]'::jsonb check (jsonb_typeof(precios) = 'array'),
  autor           text not null default '',
  fecha           date,
  activo          boolean not null default true,
  actualizado     timestamptz not null default now(),
  actualizado_por uuid
);
comment on table public.cat_desafio is 'Desafíos de diseño: enunciado, producto, demanda por período con su unidad y precios de venta';
comment on column public.cat_desafio.demanda is 'Serie de demanda con su unidad y período, tal como la guarda el mantenedor';

create table if not exists public.cat_calidad_variable (
  rubro                  text not null check (rubro in ('tomate', 'biomasa', 'enplus', 'agar')),
  id                     text not null,
  orden                  smallint not null default 0,
  nombre                 text not null,
  unidad                 text not null default '',
  lo                     double precision,
  hi                     double precision,
  limite_desde_parametro text not null default '',
  sd                     double precision not null check (sd >= 0),
  media_defecto          double precision,
  categoria              text not null default 'Supuesto',
  fuente_espec           text not null default '',
  fuente_media           text not null default '',
  decimales              smallint not null default 2 check (decimales between 0 and 6),
  actualizado            timestamptz not null default now(),
  actualizado_por        uuid,
  primary key (rubro, id),
  check (lo is null or hi is null or lo <= hi)
);
comment on table public.cat_calidad_variable is 'Variables de calidad del control estadístico: límites, desviación y fuente; la media la sigue calculando el motor con la planta resuelta';
comment on column public.cat_calidad_variable.rubro is 'tomate, biomasa (pellet, chip y leña), enplus (variables que se agregan cuando la norma del despacho es ENplus) o agar';
comment on column public.cat_calidad_variable.limite_desde_parametro is 'Equipo y parámetro del que sale el límite cuando no es fijo (por ejemplo despacho.humedad_max)';

create table if not exists public.cat_parametro_defecto (
  ambito          text not null check (ambito in ('escenario', 'perfil_demanda', 'distribucion_llegada', 'temporada', 'dinamico',
                                                  'rango_curso', 'holgura_capacidad', 'criterio_operacion', 'sintesis')),
  dueno           text not null,
  clave           text not null,
  orden           smallint not null default 0,
  nombre          text not null default '',
  tipo_valor      text not null check (tipo_valor in ('float', 'int', 'bool', 'texto', 'nulo')),
  valor_num       double precision,
  valor_texto     text,
  unidad          text not null default '',
  categoria       text not null default '',
  fuente          text not null default '',
  justificacion   text not null default '',
  minimo          double precision,
  maximo          double precision,
  paso            double precision check (paso is null or paso > 0),
  decimales       smallint,
  opciones        text[] not null default '{}',
  actualizado     timestamptz not null default now(),
  actualizado_por uuid,
  primary key (ambito, dueno, clave),
  check (minimo is null or maximo is null or minimo <= maximo),
  check ((tipo_valor in ('float', 'int', 'bool') and valor_num is not null and valor_texto is null)
         or (tipo_valor = 'texto' and valor_num is null and valor_texto is not null)
         or (tipo_valor = 'nulo' and valor_num is null and valor_texto is null))
);
comment on table public.cat_parametro_defecto is 'Valores de partida con fuente que no son de un equipo: escenarios, perfiles y distribuciones de demanda, temporada, modelo dinámico, rangos del modo curso, holguras, criterios y síntesis';
comment on column public.cat_parametro_defecto.dueno is 'Rubro, perfil, distribución o tipo de planta al que pertenece el valor, según el ámbito';

create or replace function privado.catalogo_marcar()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  new.actualizado := now();
  new.actualizado_por := auth.uid();
  return new;
end
$$;
comment on function privado.catalogo_marcar() is 'Fecha y cuenta del último cambio de una fila de catálogo';

create or replace function privado.catalogo_version_tocar()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  v_filas  integer;
  v_huella text;
begin
  execute format(
    'select count(*)::integer, coalesce(md5(string_agg(x, %L order by x)), %L) '
    'from (select (to_jsonb(t) - %L - %L)::text as x from %I.%I t) s',
    '|', '', 'actualizado', 'actualizado_por', tg_table_schema, tg_table_name)
    into v_filas, v_huella;
  insert into public.catalogo_version as c (catalogo, version, filas, huella, actualizado, actualizado_por)
  values (tg_table_name, 1, v_filas, v_huella, now(), auth.uid())
  on conflict (catalogo) do update
    set version = c.version + 1, filas = excluded.filas, huella = excluded.huella,
        actualizado = excluded.actualizado, actualizado_por = excluded.actualizado_por
    where c.huella is distinct from excluded.huella;
  return null;
end
$$;
comment on function privado.catalogo_version_tocar() is 'Sube la versión del catálogo solo si cambió su contenido';

do $$
declare
  t text;
begin
  foreach t in array array[
    'cat_fuente', 'cat_cita', 'cat_grupo_funcion', 'cat_funcion_proceso', 'cat_iso_categoria', 'cat_norma_letra',
    'cat_layout_familia', 'cat_simbolo', 'cat_isa_senal', 'cat_isa_pista', 'cat_lazo_tipico', 'cat_lazo_miembro',
    'cat_costo_referencia', 'cat_equipo', 'cat_equipo_parametro', 'cat_equipo_referencia', 'cat_tamano_comercial',
    'cat_diametro_nominal', 'cat_factor_costo', 'cat_internacion_pais', 'cat_parametro_global', 'cat_tipo_demanda',
    'cat_tipo_planta', 'cat_operacion_tipo', 'cat_compatibilidad', 'cat_modelo_planta', 'cat_tamano_planta',
    'cat_estado_material', 'cat_precedencia', 'cat_perfil_demanda', 'cat_distribucion_llegada', 'cat_desafio',
    'cat_calidad_variable', 'cat_parametro_defecto']
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('drop trigger if exists cat_marcar on public.%I', t);
    execute format('create trigger cat_marcar before insert or update on public.%I '
                   'for each row execute function privado.catalogo_marcar()', t);
    execute format('drop trigger if exists cat_version on public.%I', t);
    execute format('create trigger cat_version after insert or update or delete on public.%I '
                   'for each statement execute function privado.catalogo_version_tocar()', t);
    execute format('drop trigger if exists cat_version_vaciar on public.%I', t);
    execute format('create trigger cat_version_vaciar after truncate on public.%I '
                   'for each statement execute function privado.catalogo_version_tocar()', t);
    insert into public.catalogo_version (catalogo) values (t) on conflict (catalogo) do nothing;
  end loop;
end
$$;

alter table public.catalogo_version enable row level security;
