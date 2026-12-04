import { useState } from 'react'
import Chart from 'react-apexcharts'

import type { Schemas } from '@/api/client'
import { esc, num } from '@/lib/format'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { COLOR, PALETTE, baseOptions } from '@/pages/dashboard/chart-theme'
import { Section } from '@/pages/dashboard/Section'

import { DecisionAside } from '@/pages/dashboard/DecisionAside'
import { pct1, tons } from './mills-format'

type Mills = Schemas['Mills']
type WaterfallRow = Schemas['MillWaterfallRow']

const ALL = '__all__'
/** น้อยกว่านี้ (ชม.) ไม่แสดงเป็นแท่ง */
const MIN_STEP = 0.05

const WF = {
  total: '#0b4f5a', // แท่งยอดรวม
  subtotal: PALETTE[0],
  uncontrol: PALETTE[6], // ควบคุมไม่ได้ (ฝน ไฟดับ) สีเทา
  stop: PALETTE[1], // เวลาหยุดที่ควบคุมได้
  speed: PALETTE[3], // ช้ากว่าเป้า
  gain: PALETTE[7], // เร็วกว่าเป้า
}

type Step = { label: string; from: number; to: number; color: string; delta: number; total?: boolean }

/** ชื่อแถว: ยอดรวม "= 23,539" ส่วนขั้นที่หัก/เพิ่ม "−1,407" / "+1,050" */
const stepLabel = (s: Step) =>
  `${s.label} ${s.total ? '= ' : s.delta > 0 ? '+' : '−'}${num(Math.abs(s.delta), 0)}`

function steps(row: WaterfallRow, groups: Schemas['MillStopGroup'][]): Step[] {
  const out: Step[] = []
  let cur = row.actual_hours
  const total = (label: string, v: number, color: string) =>
    out.push({ label, from: 0, to: v, color, delta: v, total: true })
  const minus = (label: string, v: number, color: string) => {
    if (Math.abs(v) < MIN_STEP) return
    out.push({ label, from: Math.min(cur, cur - v), to: Math.max(cur, cur - v), color, delta: -v })
    cur -= v
  }
  total('เวลาทำงานจริง', row.actual_hours, WF.total)
  minus('Uncontrol (ฝน ไฟดับ ฯลฯ)', row.uncontrol_hours, WF.uncontrol)
  total('เวลาที่ควบคุมได้', cur, WF.subtotal)
  groups.forEach((g, i) => minus(g.label, row.stop_hours[i] ?? 0, WF.stop))
  total('เวลาโม่หินจริง', row.stone_hours, WF.subtotal)
  cur = row.stone_hours
  if (row.speed_loss_hours != null && row.effective_hours != null) {
    const slow = row.speed_loss_hours >= 0
    minus(slow ? 'ช้ากว่าเป้า' : 'เร็วกว่าเป้า', row.speed_loss_hours, slow ? WF.speed : WF.gain)
    total('เวลาที่ได้ผลจริง', row.effective_hours, WF.total)
  }
  return out
}

/**
 * เวลาหายไปไหน (OEE waterfall): จากเวลาทำงานจริง หักทีละเรื่องจนเหลือเวลาที่ได้ผลจริง
 * แท่งที่ยาวสุด = เรื่องที่ควรแก้ก่อน · เวลาที่ได้ผลจริง ÷ เวลาที่ควบคุมได้ = OEE
 */
