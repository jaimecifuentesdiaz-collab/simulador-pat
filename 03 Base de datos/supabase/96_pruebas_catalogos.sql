-- Título: Pruebas de permisos y de versión de los catálogos con cuentas simuladas, dentro de una transacción que se deshace

begin;

insert into privado.preasignaciones (email, rol, nombre) values
  ('prueba.cat.docente@pruebas.invalid', 'docente', 'Docente de prueba'),
  ('prueba.cat.est@pruebas.invalid', 'estudiante', 'Estudiante de prueba')
on conflict (email) do update set rol = excluded.rol, nombre = excluded.nombre;

insert into auth.users (id, email, aud, role, raw_user_meta_data) values
  ('00000000-0000-4000-8000-0000000c0d01', 'prueba.cat.docente@pruebas.invalid', 'authenticated', 'authenticated', '{}'),
  ('00000000-0000-4000-8000-0000000c0e01', 'prueba.cat.est@pruebas.invalid',     'authenticated', 'authenticated', '{}');

do $$
begin
  if (select rol from public.perfiles where id = '00000000-0000-4000-8000-0000000c0d01') is distinct from 'docente' then
    raise exception 'FALLA: la cuenta docente de prueba no quedó con su rol';
  end if;
  if (select rol from public.perfiles where id = '00000000-0000-4000-8000-0000000c0e01') is distinct from 'estudiante' then
    raise exception 'FALLA: la cuenta estudiante de prueba no quedó con su rol';
  end if;
  if exists (select 1 from public.cat_iso_categoria where numero in (98, 99)) then
    raise exception 'FALLA: las categorías 98 y 99 ya existen y la prueba las necesita libres';
  end if;
  perform set_config('pruebas_cat.version0', (select version::text from public.catalogo_version where catalogo = 'cat_iso_categoria'), true);
  perform set_config('pruebas_cat.filas0', (select filas::text from public.catalogo_version where catalogo = 'cat_iso_categoria'), true);
end $$;

set local role anon;
do $$
declare
  n int;
begin
  perform 1 from public.cat_iso_categoria limit 1;
  perform 1 from public.catalogo_version limit 1;
  perform 1 from public.cat_simbolo limit 1;
  if (select count(*) from public.catalogo_version) < 34 then
    raise exception 'FALLA: anon no ve las 34 filas de catalogo_version';
  end if;
  begin
    insert into public.cat_iso_categoria (numero, nombre) values (98, 'anon');
    raise exception 'FALLA: anon insertó en un catálogo';
  exception when insufficient_privilege then null;
  end;
  begin
    update public.cat_iso_categoria set nombre = 'anon';
    raise exception 'FALLA: anon actualizó un catálogo';
  exception when insufficient_privilege then null;
  end;
  begin
    delete from public.cat_iso_categoria;
    raise exception 'FALLA: anon borró de un catálogo';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.catalogo_version (catalogo, version) values ('cat_anon', 1);
    raise exception 'FALLA: anon escribió catalogo_version';
  exception when insufficient_privilege then null;
  end;
  begin
    update public.catalogo_version set version = 0;
    raise exception 'FALLA: anon actualizó catalogo_version';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000c0e01","role":"authenticated"}', true);
do $$
begin
  perform 1 from public.cat_iso_categoria limit 1;
  if (select count(*) from public.catalogo_version) < 34 then
    raise exception 'FALLA: el estudiante no ve las 34 filas de catalogo_version';
  end if;
  begin
    insert into public.cat_iso_categoria (numero, nombre) values (98, 'estudiante');
    raise exception 'FALLA: el estudiante insertó en un catálogo';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.cat_equipo (tipo) values ('prueba_cat_est');
    raise exception 'FALLA: el estudiante insertó en cat_equipo';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.catalogo_version (catalogo, version) values ('cat_est', 1);
    raise exception 'FALLA: el estudiante escribió catalogo_version';
  exception when insufficient_privilege then null;
  end;
  begin
    update public.catalogo_version set version = 0;
    raise exception 'FALLA: el estudiante actualizó catalogo_version';
  exception when insufficient_privilege then null;
  end;
  begin
    delete from public.catalogo_version;
    raise exception 'FALLA: el estudiante borró catalogo_version';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000c0d01","role":"authenticated"}', true);
insert into public.cat_iso_categoria (numero, nombre) values (98, 'Prueba uno'), (99, 'Prueba dos');
do $$
declare
  v0 bigint := current_setting('pruebas_cat.version0')::bigint;
  f0 int := current_setting('pruebas_cat.filas0')::int;
  r record;
begin
  select * into r from public.catalogo_version where catalogo = 'cat_iso_categoria';
  if r.version <> v0 + 1 then
    raise exception 'FALLA: insertar dos filas en una sentencia no subió la versión en 1 (era %, quedó %)', v0, r.version;
  end if;
  if r.filas <> f0 + 2 then
    raise exception 'FALLA: catalogo_version no cuenta las filas insertadas';
  end if;
  if r.actualizado_por is distinct from '00000000-0000-4000-8000-0000000c0d01'::uuid then
    raise exception 'FALLA: catalogo_version no guarda la cuenta que cambió el catálogo';
  end if;
  perform set_config('pruebas_cat.version1', r.version::text, true);
  perform set_config('pruebas_cat.huella1', r.huella, true);
