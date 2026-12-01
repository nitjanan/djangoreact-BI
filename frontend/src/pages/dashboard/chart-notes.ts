/**
 * ข้อสรุปของกราฟหน้า Maintenance (คำนวณจากข้อมูลกราฟเอง ไม่ query เพิ่ม)
 * แต่ละข้อ: title = ข้อสรุปแทนชื่อกราฟ, detail/hint/measure = พบ/ควรทำ/วัดผล, focus = index ที่ใส่สีเน้น
 * ไม่มีประเด็น = null แล้วกราฟใช้ชื่อและสีแบบเดิม
 */
import type { Schemas } from '@/api/client'
import { num } from '@/lib/format'

import type { ChartNote } from './DecisionAside'

type Charts = Schemas['Charts']
export type FocusNote = ChartNote & { focus: number }

/** เดือนสูงสุดต้องเกินค่าเฉลี่ยกี่เท่าจึงเป็นประเด็น */
const MONTH_RATIO = 1.3
/** หมวดอันดับ 1 ต้องมีสัดส่วนเท่าไรจึงเป็นประเด็น */
const TOP_SHARE = 0.25

export const money = (v: number) => (Math.abs(v) >= 1e6 ? `${num(v / 1e6, 2)} ล้านบาท` : `${num(v, 0)} บาท`)

/** "ชื่อ:รหัส" -> "ชื่อ (รหัส)" */
const plainCar = (label: string) => {
  const [name, code] = label.split(':')
  return code ? `${name} (${code})` : name
}

/** เดือนที่จ่ายค่าซ่อมมากผิดปกติ */
export function repairMonthNote(chart: Charts['repair_by_month']): FocusNote | null {
  const active = chart.series.filter((v) => v > 0)
  if (active.length < 3) return null
  const avg = active.reduce((a, v) => a + v, 0) / active.length
  const focus = chart.series.indexOf(Math.max(...chart.series))
  const top = chart.series[focus]
  if (!avg || top / avg < MONTH_RATIO) return null
  const month = chart.labels[focus]
  return {
    title: `เดือน${month}จ่ายค่าซ่อมสูงสุด ${num(top / avg, 1)} เท่าของเดือนทั่วไป`,
    detail: `${money(top)} · เฉลี่ย ${money(avg)}/เดือน`,
    hint: 'ดูว่าเป็นงานซ่อมใหญ่ที่วางแผนไว้ หรือเสียกะทันหัน',
    measure: `ค่าซ่อมรายเดือน เทียบเฉลี่ย ${money(avg)}`,
    focus,
  }
}

/** หมวดที่ใช้ค่าซ่อมมากที่สุด (ประเภทการซ่อม หรือประเภทรถ) */
export function breakdownNote(
  chart: Schemas['SeriesTotalChart'],
  view: 'type' | 'carType',
  noun: string,
): FocusNote | null {
  if (chart.series.length < 2 || !chart.total) return null
  const share = chart.series[0] / chart.total
  if (share < TOP_SHARE) return null
  const top = chart.labels[0]
  const second = `${chart.labels[1]} ${num((chart.series[1] / chart.total) * 100, 0)}%`
  return {
    title: `${top} ใช้ค่าซ่อมมากสุด ${num(share * 100, 0)}%`,
    detail: `${money(chart.series[0])} จาก ${money(chart.total)} · อันดับ 2 ${second}`,
    hint:
      view === 'type'
        ? `ดูว่า${top}เกิดซ้ำกับ${noun}คันเดิมหรือไม่ แล้ววางแผน PM ให้ตรงจุด`
        : `เทียบต้นทุนซ่อม/ชม. ของ${top}ในหัวข้อ "เทียบยี่ห้อ/รุ่น" ว่าแพงเพราะจำนวนคันหรือเพราะซ่อมบ่อย`,
    measure: `ค่าซ่อม${top}รายเดือน`,
    focus: 0,
  }
}

/** รถที่เสียบ่อย/หยุดนานที่สุด */
export function topCarNote(
  labels: string[],
  values: number[],
  view: 'count' | 'hours',
  noun: string,
): FocusNote | null {
  if (labels.length < 2 || !values[0]) return null
  const unit = view === 'count' ? 'ครั้ง' : 'ชม.'
  const fmt = (v: number) => `${num(v, 0)} ${unit}`
  const ratio = values[1] ? values[0] / values[1] : null
  const next = labels
    .slice(1, 3)
    .map((l, i) => `${plainCar(l)} ${fmt(values[i + 1])}`)
    .join(', ')
  return {
    title:
      `${plainCar(labels[0])} ${view === 'count' ? 'เสียบ่อยสุด' : 'หยุดซ่อมนานสุด'} ${fmt(values[0])}` +
      (ratio && ratio >= 1.5 ? ` (${num(ratio, 1)} เท่าของอันดับ 2)` : ''),
    detail: `ถัดมา: ${next}`,
    hint:
      view === 'count'
        ? `ดูประวัติซ่อมของ${noun}คันนี้ว่าเสียเรื่องเดิมซ้ำหรือไม่ และรอบ PM ถึงกำหนดหรือยัง`
        : 'ดูว่าหยุดนานเพราะรออะไหล่ รอช่าง หรืองานซ่อมใหญ่ แล้วแก้ที่ขั้นตอนนั้น',
    measure: view === 'count' ? `จำนวนครั้งที่เสียต่อเดือนของ${noun}คันนี้` : 'ชั่วโมงหยุดซ่อมต่อครั้งของคันนี้',
    focus: 0,
  }
}
