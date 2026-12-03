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
export type CommitteeReport = Schemas["CommitteeReportResponse"];
export type CapacityMonth = Schemas["CapacityMonthModel"];
export type PlanBState = Schemas["PlanBStateResponse"];
export type PlanBAction = Schemas["PlanBActionRequest"]["action"];
export type PlanBStatus = PlanBState["status"];
export type EnfenStatus = Schemas["EnfenStatusResponse"];
export type RestructuringRequest = Schemas["RestructuringRequest"];
export type RestructuringOption = Schemas["RestructuringOptionModel"];
export type RestructuringResponse = Schemas["RestructuringResponse"];
export type Installment = Schemas["InstallmentModel"];
