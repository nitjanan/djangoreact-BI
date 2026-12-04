/**
 * ข้อสรุปของกราฟหน้า Mine PO Spend (คำนวณจากข้อมูลในหน้าเอง ไม่ query เพิ่ม)
 * title = ข้อสรุปแทนชื่อกราฟ, detail/hint/measure = พบ/ควรทำ/วัดผล
 * ไม่มีประเด็น = null แล้วกราฟใช้ชื่อเดิม · เกณฑ์ตรงกับ backend dbapp/services/po_spend_insights.py
 */
import type { PoSpend } from '@/api/hooks'
import { num } from '@/lib/format'
import type { ChartNote } from '@/pages/dashboard/DecisionAside'

import { combineMines, monthName, sum } from './po-spend-data'

type Combined = ReturnType<typeof combineMines>

/** ยอดเดือนต่างจากเดือนปกติเกินนี้จึงเป็นประเด็น (เท่ากับ MONTH_CHANGE ของ backend) */
const MONTH_CHANGE = 0.25
/** ราคาน้ำมันที่จ่ายต่างจากราคาตลาดเกินนี้ (OIL_PRICE_GAP) */
const OIL_PRICE_GAP = 0.05
/** เดือนที่ซื้อน้ำมันน้อยกว่านี้ ราคาต่อลิตรไม่น่าเชื่อถือ (MIN_LITRES) */
const MIN_LITRES = 5_000
/** PO ใบเล็กมากกว่าสัดส่วนนี้ของจำนวนใบ แต่ยอดรวมไม่เกินสัดส่วนนี้ของเงิน */
const SMALL_COUNT_SHARE = 0.6
const SMALL_VALUE_SHARE = 0.1

const mb = (v: number) => `${num(v / 1e6, 2)} ล้านบาท`
const signed = (ratio: number) => `${ratio >= 0 ? '+' : ''}${num(ratio * 100, 0)}%`

function median(values: number[]) {
  const s = [...values].sort((a, b) => a - b)
  const mid = Math.floor(s.length / 2)
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2
}

/** index ของเดือนที่จบแล้ว (ไม่นับเดือนปัจจุบันที่ยังไม่จบ) */
const completeMonths = (data: PoSpend) =>
  data.months.map((_, i) => i).slice(0, data.partial_month ? -1 : undefined)

export type MonthNote = ChartNote & {
  /** เดือนที่เป็นประเด็น */
  focus: number
  /** ยอดเดือนปกติ (ค่ากลางของเดือนอื่นที่จบแล้ว) ไว้วาดเส้นเทียบ */
  usual: number
  /** ยอดรวมของเดือนที่เป็นประเด็น */
  total: number
  change: number
}

/**
 * ยอด PO รายเดือน: เดือนล่าสุดที่จบแล้วต่างจากเดือนปกติเกิน 25%
 * (ไม่เข้าเกณฑ์ -> ดูเดือนที่สูงสุดแทน) และบอกว่าประเภทไหนทำให้ต่าง
 */
