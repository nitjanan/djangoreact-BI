import type { Schemas } from '@/api/client'
import { num } from '@/lib/format'

import { GOOD, HIGH_P, pct, pct1, tons } from './mills-format'

type Mills = Schemas['Mills']
type Mill = Schemas['Mill']
type Item = Schemas['InsightItem']
type Fact = Schemas['OverviewFact']

/**
 * ผลสรุปหน้าโรงโม่ เรียงแบบพีระมิดกลับหัว
 * - headline: ประโยคเดียวที่บอกประเด็นใหญ่ + ทำไมสำคัญ
 * - items: แต่ละเรื่องใช้ title = ข้อสรุป, detail = สิ่งที่พบ, hint = ควรทำ, measure = วัดผลด้วย
 */
export type MillsSummaryData = Schemas['Insights']

/** OEE ต่ำกว่านี้ = ต้องดูด่วน */
const POOR_OEE = 0.6
/** ผลิตได้ต่ำกว่านี้ของเป้า = ผลิตไม่ถึงเป้า */
const GOAL_MISS = 0.9
/** บาท/ตันสูงกว่าค่ากลางของโรงอื่นเกินกี่เท่า = สูงผิดปกติ */
const COST_RATIO = 1.5
/** รายชื่อโรงในรายละเอียดสูงสุดกี่โรง */
const MAX_MILLS = 5
/** ชื่อโรงในบรรทัด "พบ" */
const INLINE = 3

const SEVERITY_ORDER: Record<Item['severity'], number> = { high: 0, medium: 1, info: 2, good: 3 }

function median(values: number[]) {
  if (values.length === 0) return null
  const s = [...values].sort((a, b) => a - b)
  const mid = Math.floor(s.length / 2)
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2
}

/** "ก 1%, ข 2%, ค 3% +2" */
function inline<T>(list: T[], fmt: (x: T) => string) {
  const more = list.length - INLINE
  return list.slice(0, INLINE).map(fmt).join(', ') + (more > 0 ? ` +${more}` : '')
}

const bigTons = (v: number) => (v >= 1e6 ? `${num(v / 1e6, 2)} ล้านตัน` : `${tons(v)} ตัน`)

const millCar = (m: Mill, value: string): Schemas['InsightCar'] => ({
  name: m.name,
  company: m.branch_company_name || m.company_code,
  value,
  target: null,
})

function item(partial: Pick<Item, 'severity' | 'kind' | 'title' | 'detail' | 'hint'> & Partial<Item>): Item {
  return {
    target: null,
    action: null,
    measure: '',
    stat: '',
    compare: null,
    cars: [],
    points: [],
    chart: null,
    ...partial,
  }
}

/**
 * ข้อสรุป 1 เรื่อง ใช้ร่วมกันระหว่างการ์ดสรุปกับกราฟ
 * focus = site_id (หรือชื่อสาเหตุ) ที่กราฟควรใส่สีเน้น ที่เหลือเป็นสีเทา
 */
export type Note = {
  title: string
  detail: string
  hint: string
  measure: string
  focus: string[]
  mills: Mill[]
}

const activeMills = (data: Mills) => data.mills.filter((m) => m.days > 0)

/** โรงที่บาท/ตันสูงกว่าค่ากลางเกิน COST_RATIO เท่า (ต้องมีอย่างน้อย 3 โรงที่คิดได้) */
export function costNote(data: Mills): (Note & { median: number }) | null {
  const priced = activeMills(data).filter((m) => m.baht_per_ton != null)
  const mid = median(priced.map((m) => m.baht_per_ton!))
  if (!mid || priced.length < 3) return null
  const high = priced.filter((m) => m.baht_per_ton! > mid * COST_RATIO).sort((a, b) => b.baht_per_ton! - a.baht_per_ton!)
  if (high.length === 0) return null
  const w = high[0]
  return {
    title: `${w.name} บาท/ตันสูง ${num(w.baht_per_ton! / mid, 1)} เท่าของค่ากลาง${high.length > 1 ? ` (+อีก ${high.length - 1} โรง)` : ''}`,
    detail: `${num(w.baht_per_ton!, 2)} บาท/ตัน (ค่ากลาง ${num(mid, 2)}) · ค่าซ่อม ${num(w.repair / 1e6, 2)} ล้าน`,
    hint: `ไล่ค่าซ่อมรายเครื่องของ ${w.name} ว่าก้อนใหญ่มาจากเครื่องไหน`,
    measure: `บาท/ตันของ ${w.name} เดือนถัดไป`,
    focus: high.map((m) => m.site_id),
    mills: high,
    median: mid,
  }
}

