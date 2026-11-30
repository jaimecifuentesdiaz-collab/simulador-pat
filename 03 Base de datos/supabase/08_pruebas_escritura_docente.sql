-- Título: Pruebas de la escritura del docente desde el Mantenedor en los catálogos cat_, dentro de una transacción que se deshace
-- Repite las mismas sentencias que manda la aplicación (pat_sim/datos/mantenedor_catalogos.escribir_nube por la Data API):
-- upsert por la clave primaria (insert ... on conflict do update), update por id e insert sin id en las tablas con identidad,
-- y delete por la clave primaria. Comprueba que solo la cuenta docente escribe, que la versión sube solo si cambia el contenido y
-- que actualizado_por queda con la cuenta. Se corre después de 05, 06 y 96; no deja nada escrito (rollback al final).
-- No se pudo probar contra PostgreSQL en esta tarea: queda para el SQL Editor del proyecto real.

begin;

insert into privado.preasignaciones (email, rol, nombre) values
  ('prueba.mant.docente@pruebas.invalid', 'docente', 'Docente de prueba del mantenedor'),
  ('prueba.mant.est@pruebas.invalid', 'estudiante', 'Estudiante de prueba del mantenedor')
on conflict (email) do update set rol = excluded.rol, nombre = excluded.nombre;

insert into auth.users (id, email, aud, role, raw_user_meta_data) values
  ('00000000-0000-4000-8000-0000000d0d01', 'prueba.mant.docente@pruebas.invalid', 'authenticated', 'authenticated', '{}'),
  ('00000000-0000-4000-8000-0000000d0e01', 'prueba.mant.est@pruebas.invalid',     'authenticated', 'authenticated', '{}');

do $$
begin
  if exists (select 1 from public.cat_equipo where tipo = 'prueba_mant_eq') then
    raise exception 'FALLA: el tipo prueba_mant_eq ya existe y la prueba lo necesita libre';
  end if;
end $$;

-- 1. El docente crea un tipo de equipo de prueba y su parámetro con upsert, como el Mantenedor.
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000d0d01","role":"authenticated"}', true);
insert into public.cat_equipo (tipo, nombre, rubro, rubros, clase_en_codigo, modulo, simbolo, iso_letra, nombre_referencia,
                               unidad_capacidad, variable_costo, familia_hand, equipo_turton, clase_costo, nota_costo, fuente)
values ('prueba_mant_eq', 'Equipo de prueba', 'general', '{}', false, '', '', '', '', '', '', '', '', '', '', 'Prueba')
on conflict (tipo) do update set nombre = excluded.nombre;
insert into public.cat_equipo_parametro (tipo, clave, orden, nombre, tipo_valor, valor_num, valor_texto, unidad, categoria, fuente,
                                         justificacion, minimo, maximo)
values ('prueba_mant_eq', 'eta', 1, 'Rendimiento', 'float', 0.85, null, '', 'Supuesto', 'Prueba', '', 0, 1)
on conflict (tipo, clave) do update set valor_num = excluded.valor_num, fuente = excluded.fuente;
reset role;

do $$
begin
  perform set_config('pruebas_mant.v1', (select version::text from public.catalogo_version where catalogo = 'cat_equipo_parametro'), true);
  if (select actualizado_por from public.cat_equipo_parametro where tipo = 'prueba_mant_eq' and clave = 'eta')
     is distinct from '00000000-0000-4000-8000-0000000d0d01'::uuid then
    raise exception 'FALLA: actualizado_por no quedó con la cuenta docente';
  end if;
end $$;

-- 2. El mismo upsert con el mismo valor no sube la versión; con otro valor la sube en 1.
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000d0d01","role":"authenticated"}', true);
insert into public.cat_equipo_parametro (tipo, clave, orden, nombre, tipo_valor, valor_num, valor_texto, unidad, categoria, fuente,
                                         justificacion, minimo, maximo)
