import type { ApexOptions } from 'apexcharts'
import { useState, type ReactNode } from 'react'
import Chart from 'react-apexcharts'

import type { CarRow, Schemas } from '@/api/client'
import { pieRows, seriesRows, type ExportTable } from '@/lib/export-excel'
import { esc, num } from '@/lib/format'

import { ChartCard } from './ChartCard'
import { breakdownNote, repairMonthNote, type FocusNote } from './chart-notes'
import { DecisionAside } from './DecisionAside'
import { useChartHelp, type ChartHelp } from './chart-help'
import { useNoun } from './export-context'
import { ViewToggle } from './ViewToggle'
import {
  CATEGORY_COLORS,
  COLOR,
  PALETTE,
  TEXT,
  baht,
  baseOptions,
  carLabel,
  comboOptions,
  kilo,
} from './chart-theme'

type Charts = Schemas['Charts']

const SIGNAL = COLOR.highlight
const round2 = (v: number) => Math.round(v * 100) / 100
const percent = (part: number, total: number) => (total ? (part / total) * 100 : 0)

/** ค่าเฉลี่ยต่อเดือนของปีก่อน (ช่วงเดือนเดียวกัน) ไว้วาดเส้นเทียบ · value null = ปีก่อนไม่มีข้อมูล */
export type PrevAvg = { year: number; value: number | null }

const PREV_COLOR = PALETTE[2]

/** เฉลี่ยเฉพาะเดือนที่มีค่า (เหมือนฝั่ง backend) */
const monthAvg = (values: (number | null)[]) => {
  const v = values.filter((x): x is number => x != null && x !== 0)
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0
}

/** เส้นประค่าเฉลี่ยต่อเดือนของปีก่อน (แกนซ้าย) · ไม่วาดเส้นเฉลี่ยปีนี้ (ตัวเลขอยู่ในคำอธิบายกราฟ) */
function avgLines(prev: PrevAvg | undefined, format: (v: number) => string) {
  const lines: NonNullable<NonNullable<ApexOptions['annotations']>['yaxis']> = []
  const label = (text: string, color: string, right: boolean) => ({
    text,
    position: right ? 'right' : 'left',
    textAnchor: right ? 'end' : 'start',
    borderWidth: 0,
    style: { background: '#fff', color, fontSize: '11px' },
  })
  if (prev?.value) {
    lines.push({
      y: prev.value,
      yAxisIndex: 0,
      borderColor: PREV_COLOR,
      strokeDashArray: 3,
      label: label(`เฉลี่ยปี ${prev.year} ${format(prev.value)}`, PREV_COLOR, true),
    })
  }
  return lines
}

/** ข้อความใต้ชื่อกราฟ: เทียบค่าเฉลี่ยต่อเดือนกับปีก่อน */
function prevNote(current: number, prev: PrevAvg | undefined, format: (v: number) => string) {
  if (!prev) return undefined
  if (!prev.value) return `ไม่มีข้อมูลปี ${prev.year} ให้เทียบเส้นเฉลี่ย`
  const diff = ((current - prev.value) / prev.value) * 100
  return `เฉลี่ย ${format(current)}/เดือน · ปี ${prev.year} ${format(prev.value)}/เดือน (${diff >= 0 ? '+' : ''}${num(diff, 1)}%)`
}


/* ---------- ค่าซ่อมรายเดือน + เส้นค่าเฉลี่ย + คาดการณ์เดือนนี้/เดือนหน้า ---------- */

