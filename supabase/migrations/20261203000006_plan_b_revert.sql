-- Revertir un plan B confirmado, a pedido del cliente.
--
-- Entrevista sobre el ciclo del negocio (docs/entrevista-ciclo-negocio.md, decisión 8): en
-- la pandemia se reprogramó de forma masiva y unilateral; los clientes que querían seguir
-- pagando llamaban al asesor y él gestionaba la vuelta al cronograma anterior. Aquí, la
-- misma idea: un plan B confirmado se puede revertir (vuelve el cronograma original), y
-- queda en el historial quién lo hizo y por qué.
--
-- Transiciones válidas:
--   not_offered → offered → accepted → confirmed → reverted
--                         ↘ rejected

alter table public.evaluations
  drop constraint if exists evaluations_plan_b_status_check;

alter table public.evaluations
  add constraint evaluations_plan_b_status_check
  check (plan_b_status in ('not_offered', 'offered', 'accepted', 'rejected', 'confirmed', 'reverted'));

comment on column public.evaluations.plan_b_status is
  'Estado del plan B: not_offered | offered | accepted | rejected | confirmed | reverted. Se aplica solo si el cliente lo acepta y el asesor lo confirma; si después el cliente no lo quiere, se revierte.';

alter table public.plan_b_status_history
  drop constraint if exists plan_b_status_history_transition_check;

alter table public.plan_b_status_history
  add constraint plan_b_status_history_transition_check check (
    (from_status, to_status) in (
      ('not_offered', 'offered'),
      ('offered', 'accepted'),
      ('offered', 'rejected'),
      ('accepted', 'confirmed'),
      ('confirmed', 'reverted')
    )
  );
