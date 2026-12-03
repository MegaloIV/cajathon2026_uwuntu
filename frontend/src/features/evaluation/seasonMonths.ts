import type { ClientProfile } from "@/api/types";

export type MonthKind = "normal" | "strong" | "weak" | "none";
export type SeasonMonths = MonthKind[];

export const EMPTY_SEASON: SeasonMonths = Array.from({ length: 12 }, () => "normal");

const NEXT: Record<MonthKind, MonthKind> = {
  normal: "strong",
  strong: "weak",
  weak: "none",
  none: "normal",
};

export const cycleMonth = (season: SeasonMonths, index: number) =>
  season.map((kind, i) => (i === index ? NEXT[kind] : kind));

const monthsOf = (season: SeasonMonths, kind: MonthKind) =>
  season.flatMap((k, i) => (k === kind ? [i + 1] : []));

export const seasonToProfile = (season: SeasonMonths) => ({
  strong_months: monthsOf(season, "strong"),
  weak_months: monthsOf(season, "weak"),
  no_income_months: monthsOf(season, "none"),
});

export const profileToSeason = (profile: ClientProfile): SeasonMonths =>
  EMPTY_SEASON.map((_, i) => {
    const month = i + 1;
    if (profile.no_income_months?.includes(month)) return "none";
    if (profile.strong_months?.includes(month)) return "strong";
    if (profile.weak_months?.includes(month)) return "weak";
    return "normal";
  });