export function RepairByMonthChart({
  chart,
  forecast,
  actions,
  plainTitle = false,
  prev,
}: {
  chart: Charts['repair_by_month']
  forecast?: Schemas['Forecast'] | null
  actions?: ReactNode
  prev?: PrevAvg
  /** true = ชื่อกราฟกลางๆ ไม่ใส่ข้อสรุป/พบ-ควรทำ (หน้าที่สรุปเรื่องเดียวกันไว้แล้วด้านบน) */
  plainTitle?: boolean
}) {
  const CHART_HELP = useChartHelp()
  const name = 'ค่าใช้จ่ายซ่อมบำรุง'
  const avg = chart.series.length ? chart.series.reduce((a, b) => a + b, 0) / chart.series.length : 0

  // คาดการณ์: เดือนนี้ = ยอดที่บันทึกแล้ว + ส่วนที่คาดว่าจะเข้ามาอีก (แท่งลายทาง) · เดือนหน้า = คาดการณ์ทั้งแท่ง
  const labels = [...chart.labels]
  const recorded: (number | null)[] = [...chart.series]
  const expected: (number | null)[] = chart.series.map(() => null)
  if (forecast) {
    const current = labels.indexOf(forecast.current_label)
    if (current >= 0) {
      expected[current] = Math.max(forecast.repair.expected - (recorded[current] ?? 0), 0)
    }
    if (!labels.includes(forecast.next_label)) {
      labels.push(forecast.next_label)
      recorded.push(null)
      expected.push(forecast.repair.expected)
    }
  }
  const series = forecast
    ? [
        { name: 'บันทึกแล้ว', data: recorded },
        { name: 'คาดการณ์', data: expected },
      ]
    : [{ name, data: chart.series }]
  // เดือนที่สูงผิดปกติ: แท่งนั้นสีเน้น เดือนอื่นสีเทา + ชื่อกราฟเป็นข้อสรุป
  const note = repairMonthNote(chart)
  const headline = plainTitle ? null : note
  const forecastNote = forecast
    ? `แท่งลายทาง = คาดการณ์ (ค่าเฉลี่ย ${forecast.base_months} เดือนล่าสุดที่จบแล้ว) · ${forecast.current_label}และ${forecast.next_label} น่าจะอยู่ราว ${num(forecast.repair.expected, 0)} บาท/เดือน (ช่วง ${num(forecast.repair.low, 0)}–${num(forecast.repair.high, 0)}) · ${forecast.current_label}เพิ่งบันทึก ${num(forecast.repair.month_to_date, 0)} บาท เพราะเอกสารส่วนใหญ่เข้าปลายเดือน`
    : undefined
  const description =
    [
      note ? 'ค่าใช้จ่ายซ่อมบำรุงรายเดือน · สีเทา = เดือนอื่น' : null,
      prevNote(avg, prev, kilo),
      forecastNote,
    ]
      .filter(Boolean)
      .join(' · ') || undefined

  return (
    <ChartCard
      title={headline?.title ?? 'ค่าใช้จ่ายซ่อมบำรุงรายเดือน'}
      warnKey="repair_by_month"
      help={CHART_HELP.repairByMonth}
      actions={actions}
      unit="บาท"
      description={description}
      aside={headline && <DecisionAside note={headline} />}
      empty={chart.series.length === 0}
      rows={seriesRows(labels, series)}
    >
      <Chart
        type="bar"
        height={280}
        series={series}
        options={baseOptions({
          chart: { stacked: Boolean(forecast) },
          colors: note
            ? [
                ({ dataPointIndex }: { dataPointIndex: number }) =>
                  dataPointIndex === note.focus ? COLOR.highlight : COLOR.muted,
                COLOR.muted,
              ]
            : [COLOR.repair, COLOR.repair],
          fill: forecast
            ? { type: ['solid', 'pattern'], pattern: { style: 'slantedLines', width: 6, height: 6, strokeWidth: 2 } }
            : undefined,
          legend: { show: false },
          xaxis: { categories: labels },
          plotOptions: {
            bar: {
              borderRadius: 6,
              borderRadiusApplication: 'end',
              borderRadiusWhenStacked: 'last',
              columnWidth: '55%',
              dataLabels: forecast
                ? { total: { enabled: true, formatter: (v) => kilo(Number(v)), offsetY: -4, style: { fontSize: '11px', fontWeight: 400, color: TEXT } } }
                : { position: 'top' },
            },
          },
          dataLabels: forecast
            ? { enabled: false }
            : { enabled: true, formatter: (v) => kilo(Number(v)), offsetY: -20, style: { fontSize: '11px', colors: [TEXT] } },
          yaxis: { labels: { formatter: kilo } },
          tooltip: { y: { formatter: baht } },
          annotations: { yaxis: avgLines(prev, kilo) },
        })}
      />
    </ChartCard>
  )
}

/* ---------- ต้นทุนซ่อมต่อชั่วโมงทำงาน (เส้นเดียว) ---------- */

