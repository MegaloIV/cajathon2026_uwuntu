import type { components } from "./schema";

type Schemas = components["schemas"];

export type BusinessType = Schemas["BusinessType"];
export type Zone = Schemas["Zone"];
export type ClientProfile = Schemas["ClientProfileModel"];
export type ProfileResponse = Schemas["ProfileResponse"];
export type ScheduleRequest = Schemas["ScheduleRequest"];
export type SchedulesResponse = Schemas["SchedulesResponse"];
export type Schedule = Schemas["ScheduleModel"];
export type BusinessCycle = Schemas["BusinessCycleModel"];
export type CyclePhase = BusinessCycle["current_phase"];
export type EarlyWarning = Schemas["EarlyWarningModel"];
export type AdvisorSummary = Schemas["AdvisorSummaryModel"];
export type CreditBureau = Schemas["CreditBureauModel"];
export type SbsRating = CreditBureau["sbs_rating"];
export type ExpectedEvent = Schemas["ExpectedEventModel"];
export type CommitteeReport = Schemas["CommitteeReportResponse"];
export type CapacityMonth = Schemas["CapacityMonthModel"];
export type PlanBState = Schemas["PlanBStateResponse"];
export type PlanBAction = Schemas["PlanBActionRequest"]["action"];
export type PlanBStatus = PlanBState["status"];
export type EvaluationSummary = Schemas["EvaluationSummaryModel"];
export type EvaluationList = Schemas["EvaluationListResponse"];
export type EvaluationDetail = Schemas["EvaluationDetailResponse"];
export type EvaluationAdvisorList = Schemas["EvaluationAdvisorList"];
export type EnfenStatus = Schemas["EnfenStatusResponse"];
export type EnfenStatusUpdate = Schemas["EnfenStatusUpdate"];
export type ExplanationRequest = Schemas["ExplanationRequest"];
export type ExplanationResponse = Schemas["ExplanationResponse"];
export type ScenariosResponse = Schemas["ScenariosResponse"];
export type RestructuringRequest = Schemas["RestructuringRequest"];
export type RestructuringOption = Schemas["RestructuringOptionModel"];
export type RestructuringResponse = Schemas["RestructuringResponse"];
export type Installment = Schemas["InstallmentModel"];
export type Scenario = Schemas["PortfolioSimulationRequest"]["scenario"];
export type PlanningResponse = Schemas["PlanningResponse"];
export type PlanningRow = Schemas["PlanningRow"];
export type CollectionResponse = Schemas["CollectionResponse"];
export type CollectionLoan = Schemas["CollectionLoanModel"];
export type CollectionAction = CollectionLoan["action"];
export type RainConfirmation = Schemas["RainConfirmationModel"];
export type PortfolioSimulationRequest = Schemas["PortfolioSimulationRequest"];
export type PortfolioSimulationResponse = Schemas["PortfolioSimulationResponse"];
export type PortfolioResult = Schemas["PortfolioResultByType"];
export type ExposureCollection = Schemas["ExposureCollection"];
export type ZoneExposure = Schemas["ZoneFeature"];
export type RiskLevel = Schemas["ZoneProperties"]["risk_level"];

// Streams SSE de la explicación y del sustento (`…/stream`). El OpenAPI no describe cada evento,
// así que su forma sale de los tipos de las respuestas sin streaming.
export type TextOrigin = ExplanationResponse["origin"];
export type CommitteeReportFacts = Omit<CommitteeReport, "text" | "origin">;
export type TextStreamEvent<Facts = never> =
  | { event: "facts"; data: Facts }
  | { event: "delta" | "replace"; data: { text: string } }
  | { event: "done"; data: { text: string; origin: TextOrigin } };
