// What the statistics and export commands answer (backend app/statistics.py, app/exports.py).
import type { CountItem } from "../../components/HBarTable.vue";

export interface Stats {
  as_of: string;
  total: number;
  paused: number; // of them, whose membership rests
  by_gender: CountItem[];
  by_department: CountItem[];
  by_group: CountItem[];
  by_category: CountItem[];
  by_age_band: CountItem[];
  age_distribution: CountItem[];
  by_duration: CountItem[];
  by_duration_current: CountItem[];
  average_age: number | null;
  average_years: number | null;
  average_years_current: number | null;
  years: { year: number; joined: number; left: number; on_january_1: number }[];
}

export interface ReportRow {
  band: string;
  f: number;
  m: number;
  d: number;
  unknown: number;
  total: number;
}

export interface Report {
  as_of: string;
  age_basis: "year" | "day";
  bands: string[];
  sections: { key: string; label: string; rows: ReportRow[]; total: ReportRow }[];
}

export interface StatsSettings {
  age_bands: number[];
  report_bands: number[];
  report_age_basis: "year" | "day";
  report_paused: boolean;
  age_band_labels: string[];
  report_band_labels: string[];
}

export interface ExportColumn {
  key: string;
  label: string;
  bank: boolean;
  allowed: boolean;
}

export interface Preset {
  key: string;
  name: string;
  label: string;
  columns: string[];
}

export interface ExportOptions {
  columns: ExportColumn[];
  full_iban_allowed: boolean;
  presets: Preset[];
  consent_topics: { topic: string; title: string }[];
  categories: { id: number; name: string }[];
}

/** "0, 7, 15" -> [0, 7, 15]; null if it is not a list of whole numbers. */
export function parseBands(text: string): number[] | null {
  const parts = text.split(/[,;\s]+/).filter(Boolean);
  if (!parts.length || parts.some((p) => !/^\d+$/.test(p))) return null;
  return parts.map(Number);
}