export function CostPerHourChart({ chart, actions }: { chart: Charts['repair_vs_work']; actions?: ReactNode }) {
  const CHART_HELP = useChartHelp()
  // เดือนที่ชั่วโมงทำงาน ≤ 0 หารไม่ได้ -> เว้นช่องว่าง
  // ค่าซ่อมคิดเฉพาะรถที่มีชั่วโมงในเดือนนั้น (backend ส่ง rated_repair) ที่เหลือแจ้งในกรอบเตือน
  const rated = chart.rated_repair ?? chart.repair
  const cost = chart.labels.map((_, i) => (chart.work[i] > 0 ? round2(rated[i] / chart.work[i]) : null))
  const name = 'ต้นทุนซ่อมต่อชั่วโมง'
  const rows = seriesRows(chart.labels, [
    { name: 'ค่าซ่อมทั้งหมด (บาท)', data: chart.repair },
    { name: 'ค่าซ่อมของรถที่มีชั่วโมง (บาท)', data: rated },
    { name: 'ชั่วโมงทำงาน', data: chart.work },
    { name: `${name} (บาท/ชม.)`, data: cost },
  ])
  return (
    <ChartCard
      title="ต้นทุนซ่อมต่อชั่วโมงทำงาน"
      help={CHART_HELP.costPerHour}
      actions={actions}
      unit="บาท/ชั่วโมง"
      description="ค่าซ่อมของรถที่มีชั่วโมงในเดือนนั้น หารด้วยชั่วโมงทำงานของเดือนเดียวกัน"
      warnKey="cost_per_hour"
      empty={cost.every((v) => v === null)}
      rows={rows}
    >
      <Chart
        type="line"
        height={280}
        series={[{ name, data: cost }]}
        options={baseOptions({
          colors: [COLOR.line],
          stroke: { width: 3, curve: 'straight' },
          markers: { size: 5 },
          xaxis: { categories: chart.labels },
          yaxis: { min: 0, labels: { formatter: (v) => num(v, 0) } },
          dataLabels: {
            enabled: true,
            formatter: (v) => (typeof v === 'number' ? num(v, 0) : ''),
            offsetY: -6,
            background: { enabled: false },
            style: { fontSize: '11px', colors: [TEXT] },
          },
          tooltip: { y: { formatter: (v) => (v == null ? 'ไม่มีข้อมูล' : `${num(v, 2)} บาท/ชม.`) } },
        })}
      />
    </ChartCard>
  )
}

/** ค่าซ่อมรายเดือน: สลับได้ระหว่างยอดบาท กับบาทต่อชั่วโมงทำงาน (กราฟเดียว) */
export function RepairTrendChart({
  chart,
  repairVsWork,
  forecast,
  prev,
}: {
  chart: Charts['repair_by_month']
  repairVsWork: Charts['repair_vs_work']
  forecast?: Schemas['Forecast'] | null
  prev?: PrevAvg
}) {
  const [view, setView] = useState<'total' | 'perHour'>('total')
  const toggle = (
    <ViewToggle
      label="ค่าซ่อมรายเดือนแบบ"
      views={[
        { key: 'total', label: 'ยอดค่าซ่อม' },
        { key: 'perHour', label: 'บาท/ชม.' },
      ]}
      value={view}
      onChange={setView}
    />
  )
  return view === 'total' ? (
    <RepairByMonthChart chart={chart} forecast={forecast} actions={toggle} prev={prev} />
  ) : (
    <CostPerHourChart chart={repairVsWork} actions={toggle} />
  )
}

/* ---------- แท่งแนวนอนเรียงมากไปน้อย (แทนกราฟวงกลม) ---------- */

