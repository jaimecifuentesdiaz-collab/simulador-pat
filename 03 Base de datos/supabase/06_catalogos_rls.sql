-- Título: Reglas RLS y permisos de los catálogos: lectura para todos y escritura solo para la cuenta docente

alter table public.catalogo_version enable row level security;
revoke all on table public.catalogo_version from public, anon, authenticated;
grant usage on schema public to anon, authenticated;
grant select on table public.catalogo_version to anon, authenticated;

drop policy if exists catalogo_version_ver on public.catalogo_version;
create policy catalogo_version_ver on public.catalogo_version
  for select to anon, authenticated
  using (true);

revoke all on function privado.catalogo_marcar() from public, anon, authenticated;
revoke all on function privado.catalogo_version_tocar() from public, anon, authenticated;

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
    execute format('revoke all on table public.%I from public, anon, authenticated', t);
    execute format('grant select on table public.%I to anon, authenticated', t);
    execute format('grant insert, update, delete on table public.%I to authenticated', t);

    execute format('drop policy if exists %I on public.%I', t || '_ver', t);
    if t = 'cat_desafio' then
      execute format('create policy %I on public.%I for select to anon, authenticated using (activo)', t || '_ver', t);
      execute format('drop policy if exists %I on public.%I', t || '_ver_docente', t);
      execute format('create policy %I on public.%I for select to authenticated using ((select public.es_docente()))',
                     t || '_ver_docente', t);
    else
      execute format('create policy %I on public.%I for select to anon, authenticated using (true)', t || '_ver', t);
    end if;

    execute format('drop policy if exists %I on public.%I', t || '_crear', t);
    execute format('create policy %I on public.%I for insert to authenticated with check ((select public.es_docente()))',
                   t || '_crear', t);
    execute format('drop policy if exists %I on public.%I', t || '_cambiar', t);
    execute format('create policy %I on public.%I for update to authenticated '
                   'using ((select public.es_docente())) with check ((select public.es_docente()))', t || '_cambiar', t);
    execute format('drop policy if exists %I on public.%I', t || '_quitar', t);
    execute format('create policy %I on public.%I for delete to authenticated using ((select public.es_docente()))',
                   t || '_quitar', t);
  end loop;
end
$$;

revoke all on sequence public.cat_equipo_referencia_id_seq from public, anon, authenticated;
revoke all on sequence public.cat_desafio_id_seq from public, anon, authenticated;
grant usage, select on sequence public.cat_equipo_referencia_id_seq to authenticated;
grant usage, select on sequence public.cat_desafio_id_seq to authenticated;