/** โรงที่ OEE ต่ำกว่า POOR_OEE: บอกว่าต่ำเพราะหยุดบ่อย (A) หรือเดินช้า (P) */
export function oeeNote(data: Mills): Note | null {
  const low = activeMills(data)
    .filter((m) => m.oee != null && m.oee < POOR_OEE)
    .sort((a, b) => a.oee! - b.oee!)
  if (low.length === 0) return null
  const w = low[0]
  const slow = (w.performance ?? 1) < (w.availability ?? 1)
  const others = low.slice(1)
  return {
    title: `${w.name} OEE ${pct(w.oee)} เพราะ${slow ? 'เดินช้า' : 'หยุดบ่อย'}`,
    detail:
      `A ${pct1(w.availability)} · P ${pct1(w.performance)}` +
      (others.length ? ` · ${inline(others, (m) => `${m.name} ${pct(m.oee)}`)} ก็ต่ำ` : ''),
    hint: slow ? 'ตรวจขนาดหินและการป้อนหินเข้าเครื่อง' : 'ดูว่าเวลาหายไปกับการหยุดเรื่องอะไรมากที่สุด',
    measure: `${slow ? 'P' : 'A'} รายสัปดาห์ของ ${w.name} เป้า ≥ 80%`,
    focus: low.map((m) => m.site_id),
    mills: low,
  }
}

/** โรงที่ผลิตได้ต่ำกว่า GOAL_MISS ของเป้า (เฉพาะโรงที่ตาชั่งครบ) */
export function goalNote(data: Mills): (Note & { short: number }) | null {
  const miss = activeMills(data)
    .filter((m) => m.scale_ok && m.goal_attainment != null && m.goal_attainment < GOAL_MISS)
    .sort((a, b) => a.goal_attainment! - b.goal_attainment!)
  if (miss.length === 0) return null
  const short = miss.reduce((a, m) => a + Math.max(m.goal_scale_days - m.tons, 0), 0)
  return {
    title: `${miss.length} โรงไม่ถึงเป้า ขาด ${tons(short)} ตัน`,
    detail: inline(miss, (m) => `${m.name} ${pct(m.goal_attainment)}`),
    hint: 'แยกว่าขาดเพราะหยุดทั้งวัน หรือเดินได้แต่ตันต่ำ',
    measure: '% ผลิตตามเป้ารายเดือน',
    focus: miss.map((m) => m.site_id),
    mills: miss,
    short,
  }
}

/** สาเหตุที่ทำให้เสียตันมากที่สุด */
export function causeNote(data: Mills): (Note & { share: number }) | null {
  const top = data.losses.causes[0]
  const lost = data.losses.total_lost_tons
  if (!top || lost <= 0) return null
  const share = top.lost_tons / lost
  const notRepair = top.group !== 'เครื่องจักร'
  return {
    title: `"${top.cause}" ทำให้เสียตันมากสุด ${pct(share)}`,
    detail: `${num(top.hours, 0)} ชม. · ${num(top.count, 0)} ครั้ง · ≈ ${tons(top.lost_tons)} ตัน · เกิดใน ${top.sites.length} โรง`,
    hint: notRepair
      ? 'ไม่ใช่เรื่องเครื่องเสีย แก้ที่การวางแผนรถ/หน้าเหมือง/คนผลิต'
      : 'ดูเครื่องคอขวดของโรงที่เกิดบ่อย และแผน PM ของเครื่องนั้น',
    measure: `ชม. "${top.cause}" รายเดือน`,
    focus: [top.cause],
    mills: [],
    share,
  }
}

