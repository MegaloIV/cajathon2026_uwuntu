import { request } from "./client";
import type {
  BusinessType,
  CommitteeReport,
  EnfenStatus,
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
  Zone,
} from "./types";

export const api = {
  businessTypes: () => request<BusinessType[]>("/catalogs/business-types"),
  zones: () => request<Zone[]>("/catalogs/zones"),
  enfenStatus: () => request<EnfenStatus>("/enfen/status"),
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
  planB: (evaluationId: string) => request<PlanBState>(`/evaluations/${evaluationId}/plan-b`),
  planBAction: (evaluationId: string, action: PlanBAction, note?: string) =>
    request<PlanBState>(`/evaluations/${evaluationId}/plan-b`, {
      method: "POST",
      body: { action, note: note?.trim() || null },
    }),
  restructuring: (body: RestructuringRequest) =>
    request<RestructuringResponse>("/restructuring/simulation", { method: "POST", body }),
  planningZones: () => request<PlanningResponse>("/planning/zones"),
  portfolioSimulation: (body: PortfolioSimulationRequest) =>
    request<PortfolioSimulationResponse>("/portfolio/simulation", { method: "POST", body }),
  exposure: () => request<ExposureCollection>("/exposure"),
};