export function monthTotalNote(data: PoSpend, c: Combined, isAll: boolean): MonthNote | null {
  const complete = completeMonths(data)
  if (complete.length < 4) return null
  const totals = data.months.map((_, i) => sum(data.types.map((t) => c.types[t.code][i])))

  const check = (focus: number) => {
    const others = complete.filter((i) => i !== focus)
    const usual = median(others.map((i) => totals[i]))
    if (!usual) return null
    const change = totals[focus] / usual - 1
    return Math.abs(change) > MONTH_CHANGE ? { focus, others, usual, change } : null
  }
  const last = complete[complete.length - 1]
  const peak = complete.reduce((a, i) => (totals[i] > totals[a] ? i : a), complete[0])
  const hit = check(last) ?? (peak !== last ? check(peak) : null)
  if (!hit || (hit.focus === peak && hit.change < 0)) return null
  const { focus, others, usual, change } = hit

  // ประเภทที่ต่างจากเดือนปกติของตัวเองมากที่สุด (ทิศเดียวกับยอดรวม)
  const diffs = data.types
    .map((t) => ({
      name: t.name,
      diff: c.types[t.code][focus] - median(others.map((i) => c.types[t.code][i])),
    }))
    .sort((a, b) => (change > 0 ? b.diff - a.diff : a.diff - b.diff))
  const driver = diffs[0] && Math.sign(diffs[0].diff) === Math.sign(change) ? diffs[0] : null

  const month = monthName(data.months[focus])
  const up = change > 0
  const driverText = driver ? ` ส่วนใหญ่มาจาก${driver.name} (${driver.diff >= 0 ? '+' : ''}${mb(driver.diff)})` : ''
  return {
    title: `ยอด PO เดือน${month}${up ? 'สูง' : 'ต่ำ'}กว่าเดือนปกติ ${num(Math.abs(change) * 100, 0)}%${driverText}`,
    detail:
      `${month} ${mb(totals[focus])} เทียบเดือนปกติ ${mb(usual)} (${signed(change)})` +
      ` · เดือนปกติ = ค่ากลางของ ${others.length} เดือนอื่นที่จบแล้ว`,
    hint: up
      ? isAll
        ? `ดูว่าเหมืองไหนเพิ่มในหัวข้อ 2 แล้วตรวจว่าเป็นการซื้อครั้งเดียว (เช่น เครื่องจักรใหม่) หรือจะเกิดต่อเนื่อง`
        : `ตรวจ PO ${driver?.name ?? ''}เดือน${month}ว่าเป็นการซื้อครั้งเดียว หรือค่าใช้จ่ายที่จะเกิดต่อเนื่อง`
      : 'ตรวจว่ายอดลดจริง หรือ PO ยังเข้าระบบไม่ครบ / เลื่อนไปเดือนถัดไป',
    measure: `ยอด PO เดือนถัดไป เทียบเส้นเดือนปกติ ${mb(usual)}`,
    focus,
    usual,
    total: totals[focus],
    change,
  }
}

/** ราคาน้ำมันที่จ่ายใน PO เทียบราคาตลาด B7 (ถ่วงตามลิตร) */
export function oilPriceNote(data: PoSpend, c: Combined): ChartNote | null {
  const months = data.months
    .map((_, i) => i)
    .filter((i) => c.litres[i] >= MIN_LITRES && data.market[i])
  if (!months.length) return null
  const litres = sum(months.map((i) => c.litres[i]))
  const paid = sum(months.map((i) => c.oilAmount[i])) / litres
  const market = sum(months.map((i) => (data.market[i] ?? 0) * c.litres[i])) / litres
  const gap = paid / market - 1
  if (Math.abs(gap) <= OIL_PRICE_GAP) return null
  const extra = litres * (paid - market)
  const period =
    monthName(data.months[months[0]]) +
    (months.length > 1 ? `–${monthName(data.months[months[months.length - 1]])}` : '')
  const detail = `${period} จ่ายเฉลี่ย ${num(paid, 2)} บาท/ลิตร · ตลาด B7 ${num(market, 2)} บาท/ลิตร (${signed(gap)})`
  return gap > 0
    ? {
        title: `ซื้อน้ำมันแพงกว่าราคาตลาด ${num(gap * 100, 0)}% จ่ายเกินราว ${mb(extra)}`,
        detail,
        hint: 'เทียบราคาต่อลิตรของแต่ละผู้ขาย/เหมือง และเงื่อนไขราคาในสัญญา',
        measure: 'ส่วนต่างราคาที่จ่ายกับราคาตลาด รายเดือน',
      }
    : {
        title: `ซื้อน้ำมันถูกกว่าราคาตลาด ${num(-gap * 100, 0)}% ประหยัดราว ${mb(-extra)}`,
        detail,
        hint: 'คงเงื่อนไขสัญญาปัจจุบันไว้ และติดตามว่าส่วนลดยังอยู่เมื่อราคาตลาดเปลี่ยน',
        measure: 'ส่วนต่างราคาที่จ่ายกับราคาตลาด รายเดือน',
      }
}