function RankedBarCard({
  title,
  help,
  chart,
  actions,
  note,
  plainTitle = false,
}: {
  title: string
  help: ChartHelp
  chart: Schemas['SeriesTotalChart']
  actions?: ReactNode
  /** หมวดที่เป็นประเด็น: สีเน้น หมวดอื่นสีเทา */
  note?: FocusNote | null
  /** true = ชื่อกราฟกลางๆ ไม่ใส่ข้อสรุป/พบ-ควรทำ (ยังเน้นสีหมวดเดิม) */
  plainTitle?: boolean
}) {
  const name = 'ค่าใช้จ่ายซ่อมบำรุง'
  const headline = plainTitle ? null : note
  return (
    <ChartCard
      title={headline?.title ?? title}
      warnKey="repair_breakdown"
      description={note ? `${title} · สีเทา = หมวดอื่น` : undefined}
      aside={headline && <DecisionAside note={headline} />}
      help={help}
      actions={actions}
      unit="บาท"
      empty={chart.series.length === 0}
      rows={pieRows(chart.labels, chart.series)}
    >
      <Chart
        type="bar"
        height={Math.max(220, chart.labels.length * 36 + 50)}
        series={[{ name, data: chart.series }]}
        options={baseOptions({
          // แต่ละหมวดคนละสี (ชื่อหมวดอยู่บนแกนแล้ว จึงไม่ต้องมีคำอธิบายสี)
          colors: note
            ? chart.labels.map((_, i) => (i === note.focus ? COLOR.highlight : COLOR.muted))
            : CATEGORY_COLORS,
          legend: { show: false },
          plotOptions: {
            bar: {
              horizontal: true,
              distributed: true,
              borderRadius: 4,
              barHeight: '62%',
              dataLabels: { position: 'top' },
            },
          },
          // เผื่อที่ด้านขวาให้ตัวเลขท้ายแท่งที่ยาวที่สุดไม่ล้นกราฟ
          xaxis: {
            categories: chart.labels,
            min: 0,
            max: Math.max(...chart.series, 0) * 1.3 || undefined,
            tickAmount: 4,
            labels: { formatter: (v) => kilo(Number(v)) },
          },
          yaxis: { labels: { maxWidth: 160 } },
          grid: { yaxis: { lines: { show: false } }, xaxis: { lines: { show: true } } },
          dataLabels: {
            enabled: true,
            formatter: (v) => `${kilo(Number(v))} (${num(percent(Number(v), chart.total), 1)}%)`,
            offsetX: 8,
            textAnchor: 'start',
            style: { fontSize: '11px', fontWeight: 500, colors: [TEXT] },
          },
          tooltip: { y: { formatter: baht } },
        })}
      />
    </ChartCard>
  )
}

/** ค่าซ่อมแยกประเภท: สลับได้ระหว่างประเภทการซ่อม กับประเภทรถ (กราฟเดียว) */
export function RepairBreakdownChart({
  byType,
  byCarType,
  plainTitle = false,
}: {
  byType: Charts['repair_by_type']
  byCarType: Charts['repair_by_car_type']
  plainTitle?: boolean
}) {
  const CHART_HELP = useChartHelp()
  const noun = useNoun()
  const [view, setView] = useState<'type' | 'carType'>('type')
  const toggle = (
    <ViewToggle
      label="แยกค่าซ่อมตาม"
      views={[
        { key: 'type', label: 'ประเภทการซ่อม' },
        { key: 'carType', label: `ประเภท${noun}` },
      ]}
      value={view}
      onChange={setView}
    />
  )
  return view === 'type' ? (
    <RankedBarCard
      title="ค่าซ่อมแยกตามประเภทการซ่อม"
      help={CHART_HELP.repairByType}
      chart={byType}
      actions={toggle}
      note={breakdownNote(byType, 'type', noun)}
      plainTitle={plainTitle}
    />
  ) : (
    <RankedBarCard
      title={`ค่าซ่อมแยกตามประเภท${noun}`}
      help={CHART_HELP.repairByCarType}
      chart={byCarType}
      actions={toggle}
      note={breakdownNote(byCarType, 'carType', noun)}
      plainTitle={plainTitle}
    />
  )
}

/** ขอบบนของค่าปกติ: Q3 + 3×IQR (ข้อมูลน้อยกว่า 4 ค่าไม่ตัด) */
function outlierLimit(values: number[]) {
  if (values.length < 4) return Infinity
  const sorted = [...values].sort((a, b) => a - b)
  const q = (p: number) => sorted[Math.floor((sorted.length - 1) * p)]
  const iqr = q(0.75) - q(0.25)
  return iqr > 0 ? q(0.75) + 3 * iqr : Infinity
}

