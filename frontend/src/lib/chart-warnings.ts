import { createContext, useContext } from 'react'

/** chart_warnings ของหน้า {กราฟ: [ข้อความ]} ให้ ChartCard/Section ดึงตาม warnKey */
export const ChartWarningsContext = createContext<Record<string, string[]>>({})

/** ข้อความเตือนของกราฟ: จาก backend (ตาม key) + ที่กราฟคิดเอง (extra) */
export function useChartWarnings(key: string | undefined, extra?: (string | false | null | undefined)[]) {
  const all = useContext(ChartWarningsContext)
  return [...(key ? (all[key] ?? []) : []), ...(extra ?? []).filter((t): t is string => Boolean(t))]
}