export function OeeWaterfall({ data }: { data: Mills }) {
  const wf = data.waterfall
  const [picked, setPicked] = useState(ALL)
  const site = wf.sites.find((s) => s.site_id === picked)
  const row: WaterfallRow = site ?? wf.total
  if (row.actual_hours <= 0) return null

  const list = steps(row, wf.groups)
  const stops = list.filter((s) => !s.total)
  const worst = [...stops].filter((s) => s.delta < 0).sort((a, b) => a.delta - b.delta)[0]
  const controllable = row.actual_hours - row.uncontrol_hours
  const share = (v: number) => (row.actual_hours ? v / row.actual_hours : null)

  return (
    <Section
      title="เวลาหายไปไหน"
      description="จากเวลาทำงานจริง หักทีละเรื่องจนเหลือเวลาที่ได้ผลจริง (เวลาที่ถ้าเดินเต็มกำลังการผลิตเป้า จะได้ตันเท่าที่ผลิตจริง) · แท่งยาวสุด = เรื่องที่ควรแก้ก่อน"
    >
      <ChartCard
        title={site ? `เวลาหายไปไหน: ${site.name}` : 'เวลาหายไปไหน: ทุกโรงโม่'}
        warnKey="waterfall"
        unit="ชั่วโมง"
        description={
          row.effective_hours == null
            ? 'ตาชั่งไม่ครบ คิดช่วงช้ากว่าเป้าไม่ได้ จึงจบที่เวลาโม่หินจริง'
            : `เวลาที่ได้ผลจริง ${num(row.effective_hours, 0)} จาก ${num(controllable, 0)} ชม. ที่ควบคุมได้ = OEE ${pct1(row.effective_hours / controllable)}`
        }
        rows={[['ขั้น', 'ชั่วโมง', '% ของเวลาทำงานจริง'], ...list.map((s) => [
          s.label, Math.round(s.delta * 10) / 10, Math.round((share(Math.abs(s.delta)) ?? 0) * 1000) / 10,
        ])]}  // prettier-ignore
        actions={
          <select
            value={picked}
            onChange={(e) => setPicked(e.target.value)}
            aria-label="เลือกโรงโม่"
            className="h-8 max-w-48 rounded-md border bg-background px-2 text-sm"
          >
            <option value={ALL}>ทุกโรงโม่</option>
            {wf.sites.map((s) => (
              <option key={s.site_id} value={s.site_id}>
                {s.name}
              </option>
            ))}
          </select>
        }
      >
        <Chart
          // key: ให้วาดใหม่ตอนเปลี่ยนโรงโม่ (rangeBar ไม่อัปเดตแท่งเองเมื่อ series เปลี่ยน)
          key={picked}
          type="rangeBar"
          height={list.length * 34 + 70}
          series={[
            {
              name: 'ชั่วโมง',
              data: list.map((s) => ({ x: stepLabel(s), y: [s.from, s.to], fillColor: s.color })),
            },
          ]}
          options={baseOptions({
            // แนวนอน: ชื่อขั้นยาวอ่านได้ครบแม้จอแคบ ตัวเลขอยู่ในชื่อแถว ไม่ถูกตัดในแท่งสั้น
            plotOptions: { bar: { horizontal: true, barHeight: '70%', borderRadius: 3 } },
            dataLabels: { enabled: false },
            xaxis: { min: 0, labels: { formatter: (v) => num(Number(v), 0) } },
            yaxis: { labels: { maxWidth: 260, style: { fontSize: '12px' } } },
            tooltip: {
              custom: ({ dataPointIndex }) => {
                const s = list[dataPointIndex]
                const p = share(Math.abs(s.delta))
                return `<div style="padding:6px 10px;font-size:12px"><b>${esc(s.label)}</b><br/>${
                  s.total ? '' : s.delta > 0 ? 'เพิ่ม ' : 'หัก '
                }${num(Math.abs(s.delta), 1)} ชม.${p == null ? '' : ` (${num(p * 100, 1)}% ของเวลาทำงานจริง)`}</div>`
              },
            },
            legend: { show: false },
          })}
        />
      </ChartCard>
      {worst && (
        <p className="text-sm text-muted-foreground">
          เสียมากสุด: <span className="font-medium text-foreground">{worst.label}</span>{' '}
          {num(-worst.delta, 0)} ชม. ({pct1(share(-worst.delta))} ของเวลาทำงานจริง)
          {worst.label === 'ช้ากว่าเป้า' &&
            ' — เดินเครื่องได้แต่ตัน/ชม. ต่ำกว่ากำลังการผลิตเป้า ดูหินติด/ขนาดหิน/การป้อนหิน หรือทบทวน target'}
        </p>
      )}
    </Section>
  )
}