/* ---------- กราฟจุด: ชั่วโมงทำงาน vs ต้นทุนซ่อม/ชม. ---------- */

function HoursCostScatter({
  rows,
  selected,
  onSelect,
  actions,
}: {
  rows: CarRow[]
  selected: CarRow | null
  onSelect: (row: CarRow) => void
  actions?: ReactNode
}) {
  const CHART_HELP = useChartHelp()
  const noun = useNoun()
  // ตัดรถที่ไม่มีชั่วโมงทำงานหรือไม่มีค่าซ่อม (หาต้นทุนต่อชั่วโมงไม่ได้)
  const valid = rows.filter((r) => r.work_total > 0 && r.repair_total > 0 && r.repair_cost_per_hr != null)
  // ค่าที่สูงผิดปกติ (เกิน Q3 + 3×IQR) ทำให้จุดอื่นกองอยู่มุมเดียว -> ไม่แสดงบนกราฟ แต่บอกจำนวนไว้
  const xLimit = outlierLimit(valid.map((r) => r.work_total))
  const yLimit = outlierLimit(valid.map((r) => r.repair_cost_per_hr ?? 0))
  const cars = valid.filter((r) => r.work_total <= xLimit && (r.repair_cost_per_hr ?? 0) <= yLimit)
  const hidden = valid.length - cars.length
  const isSel = (r: CarRow) =>
    selected?.car_id === r.car_id && selected.branch_company_id === r.branch_company_id
  const point = (r: CarRow) => ({ x: round2(r.work_total), y: round2(r.repair_cost_per_hr ?? 0), z: r.failure_count + 1 })
  const groups = [cars.filter((r) => !isSel(r)), cars.filter(isSel)]
  const series = [
    { name: noun, data: groups[0].map(point) },
    { name: 'คันที่เลือก', data: groups[1].map(point) },
  ]
  const label = (r: CarRow) => carLabel([r.code, r.name].filter(Boolean).join(' '), r.branch_company_name)

  const exportRows: ExportTable = [
    [noun, 'ชั่วโมงทำงาน', 'ต้นทุนซ่อม (บาท/ชม.)', 'ค่าซ่อม (บาท)', 'ครั้งที่เสีย'],
    ...valid.map((r) => [label(r), round2(r.work_total), round2(r.repair_cost_per_hr ?? 0), round2(r.repair_total), r.failure_count]),
  ]

  return (
    <ChartCard
      title="ชั่วโมงทำงานเทียบต้นทุนซ่อมต่อชั่วโมง"
      warnKey="scatter"
      help={CHART_HELP.scatter}
      unit="ชั่วโมง, บาท/ชั่วโมง"
      description={hidden ? `ไม่แสดง ${hidden} คันที่ค่าสูงผิดปกติ ดูได้ในตาราง` : undefined}
      actions={actions}
      empty={cars.length === 0}
      rows={exportRows}
    >
      <Chart
        type="bubble"
        height={380}
        series={series}
        options={baseOptions({
          chart: {
            type: 'bubble',
            zoom: { enabled: true, type: 'xy' },
            events: {
              dataPointSelection: (_e, _c, opts) => {
                const { seriesIndex, dataPointIndex } = opts as { seriesIndex: number; dataPointIndex: number }
                const row = groups[seriesIndex]?.[dataPointIndex]
                if (row) onSelect(row)
              },
            },
          },
          colors: [COLOR.repair, SIGNAL],
          fill: { opacity: [0.55, 0.95] },
          stroke: { width: 1, colors: ['#fff'] },
          plotOptions: { bubble: { minBubbleRadius: 5, maxBubbleRadius: 22 } },
          dataLabels: { enabled: false },
          legend: { show: groups[1].length > 0 },
          xaxis: {
            type: 'numeric',
            tickAmount: 6,
            title: { text: 'ชั่วโมงทำงานรวม' },
            labels: { formatter: (v) => kilo(Number(v)) },
          },
          yaxis: { min: 0, title: { text: 'บาท/ชม.' }, labels: { formatter: (v) => num(v, 0) } },
          tooltip: {
            custom: ({ seriesIndex, dataPointIndex }) => {
              const r = groups[seriesIndex]?.[dataPointIndex]
              if (!r) return ''
              return `<div style="padding:8px 10px;font-size:12px;line-height:1.6">
                <b>${esc(label(r))}</b><br/>
                ชั่วโมงทำงาน ${num(r.work_total, 0)} ชม.<br/>
                ต้นทุนซ่อม ${num(r.repair_cost_per_hr, 2)} บาท/ชม.<br/>
                ค่าซ่อม ${num(r.repair_total, 0)} บาท, เสีย ${r.failure_count} ครั้ง
              </div>`
            },
          },
        })}
      />
    </ChartCard>
  )
}

