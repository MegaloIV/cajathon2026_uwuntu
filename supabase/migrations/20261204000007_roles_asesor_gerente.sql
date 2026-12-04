-- Deja dos roles en perfiles: asesor y gerente.
--
-- Motivo: las entrevistas (docs/entrevista-mentor.md, docs/entrevista-experto-financiero.md
-- y docs/entrevista-ciclo-negocio.md) describen dos usuarios: el asesor de negocios, que
-- evalúa al cliente en la visita, y el gerente (de negocios o regional), que planifica por
-- zona. 'analista' pasa a llamarse 'asesor', como en la Caja. 'supervisor' no aparece en
-- ninguna entrevista y tenía los mismos permisos que los gerentes; 'gerente_negocios' y
-- 'gerente_regional' también tenían los mismos permisos. Los tres pasan a 'gerente', así
-- que nadie pierde acceso.

alter table public.perfiles
  drop constraint if exists perfiles_rol_check;

update public.perfiles set rol = 'asesor' where rol = 'analista';
update public.perfiles set rol = 'gerente'
  where rol in ('supervisor', 'gerente_negocios', 'gerente_regional');

alter table public.perfiles
  alter column rol set default 'asesor';

alter table public.perfiles
  add constraint perfiles_rol_check
  check (rol in ('asesor', 'gerente'));

comment on column public.perfiles.rol is
  'asesor: evalúa clientes en la visita y lleva el plan B de sus evaluaciones. '
  'gerente (de negocios o regional): además, planificación por zona, cartera, estado ENFEN '
  'y todas las evaluaciones.';

comment on table public.perfiles is
  'Datos de aplicación del usuario (asesor o gerente). 1:1 con auth.users.';
