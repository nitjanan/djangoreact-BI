import { num } from '@/lib/format'

/** พ.ศ. = ค.ศ. + 543 */
export const BE = 543
export const pct = (v: number | null | undefined) => (v == null ? '-' : `${num(v * 100, 0)}%`)
export const tons = (v: number) => (Math.abs(v) >= 10_000 ? `${num(v / 1000, 1)}K` : num(v, 0))
/** สัดส่วน 0–1 เป็น % ทศนิยม 1 ตำแหน่ง (OEE/A/P) */
export const pct1 = (v: number | null | undefined) => (v == null ? '-' : `${num(v * 100, 1)}%`)
export const monthShort = (m: number) => new Date(2000, m - 1, 1).toLocaleDateString('th-TH', { month: 'short' })
/** ช่วงเดือนที่เลือก: ทั้งปี = '' , เดือนเดียว = 'ม.ค.', หลายเดือน = 'ม.ค.–มี.ค.' */
export const monthRange = (from: number, to: number) =>
  from === 1 && to === 12 ? '' : from === to ? monthShort(from) : `${monthShort(from)}–${monthShort(to)}`

/** เกณฑ์ OEE ที่ใช้ระบายสี: >= 85% ดี (ระดับสากล), < 60% ต้องดู */
export const GOOD = 0.85
const POOR = 0.6
/** %P เกินนี้ = เร็วกว่าเป้ามาก กำลังการผลิตเป้า (target) อาจตั้งต่ำไป */
export const HIGH_P = 1.1
export const BAD_TEXT = 'text-[#a83a1c] dark:text-[#ff9b80]'

/** สีตัวเลข OEE/%ตามเป้า: เขียว = ดี, แดง = ต้องดู */
export function tone(v: number | null | undefined) {
  if (v == null) return 'text-muted-foreground'
  if (v >= GOOD) return 'text-emerald-700 dark:text-emerald-400'
  if (v < POOR) return BAD_TEXT
  return ''
}
