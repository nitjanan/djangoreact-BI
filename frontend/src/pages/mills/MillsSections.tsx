import type { ApexOptions } from 'apexcharts'
import { CircleAlert } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import Chart from 'react-apexcharts'

import type { Schemas } from '@/api/client'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { seriesRows } from '@/lib/export-excel'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { COLOR, FOCUS, PALETTE, baseOptions, comboOptions, kilo } from '@/pages/dashboard/chart-theme'

import { DecisionSummary } from '@/pages/dashboard/DecisionSummary'
import { FoldedSections, Section } from '@/pages/dashboard/Section'
import { ViewToggle } from '@/pages/dashboard/ViewToggle'

import { BAD_TEXT, HIGH_P, pct, pct1, tone, tons } from './mills-format'
import { causeNote, costNote, millsSummary } from './mills-summary'
import { DecisionAside } from '@/pages/dashboard/DecisionAside'
import { Machines, Quality, Timeline } from './MillsDetail'
import { Bottlenecks, Stops } from './MillsInsights'
import { Freshness } from './MillsFreshness'
import { DailyProduction, OeeWaterfall } from './MillsCharts'
import { OeeGoal } from './MillsOee'
import { ReliabilityTrend, WeeklyHeatmap } from './MillsTrends'

type Mills = Schemas['Mills']
type Mill = Schemas['Mill']

/** การ์ดในหน้าโรงโม่ไม่มีรถให้กดเลือก */


/**
 * หน้าโรงโม่ = เรื่องการผลิต (webweight): ตัน, OEE/เป้า, เวลาเสีย/ตันที่หาย, คอขวด, ความถูกต้องของข้อมูลผลิต
 * มีค่าซ่อมแค่ในรูปบาท/ตัน (ตัวเชื่อมสองเรื่อง) ส่วนงานซ่อมเต็มอยู่แท็บเครื่องจักรโรงโม่ (repairLink)
 */
export function MillsContent({ data, repairLink }: { data: Mills; repairLink?: ReactNode }) {
  if (data.mills.length === 0) {
    return (
      <Alert>
        <AlertDescription>
          ไม่มีข้อมูลผลิตจาก webweight ของบริษัทนี้ในปีที่เลือก
        </AlertDescription>
      </Alert>
    )
  }
  return (
    <>
      <Freshness data={data.freshness} />
      {repairLink}
      <Section
        title="สรุปและข้อสังเกต"
        description="คำนวณจากข้อมูลผลิต webweight ในช่วงที่เลือก · สรุปประเด็นใหญ่ก่อน แล้วตามด้วยเรื่องที่ต้องตัดสินใจ"
      >
        <DecisionSummary data={millsSummary(data)} />
      </Section>
      <Overview data={data} />
      <OeeGoal data={data} />
      <DailyProduction data={data} />
      <OeeWaterfall data={data} />
      <Losses data={data} />
      <Bottlenecks data={data} />
      <Trend data={data} />
      {/* ส่วนรอง: พับไว้ กดหัวข้อเพื่อเปิด */}
      <Section title="รายละเอียดเพิ่มเติม">
        <FoldedSections>
          <Stops data={data} />
          <WeeklyHeatmap data={data} />
          <ReliabilityTrend data={data} />
          <Machines data={data} />
          <Timeline data={data} />
          <Quality data={data} topic="production" />
        </FoldedSections>
      </Section>
      {/* หมายเหตุข้อมูล (จับคู่โรง/ตาชั่งไม่ครบ): ไว้ล่างสุด ไม่บังเนื้อหาหลัก */}
      <Notices data={data} />
    </>
  )
}