export function millsSummary(data: Mills): MillsSummaryData {
  const active = data.mills.filter((m) => m.days > 0)
  const t = data.totals
  const ok = active.filter((m) => m.scale_ok)
  const tonsOk = ok.reduce((a, m) => a + m.tons, 0)
  const goalOk = ok.reduce((a, m) => a + m.goal_scale_days, 0)
  const lostTons = data.losses.total_lost_tons
  const topCause = data.losses.causes[0]
  const s = data.stops
  const wi = s.groups.findIndex((g) => g.key === 'waiting')
  const waiting = wi >= 0 ? s.hours[wi] : 0
  const waitingWins = waiting > 0 && s.breakdown_hours > 0 && waiting > s.breakdown_hours

  // ------------------------------------------------------------ hook
  let headline: MillsSummaryData['headline'] = null
  if (lostTons > 0) {
    const share = t.tons > 0 ? ` (${pct(lostTons / t.tons)} ของที่ผลิตได้)` : ''
    const cause = topCause ? ` ส่วนใหญ่เพราะ${topCause.cause}` : ''
    headline = {
      title: `เสียไป ≈${bigTons(lostTons)}${share}${cause}${waitingWins ? ' ไม่ใช่เครื่องเสีย' : ''}`,
      why: waitingWins
        ? `เวลารอ ${num(waiting, 0)} ชม. มากกว่าเวลาเครื่องเสีย ${num(s.breakdown_hours, 0)} ชม. แก้ที่การวางแผนรถ/หน้าเหมืองจะได้ตันคืนเร็วกว่างานซ่อม`
        : `เครื่องเสีย ${num(s.breakdown_hours, 0)} ชม. เป็นส่วนใหญ่ของเวลาที่หาย เริ่มจากเครื่องคอขวดของแต่ละโรง`,
    }
  }

  // ------------------------------------------------------------ ตัวเลขสรุป
  const overview: Fact[] = [
    {
      label: 'บาท/ตัน',
      value: t.baht_per_ton == null ? '-' : num(t.baht_per_ton, 2),
      note: `ค่าซ่อม ${num(t.repair / 1e6, 2)} ล้านบาท · คิดเฉพาะ ${t.scale_ok_mills} โรงที่ตาชั่งครบ`,
      share: null,
      tone: null,
    },
    {
      label: 'OEE รวม',
      value: pct1(t.oee),
      note: `A ${pct1(t.availability)} × P ${pct1(t.performance)} · ระดับที่ดี ${num(GOOD * 100, 0)}% ขึ้นไป`,
      share: null,
      tone: t.oee == null ? null : t.oee >= GOOD ? 'good' : t.oee < POOR_OEE ? 'bad' : null,
    },
    {
      label: 'ตามเป้า',
      value: pct(t.goal_attainment),
      note: goalOk
        ? `${tons(tonsOk)} จาก ${tons(goalOk)} ตัน · ${tonsOk >= goalOk ? 'เกิน' : 'ขาด'} ${tons(Math.abs(goalOk - tonsOk))} ตัน`
        : 'ไม่มีโรงที่ตาชั่งครบ',
      share: null,
      tone: t.goal_attainment == null ? null : t.goal_attainment >= 1 ? 'good' : t.goal_attainment < GOAL_MISS ? 'bad' : null,
    },
    {
      label: 'ตันที่หาย',
      value: tons(lostTons),
      note: `เสีย ${num(t.loss_hours, 0)} ชม.${topCause ? ` · อันดับ 1: ${topCause.cause}` : ''}`,
      share: null,
      tone: null,
    },
  ]

  // ------------------------------------------------------------ ข้อสังเกต
  const items: Item[] = []

  const pick = (n: Note) => ({ title: n.title, detail: n.detail, hint: n.hint, measure: n.measure })

  // 1) บาท/ตันสูงกว่าโรงอื่นมาก
  const cost = costNote(data)
  if (cost) {
    items.push(
      item({
        severity: 'high',
        kind: 'anomaly',
        ...pick(cost),
        stat: `${num(cost.mills[0].baht_per_ton! / cost.median, 1)}×`,
        cars: cost.mills
          .slice(0, MAX_MILLS)
          .map((m) => millCar(m, `${num(m.baht_per_ton!, 2)} บาท/ตัน · ค่าซ่อม ${num(m.repair / 1e6, 2)} ล้าน`)),
      }),
    )
  }

  // 2) OEE ต่ำ
  const oee = oeeNote(data)
  if (oee) {
    items.push(
      item({
        severity: 'high',
        kind: 'efficiency',
        ...pick(oee),
        stat: pct(oee.mills[0].oee),
        cars: oee.mills
          .slice(0, MAX_MILLS)
          .map((m) => millCar(m, `OEE ${pct1(m.oee)} · A ${pct1(m.availability)} · P ${pct1(m.performance)}`)),
      }),
    )
  }

  // 3) ผลิตไม่ถึงเป้า
  const goal = goalNote(data)
  if (goal) {
    items.push(
      item({
        severity: 'medium',
        kind: 'efficiency',
        ...pick(goal),
        stat: `${goal.mills.length} โรง`,
        cars: goal.mills
          .slice(0, MAX_MILLS)
          .map((m) => millCar(m, `ได้ ${pct(m.goal_attainment)} · ขาด ${tons(Math.max(m.goal_scale_days - m.tons, 0))} ตัน`)),
      }),
    )
  }

  // 4) สาเหตุที่ทำให้เสียตันมากที่สุด
  const cause = causeNote(data)
  if (cause) {
    items.push(item({ severity: cause.share >= 0.3 ? 'high' : 'medium', kind: 'anomaly', ...pick(cause), stat: pct(cause.share) }))
  }

  // (เวลารอมากกว่าเครื่องเสีย อยู่ใน hook แล้ว ไม่ซ้ำเป็นการ์ด)

  // 5) คอขวดที่ซ้ำกันหลายโรง
  const topTypes = new Map<string, string[]>()
  for (const b of data.bottlenecks) {
    const top = b.machines[0]
    if (top) topTypes.set(top.machine_type, [...(topTypes.get(top.machine_type) ?? []), b.name])
  }
  const [commonType, commonSites] = [...topTypes.entries()].sort((a, b) => b[1].length - a[1].length)[0] ?? []
  if (commonType && commonSites && commonSites.length >= 3) {
    items.push(
      item({
        severity: 'medium',
        kind: 'anomaly',
        stat: `${commonSites.length} โรง`,
        title: `${commonType} เป็นคอขวดอันดับ 1 ใน ${commonSites.length} โรง`,
        detail: inline(commonSites, (n) => n),
        hint: 'ปัญหาซ้ำหลายโรง ดูอะไหล่สึกหรอและรอบ PM ของเครื่องชนิดนี้ร่วมกัน',
        measure: `ชม.เสียของ${commonType}รายเดือน`,
        points: commonSites.length > INLINE ? [commonSites.join(', ')] : [],
      }),
    )
  }

  // 6) เป้ากำลังการผลิตอาจตั้งต่ำไป
  const highP = active.filter((m) => m.performance != null && m.performance > HIGH_P)
  if (highP.length > 0) {
    items.push(
      item({
        severity: 'info',
        kind: 'data',
        stat: `${highP.length} โรง`,
        title: `${highP.length} โรงเดินเร็วกว่าเป้าเกิน ${num((HIGH_P - 1) * 100, 0)}% เป้าอาจตั้งต่ำไป`,
        detail: inline(highP, (m) => `${m.name} P ${pct(m.performance)}`),
        hint: 'ทบทวน target ใน webweight ไม่งั้น OEE จะสูงเกินจริง',
        cars: highP
          .slice(0, MAX_MILLS)
          .map((m) => millCar(m, `P ${pct1(m.performance)} · ${num(m.tons_per_hour ?? 0, 0)} / ${num(m.target, 0)} ตัน/ชม.`)),
      }),
    )
  }

  // 7) คุณภาพข้อมูล
  const incomplete = active.filter((m) => !m.scale_ok)
  const stale = (data.freshness?.sites ?? []).filter((x) => x.stale && x.days_behind <= 365)
  const quality = [
    t.unmapped_mills > 0 && `${t.unmapped_mills} โรงยังไม่จับคู่รถ จึงไม่มีค่าซ่อมและบาท/ตัน`,
    incomplete.length > 0 && `${incomplete.length} โรงตาชั่งไม่ครบ ไม่คิดบาท/ตันและ %P ให้`,
    stale.length > 0 && `${stale.length} โรงไม่ได้คีย์ข้อมูลผลิตเกิน ${data.freshness.stale_days} วัน`,
  ].filter(Boolean) as string[]
  if (quality.length > 0) {
    items.push(
      item({
        severity: 'info',
        kind: 'data',
        title: 'ข้อมูลยังไม่ครบ ตัวเลขบางส่วนยังไม่สะท้อนจริง',
        detail: quality[0],
        points: quality.length > 1 ? quality : [],
        hint: 'จับคู่โรงโม่ที่ Admin › โรงโม่ webweight · ข้อมูลผลิตที่ค้างต้องคีย์ใน webweight',
      }),
    )
  }

  // 8) โรงที่ทำได้ดี
  const good = active
    .filter((m) => m.oee != null && m.oee >= GOOD && (m.goal_attainment ?? 0) >= 1 && (m.performance ?? 0) <= HIGH_P)
    .sort((a, b) => b.oee! - a.oee!)
  if (good.length > 0) {
    items.push(
      item({
        severity: 'good',
        kind: 'efficiency',
        stat: `${good.length} โรง`,
        title: `${good.length} โรงทำ OEE ${num(GOOD * 100, 0)}%+ และถึงเป้า`,
        detail: inline(good, (m) => `${m.name} ${pct(m.oee)}`),
        hint: 'ใช้วิธีทำงานของกลุ่มนี้เป็นตัวอย่างให้โรงอื่น',
      }),
    )
  }

  items.sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity])
  return { headline, overview, items }
}