values ('prueba_mant_eq', 'eta', 1, 'Rendimiento', 'float', 0.85, null, '', 'Supuesto', 'Prueba', '', 0, 1)
on conflict (tipo, clave) do update set valor_num = excluded.valor_num, fuente = excluded.fuente;
reset role;
do $$
begin
  if (select version from public.catalogo_version where catalogo = 'cat_equipo_parametro') <> current_setting('pruebas_mant.v1')::bigint then
    raise exception 'FALLA: un upsert sin cambios subió la versión';
  end if;
end $$;
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000d0d01","role":"authenticated"}', true);
insert into public.cat_equipo_parametro (tipo, clave, orden, nombre, tipo_valor, valor_num, valor_texto, unidad, categoria, fuente,
                                         justificacion, minimo, maximo)
values ('prueba_mant_eq', 'eta', 1, 'Rendimiento', 'float', 0.9, null, '', 'Supuesto', 'Prueba editada', '', 0, 1)
on conflict (tipo, clave) do update set valor_num = excluded.valor_num, fuente = excluded.fuente;
reset role;
do $$
begin
  if (select version from public.catalogo_version where catalogo = 'cat_equipo_parametro') <> current_setting('pruebas_mant.v1')::bigint + 1 then
    raise exception 'FALLA: el upsert con un valor nuevo no subió la versión en 1';
  end if;
  if (select valor_num from public.cat_equipo_parametro where tipo = 'prueba_mant_eq' and clave = 'eta') <> 0.9 then
    raise exception 'FALLA: el upsert del docente no cambió el valor';
  end if;
end $$;

-- 3. La cuenta estudiante no puede hacer el upsert, el update ni el delete.
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000d0e01","role":"authenticated"}', true);
do $$
declare
  n int;
begin
  begin
    insert into public.cat_equipo_parametro (tipo, clave, orden, nombre, tipo_valor, valor_num, valor_texto, unidad, categoria, fuente,
                                             justificacion, minimo, maximo)
    values ('prueba_mant_eq', 'eta', 1, 'Rendimiento', 'float', 0.1, null, '', 'Supuesto', 'Estudiante', '', 0, 1)
    on conflict (tipo, clave) do update set valor_num = excluded.valor_num;
    raise exception 'FALLA: el estudiante hizo un upsert en un catálogo';
  exception when insufficient_privilege then null;
  end;
  update public.cat_equipo_parametro set valor_num = 0.2 where tipo = 'prueba_mant_eq' and clave = 'eta';
  get diagnostics n = row_count;
  if n <> 0 then
    raise exception 'FALLA: el estudiante cambió un parámetro';
  end if;
  delete from public.cat_equipo_parametro where tipo = 'prueba_mant_eq' and clave = 'eta';
  get diagnostics n = row_count;
  if n <> 0 then
    raise exception 'FALLA: el estudiante borró un parámetro';
  end if;
end $$;
reset role;

-- 4. Tabla con identidad generada: el docente cambia por id e inserta sin id; después borra por la clave primaria.
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000d0d01","role":"authenticated"}', true);
insert into public.cat_desafio (titulo, enunciado, producto, rubro, demanda, precios, autor, activo)
values ('prueba_mant_desafio', 'diseñar', 'X', 'general', '{}'::jsonb, '[]'::jsonb, 'Prueba', true);
update public.cat_desafio set activo = false where id = (select id from public.cat_desafio where titulo = 'prueba_mant_desafio');
delete from public.cat_equipo_parametro where tipo = 'prueba_mant_eq' and clave = 'eta';
reset role;
do $$
begin
  if (select activo from public.cat_desafio where titulo = 'prueba_mant_desafio') then
    raise exception 'FALLA: el docente no pudo cambiar un desafío por su id';
  end if;
  if exists (select 1 from public.cat_equipo_parametro where tipo = 'prueba_mant_eq') then
    raise exception 'FALLA: el docente no pudo borrar un parámetro por su clave primaria';
  end if;
  if (select version from public.catalogo_version where catalogo = 'cat_equipo_parametro') <> current_setting('pruebas_mant.v1')::bigint + 2 then
    raise exception 'FALLA: borrar un parámetro no subió la versión';
  end if;
end $$;

rollback;

select '08_pruebas_escritura_docente: todas las pruebas pasaron' as resultado;