end $$;

update public.cat_iso_categoria set nombre = nombre where numero = 98;
do $$
declare
  r record;
begin
  select * into r from public.catalogo_version where catalogo = 'cat_iso_categoria';
  if r.version <> current_setting('pruebas_cat.version1')::bigint then
    raise exception 'FALLA: un update que deja la fila igual subió la versión';
  end if;
  if r.huella <> current_setting('pruebas_cat.huella1') then
    raise exception 'FALLA: un update que deja la fila igual cambió la huella';
  end if;
end $$;

update public.cat_iso_categoria set nombre = 'Prueba dos cambiada' where numero = 99;
do $$
declare
  r record;
begin
  select * into r from public.catalogo_version where catalogo = 'cat_iso_categoria';
  if r.version <> current_setting('pruebas_cat.version1')::bigint + 1 then
    raise exception 'FALLA: un cambio real no subió la versión en 1';
  end if;
  if r.huella = current_setting('pruebas_cat.huella1') then
    raise exception 'FALLA: un cambio real no cambió la huella';
  end if;
  if (select version from public.catalogo_version where catalogo = 'cat_cita') is null then
    raise exception 'FALLA: falta la fila de cat_cita en catalogo_version';
  end if;
  perform set_config('pruebas_cat.version2', r.version::text, true);
end $$;

insert into public.cat_desafio (titulo, activo) values ('prueba_cat_oculto', false), ('prueba_cat_visible', true);
insert into public.cat_equipo (tipo) values ('prueba_cat_equipo');
insert into public.cat_equipo_referencia (tipo, punto, modelo) values ('prueba_cat_equipo', 'medio', 'modelo de prueba');
do $$
begin
  if (select count(*) from public.cat_desafio where titulo like 'prueba\_cat\_%') <> 2 then
    raise exception 'FALLA: el docente no ve los dos desafíos, el oculto y el visible';
  end if;
  if (select count(*) from public.cat_equipo_referencia where tipo = 'prueba_cat_equipo') <> 1 then
    raise exception 'FALLA: el docente no pudo insertar una referencia de equipo con identificador generado';
  end if;
  begin
    update public.catalogo_version set version = 0;
    raise exception 'FALLA: el docente actualizó catalogo_version';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.catalogo_version (catalogo, version) values ('cat_docente', 1);
    raise exception 'FALLA: el docente insertó en catalogo_version';
  exception when insufficient_privilege then null;
  end;
  begin
    delete from public.catalogo_version;
    raise exception 'FALLA: el docente borró de catalogo_version';
  exception when insufficient_privilege then null;
  end;
end $$;
reset role;

set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000c0e01","role":"authenticated"}', true);
do $$
declare
  n int;
begin
  if (select count(*) from public.cat_desafio where titulo like 'prueba\_cat\_%') <> 1 then
    raise exception 'FALLA: el estudiante no ve solo el desafío activo';
  end if;
  update public.cat_iso_categoria set nombre = 'estudiante' where numero = 98;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLA: el estudiante actualizó una fila de un catálogo'; end if;
  if (select nombre from public.cat_iso_categoria where numero = 98) <> 'Prueba uno' then
    raise exception 'FALLA: el nombre de la categoría cambió por la acción del estudiante';
  end if;
  delete from public.cat_iso_categoria where numero in (98, 99);
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FALLA: el estudiante borró filas de un catálogo'; end if;
  if (select count(*) from public.cat_iso_categoria where numero in (98, 99)) <> 2 then
    raise exception 'FALLA: las filas de prueba desaparecieron por la acción del estudiante';
  end if;
  if (select version from public.catalogo_version where catalogo = 'cat_iso_categoria') <> current_setting('pruebas_cat.version2')::bigint then
    raise exception 'FALLA: intentos del estudiante sin efecto subieron la versión';
  end if;
end $$;
reset role;

set local role anon;
do $$
begin
  if (select count(*) from public.cat_desafio where titulo like 'prueba\_cat\_%') <> 1 then
    raise exception 'FALLA: anon no ve solo el desafío activo';
  end if;
end $$;
reset role;

set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-0000000c0d01","role":"authenticated"}', true);
update public.cat_desafio set activo = true where titulo = 'prueba_cat_oculto';
delete from public.cat_iso_categoria where numero = 99;
do $$
declare
  r record;
begin
  select * into r from public.catalogo_version where catalogo = 'cat_iso_categoria';
  if r.version <> current_setting('pruebas_cat.version2')::bigint + 1 then
    raise exception 'FALLA: borrar una fila no subió la versión en 1';
  end if;
  if r.filas <> current_setting('pruebas_cat.filas0')::int + 1 then
    raise exception 'FALLA: catalogo_version no cuenta las filas tras borrar';
  end if;
  if exists (select 1 from public.cat_iso_categoria where numero = 99) then
    raise exception 'FALLA: el docente no pudo borrar una fila de un catálogo';
  end if;
  if (select version from public.catalogo_version where catalogo = 'cat_desafio') < 1 then
    raise exception 'FALLA: cat_desafio no registró sus cambios en catalogo_version';
  end if;
end $$;
reset role;

rollback;

select '96_pruebas_catalogos: todas las pruebas pasaron' as resultado;
