import { request, streamPost, type StreamEvent } from "./client";
import type { components } from "./schema";
import type {
  BusinessType,
  CollectionResponse,
  CommitteeReport,
  CommitteeReportFacts,
  EnfenStatus,
  EnfenStatusUpdate,
  EvaluationAdvisorList,
  EvaluationDetail,
  EvaluationList,
  ExplanationRequest,
  ExplanationResponse,
  ExposureCollection,
  PlanBAction,
  PlanBState,
  PlanningResponse,
  PortfolioSimulationRequest,
  PortfolioSimulationResponse,
  ProfileResponse,
  RestructuringRequest,
  RestructuringResponse,
  ScenariosResponse,
  Schedule,
  ScheduleRequest,
  SchedulesResponse,
  TextStreamEvent,
  Zone,
} from "./types";

// Solicitudes de reprogramación (tipos directos del OpenAPI).
type RestructuringSchemas = components["schemas"];

export type EvaluationFilters = {
  limit?: number;
  offset?: number;
  zone_id?: string;
  business_type_id?: string;
  /** Solo gerentes: un asesor (ids de `evaluationAdvisors`). */
  advisor_id?: string;
};

export const api = {
  businessTypes: () => request<BusinessType[]>("/catalogs/business-types"),
  zones: () => request<Zone[]>("/catalogs/zones"),
  enfenStatus: () => request<EnfenStatus>("/enfen/status"),
  /** Solo gerentes: cambia el estado oficial del ENFEN para todas las evaluaciones nuevas. */
  updateEnfenStatus: (body: EnfenStatusUpdate) =>
    request<EnfenStatus>("/enfen/status", { method: "PUT", body }),
  scenarios: () => request<ScenariosResponse>("/scenarios"),
  extractProfile: (conversation: string, businessType?: string) =>
    request<ProfileResponse>("/profile", {
      method: "POST",
      body: { conversation, business_type: businessType ?? null },
    }),
  schedules: (body: ScheduleRequest) =>
    request<SchedulesResponse>("/schedules", { method: "POST", body }),
  committeeReport: (body: ScheduleRequest, chosenSchedule: Schedule["kind"]) =>
    request<CommitteeReport>("/schedules/committee-report", {
      method: "POST",
      body: { ...body, chosen_schedule: chosenSchedule },
    }),
  scheduleExplanation: (body: ExplanationRequest) =>
    request<ExplanationResponse>("/schedules/explanation", { method: "POST", body }),
  /** El sustento a medida que el LLM lo escribe: `facts`, `delta`/`replace` y `done`. */
  streamCommitteeReport: (
    body: ScheduleRequest,
    chosenSchedule: Schedule["kind"],
    onEvent: (event: TextStreamEvent<CommitteeReportFacts>) => void,
    signal?: AbortSignal,
  ) =>
    streamPost(
      "/schedules/committee-report/stream",
      { ...body, chosen_schedule: chosenSchedule },
      onEvent as (event: StreamEvent) => void,
      signal,
    ),
  /** La explicación a medida que el LLM la escribe: `delta`/`replace` y `done`. */
  streamScheduleExplanation: (
    body: ExplanationRequest,
    onEvent: (event: TextStreamEvent) => void,
    signal?: AbortSignal,
  ) =>
    streamPost(
      "/schedules/explanation/stream",
      body,
      onEvent as (event: StreamEvent) => void,
      signal,
    ),
  evaluations: (filters: EvaluationFilters = {}) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters))
      if (value !== undefined && value !== "") params.set(key, String(value));
    const query = params.toString();
    return request<EvaluationList>(`/evaluations${query ? `?${query}` : ""}`);
  },
  /** Solo gerentes: asesores con evaluaciones (el regional, los de su región), para filtrar. */
  evaluationAdvisors: () => request<EvaluationAdvisorList>("/evaluations/advisors"),
  evaluation: (evaluationId: string) =>
    request<EvaluationDetail>(`/evaluations/${encodeURIComponent(evaluationId)}`),
  planB: (evaluationId: string) => request<PlanBState>(`/evaluations/${evaluationId}/plan-b`),
  planBAction: (evaluationId: string, action: PlanBAction, note?: string) =>
    request<PlanBState>(`/evaluations/${evaluationId}/plan-b`, {
      method: "POST",
      body: { action, note: note?.trim() || null },
    }),
  restructuring: (body: RestructuringRequest) =>
    request<RestructuringResponse>("/restructuring/simulation", { method: "POST", body }),
  restructuringEvaluation: (body: RestructuringSchemas["RestructuringEvaluationRequest"]) =>
    request<RestructuringSchemas["RestructuringEvaluationResponse"]>("/restructuring/evaluation", {
      method: "POST",
      body,
    }),
  restructuringRequests: (limit = 20) =>
    request<RestructuringSchemas["RestructuringRequestList"]>(
      `/restructuring/requests?limit=${limit}`,
    ),
  restructuringRequest: (id: string) =>
    request<RestructuringSchemas["RestructuringRequestDetail"]>(`/restructuring/requests/${id}`),
  createRestructuringRequest: (body: RestructuringSchemas["RestructuringRequestCreate"]) =>
    request<RestructuringSchemas["RestructuringRequestDetail"]>("/restructuring/requests", {
      method: "POST",
      body,
    }),
  restructuringAction: (id: string, body: RestructuringSchemas["RestructuringActionRequest"]) =>
    request<RestructuringSchemas["RestructuringRequestDetail"]>(
      `/restructuring/requests/${id}/status`,
      { method: "POST", body },
    ),
  planningZones: (params: { start?: string; months?: number; zone?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.start) query.set("start", params.start);
    if (params.months) query.set("months", String(params.months));
    if (params.zone) query.set("zone", params.zone);
    const suffix = query.toString();
    return request<PlanningResponse>(`/planning/zones${suffix ? `?${suffix}` : ""}`);
  },
  planningCollection: (zoneId: string, month: string, limit = 50) =>
    request<CollectionResponse>(
      `/planning/collection?${new URLSearchParams({ zone_id: zoneId, month, limit: String(limit) })}`,
    ),
  portfolioSimulation: (body: PortfolioSimulationRequest) =>
    request<PortfolioSimulationResponse>("/portfolio/simulation", { method: "POST", body }),
  exposure: () => request<ExposureCollection>("/exposure"),
};
