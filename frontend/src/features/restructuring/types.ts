import type { components } from "@/api/schema";

type Schemas = components["schemas"];

export type RepaymentCapacity = Schemas["RepaymentCapacityModel"];
export type RestructuringEvaluation = Schemas["RestructuringEvaluationRequest"];
export type RestructuringEvaluationResult = Schemas["RestructuringEvaluationResponse"];
export type RestructuringDetail = Schemas["RestructuringRequestDetail"];
export type RestructuringSummary = Schemas["RestructuringRequestSummary"];
export type RestructuringContract = Schemas["RestructuringContractModel"];
export type RestructuringStatus = RestructuringDetail["status"];
export type RestructuringAction = Schemas["RestructuringActionRequest"]["action"];
