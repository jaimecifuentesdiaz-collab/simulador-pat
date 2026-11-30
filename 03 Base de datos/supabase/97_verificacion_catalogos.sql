-- Título: Verificación de los catálogos: tablas, RLS, permisos, disparadores, índices y coherencia de los datos

with
tablas(tabla) as (
  values ('cat_fuente'), ('cat_cita'), ('cat_grupo_funcion'), ('cat_funcion_proceso'), ('cat_iso_categoria'), ('cat_norma_letra'),
         ('cat_layout_familia'), ('cat_simbolo'), ('cat_isa_senal'), ('cat_isa_pista'), ('cat_lazo_tipico'), ('cat_lazo_miembro'),
         ('cat_costo_referencia'), ('cat_equipo'), ('cat_equipo_parametro'), ('cat_equipo_referencia'), ('cat_tamano_comercial'),
         ('cat_diametro_nominal'), ('cat_factor_costo'), ('cat_internacion_pais'), ('cat_parametro_global'), ('cat_tipo_demanda'),
         ('cat_tipo_planta'), ('cat_operacion_tipo'), ('cat_compatibilidad'), ('cat_modelo_planta'), ('cat_tamano_planta'),
         ('cat_estado_material'), ('cat_precedencia'), ('cat_perfil_demanda'), ('cat_distribucion_llegada'), ('cat_desafio'),
         ('cat_calidad_variable'), ('cat_parametro_defecto')
),
funciones(firma) as (
  values ('privado.catalogo_marcar()'), ('privado.catalogo_version_tocar()')
),
cargado as (
  select coalesce(sum(filas), 0) > 0 as hay from public.catalogo_version
),
conteo as (
  select t.tabla,
         (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from public.%I', t.tabla), false, true, '')))[1]::text::integer as n
    from tablas t
   where to_regclass('public.' || t.tabla) is not null
),
fk_sin_indice as (
  select c.conrelid::regclass::text as tabla, c.conname
    from pg_constraint c
    join pg_class r on r.oid = c.conrelid
    join pg_namespace s on s.oid = r.relnamespace
   where c.contype = 'f' and s.nspname = 'public' and r.relname like 'cat\_%'
     and not exists (select 1 from pg_index i
                      where i.indrelid = c.conrelid
                        and (i.indkey::int2[])[0:cardinality(c.conkey) - 1] @> c.conkey
                        and (i.indkey::int2[])[0:cardinality(c.conkey) - 1] <@ c.conkey)
),
controles(n, control, ok) as (
  select 1, 'Existe y tiene RLS activo: public.' || t.tabla,
         coalesce((select c.relrowsecurity from pg_class c join pg_namespace s on s.oid = c.relnamespace
                    where s.nspname = 'public' and c.relname = t.tabla and c.relkind = 'r'), false)
    from tablas t
  union all
  select 1, 'Existe y tiene RLS activo: public.catalogo_version',
         coalesce((select c.relrowsecurity from pg_class c join pg_namespace s on s.oid = c.relnamespace
                    where s.nspname = 'public' and c.relname = 'catalogo_version' and c.relkind = 'r'), false)
  union all
  select 2, 'anon y authenticated leen public.' || t.tabla,
         to_regclass('public.' || t.tabla) is not null
         and has_table_privilege('anon', 'public.' || t.tabla, 'select')
         and has_table_privilege('authenticated', 'public.' || t.tabla, 'select')
    from tablas t
  union all
  select 2, 'anon y authenticated leen public.catalogo_version',
         to_regclass('public.catalogo_version') is not null
         and has_table_privilege('anon', 'public.catalogo_version', 'select')
         and has_table_privilege('authenticated', 'public.catalogo_version', 'select')
  union all
  select 3, 'anon no escribe public.' || t.tabla,
         to_regclass('public.' || t.tabla) is not null
         and not (has_table_privilege('anon', 'public.' || t.tabla, 'insert')
                  or has_table_privilege('anon', 'public.' || t.tabla, 'update')
                  or has_table_privilege('anon', 'public.' || t.tabla, 'delete')
                  or has_table_privilege('anon', 'public.' || t.tabla, 'truncate'))
    from tablas t
  union all
  select 3, 'Nadie escribe public.catalogo_version por fuera del disparador',
         to_regclass('public.catalogo_version') is not null
         and not (has_table_privilege('anon', 'public.catalogo_version', 'insert')
                  or has_table_privilege('authenticated', 'public.catalogo_version', 'insert')
                  or has_table_privilege('authenticated', 'public.catalogo_version', 'update')
                  or has_table_privilege('authenticated', 'public.catalogo_version', 'delete'))
  union all
  select 3, 'authenticated no vacía public.' || t.tabla,
         to_regclass('public.' || t.tabla) is not null and not has_table_privilege('authenticated', 'public.' || t.tabla, 'truncate')
    from tablas t
  union all
  select 4, 'Lectura abierta y escritura solo docente en public.' || t.tabla,
         exists (select 1 from pg_policies p where p.schemaname = 'public' and p.tablename = t.tabla and p.cmd = 'SELECT'
                    and p.roles @> array['anon']::name[])
         and exists (select 1 from pg_policies p where p.schemaname = 'public' and p.tablename = t.tabla and p.cmd = 'INSERT'
                        and p.roles = array['authenticated']::name[] and p.with_check like '%es_docente()%')
         and exists (select 1 from pg_policies p where p.schemaname = 'public' and p.tablename = t.tabla and p.cmd = 'UPDATE'
                        and p.roles = array['authenticated']::name[] and p.qual like '%es_docente()%' and p.with_check like '%es_docente()%')
         and exists (select 1 from pg_policies p where p.schemaname = 'public' and p.tablename = t.tabla and p.cmd = 'DELETE'
                        and p.roles = array['authenticated']::name[] and p.qual like '%es_docente()%')
         and not exists (select 1 from pg_policies p where p.schemaname = 'public' and p.tablename = t.tabla and p.cmd <> 'SELECT'
                            and (p.roles && array['anon', 'public']::name[]
                                 or (coalesce(p.qual, '') || coalesce(p.with_check, '')) not like '%es_docente()%'))
    from tablas t
  union all
  select 5, 'Disparadores de fecha y de versión en public.' || t.tabla,
         (select count(*) from pg_trigger g
           where g.tgrelid = to_regclass('public.' || t.tabla) and not g.tgisinternal
             and g.tgname in ('cat_marcar', 'cat_version', 'cat_version_vaciar')) = 3
    from tablas t
  union all
  select 6, 'Fila de versión para public.' || t.tabla,
         exists (select 1 from public.catalogo_version v where v.catalogo = t.tabla)
    from tablas t
  union all
  select 7, 'security definer y search_path vacío: ' || f.firma,
         coalesce((select p.prosecdef and coalesce(p.proconfig, '{}'::text[]) @> array['search_path=""']
                     from pg_proc p where p.oid = to_regprocedure(f.firma)), false)
    from funciones f
  union all
  select 7, 'anon y authenticated no ejecutan ' || f.firma,
         to_regprocedure(f.firma) is not null
         and not has_function_privilege('anon', to_regprocedure(f.firma), 'execute')
         and not has_function_privilege('authenticated', to_regprocedure(f.firma), 'execute')
    from funciones f
  union all
  select 7, 'La función public.es_docente() existe (02_funciones.sql)', to_regprocedure('public.es_docente()') is not null
  union all
  select 8, 'Llave foránea con índice: ' || coalesce((select string_agg(tabla || '.' || conname, ', ') from fk_sin_indice), 'todas'),
         not exists (select 1 from fk_sin_indice)
  union all
  select 9, 'La versión guarda la cantidad de filas de public.' || c.tabla,
         coalesce((select v.filas from public.catalogo_version v where v.catalogo = c.tabla), -1) = c.n
    from conteo c
  union all
  select 10, 'Catálogo con datos (después de la carga): public.' || c.tabla,
         c.n > 0 or not (select hay from cargado)
    from conteo c
  union all
  select 11, 'Cada parámetro de perfil de demanda tiene su perfil',
         not exists (select 1 from public.cat_parametro_defecto p
                      where p.ambito = 'perfil_demanda' and not exists (select 1 from public.cat_perfil_demanda d where d.id = p.dueno))
  union all
  select 11, 'Cada parámetro de distribución tiene su distribución',
         not exists (select 1 from public.cat_parametro_defecto p
                      where p.ambito = 'distribucion_llegada'
                        and not exists (select 1 from public.cat_distribucion_llegada d where d.id = p.dueno))
  union all
  select 11, 'Cada parámetro de síntesis tiene su tipo de planta',
         not exists (select 1 from public.cat_parametro_defecto p
                      where p.ambito = 'sintesis' and not exists (select 1 from public.cat_tipo_planta d where d.id = p.dueno))
  union all
  select 11, 'Cada estado que entrega la precedencia existe en su rubro',
         not exists (select 1 from public.cat_precedencia p
                      where p.entrega <> '' and p.rubro <> '*'
                        and not exists (select 1 from public.cat_estado_material e where e.rubro = p.rubro and e.codigo = p.entrega))
  union all
  select 11, 'Cada familia de modelos tiene un solo modelo base',
         not exists (select familia from public.cat_modelo_planta group by familia having count(*) filter (where es_base) <> 1)
  union all
  select 11, 'Cada tipo de planta tiene su cadena de operaciones',
         not exists (select 1 from public.cat_tipo_planta p where not exists (select 1 from public.cat_operacion_tipo o where o.planta_id = p.id))
  union all
  select 11, 'Toda combinación planta y demanda tiene nivel',
         (select count(*) from public.cat_compatibilidad)
           = (select count(*) from public.cat_tipo_planta) * (select count(*) from public.cat_tipo_demanda)
  union all
  select 11, 'Cada fila con valor numérico declara su tipo exacto',
         not exists (select 1 from public.cat_equipo_parametro where tipo_valor = 'int' and valor_num <> trunc(valor_num))
  union all
  select 12, 'Aviso de datos: parámetros de equipo sin fuente ni justificación: ' ||
             (select count(*) from public.cat_equipo_parametro
               where categoria <> 'Usuario' and btrim(fuente) = '' and btrim(justificacion) = ''),
         not exists (select 1 from public.cat_equipo_parametro
                      where categoria not in ('Usuario') and btrim(fuente) = '' and btrim(justificacion) = '')
)
select n, control, ok from controles
union all
select 99, 'Controles que fallaron: ' || count(*) filter (where not ok and n < 12) || '; avisos de datos: ' || count(*) filter (where not ok and n = 12),
       count(*) filter (where not ok and n < 12) = 0
  from controles
order by 1, 2;