/* ---------- กราฟจุด: อายุ vs ต้นทุนซ่อม/ชม. แยกสีตามชนิดรถ ---------- */

// ผ่าน validate_palette (light): ไม่ใช้ปะการังเพราะสงวนไว้เป็นสีคันที่เลือก
const CAR_TYPE_COLORS = [PALETTE[2], PALETTE[3], PALETTE[4], PALETTE[7]]
const OTHER_TYPES = 'ชนิดอื่น'

function AgeCostScatter({
  rows,
  onSelect,
  actions,
}: {
  rows: CarRow[]
  onSelect: (row: CarRow) => void
  actions?: ReactNode
}) {
  const CHART_HELP = useChartHelp()
  const noun = useNoun()
  const valid = rows.filter(
    (r) => r.age != null && r.work_total > 0 && r.repair_total > 0 && r.repair_cost_per_hr != null,
  )
  const yLimit = outlierLimit(valid.map((r) => r.repair_cost_per_hr ?? 0))
  const cars = valid.filter((r) => (r.repair_cost_per_hr ?? 0) <= yLimit)
  const hidden = valid.length - cars.length
  const noAge = rows.filter((r) => r.age == null).length

  // ชนิดที่มีรถมากสุด 4 ชนิดได้สีของตัวเอง ที่เหลือรวมเป็นสีเทา (ไม่สร้างสีใหม่)
  const typeName = (r: CarRow) => r.car_type_name || 'ไม่ระบุชนิด'
  const counts = new Map<string, number>()
  for (const r of cars) counts.set(typeName(r), (counts.get(typeName(r)) ?? 0) + 1)
  const top = [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'th'))
    .slice(0, CAR_TYPE_COLORS.length)
    .map(([name]) => name)
    .sort((a, b) => a.localeCompare(b, 'th')) // สีผูกกับชื่อชนิด ไม่ใช่ลำดับจำนวน
  const groupOf = (r: CarRow) => (top.includes(typeName(r)) ? typeName(r) : OTHER_TYPES)
  const names = [...top, ...(cars.some((r) => groupOf(r) === OTHER_TYPES) ? [OTHER_TYPES] : [])]
  const groups = names.map((n) => cars.filter((r) => groupOf(r) === n))
  const series = names.map((n, i) => ({
    name: n,
    data: groups[i].map((r) => ({ x: r.age ?? 0, y: round2(r.repair_cost_per_hr ?? 0) })),
  }))
  const colors = names.map((n, i) => (n === OTHER_TYPES ? PALETTE[6] : CAR_TYPE_COLORS[i]))
  const label = (r: CarRow) => carLabel([r.code, r.name].filter(Boolean).join(' '), r.branch_company_name)

  const exportRows: ExportTable = [
    [noun, 'ชนิด', 'ยี่ห้อ', 'รุ่น', 'อายุ (ปี)', 'ต้นทุนซ่อม (บาท/ชม.)', 'ค่าซ่อม (บาท)', 'ชั่วโมงทำงาน'],
    ...valid.map((r) => [
      label(r),
      typeName(r),
      r.brand ?? '',
      r.car_model ?? '',
      r.age ?? '',
      round2(r.repair_cost_per_hr ?? 0),
      round2(r.repair_total),
      round2(r.work_total),
    ]),
  ]
  const notes = [hidden ? `ไม่แสดง ${hidden} คันที่ค่าสูงผิดปกติ` : ''].filter(Boolean)

  return (
    <ChartCard
      title="อายุเทียบต้นทุนซ่อมต่อชั่วโมง"
      warnKey="scatter"
      warnings={[noAge > 0 && `${noAge} คันยังไม่ได้กรอกปีที่เริ่มใช้งานใน webstock จึงไม่อยู่ในกราฟ`]}
      help={CHART_HELP.ageCost}
      unit="ปี, บาท/ชั่วโมง"
      description={notes.length ? notes.join(' · ') : undefined}
      actions={actions}
      empty={cars.length === 0}
      rows={exportRows}
    >
      <Chart
        type="scatter"
        height={380}
        series={series}
        options={baseOptions({
          chart: {
            type: 'scatter',
            zoom: { enabled: true, type: 'xy' },
            events: {
              dataPointSelection: (_e, _c, opts) => {
                const { seriesIndex, dataPointIndex } = opts as { seriesIndex: number; dataPointIndex: number }
                const row = groups[seriesIndex]?.[dataPointIndex]
                if (row) onSelect(row)
              },
            },
          },
          colors,
          markers: { size: 6, strokeWidth: 2, strokeColors: '#fff', hover: { sizeOffset: 2 } },
          fill: { opacity: 0.85 },
          dataLabels: { enabled: false },
          legend: { show: true },
          xaxis: {
            type: 'numeric',
            min: 0,
            tickAmount: 6,
            title: { text: 'อายุ (ปี)' },
            labels: { formatter: (v) => num(Number(v), 0) },
          },
          yaxis: { min: 0, title: { text: 'บาท/ชม.' }, labels: { formatter: (v) => num(v, 0) } },
          tooltip: {
            custom: ({ seriesIndex, dataPointIndex }) => {
              const r = groups[seriesIndex]?.[dataPointIndex]
              if (!r) return ''
              const model = [r.brand, r.car_model].filter(Boolean).join(' ')
              return `<div style="padding:8px 10px;font-size:12px;line-height:1.6">
                <b>${esc(label(r))}</b><br/>
                ${esc(typeName(r))}${model ? ` · ${esc(model)}` : ''}<br/>
                อายุ ${esc(r.age)} ปี (เริ่มใช้ ${esc(r.start_year)})<br/>
                ต้นทุนซ่อม ${num(r.repair_cost_per_hr, 2)} บาท/ชม.<br/>
                ค่าซ่อม ${num(r.repair_total, 0)} บาท, ทำงาน ${num(r.work_total, 0)} ชม.
              </div>`
            },
          },
        })}
      />
    </ChartCard>
  )
}