export function Notices({ data }: { data: Mills }) {
  const incomplete = data.mills.filter((m) => m.days > 0 && !m.scale_ok)
  const shared = data.mills.filter((m) => m.shared_with.length > 0)
  const items = [
    data.totals.unmapped_mills > 0 &&
      `${data.totals.unmapped_mills} โรงยังไม่จับคู่โรงโม่ — แสดงข้อมูลผลิตจาก webweight ครบ แต่ยังไม่มีค่าซ่อมและบาท/ตัน · จับคู่ได้ที่ Admin › โรงโม่ webweight`,
    incomplete.length > 0 &&
      `ตาชั่งไม่ครบ ${num(data.min_scale_coverage * 100, 0)}% ของวันผลิต: ${incomplete.map((m) => m.name).join(', ')} — ไม่คิดบาท/ตัน และ ตัน/ชม. ให้`,
    shared.length > 0 &&
      `รถคันเดียวกันจับคู่หลายโรงโม่ ค่าซ่อมจึงนับซ้ำ: ${shared.map((m) => m.name).join(', ')}`,
  ].filter(Boolean) as string[]
  if (items.length === 0) return null
  return (
    <Alert>
      <CircleAlert />
      <AlertDescription>
        <ul className="list-disc space-y-1 pl-4">
          {items.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  )
}

// --------------------------------------------------------- 1) ภาพรวม

/**
 * ภาพรวมรายโรงโม่: ตารางแถวละโรง (แทนการ์ด) รวมคอลัมน์ OEE/เป้า ไว้ที่นี่ที่เดียว
 * เรียงตามลำดับจาก backend (บาท/ตันมากไปน้อย)
 */
export function Overview({ data }: { data: Mills }) {
  const highP = data.mills.filter((m) => m.days > 0 && m.performance != null && m.performance > HIGH_P)
  const maxPerTon = Math.max(...data.mills.map((m) => m.baht_per_ton ?? 0), 0)
  return (
    <Section
      title="ภาพรวมรายโรงโม่"
      description="รายชื่อโรงโม่ตาม webweight · line 1 เท่านั้น · ตัน = น้ำหนักตาชั่งโรงโม่ · ค่าซ่อม = รถที่จับคู่ในบริษัทของโรงโม่ (โรงที่ยังไม่จับคู่ไม่มีค่าซ่อม) · เรียงบาท/ตันมากไปน้อย"
    >
      {/* ตารางหลักของหน้า: หัวตารางสีเดียวกับแถบหัวหน้า ตัวเลขหลัก (บาท/ตัน OEE) ตัวใหญ่ */}
      <div className="overflow-x-auto rounded-xl border-2 border-hero/30 bg-card shadow-sm">
        <table className="w-full min-w-[900px] text-sm">
          <thead className="bg-hero/15 text-left text-hero dark:bg-hero/40 dark:text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">โรงโม่</th>
              <th className="bg-signal/20 px-3 py-3 text-right font-semibold text-[#a83a1c] dark:bg-signal/40 dark:text-white">บาท/ตัน</th>
              <th className="px-3 py-3 text-right font-semibold">ตันผลิต</th>
              <th className="px-3 py-3 text-right font-semibold" title="OEE = %A × %P">OEE</th>
              <th className="px-3 py-3 text-right font-semibold" title="ตันจริง ÷ เป้า เฉพาะวันที่มีตาชั่ง">ตามเป้า</th>
              <th className="px-3 py-3 text-right font-semibold">ตัน/ชม. จริง / เป้า</th>
              <th className="px-3 py-3 text-right font-semibold" title="ชั่วโมงเดินเครื่อง ÷ ชั่วโมงตามแผน">เดินเครื่อง</th>
              <th className="px-4 py-3 text-right font-semibold" title="สัดส่วนวันผลิตที่มีน้ำหนักจากตาชั่ง">ตาชั่ง</th>
            </tr>
          </thead>
          <tbody>
            {data.mills.map((m) => (
              <MillRow key={m.site_id} m={m} maxPerTon={maxPerTon} />
            ))}
          </tbody>
        </table>
      </div>
      {highP.length > 0 && (
        <p className="text-sm text-muted-foreground">
          * %P เกิน {num(HIGH_P * 100, 0)}%: {highP.map((m) => m.name).join(', ')} ทำได้เร็วกว่ากำลังการผลิตเป้ามาก
          ควรทบทวน target ใน webweight (ข้อมูลต้นทาง › ปลายทาง) ไม่งั้น OEE จะสูงเกินจริง
        </p>
      )}
    </Section>
  )
}

const sub = 'block text-xs font-normal text-muted-foreground'

function MillRow({ m, maxPerTon }: { m: Mill; maxPerTon: number }) {
  const idle = m.days === 0
  const gap = m.scale_ok ? m.tons - m.goal_scale_days : null
  const highP = m.performance != null && m.performance > HIGH_P
  const dash = <span className="text-muted-foreground">-</span>
  return (
    <tr className={cn('border-t align-top transition-colors hover:bg-muted/40', idle && 'opacity-70')}>
      <td className="px-4 py-3">
        <span className="text-base font-semibold">{m.name}</span>
        <span className={sub}>
          {m.branch_company_name || m.company_code} ·{' '}
          {m.mapped ? (
            [m.car_code, m.car_name].filter(Boolean).join(' - ')
          ) : (
            <span className={BAD_TEXT}>ยังไม่จับคู่โรงโม่</span>
          )}
          {!idle && ` · ผลิต ${m.run_days} วัน`}
        </span>
      </td>
      {idle ? (
        <td colSpan={7} className="px-3 py-3 text-muted-foreground">
          ไม่มีข้อมูลผลิตในช่วงนี้ · ค่าซ่อม {num(m.repair, 0)} บาท
        </td>
      ) : (
        <>
          <td
            className="bg-signal/5 px-3 py-3 text-right tabular-nums"
            title={m.mapped ? `ค่าซ่อม ${num(m.repair, 0)} บาท ÷ ${num(m.tons, 0)} ตัน` : 'จับคู่รถใน Admin เพื่อดูค่าซ่อม'}
          >
            {m.baht_per_ton == null ? (
              <span className="text-xs text-muted-foreground">{m.mapped ? 'ตาชั่งไม่ครบ' : 'ไม่มีค่าซ่อม'}</span>
            ) : (
              <>
                <span className="font-heading text-xl font-semibold">{num(m.baht_per_ton, 2)}</span>
                {/* แถบเทียบกับโรงที่บาท/ตันสูงสุด */}
                <span className="mt-1 ml-auto block h-1 w-20 overflow-hidden rounded-full bg-muted" aria-hidden>
                  <span
                    className="ml-auto block h-full rounded-full bg-signal"
                    style={{ width: `${maxPerTon ? (m.baht_per_ton / maxPerTon) * 100 : 0}%` }}
                  />
                </span>
              </>
            )}
            {m.mapped && <span className={sub}>ซ่อม {num(m.repair / 1e6, 2)} ล้าน</span>}
          </td>
          <td className="px-3 py-3 text-right text-base tabular-nums">{tons(m.tons)}</td>
          <td className="px-3 py-3 text-right tabular-nums">
            <span className={cn('font-heading text-xl font-semibold', tone(m.oee))}>{pct1(m.oee)}</span>
            <span className={sub} title={highP ? 'เร็วกว่าเป้าเกิน 10%: กำลังการผลิตเป้าอาจตั้งต่ำไป' : undefined}>
              A {pct1(m.availability)} · P {pct1(m.performance)}
              {highP && ' *'}
            </span>
          </td>
          <td className="px-3 py-3 text-right tabular-nums">
            {m.scale_ok ? (
              <>
                <span className={cn('text-base font-semibold', tone(m.goal_attainment))}>{pct(m.goal_attainment)}</span>
                {gap != null && (
                  <span className={cn(sub, gap < 0 && BAD_TEXT)}>
                    {gap > 0 ? 'เกิน ' : 'ขาด '}
                    {tons(Math.abs(gap))} ตัน
                  </span>
                )}
              </>
            ) : (
              dash
            )}
          </td>
          <td className="px-3 py-3 text-right tabular-nums">
            {m.tons_per_hour == null ? '-' : num(m.tons_per_hour, 0)} / {num(m.target, 0)}
          </td>
          <td className="px-3 py-3 text-right tabular-nums">
            {pct(m.utilization)}
            <span className={sub}>
              {num(m.run_hours, 0)} / {num(m.plan_hours, 0)} ชม.
            </span>
          </td>
          <td className="px-4 py-3 text-right">
            <span
              className={cn(
                'rounded-md px-2 py-0.5 text-xs font-medium tabular-nums',
                m.scale_ok ? 'bg-emerald-100 text-emerald-800' : 'bg-[#ffe6dd] text-[#a83a1c]',
              )}
            >
              {pct(m.scale_coverage)}
            </span>
          </td>
        </>
      )}
    </tr>
  )
}

// --------------------------------------------------------- 2) แนวโน้ม

export function Trend({ data }: { data: Mills }) {
  const active = data.mills.filter((m) => m.days > 0)
  const [picked, setPicked] = useState<string | null>(null)
  // มีโรงบาท/ตันสูงผิดปกติ = เปิดมุมมองเทียบทุกโรงก่อน
  const cost = costNote(data)
  const [view, setView] = useState<'mill' | 'perTon'>(cost ? 'perTon' : 'mill')
  const siteId = picked && active.some((m) => m.site_id === picked) ? picked : active[0]?.site_id
  if (!siteId) return null

  const mill = active.find((m) => m.site_id === siteId)!
  const points = data.monthly.find((m) => m.site_id === siteId)?.points ?? []
  const labels = data.months
  const combo = [
    { name: 'ค่าซ่อม (บาท)', type: 'column', data: points.map((p) => p.repair) },
    { name: 'ตันผลิต', type: 'line', data: points.map((p) => p.tons) },
  ]
  const toggle = (
    <ViewToggle
      label="แนวโน้มแสดง"
      views={[
        { key: 'mill', label: 'รายโรง' },
        { key: 'perTon', label: 'บาท/ตัน ทุกโรง' },
      ]}
      value={view}
      onChange={setView}
    />
  )
  const perTon = active.map((m) => ({
    name: m.name,
    data: (data.monthly.find((x) => x.site_id === m.site_id)?.points ?? []).map((p) => p.baht_per_ton),
  }))
  // ใส่สีเฉพาะโรงที่สูงผิดปกติ โรงอื่นเป็นสีเทา
  const focusAt = (id: string) => cost?.focus.indexOf(id) ?? -1
  const perTonColors = cost
    ? active.map((m) => (focusAt(m.site_id) >= 0 ? FOCUS[focusAt(m.site_id) % FOCUS.length] : COLOR.muted))
    : PALETTE
  const perTonWidths = active.map((m) => (cost && focusAt(m.site_id) < 0 ? 2 : 3))

  return (
    <Section
      title="แนวโน้มรายเดือน"
      description={`ไม่คิดบาท/ตันของเดือนที่ผลิตไม่ถึง ${data.min_month_days} วัน หรือตาชั่งไม่ครบ ${num(data.min_scale_coverage * 100, 0)}% ของวันผลิต (เส้นขาด)`}
    >
      {view === 'mill' ? (
        <ChartCard
          title={`ค่าซ่อมและตันผลิต: ${mill.name}`}
          unit="บาท, ตัน"
          rows={seriesRows(labels, combo)}
          actions={
            <div className="flex flex-wrap gap-2">
            {toggle}
            <select
              value={siteId}
              onChange={(e) => setPicked(e.target.value)}
              aria-label="เลือกโรงโม่"
              className="h-8 rounded-md border bg-background px-2 text-sm"
            >
              {active.map((m) => (
                <option key={m.site_id} value={m.site_id}>
                  {m.name}
                </option>
              ))}
            </select>
            </div>
          }
        >
          <Chart
            key="mill"
            type="line"
            height={300}
            series={combo}
            options={comboOptions({
              labels,
              colors: [COLOR.repair, COLOR.line],
              leftTitle: 'บาท',
              rightTitle: 'ตัน',
              leftFormat: kilo,
              rightFormat: tons,
            })}
          />
        </ChartCard>
      ) : (
        <ChartCard
          title={cost?.title ?? 'บาท/ตัน เทียบกันทุกโรงโม่'}
          unit="บาท/ตัน"
          description={
            cost
              ? `บาท/ตัน เทียบกันทุกโรงโม่ · สีเทา = โรงอื่น · เส้นประ = ค่ากลาง ${num(cost.median, 2)} บาท`
              : undefined
          }
          actions={toggle}
          empty={perTon.every((s) => s.data.every((v) => v == null))}
          rows={seriesRows(labels, perTon)}
          aside={cost && <DecisionAside note={cost} />}
        >
          <Chart
            key="perTon"
            type="line"
            height={300}
            series={perTon}
            options={baseOptions({
              colors: perTonColors,
              stroke: { width: perTonWidths, curve: 'straight' },
              annotations: cost
                ? {
                    yaxis: [
                      {
                        y: cost.median,
                        borderColor: PALETTE[6],
                        strokeDashArray: 4,
                        label: { text: `ค่ากลาง ${num(cost.median, 2)}`, style: { background: 'transparent', color: PALETTE[6] } },
                      },
                    ],
                  }
                : undefined,
              xaxis: { categories: labels },
              yaxis: { tickAmount: 5, forceNiceScale: true, labels: { formatter: (v) => num(v, 1) } },
              tooltip: { shared: true, y: { formatter: (v) => (v == null ? 'ไม่คิด' : `${num(v, 2)} บาท`) } },
              legend: { position: 'top', horizontalAlign: 'left' },
            })}
          />
        </ChartCard>
      )}
    </Section>
  )
}

// --------------------------------------------------------- 3) เวลาที่เสีย

/** เส้นแบ่ง Pareto: สาเหตุไม่กี่ตัวที่รวมกันถึง 80% */
const PARETO_CUT = 80

/** แกนขวา (% สะสม) ของ Pareto ตายตัว 0–100% */
function paretoOptions(options: ApexOptions): ApexOptions {
  const axes = Array.isArray(options.yaxis) ? options.yaxis : []
  return { ...options, yaxis: axes.map((y, i) => (i === 1 ? { ...y, min: 0, max: 100, tickAmount: 5 } : y)) }
}

export function Losses({ data }: { data: Mills }) {
  const { causes } = data.losses
  const cause = causeNote(data)
  const names = Object.fromEntries(data.mills.map((m) => [m.site_id, m.name]))

  // Pareto: สาเหตุอันดับต้น + "อื่นๆ" ที่เหลือ ให้เส้นสะสมไปถึง 100%
  const total = data.losses.total_lost_tons
  const shown = causes.reduce((a, c) => a + c.lost_tons, 0)
  const rest = total - shown
  const restCount = data.losses.cause_count - causes.length
  const bars = [
    ...causes.map((c) => ({ label: c.cause, tons: c.lost_tons })),
    ...(restCount > 0 && rest > 0 ? [{ label: `อื่นๆ (${restCount} สาเหตุ)`, tons: rest }] : []),
  ]
  let running = 0
  const cumulative = bars.map((b) => {
    running += b.tons
    return total ? (running / total) * 100 : 0
  })
  // สาเหตุสำคัญไม่กี่ตัวที่รวมกันถึง 80% (ไม่นับ "อื่นๆ")
  const vital = cumulative.findIndex((v, i) => v >= PARETO_CUT && i < causes.length) + 1
  const causeLabels = bars.map((b) => b.label)
  const pareto = [
    { name: 'ตันที่หายไป', type: 'column', data: bars.map((b) => b.tons) },
    { name: 'สะสม (%)', type: 'line', data: cumulative },
  ]

  return (
    <Section
      title="เวลาที่เสีย → ตันที่หายไป"
      description="ตันที่หายไป = ชม.ที่เสีย × กำลังการผลิต (ตัน/ชม.) ของโรงโม่นั้น · ประมาณการ ไม่ใช่ยอดชั่งจริง"
    >
        <ChartCard
          title={cause?.title ?? 'สาเหตุที่ทำให้เสียตันมากที่สุด (Pareto)'}
          unit="ตัน, % สะสม"
          aside={cause && <DecisionAside note={cause} />}
          description={
            (cause ? 'Pareto สาเหตุที่ทำให้เสียตัน · ' : '') +
            (vital > 0
              ? `${vital} สาเหตุแรก จาก ${data.losses.cause_count} รวมเป็น ${num(cumulative[vital - 1], 0)}% ของตันที่หายไป — แก้กลุ่มนี้ก่อน · เส้นประ = 80%`
              : `${causes.length} สาเหตุแรกรวม ${num(cumulative[causes.length - 1] ?? 0, 0)}% ของตันที่หายไป ยังไม่ถึง 80% (สาเหตุกระจาย) · เส้นประ = 80%`)
          }
          empty={causes.length === 0}
          rows={[
            ['สาเหตุ', 'หมวด', 'ชั่วโมง', 'ครั้ง', 'ตันที่หายไป', 'โรงโม่'],
            ...causes.map((c) => [
              c.cause, c.group, Math.round(c.hours * 10) / 10, c.count, Math.round(c.lost_tons),
              c.sites.map((s) => names[s] ?? s).join(', '),
            ]),
          ]}  // prettier-ignore
        >
          <Chart
            type="line"
            height={340}
            series={pareto}
            options={paretoOptions({
              ...comboOptions({
                labels: causeLabels,
                colors: [COLOR.failure, PALETTE[2]],
                leftTitle: 'ตัน',
                rightTitle: '% สะสม',
                leftFormat: tons,
                rightFormat: (v) => `${num(v, 0)}%`,
              }),
              // แท่งอันดับ 1 สีเน้น ที่เหลือสีเทา (เส้นสะสมคงสีเดิม)
              colors: [
                ({ dataPointIndex }: { dataPointIndex: number }) =>
                  cause && dataPointIndex === 0 ? COLOR.highlight : cause ? COLOR.muted : COLOR.failure,
                PALETTE[2],
              ],
              xaxis: { labels: { rotate: -40, trim: true, maxHeight: 110 } },
              annotations: {
                yaxis: [
                  {
                    y: PARETO_CUT,
                    yAxisIndex: 1,
                    borderColor: PALETTE[2],
                    strokeDashArray: 4,
                    label: { text: '80%', style: { background: 'transparent', color: PALETTE[2] } },
                  },
                ],
              },
            })}
          />
        </ChartCard>
      <CauseTable causes={causes} names={names} />
    </Section>
  )
}

function CauseTable({
  causes,
  names,
}: {
  causes: Schemas['MillLossCause'][]
  names: Record<string, string>
}) {
  if (causes.length === 0) return null
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full min-w-[760px] text-sm">
        <thead className="bg-hero/15 text-left text-hero dark:bg-hero/40 dark:text-white">
          <tr>
            <th className="px-4 py-3 font-semibold">สาเหตุ</th>
            <th className="px-4 py-3 font-semibold">หมวด</th>
            <th className="px-4 py-3 text-right font-semibold">ชั่วโมง</th>
            <th className="px-4 py-3 text-right font-semibold">ครั้ง</th>
            <th className="px-4 py-3 text-right font-semibold whitespace-nowrap">ตันที่หายไป</th>
            <th className="px-4 py-3 font-semibold">โรงโม่ที่เกิด</th>
          </tr>
        </thead>
        <tbody>
          {causes.map((c) => (
            <tr key={`${c.group}:${c.cause}`} className="border-t align-top">
              <td className="px-4 py-3 font-medium">{c.cause}</td>
              <td className="px-4 py-3 text-muted-foreground">{c.group}</td>
              <td className="px-4 py-3 text-right tabular-nums">{num(c.hours, 1)}</td>
              <td className="px-4 py-3 text-right tabular-nums">{num(c.count, 0)}</td>
              <td className="px-4 py-3 text-right font-semibold tabular-nums">{num(c.lost_tons, 0)}</td>
              <td className="px-4 py-3">
                <SiteChips sites={c.sites.map((id) => names[id] ?? id)} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** โรงที่ให้เห็นก่อน ที่เหลือกด "+N โรง" เพื่อเปิด */
const CHIP_LIMIT = 4

/** รายชื่อโรงโม่เป็นป้ายแยกทีละโรง (อ่านง่ายกว่าข้อความคั่นจุลภาคยาวๆ) */
function SiteChips({ sites }: { sites: string[] }) {
  const [all, setAll] = useState(false)
  const shown = all ? sites : sites.slice(0, CHIP_LIMIT)
  const more = sites.length - CHIP_LIMIT
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="mr-1 text-xs font-medium tabular-nums text-muted-foreground">{sites.length} โรง</span>
      {shown.map((n) => (
        <span key={n} className="rounded-md bg-muted px-2 py-0.5 text-xs whitespace-nowrap">
          {n}
        </span>
      ))}
      {more > 0 && (
        <button
          type="button"
          onClick={() => setAll((v) => !v)}
          aria-expanded={all}
          className="rounded-md px-1.5 py-0.5 text-xs font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring"
        >
          {all ? 'ย่อ' : `+${more} โรง`}
        </button>
      )}
    </div>
  )
}