// ---------------------------------------------------------------- ตันรายวัน

const thDay = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('th-TH', { day: 'numeric', month: 'short' })

/** ตันผลิตรายวันเทียบเป้า: เห็นวันที่ตก และความสม่ำเสมอ ที่รายเดือนซ่อนไว้ */
export function DailyProduction({ data }: { data: Mills }) {
  // เรียงตามลำดับการ์ดภาพรวม
  const order = new Map(data.mills.map((m, i) => [m.site_id, i]))
  const mills = [...data.daily].sort((a, b) => (order.get(a.site_id) ?? 0) - (order.get(b.site_id) ?? 0))
  const [picked, setPicked] = useState<string | null>(null)
  const mill = mills.find((m) => m.site_id === picked) ?? mills[0]
  if (!mill) return null

  const scaled = mill.points.filter((p) => p.tons != null)
  const values = scaled.map((p) => p.tons!)
  const mean = values.length ? values.reduce((a, v) => a + v, 0) / values.length : 0
  const sd = values.length
    ? Math.sqrt(values.reduce((a, v) => a + (v - mean) ** 2, 0) / values.length)
    : 0
  const hit = scaled.filter((p) => p.goal > 0 && p.tons! >= p.goal).length
  const withGoal = scaled.filter((p) => p.goal > 0).length
  const low = scaled.reduce<(typeof scaled)[number] | null>((a, p) => (a == null || p.tons! < a.tons! ? p : a), null)
  const noScale = mill.points.length - scaled.length

  // ข้อสรุปของโรงที่เลือก: ถึงเป้ากี่วัน และตันสม่ำเสมอไหม
  const hitRate = withGoal ? hit / withGoal : null
  const cv = mean ? sd / mean : null
  const note = hitRate == null
    ? null
    : {
        title: `${mill.name} ถึงเป้า ${hit} จาก ${withGoal} วัน (${num(hitRate * 100, 0)}%)`,
        detail: `เฉลี่ย ${num(mean, 0)} ตัน/วัน · ผันผวน ${num((cv ?? 0) * 100, 0)}%${low ? ` · ต่ำสุด ${num(low.tons!, 0)} ตัน (${thDay(low.date)})` : ''}`,
        hint:
          hitRate < 0.5
            ? 'ดูวันที่ต่ำกว่าเป้า (แท่งสีส้ม) ว่าหยุดเพราะอะไรในหัวข้อ "เวลาหายไปไหน"'
            : (cv ?? 0) > 0.4
              ? 'ตันไม่สม่ำเสมอ ดูการป้อนหินและรอรถในวันที่ตก'
              : 'ทำได้ใกล้เป้า รักษาระดับเดิม',
        measure: '% วันที่ถึงเป้า รายสัปดาห์',
      }
  // แท่งที่ต่ำกว่าเป้าสีส้ม ที่ถึงเป้าสีเขียว
  const below = mill.points.map((p) => p.tons != null && p.goal > 0 && p.tons < p.goal)

  const labels = mill.points.map((p) => p.date)
  const series = [
    { name: 'ตันผลิต (ตาชั่ง)', type: 'column', data: mill.points.map((p) => p.tons) },
    { name: 'เป้ารายวัน', type: 'line', data: mill.points.map((p) => (p.goal > 0 ? p.goal : null)) },
  ]

  return (
    <Section
      title="ตันผลิตรายวันเทียบเป้า"
      description="รายเดือนเฉลี่ยวันดี-วันแย่ปนกัน กราฟรายวันจะเห็นวันที่ตกและความสม่ำเสมอของแต่ละโรงโม่"
    >
      <ChartCard
        title={note?.title ?? `ตันผลิตรายวัน: ${mill.name}`}
        warnings={[
          noScale > 0 &&
            `${noScale} จาก ${mill.points.length} วันผลิตไม่มีข้อมูลตาชั่ง (แท่งว่าง) จำนวนวันที่ถึงเป้าคิดเฉพาะวันที่มีตาชั่ง`,
          scaled.length > 0 && withGoal === 0 && 'ยังไม่ได้ตั้งเป้ารายวันใน webweight จึงเทียบกับเป้าไม่ได้',
        ]}
        unit="ตัน"
        aside={note && <DecisionAside note={note} />}
        description={`${note ? 'แท่งสีส้ม = ต่ำกว่าเป้า · ' : ''}เส้นประ = เป้ารายวัน · เส้นแนวนอน = ค่าเฉลี่ย${noScale ? ` · ${noScale} วันไม่มีน้ำหนักตาชั่ง (ช่องว่าง)` : ''}`}
        empty={scaled.length === 0}
        rows={[['วันที่', 'ตันผลิต', 'เป้า'], ...mill.points.map((p) => [p.date, p.tons, p.goal])]}
        actions={
          <select
            value={mill.site_id}
            onChange={(e) => setPicked(e.target.value)}
            aria-label="เลือกโรงโม่"
            className="h-8 max-w-48 rounded-md border bg-background px-2 text-sm"
          >
            {mills.map((m) => (
              <option key={m.site_id} value={m.site_id}>
                {m.name}
              </option>
            ))}
          </select>
        }
      >
        <Chart
          type="line"
          height={320}
          series={series}
          options={baseOptions({
            colors: [
              ({ dataPointIndex }: { dataPointIndex: number }) => (below[dataPointIndex] ? COLOR.highlight : PALETTE[0]),
              PALETTE[6],
            ],
            labels,
            stroke: { width: [0, 2], curve: 'stepline', dashArray: [0, 5] },
            markers: { size: 0 },
            plotOptions: { bar: { columnWidth: '80%' } },
            dataLabels: { enabled: false },
            xaxis: {
              type: 'category',
              tickAmount: 10,
              labels: { rotate: 0, hideOverlappingLabels: true, formatter: (v) => (v ? thDay(String(v)) : '') },
              tooltip: { enabled: false },
            },
            yaxis: { min: 0, labels: { formatter: (v) => tons(v) } },
            tooltip: {
              shared: true,
              x: { formatter: (_v, o) => thDay(labels[o?.dataPointIndex ?? 0]) },
              y: { formatter: (v) => (v == null ? 'ไม่มีตาชั่ง' : `${num(v, 0)} ตัน`) },
            },
            legend: { position: 'top', horizontalAlign: 'left' },
            annotations: mean
              ? {
                  yaxis: [
                    {
                      y: mean,
                      borderColor: PALETTE[2],
                      strokeDashArray: 0,
                      label: {
                        text: `เฉลี่ย ${num(mean, 0)}`,
                        style: { background: 'transparent', color: PALETTE[2] },
                      },
                    },
                  ],
                }
              : undefined,
          })}
        />
      </ChartCard>
      <dl className="grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
        <Stat label="วันที่ถึงเป้า" value={withGoal ? `${hit} / ${withGoal} วัน` : '-'}
          note={withGoal ? `${num((hit / withGoal) * 100, 0)}% ของวันที่มีเป้าและตาชั่ง` : undefined} />
        <Stat label="เฉลี่ยต่อวัน" value={`${num(mean, 0)} ตัน`} note={`${values.length} วันที่มีตาชั่ง`} />
        <Stat label="ความผันผวน (CV)" value={mean ? `${num((sd / mean) * 100, 0)}%` : '-'}
          note="ส่วนเบี่ยงเบน ÷ ค่าเฉลี่ย · ยิ่งต่ำยิ่งสม่ำเสมอ" />
        <Stat label="วันที่ต่ำสุด" value={low ? `${num(low.tons!, 0)} ตัน` : '-'}
          note={low ? thDay(low.date) : undefined} />
      </dl>
    </Section>
  )
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-lg border bg-card p-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-heading text-xl font-semibold tabular-nums">{value}</dd>
      {note && <p className="text-xs text-muted-foreground">{note}</p>}
    </div>
  )
}
