import type { BusinessCode, IssueKindCode } from "@/api/hooks";
import { num } from "@/lib/format";
import { MONTHS_SHORT } from "@/pages/dashboard/period";

export const ALL = "ALL";
export const ALL_KINDS = "all";

/** สีประจำหมวดค่าใช้จ่ายและกลุ่มธุรกิจ (ตามต้นแบบ Machine Maintenance) */
export const KIND_COLOR: Record<IssueKindCode, string> = {
  parts: "#2a78d6",
  fuel: "#7c6fe0",
  service: "#d661a6",
  lube: "#0e8a8f",
  grease: "#c98500",
  explosive: "#d95926",
};
export const BUSINESS_COLOR: Record<BusinessCode, string> = {
  gypsum: "#2a78d6",
  stone: "#c98500",
  dolomite: "#7c6fe0",
  port: "#199e70",
  transport: "#d95926",
};
export const MAINTENANCE_KINDS: IssueKindCode[] = [
  "parts",
  "service",
  "lube",
  "grease",
];

export const millions = (v: number) => num(v / 1_000_000, 2);
export const monthLabel = (m: string) =>
  MONTHS_SHORT[Number(m.slice(5, 7)) - 1];
/** "2026-03" -> "มี.ค. 69" */
export const monthYear = (m: string) =>
  `${monthLabel(m)} ${String(Number(m.slice(0, 4)) + 543).slice(2)}`;

export const COST_CENTRE = "ศูนย์ต้นทุน/ยังไม่ผูกรถ";
export const NO_GROUP = "ไม่ระบุกลุ่มเครื่องจักร";

/** "2026-08-07" -> "07/08/2569" (วัน/เดือน/ปี พ.ศ.) */
export const thaiDate = (iso: string) => {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return y && m && d ? `${d}/${m}/${Number(y) + 543}` : iso;
};
