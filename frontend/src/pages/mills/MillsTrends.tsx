import { useState } from 'react'
import Chart from 'react-apexcharts'

import type { Schemas } from '@/api/client'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { PALETTE, baseOptions } from '@/pages/dashboard/chart-theme'
import { Section } from '@/pages/dashboard/Section'
import { ViewToggle } from '@/pages/dashboard/ViewToggle'

import { monthShort } from './mills-format'

type Mills = Schemas['Mills']

const ALL = '__all__'
/** ช่องที่ไม่มีข้อมูลใน heatmap (ApexCharts ต้องมีค่า) */
const NO_DATA = -1
const COLD = '#e6eeee'
const BAD = '#e8795c'
const MID = '#f2c14e'
/** เดือนน้อยกว่านี้ ยังดูแนวโน้ม MTBF/MTTR ไม่ได้ */
const MIN_TREND_MONTHS = 3
const GOOD = '#2f9e74'

const thDay = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('th-TH', { day: 'numeric', month: 'short' })

// ------------------------------------------------------- 4) heatmap รายสัปดาห์

type Metric = 'oee' | 'availability' | 'goal_attainment'
const METRICS: { key: Metric; label: string; poor: number; good: number; note: string }[] = [
  { key: 'oee', label: 'OEE', poor: 60, good: 85, note: 'สัปดาห์ที่ตาชั่งไม่ครบ คิด OEE ไม่ได้ (ช่องเทา)' },
  { key: 'availability', label: '%A', poor: 70, good: 85, note: 'เวลาโม่หินจริง ÷ เวลาที่ควบคุมได้' },
  { key: 'goal_attainment', label: 'ตามเป้า', poor: 80, good: 100, note: 'ตันจริง ÷ เป้าของวันที่มีตาชั่ง' },
]

/** แต่ละโรงโม่ × สัปดาห์: เห็นรูปแบบซ้ำ เช่น บางโรงตกช่วงเดียวกันทุกเดือน หรือทุกโรงตกพร้อมกัน (ฝน/ไฟดับ) */
export function WeeklyHeatmap({ data }: { data: Mills }) {
  const [metric, setMetric] = useState<Metric>('oee')
  const { weeks, sites } = data.weekly
  if (weeks.length === 0 || sites.length === 0) return null
  const m = METRICS.find((x) => x.key === metric)!

  // เรียงตามการ์ดภาพรวม; heatmap วาดแถวแรกไว้ล่างสุด จึงกลับลำดับ
  const order = new Map(data.mills.map((x, i) => [x.site_id, i]))
  const rows = [...sites].sort((a, b) => (order.get(a.site_id) ?? 0) - (order.get(b.site_id) ?? 0))
  const labels = weeks.map(thDay)
  const series = [...rows].reverse().map((s) => ({
    name: s.name,
    data: s.cells.map((c, i) => {
      const v = c[metric]
      return { x: labels[i], y: v == null ? NO_DATA : Math.round(v * 1000) / 10 }
    }),
  }))

  return (
    <Section
      title="ประสิทธิภาพรายสัปดาห์"
      description="แต่ละช่อง = 1 โรงโม่ × 1 สัปดาห์ (เริ่มวันจันทร์) · มองหารูปแบบ เช่น แถวที่แดงต่อเนื่อง หรือคอลัมน์ที่แดงทุกโรงพร้อมกัน (ฝน ไฟดับ รอหิน)"
    >
      <ChartCard
        title={`${m.label} รายสัปดาห์`}
        unit="%"
        description={`แดง < ${m.poor}% · เหลือง ${m.poor}–${m.good}% · เขียว ≥ ${m.good}% · ${m.note}`}
        rows={[
          ['โรงโม่', ...weeks],
          ...rows.map((s) => [s.name, ...s.cells.map((c) => (c[metric] == null ? null : Math.round(c[metric]! * 1000) / 10))]),
        ]}
        actions={
          <div className="flex rounded-md border p-0.5 text-sm" role="group" aria-label="เลือกตัวชี้วัด">
            {METRICS.map((x) => (
              <button
                key={x.key}
                type="button"
                aria-pressed={x.key === metric}
                onClick={() => setMetric(x.key)}
                className={cn(
                  'rounded px-2.5 py-1',
                  x.key === metric ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
                )}
              >
                {x.label}
              </button>
            ))}
          </div>
        }
      >
        <Chart
          key={metric}
          type="heatmap"
          height={rows.length * 28 + 90}
          series={series}
          options={baseOptions({
            dataLabels: { enabled: false },
            stroke: { width: 1, colors: ['#fff'] },
            plotOptions: {
              heatmap: {
                enableShades: false,
                radius: 2,
                colorScale: {
                  ranges: [
                    { from: NO_DATA, to: NO_DATA, color: COLD, name: 'ไม่มีข้อมูล' },
                    { from: 0, to: m.poor - 0.05, color: BAD, name: `< ${m.poor}%` },
                    { from: m.poor, to: m.good - 0.05, color: MID, name: `${m.poor}–${m.good}%` },
                    { from: m.good, to: 10_000, color: GOOD, name: `≥ ${m.good}%` },
                  ],
                },
              },
            },
            xaxis: { labels: { rotate: -45, hideOverlappingLabels: true, style: { fontSize: '10px' } } },
            yaxis: { labels: { maxWidth: 160 } },
            tooltip: {
              y: { formatter: (v) => (v === NO_DATA ? 'ไม่มีข้อมูล' : `${num(v, 1)}%`) },
            },
            legend: { position: 'top', horizontalAlign: 'left' },
          })}
        />
      </ChartCard>
    </Section>
  )
}