/* ---------- กราฟจุดต้นทุนซ่อม/ชม. รายคัน: สลับแกนนอนเป็นชั่วโมงทำงานหรืออายุ ---------- */

export function CarCostScatterChart({
  rows,
  selected,
  onSelect,
}: {
  rows: CarRow[]
  selected: CarRow | null
  onSelect: (row: CarRow) => void
}) {
  const [axis, setAxis] = useState<'hours' | 'age'>('hours')
  const views = [
    { key: 'hours', label: 'ชั่วโมงทำงาน' },
    { key: 'age', label: 'อายุ' },
  ] as const
  const toggle = (
    <div className="inline-flex rounded-lg border bg-muted p-0.5 text-sm" role="group" aria-label="แกนนอนของกราฟ">
      {views.map((v) => (
        <button
          key={v.key}
          type="button"
          aria-pressed={axis === v.key}
          onClick={() => setAxis(v.key)}
          className={
            axis === v.key
              ? 'rounded-md bg-card px-2.5 py-1 font-medium shadow-sm'
              : 'rounded-md px-2.5 py-1 text-muted-foreground hover:text-foreground'
          }
        >
          {v.label}
        </button>
      ))}
    </div>
  )
  return axis === 'hours' ? (
    <HoursCostScatter rows={rows} selected={selected} onSelect={onSelect} actions={toggle} />
  ) : (
    <AgeCostScatter rows={rows} onSelect={onSelect} actions={toggle} />
  )
}

/* ---------- น้ำมัน / ชั่วโมงทำงาน (แท่ง + เส้น เพราะสองค่าเกี่ยวกันจริง) ---------- */

