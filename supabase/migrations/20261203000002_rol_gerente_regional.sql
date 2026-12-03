-- Añade el rol 'gerente_regional' a perfiles.
--
-- Motivo: según la entrevista con el mentor (docs/entrevista-mentor.md), los
-- gerentes regionales son el usuario más valioso de la herramienta y tienen su
-- propia vista, GET /planificacion/zonas: ajustan metas de colocación y peso de
-- cobranza por zona y mes. El rol 'supervisor' no cubre ese caso.

alter table public.perfiles
  drop constraint if exists perfiles_rol_check;

alter table public.perfiles
  add constraint perfiles_rol_check
  check (rol in ('analista', 'supervisor', 'gerente_regional'));

comment on column public.perfiles.rol is
  'analista: evalúa clientes en la visita. supervisor: revisa a los analistas. '
  'gerente_regional: planificación por zona (GET /planificacion/zonas).';
