-- Zona del negocio en las solicitudes de reprogramación: el gerente regional ve solo las
-- de su región.
--
-- Motivo: hasta ahora las solicitudes no guardaban la zona y el gerente regional
-- (perfiles.region, 20261204000008_perfiles_region.sql) veía todas. Con la zona, la API
-- aplica el mismo alcance que en GET /evaluations: el asesor ve las suyas; el gerente de
-- negocios, todas; el gerente regional, solo las de zonas de su región (zones.region).
--
-- La columna admite null solo por las filas que ya existen; la API la exige en cada
-- solicitud nueva y valida que la zona esté en el catálogo. Una solicitud sin zona no
-- entra en el alcance de ningún gerente regional (solo la ven su asesor y el gerente de
-- negocios).

alter table public.restructuring_requests
  add column if not exists zone_id text references public.zones (id);

create index if not exists restructuring_requests_zone_created_idx
  on public.restructuring_requests (zone_id, created_at desc);

comment on column public.restructuring_requests.zone_id is
  'Zona del negocio (zones.id). Obligatoria en las solicitudes nuevas (la exige la API); null solo en las anteriores a esta migración. Define el alcance del gerente regional.';

-- Seguridad: sin cambios. RLS ya está activa en la tabla (cada asesor lee solo lo suyo) y
-- la API escribe con service_role; se repiten los grants por claridad (son idempotentes).
alter table public.restructuring_requests enable row level security;

grant select on public.restructuring_requests to authenticated;
grant all on public.restructuring_requests to service_role;