export function OilByMonthChart({
  chart,
  forecast,
  actions,
  prev,
}: {
  chart: Charts['oil_by_month']
  forecast?: Schemas['Forecast'] | null
  actions?: ReactNode
  prev?: PrevAvg
}) {
  const CHART_HELP = useChartHelp()
  const avg = monthAvg(chart.liters)
  const liters = (v: number) => `${num(v, 0)} ลิตร`
  const series = [
    { name: 'ปริมาณที่ใช้น้ำมัน (ลิตร)', type: 'column', data: chart.liters },
    { name: 'อัตราการใช้พลังงาน L/Km', type: 'line', data: chart.liter_per_km },
  ]
  return (
    <ChartCard
      title="ปริมาณที่ใช้น้ำมันเชื้อเพลิงรวม"
      warnKey="oil_by_month"
      help={CHART_HELP.oil}
      actions={actions}
      unit="ลิตร, ลิตร/กม."
      description={
        [
          prevNote(avg, prev, liters),
          forecast
            ? `คาดการณ์${forecast.current_label}และ${forecast.next_label} ราว ${num(forecast.oil.expected, 0)} ลิตร/เดือน (ช่วง ${num(forecast.oil.low, 0)}–${num(forecast.oil.high, 0)})`
            : null,
        ]
          .filter(Boolean)
          .join(' · ') || undefined
      }
      empty={chart.labels.length === 0}
      rows={seriesRows(chart.labels, series)}
    >
      <Chart
        type="line"
        height={280}
        series={series}
        options={{
          ...comboOptions({
            labels: chart.labels,
            colors: [COLOR.oil, COLOR.line],
            leftTitle: 'ลิตร',
            rightTitle: 'L/Km',
            leftFormat: (v) => num(v, 0),
            rightFormat: (v) => num(v, 2),
          }),
          annotations: { yaxis: avgLines(prev, (v) => num(v, 0)) },
        }}
      />
    </ChartCard>
  )
}

export function WorkByMonthChart({
  chart,
  actions,
  prev,
}: {
  chart: Charts['work_by_month']
  actions?: ReactNode
  prev?: PrevAvg
}) {
  const CHART_HELP = useChartHelp()
  const avg = monthAvg(chart.hours)
  const hours = (v: number) => `${num(v, 0)} ชม.`
  const series = [
    { name: 'ชั่วโมงทำงาน', type: 'column', data: chart.hours },
    { name: '% อัตราการทำงานเฉลี่ย', type: 'line', data: chart.percent },
  ]
  return (
    <ChartCard
      title="มิเตอร์ทำงานรวม"
      warnKey="work_by_month"
      help={CHART_HELP.work}
      actions={actions}
      unit="ชั่วโมง, %"
      description={prevNote(avg, prev, hours)}
      empty={chart.labels.length === 0}
      rows={seriesRows(chart.labels, series)}
    >
      <Chart
        type="line"
        height={280}
        series={series}
        options={{
          ...comboOptions({
            labels: chart.labels,
            colors: [COLOR.work, COLOR.line],
            leftTitle: 'ชั่วโมง',
            rightTitle: '%',
            leftFormat: (v) => num(v, 0),
            rightFormat: (v) => `${num(v, 2)}%`,
          }),
          annotations: { yaxis: avgLines(prev, (v) => num(v, 0)) },
        }}
      />
    </ChartCard>
  )
}

/** น้ำมัน / ชั่วโมงทำงานรายเดือน: สลับในกราฟเดียว (ยอดรวมอยู่ในตัวเลขสรุปด้านบนแล้ว) */
export function UsageByMonthChart({
  oil,
  work,
  forecast,
  prevOil,
  prevWork,
}: {
  oil: Charts['oil_by_month']
  work: Charts['work_by_month']
  forecast?: Schemas['Forecast'] | null
  prevOil?: PrevAvg
  prevWork?: PrevAvg
}) {
  const [view, setView] = useState<'oil' | 'work'>('oil')
  const toggle = (
    <ViewToggle
      label="แสดงรายเดือนของ"
      views={[
        { key: 'oil', label: 'น้ำมัน' },
        { key: 'work', label: 'ชั่วโมงทำงาน' },
      ]}
      value={view}
      onChange={setView}
    />
  )
  return view === 'oil' ? (
    <OilByMonthChart chart={oil} forecast={forecast} actions={toggle} prev={prevOil} />
  ) : (
    <WorkByMonthChart chart={work} actions={toggle} prev={prevWork} />
  )
}