// --------------------------------------------------- 5) MTBF / MTTR รายเดือน

/** ความน่าเชื่อถือของเครื่องดีขึ้นไหม: MTBF ควรสูงขึ้น, MTTR ควรต่ำลง */
export function ReliabilityTrend({ data }: { data: Mills }) {
  const trend = data.reliability_trend
  const [picked, setPicked] = useState(ALL)
  const [view, setView] = useState<'mtbf' | 'mttr'>('mtbf')
  const site = trend.sites.find((s) => s.site_id === picked)
  const kinds = site ? site.kinds : trend.all
  if (trend.months.length === 0 || kinds.length === 0) return null

  const labels = trend.months.map(monthShort)
  const series = (field: 'mtbf' | 'mttr') =>
    kinds.map((k) => ({
      name: k.kind,
      data: k.points.map((p) => (p[field] == null ? null : Math.round(p[field]! * 10) / 10)),
    }))
  const mtbf = series('mtbf')
  const mttr = series('mttr')
  const lineOptions = (unit: string) =>
    baseOptions({
      colors: PALETTE,
      stroke: { width: 3, curve: 'straight' },
      markers: { size: 4 },
      xaxis: { categories: labels },
      yaxis: { min: 0, labels: { formatter: (v) => num(v, 0) } },
      tooltip: { shared: true, y: { formatter: (v) => (v == null ? 'ไม่เสีย' : `${num(v, 1)} ${unit}`) } },
      legend: { position: 'top', horizontalAlign: 'left' },
    })

  const select = (
    <select
      value={picked}
      onChange={(e) => setPicked(e.target.value)}
      aria-label="เลือกโรงโม่"
      className="h-8 max-w-48 rounded-md border bg-background px-2 text-sm"
    >
      <option value={ALL}>ทุกโรงโม่</option>
      {trend.sites.map((s) => (
        <option key={s.site_id} value={s.site_id}>
          {s.name}
        </option>
      ))}
    </select>
  )

  const actions = (
    <div className="flex flex-wrap gap-2">
      <ViewToggle
        label="แสดง"
        views={[
          { key: 'mtbf', label: 'MTBF' },
          { key: 'mttr', label: 'MTTR' },
        ]}
        value={view}
        onChange={setView}
      />
      {select}
    </div>
  )

  return (
    <Section
      title="ความน่าเชื่อถือของเครื่องรายเดือน"
      description="จากเวลาเสียที่บันทึกใน webweight แยกชนิดเครื่อง (รวมชื่อที่เขียนต่างกันของแต่ละโรง) · ครั้ง = สาเหตุที่บันทึกใน 1 วัน · จุดที่ขาด = เดือนนั้นไม่เสีย"
    >
      {view === 'mtbf' ? (
        <ChartCard
          title="MTBF: เดินได้กี่ชั่วโมงต่อการเสีย 1 ครั้ง"
          warnings={[
            trend.months.length < MIN_TREND_MONTHS &&
              `มีข้อมูลแค่ ${trend.months.length} เดือน (ควรมีอย่างน้อย ${MIN_TREND_MONTHS}) ยังดูแนวโน้มไม่ได้`,
          ]}
          unit="ชม.เดิน/ครั้ง"
          description="ยิ่งสูงยิ่งดี · ชม.เดินของโรงที่มีเครื่องชนิดนั้น ÷ ครั้งที่เสีย"
          rows={[['ชนิดเครื่อง', ...labels], ...mtbf.map((s) => [s.name, ...s.data])]}
          actions={actions}
        >
          <Chart key={`mtbf-${picked}`} type="line" height={300} series={mtbf} options={lineOptions('ชม.')} />
        </ChartCard>
      ) : (
        <ChartCard
          title="MTTR: เสียแต่ละครั้งนานกี่ชั่วโมง"
          warnings={[
            trend.months.length < MIN_TREND_MONTHS &&
              `มีข้อมูลแค่ ${trend.months.length} เดือน (ควรมีอย่างน้อย ${MIN_TREND_MONTHS}) ยังดูแนวโน้มไม่ได้`,
          ]}
          unit="ชม./ครั้ง"
          description="ยิ่งต่ำยิ่งดี · ชม.ที่เสีย ÷ ครั้งที่เสีย"
          rows={[['ชนิดเครื่อง', ...labels], ...mttr.map((s) => [s.name, ...s.data])]}
          actions={actions}
        >
          <Chart key={`mttr-${picked}`} type="line" height={300} series={mttr} options={lineOptions('ชม.')} />
        </ChartCard>
      )}
    </Section>
  )
}
