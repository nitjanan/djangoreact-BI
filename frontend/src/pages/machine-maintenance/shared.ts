import type { BusinessCode, IssueKindCode } from "@/api/hooks";
import { num } from "@/lib/format";
import { MONTHS_SHORT } from "@/pages/dashboard/period";

export const ALL = "ALL";
export const ALL_KINDS = "all";

/** สีประจำหมวดค่าใช้จ่ายและกลุ่มธุรกิจ (ตามต้นแบบ Machine Maintenance) */
export const KIND_COLOR: Record<IssueKindCode, string> = {
  parts: "#2F6BA8",
  fuel: "#E8892B",
  service: "#4FA38A",
  lube: "#8E6FB8",
  grease: "#B07D3A",
  explosive: "#C0504D",
};
export const BUSINESS_COLOR: Record<BusinessCode, string> = {
  gypsum: "#2F6BA8",
  stone: "#8a6a45",
  dolomite: "#7b62b0",
  port: "#19877a",
  transport: "#b5563c",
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