/** PO ใบละไม่เกิน 10,000 บาท จำนวนมากแต่เป็นเงินน้อย */
export function smallPoNote(c: Combined): (ChartNote & { countShare: number; valueShare: number }) | null {
  const cnt = sum(c.bands.oil.cnt) + sum(c.bands.non.cnt)
  const val = sum(c.bands.oil.val) + sum(c.bands.non.val)
  if (!cnt || !val) return null
  const smallCnt = c.bands.oil.cnt[0] + c.bands.non.cnt[0]
  const smallVal = c.bands.oil.val[0] + c.bands.non.val[0]
  const countShare = smallCnt / cnt
  const valueShare = smallVal / val
  if (countShare < SMALL_COUNT_SHARE || valueShare > SMALL_VALUE_SHARE) return null
  return {
    title: `PO ใบละไม่เกิน 10,000 บาท มี ${num(countShare * 100, 0)}% ของจำนวนใบ`,
    detail: `${num(smallCnt, 0)} จาก ${num(cnt, 0)} ใบ แต่รวมเป็นเงินแค่ ${num(valueShare * 100, 0)}% ของยอดทั้งหมด (${mb(smallVal)})`,
    hint: 'งานจัดซื้อส่วนใหญ่อยู่ที่ใบเล็ก พิจารณารวมการสั่งซื้อ หรือทำสัญญาราคาสำหรับของที่ซื้อบ่อย',
    measure: 'สัดส่วนจำนวน PO ใบละไม่เกิน 10,000 บาท รายเดือน',
    countShare,
    valueShare,
  }
}

/**
 * ประโยคสรุปใต้กราฟยอด PO รายเดือน (แสดงเสมอ ไม่ต้องเข้าเกณฑ์)
 * เดือนที่ยอดสูงสุด (ไม่นับเดือนที่ยังไม่จบ) + สัดส่วน 3 ประเภทแรก
 */
export function monthSummary(data: PoSpend, c: Combined): string | null {
  const totals = data.months.map((_, i) => sum(data.types.map((t) => c.types[t.code][i])))
  const grand = sum(totals)
  if (!grand) return null
  const months = completeMonths(data)
  const pool = months.length ? months : data.months.map((_, i) => i)
  const top = pool.reduce((a, i) => (totals[i] > totals[a] ? i : a), pool[0])
  const shares = data.types
    .map((t) => ({ name: t.name, share: sum(c.types[t.code]) / grand }))
    .filter((t) => t.share > 0)
    .sort((a, b) => b.share - a.share)
    .slice(0, 3)
    .map((t) => `${t.name} ${num(t.share * 100, 0)}%`)
  return `เดือนที่ยอดสูงสุด ${monthName(data.months[top])} ${mb(totals[top])} · สัดส่วน: ${shares.join(', ')}`
}

/** ประโยคสรุปใต้กราฟช่วงมูลค่า: ใบเล็ก (≤10K) กับใบใหญ่ (>100K) เป็นกี่ % ของใบและของเงิน */
export function bandSummary(c: Combined): string | null {
  const cnt = sum(c.bands.oil.cnt) + sum(c.bands.non.cnt)
  const val = sum(c.bands.oil.val) + sum(c.bands.non.val)
  if (!cnt || !val) return null
  const last = c.bands.oil.cnt.length - 1
  const smallCnt = c.bands.oil.cnt[0] + c.bands.non.cnt[0]
  const smallVal = c.bands.oil.val[0] + c.bands.non.val[0]
  const bigCnt = c.bands.oil.cnt[last] + c.bands.non.cnt[last]
  const bigVal = c.bands.oil.val[last] + c.bands.non.val[last]
  const p = (part: number, total: number) => `${num((part / total) * 100, part / total < 0.1 ? 1 : 0)}%`
  return (
    `PO ใบละไม่เกิน 10,000 บาท มี ${p(smallCnt, cnt)} ของจำนวนใบ แต่เป็นเงิน ${p(smallVal, val)} · ` +
    `PO เกิน 100,000 บาท มี ${p(bigCnt, cnt)} ของจำนวนใบ แต่เป็นเงิน ${p(bigVal, val)}` +
    (bigCnt ? ` (เป็น PO น้ำมัน ${num(c.bands.oil.cnt[last], 0)} จาก ${num(bigCnt, 0)} ใบ)` : '')
  )
}
