import { ArrowDown, ArrowUp, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import Chart from 'react-apexcharts'

import type { Schemas } from '@/api/client'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { PALETTE, baseOptions } from '@/pages/dashboard/chart-theme'
import { Section } from '@/pages/dashboard/Section'
import { Fold } from '@/pages/dashboard/ViewToggle'

import { monthShort, tons } from './mills-format'

type Mills = Schemas['Mills']
type Cycle = Schemas['MillWearGroupCycle']

const BAD_TEXT = 'text-[#a83a1c] dark:text-[#ff9b80]'
/** ตารางรอบอะไหล่สึกหรอ: แสดงก่อนกี่แถว ที่เหลือพับไว้ */
const PREVIEW_CYCLES = 15
const thDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('th-TH', { day: 'numeric', month: 'short', year: '2-digit' })

// ------------------------------------------- 7) ตันระหว่างการเปลี่ยนอะไหล่สึกหรอ

function status(c: Cycle, minIntervals: number): { text: string; tone: string } {
  if (c.events_after_data > 0)
    return { text: `เปลี่ยนแล้วหลังข้อมูลผลิต (${c.events_after_data} ครั้ง)`, tone: 'text-muted-foreground' }
  if (c.typical_tons == null)
    return { text: `ยังสรุปรอบไม่ได้ (ต้องมี ${minIntervals} รอบที่ตาชั่งครบ)`, tone: 'text-muted-foreground' }
  const r = c.due_ratio ?? 0
  if (r >= 1) return { text: 'เกินรอบปกติ', tone: cn('font-semibold', BAD_TEXT) }
  if (c.due) return { text: 'ใกล้ถึงรอบ เตรียมของ', tone: 'font-semibold text-amber-700 dark:text-amber-400' }
  return { text: 'ยังไม่ถึงรอบ', tone: 'text-emerald-700 dark:text-emerald-400' }
}

/** ลำดับความเร่งด่วนของสถานะ (น้อย = ต้องดูก่อน) */
function statusRank(c: Cycle) {
  if (c.events_after_data > 0) return 3
  if (c.typical_tons == null) return 4
  if ((c.due_ratio ?? 0) >= 1) return 0
  return c.due ? 1 : 2
}

type CycleRow = { site: Mills['wear_intervals']['sites'][number]; g: Cycle }
type SortKey = 'name' | 'events' | 'typical' | 'since' | 'status'
type Sort = { key: SortKey; dir: 'asc' | 'desc' } | null

/** ค่าที่ใช้เรียงแต่ละคอลัมน์ (null = ไม่มีค่า อยู่ท้ายเสมอ) */
const SORT_VALUE: Record<SortKey, (r: CycleRow) => number | string | null> = {
  name: (r) => `${r.site.name} ${r.g.group}`,
  events: (r) => r.g.events.length,
  typical: (r) => r.g.typical_tons,
  since: (r) => r.g.tons_since_last,
  status: (r) => statusRank(r.g),
}

const COLUMNS: { key: SortKey; label: string; numeric?: boolean; first: 'asc' | 'desc' }[] = [
  { key: 'name', label: 'โรงโม่ / กลุ่มอะไหล่', first: 'asc' },
  { key: 'events', label: 'เปลี่ยน (ครั้ง)', numeric: true, first: 'desc' },
  { key: 'typical', label: 'รอบปกติ (ตัน)', numeric: true, first: 'asc' },
  { key: 'since', label: 'ตั้งแต่เปลี่ยนล่าสุด', first: 'desc' },
  { key: 'status', label: 'สถานะ', first: 'asc' },
]

/** ค่าเริ่มต้น: เปลี่ยนบ่อยสุดก่อน · เท่ากันเรียงรอบปกติ (ตัน) น้อยสุดก่อน (ยังสรุปรอบไม่ได้ไว้ท้าย) */
function defaultOrder(a: CycleRow, b: CycleRow) {
  return (
    b.g.events.length - a.g.events.length ||
    (a.g.typical_tons ?? Infinity) - (b.g.typical_tons ?? Infinity)
  )
}

function sortRows(rows: CycleRow[], sort: Sort) {
  if (!sort) return [...rows].sort(defaultOrder)
  const value = SORT_VALUE[sort.key]
  const sign = sort.dir === 'asc' ? 1 : -1
  return [...rows].sort((a, b) => {
    const x = value(a)
    const y = value(b)
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1
    const c = typeof x === 'string' ? x.localeCompare(String(y), 'th') : x - (y as number)
    return c * sign || defaultOrder(a, b)
  })
}

/**
 * อะไหล่สึกหรอใช้ได้กี่ตัน: นับตันตาชั่งระหว่างการเบิกอะไหล่กลุ่มเดียวกันสองครั้ง
 * ใช้คาดว่ารอบถัดไปจะต้องเปลี่ยนเมื่อไร และเตรียมของล่วงหน้า (ประมาณการจากใบเบิก)
 */
export function WearCycles({ data }: { data: Mills }) {
  const wi = data.wear_intervals
  const [sort, setSort] = useState<Sort>(null)
  const rows = sortRows(
    wi.sites.flatMap((s) => s.groups.map((g) => ({ site: s, g }))),
    sort,
  )
  const [picked, setPicked] = useState<string | null>(null)
  const [showAll, setShowAll] = useState(false)
  const onSort = (c: (typeof COLUMNS)[number]) =>
    setSort((s) =>
      s?.key === c.key
        ? { key: c.key, dir: s.dir === 'asc' ? 'desc' : 'asc' }
        : { key: c.key, dir: c.first },
    )
  if (rows.length === 0) return null
  const shown = showAll ? rows : rows.slice(0, PREVIEW_CYCLES)

  const keyOf = (r: (typeof rows)[number]) => `${r.site.site_id}:${r.g.group}`
  // ค่าเริ่มต้น: แถวที่มีรอบให้ดูมากที่สุด
  const fallback = [...rows].sort((a, b) => b.g.intervals.length - a.g.intervals.length)[0]
  const sel = rows.find((r) => keyOf(r) === picked) ?? fallback
  const iv = sel.g.intervals
  const labels = iv.map((i) => `${thDate(i.start)}–${thDate(i.end)}`)
  const flagged = rows.filter((r) => r.g.due && r.g.events_after_data === 0)

  return (
    <Section
      title="อะไหล่สึกหรอใช้ได้กี่ตัน"
      description={`ตันตาชั่งระหว่างการเบิกอะไหล่กลุ่มเดียวกันสองครั้ง (ใบที่ห่างกันไม่เกิน ${wi.merge_days} วันนับเป็นครั้งเดียว ไม่นับยอดต่ำกว่า ${num(wi.min_amount, 0)} บาท) · เฉพาะโรงที่จับคู่โรงโม่แล้ว · ประมาณการจากใบเบิก ไม่ใช่บันทึกการเปลี่ยนจริง`}
    >
      {flagged.length > 0 && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200">
          ใกล้ถึงหรือเกินรอบ ณ ข้อมูลผลิตล่าสุด:{' '}
          <span className="font-medium">
            {flagged.map((r) => `${r.site.name} ${r.g.group}`).join(', ')}
          </span>
        </p>
      )}
      <div className="overflow-x-auto rounded-xl border bg-card">
        <table className="w-full min-w-[820px] text-sm">
          <thead className="bg-muted/60 text-left text-muted-foreground">
            <tr>
              {COLUMNS.map((c) => {
                const active = sort?.key === c.key
                const Icon = sort?.dir === 'asc' ? ArrowUp : ArrowDown
                return (
                  <th
                    key={c.key}
                    className={cn('px-4 py-2 font-medium', c.numeric && 'text-right')}
                    aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : undefined}
                  >
                    <button
                      type="button"
                      onClick={() => onSort(c)}
                      title="กดเพื่อเรียง"
                      className={cn(
                        'inline-flex items-center gap-1 rounded hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring',
                        c.numeric && 'flex-row-reverse',
                        active && 'text-foreground',
                      )}
                    >
                      {c.label}
                      {active && <Icon className="size-3.5 shrink-0 text-signal" aria-hidden />}
                    </button>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => {
              const st = status(r.g, wi.min_intervals)
              const active = keyOf(r) === keyOf(sel)
              const ratio = r.g.events_after_data === 0 ? r.g.due_ratio : null
              return (
                <tr key={keyOf(r)} className={cn('border-t', active && 'bg-muted/50')}>
                  <td className="px-4 py-2">
                    <button
                      type="button"
                      onClick={() => setPicked(keyOf(r))}
                      className="text-left font-medium text-primary underline-offset-2 hover:underline"
                      title="ดูตันของแต่ละรอบในกราฟ"
                    >
                      {r.site.name} · {r.g.group}
                    </button>
                    <span className="block max-w-[20rem] truncate text-xs text-muted-foreground" title={r.g.top_parts.join(', ')}>
                      {r.g.top_parts.slice(0, 2).join(', ')}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-right tabular-nums">{r.g.events.length}</td>
                  <td className="px-4 py-2 text-right tabular-nums">
                    {r.g.typical_tons == null ? '-' : tons(r.g.typical_tons)}
                  </td>
                  <td className="px-4 py-2">
                    <span className="tabular-nums">
                      {tons(r.g.tons_since_last)} ตัน ({thDate(r.g.last_date)} → {thDate(r.g.data_until)})
                    </span>
                    {ratio != null && (
                      <span className="mt-1 block h-1.5 w-40 overflow-hidden rounded-full bg-muted" aria-hidden>
                        <span
                          className={cn('block h-full rounded-full', ratio >= 1 ? 'bg-[#e8795c]' : ratio >= wi.due_ratio ? 'bg-[#f2c14e]' : 'bg-primary')}
                          style={{ width: `${Math.min(ratio, 1) * 100}%` }}
                        />
                      </span>
                    )}
                  </td>
                  <td className={cn("min-w-[10rem] px-4 py-2", st.tone)}>{st.text}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {rows.length > PREVIEW_CYCLES && (
          <button
            type="button"
            onClick={() => setShowAll((v) => !v)}
            aria-expanded={showAll}
            className="flex w-full items-center justify-center gap-1.5 border-t px-4 py-2.5 text-sm font-medium text-primary hover:bg-muted/50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
          >
            {showAll
              ? `แสดงเฉพาะ ${PREVIEW_CYCLES} อันดับแรก`
              : `ดูอีก ${rows.length - PREVIEW_CYCLES} รายการ`}
            <ChevronDown className={cn('size-4 transition-transform', showAll && 'rotate-180')} aria-hidden />
          </button>
        )}
      </div>

      <ChartCard
        title={`ตันต่อรอบ: ${sel.site.name} · ${sel.g.group}`}
        warnings={[
          iv.filter((i) => i.scale_ok).length < wi.min_intervals &&
            `มีรอบที่ตาชั่งครบแค่ ${iv.filter((i) => i.scale_ok).length} รอบ (ต้องมีอย่างน้อย ${wi.min_intervals}) ยังหารอบปกติไม่ได้`,
          iv.some((i) => !i.scale_ok) &&
            `${iv.filter((i) => !i.scale_ok).length} รอบตาชั่งไม่ครบ (แท่งจาง) ตันของรอบนั้นต่ำกว่าจริง ไม่นำไปคิดรอบปกติ`,
        ]}
        unit="ตัน"
        description="แต่ละแท่ง = ตันที่ผลิตได้ระหว่างการเปลี่ยนสองครั้ง · แท่งจาง = ตาชั่งไม่ครบ (ไม่นำไปคิดรอบปกติ) · เส้นประ = รอบปกติ (ค่ากลาง)"
        empty={iv.length === 0}
        rows={[['ช่วง', 'วัน', 'วันผลิต', 'ตัน', 'ตาชั่งครบ'], ...iv.map((i, k) => [labels[k], i.days, i.run_days, Math.round(i.tons), i.scale_ok ? 'ใช่' : 'ไม่'])]}
      >
        <Chart
          key={keyOf(sel)}
          type="bar"
          height={300}
          series={[{ name: 'ตันต่อรอบ', data: iv.map((i) => Math.round(i.tons)) }]}
          options={baseOptions({
            colors: [({ dataPointIndex }: { dataPointIndex: number }) => (iv[dataPointIndex]?.scale_ok ? PALETTE[0] : '#b9cfcf')],
            plotOptions: { bar: { borderRadius: 4, columnWidth: '60%' } },
            dataLabels: { enabled: false },
            xaxis: { categories: labels, labels: { rotate: -35, trim: true, maxHeight: 90 } },
            yaxis: { min: 0, labels: { formatter: (v) => tons(v) } },
            tooltip: { y: { formatter: (v, o) => `${num(v, 0)} ตัน · ${iv[o?.dataPointIndex ?? 0]?.days ?? 0} วัน` } },
            annotations: sel.g.typical_tons
              ? {
                  yaxis: [
                    {
                      y: sel.g.typical_tons,
                      borderColor: PALETTE[1],
                      strokeDashArray: 4,
                      label: { text: `รอบปกติ ${tons(sel.g.typical_tons)}`, style: { background: 'transparent', color: PALETTE[1] } },
                    },
                  ],
                }
              : undefined,
          })}
        />
      </ChartCard>
    </Section>
  )
}

// ------------------------------------------- 8) PM เทียบเวลาเสียในเดือนถัดไป

const LAGS = [0, 1, 2] as const
/** เดือนที่จับคู่ PM กับชม.เสียได้น้อยกว่านี้ ค่า r ยังไม่น่าเชื่อถือ (pearson คิดได้ตั้งแต่ 4 คู่) */
const MIN_PAIRS = 6

/** สหสัมพันธ์เพียร์สัน · ต้องมีอย่างน้อย 4 คู่ ไม่งั้น null */
function pearson(pairs: [number, number][]) {
  if (pairs.length < 4) return null
  const n = pairs.length
  const mx = pairs.reduce((a, [x]) => a + x, 0) / n
  const my = pairs.reduce((a, [, y]) => a + y, 0) / n
  let sxy = 0
  let sxx = 0
  let syy = 0
  for (const [x, y] of pairs) {
    sxy += (x - mx) * (y - my)
    sxx += (x - mx) ** 2
    syy += (y - my) ** 2
  }
  return sxx && syy ? sxy / Math.sqrt(sxx * syy) : null
}

/**
 * ทำ PM มากแล้วเครื่องเสียน้อยลงไหม: ใบ PM เดือนนี้ เทียบชั่วโมงเครื่องเสีย (webweight) เดือนเดียวกัน/ถัดไป 1–2 เดือน
 * สหสัมพันธ์ติดลบ = PM มากเดือนไหน เดือนต่อมาเสียน้อย (ชี้แนวโน้ม ไม่ใช่พิสูจน์เหตุผล)
 */
export function PmLag({ data }: { data: Mills }) {
  const [lag, setLag] = useState<(typeof LAGS)[number]>(1)
  const t = data.ticket_types
  const pmIndex = t.types.findIndex((x) => x.code === '04')
  const brIndex = data.stops.groups.findIndex((g) => g.key === 'breakdown')
  if (pmIndex < 0 || brIndex < 0) return null

  const pm = new Map(t.by_month.map((m) => [m.month, m.counts[pmIndex] ?? 0]))
  const breakdown = new Map(data.stops.by_month.map((m) => [m.month, m.hours[brIndex] ?? 0]))
  const months = [...new Set([...pm.keys(), ...breakdown.keys()])].sort((a, b) => a - b)
  if (months.length < 2) return null
  const first = months[0]
  const last = months[months.length - 1]
  const span = Array.from({ length: last - first + 1 }, (_, i) => first + i)

  const pairsFor = (l: number) =>
    span
      .filter((m) => pm.has(m) && breakdown.has(m + l))
      .map((m) => [pm.get(m)!, breakdown.get(m + l)!] as [number, number])
  const r = Object.fromEntries(LAGS.map((l) => [l, pearson(pairsFor(l))])) as Record<number, number | null>

  const labels = span.map(monthShort)
  const series = [
    { name: 'ใบ PM (เดือนนี้)', type: 'column', data: span.map((m) => pm.get(m) ?? 0) },
    {
      name: lag === 0 ? 'ชม.เครื่องเสีย (เดือนเดียวกัน)' : `ชม.เครื่องเสีย (อีก ${lag} เดือน)`,
      type: 'line',
      data: span.map((m) => {
        const v = breakdown.get(m + lag)
        return v == null ? null : Math.round(v * 10) / 10
      }),
    },
  ]
  const verdict = (v: number | null) => {
    if (v == null) return 'ข้อมูลน้อยเกินไป'
    if (v <= -0.5) return 'PM มาก → เสียน้อยลงชัด'
    if (v <= -0.2) return 'PM มาก → เสียน้อยลงเล็กน้อย'
    if (v < 0.2) return 'ไม่เห็นความสัมพันธ์'
    return 'PM มากเดือนที่เสียมาก (น่าจะซ่อมตามอาการ)'
  }

  return (
    <Fold
      title="ทำ PM แล้วเครื่องเสียน้อยลงไหม"
      hint={`ห่าง ${lag} เดือน: r = ${r[lag] == null ? '-' : num(r[lag], 2)} · ${verdict(r[lag])}`}
    >
      <p className="text-sm text-muted-foreground">
        ใบ PM ของแผนกโรงโม่ (webstock) เทียบชั่วโมงเครื่องเสียระหว่างผลิต (webweight) ของเดือนเดียวกันและเดือนถัดไป · r =
        สหสัมพันธ์ (−1 ถึง 1) ติดลบ = PM มากแล้วเสียน้อย · เดือนน้อย ใช้ดูแนวโน้มเท่านั้น
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3" role="group" aria-label="เลือกช่วงห่าง">
        {LAGS.map((l) => (
          <button
            key={l}
            type="button"
            aria-pressed={l === lag}
            onClick={() => setLag(l)}
            className={cn(
              'rounded-lg border p-3 text-left transition-colors',
              l === lag ? 'border-primary bg-primary/5' : 'bg-card hover:bg-muted/50',
            )}
          >
            <span className="block text-sm text-muted-foreground">
              {l === 0 ? 'เดือนเดียวกัน' : `ห่าง ${l} เดือน`}
            </span>
            <span className="block font-heading text-xl font-semibold tabular-nums">
              r = {r[l] == null ? '-' : num(r[l], 2)}
            </span>
            <span className="block text-xs text-muted-foreground">{verdict(r[l])}</span>
          </button>
        ))}
      </div>
      <ChartCard
        title="ใบ PM เทียบชั่วโมงเครื่องเสีย"
        warnings={[
          pairsFor(lag).length < MIN_PAIRS &&
            `มีเดือนที่จับคู่ได้แค่ ${pairsFor(lag).length} เดือน (ควรมีอย่างน้อย ${MIN_PAIRS}) ค่า r ยังไม่น่าเชื่อถือ`,
        ]}
        unit="ใบ, ชม."
        description={lag === 0 ? 'เส้น = ชม.เครื่องเสียของเดือนเดียวกัน' : `เส้น = ชม.เครื่องเสียของ ${lag} เดือนถัดไป วางตรงเดือนที่ทำ PM`}
        rows={[['เดือน', ...series.map((s) => s.name)], ...span.map((_m, i) => [labels[i], series[0].data[i], series[1].data[i]])]}
      >
        <Chart
          key={lag}
          type="line"
          height={320}
          series={series}
          options={baseOptions({
            colors: [PALETTE[0], PALETTE[1]],
            labels,
            stroke: { width: [0, 3], curve: 'straight' },
            markers: { size: [0, 5] },
            plotOptions: { bar: { borderRadius: 4, columnWidth: '50%' } },
            dataLabels: { enabled: false },
            yaxis: [
              { min: 0, title: { text: 'ใบ PM' }, labels: { formatter: (v) => num(v, 0) } },
              { opposite: true, min: 0, title: { text: 'ชม.เครื่องเสีย' }, labels: { formatter: (v) => num(v, 0) } },
            ],
            tooltip: { shared: true },
            legend: { position: 'top', horizontalAlign: 'left' },
          })}
        />
      </ChartCard>
    </Fold>
  )
}
