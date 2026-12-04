import { useState } from 'react'
import Chart from 'react-apexcharts'

import type { Schemas } from '@/api/client'
import { seriesRows } from '@/lib/export-excel'
import { num } from '@/lib/format'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { COLOR, FOCUS, PALETTE, baseOptions } from '@/pages/dashboard/chart-theme'
import { Kpi, KpiStrip } from '@/pages/dashboard/Kpi'
import { Section } from '@/pages/dashboard/Section'
import { ViewToggle } from '@/pages/dashboard/ViewToggle'

import { DecisionAside } from '@/pages/dashboard/DecisionAside'
import { GOOD, pct1, tons } from './mills-format'
import { goalNote, oeeNote, type Note } from './mills-summary'

type Mills = Schemas['Mills']

/**
 * ประสิทธิภาพการผลิต (OEE) และเป้า: สูตรเดียวกับหน้า "Performance การผลิต" ของ webweight
 * แต่เทียบทุกโรงโม่ในที่เดียว ดูแนวโน้มรายเดือนได้ และเทียบเป้ากับวันที่ผลิตจริง (ไม่ใช่เป้าทั้งเดือน)
 */
export function OeeGoal({ data }: { data: Mills }) {
  const [view, setView] = useState<'oee' | 'goal'>('oee')
  const active = data.mills.filter((m) => m.days > 0)
  if (active.length === 0) return null
  const t = data.totals
  const ok = active.filter((m) => m.scale_ok)
  const tonsOk = ok.reduce((a, m) => a + m.tons, 0)
  const goalOk = ok.reduce((a, m) => a + m.goal_scale_days, 0)

  const labels = data.months
  const series = (field: 'oee' | 'goal_attainment') =>
    active.map((m) => ({
      name: m.name,
      data: (data.monthly.find((x) => x.site_id === m.site_id)?.points ?? []).map((p) => {
        const v = p[field]
        return v == null ? null : Math.round(v * 1000) / 10
      }),
    }))
  const oeeSeries = series('oee')
  const goalSeries = series('goal_attainment')
  // แกน y: 0 ถึงค่าสูงสุด (หรือเส้นอ้างอิง) ปัดขึ้นทีละ 20%
  const yMax = (list: { data: (number | null)[] }[], ref: number) =>
    Math.ceil(Math.max(ref, ...list.flatMap((x) => x.data.filter((v): v is number => v != null))) / 20) * 20
  // ใส่สีเฉพาะโรงที่เป็นประเด็นของกราฟ โรงอื่นเป็นสีเทา
  const oee = oeeNote(data)
  const goal = goalNote(data)
  const colorsFor = (note: Note | null) =>
    note
      ? active.map((m) => {
          const i = note.focus.indexOf(m.site_id)
          return i >= 0 ? FOCUS[i % FOCUS.length] : COLOR.muted
        })
      : PALETTE
  const widthsFor = (note: Note | null) => active.map((m) => (note && !note.focus.includes(m.site_id) ? 2 : 3))
  const lineOptions = (list: { data: (number | null)[] }[], ref: number, refLabel: string, note: Note | null) =>
    baseOptions({
      colors: colorsFor(note),
      stroke: { width: widthsFor(note), curve: 'straight' },
      markers: { size: 3 },
      xaxis: { categories: labels },
      yaxis: { min: 0, max: yMax(list, ref), tickAmount: 5, labels: { formatter: (v) => `${num(v, 0)}%` } },
      tooltip: { shared: true, y: { formatter: (v) => (v == null ? 'คิดไม่ได้' : `${num(v, 1)}%`) } },
      legend: { position: 'top', horizontalAlign: 'left' },
      annotations: {
        yaxis: [
          {
            y: ref,
            borderColor: PALETTE[6],
            strokeDashArray: 4,
            label: { text: refLabel, style: { background: 'transparent', color: PALETTE[6] } },
          },
        ],
      },
    })

  const toggle = (
    <ViewToggle
      label="กราฟรายเดือนแสดง"
      views={[
        { key: 'oee', label: 'OEE' },
        { key: 'goal', label: 'ผลิตได้ตามเป้า' },
      ]}
      value={view}
      onChange={setView}
    />
  )

  const gapText =
    goalOk > tonsOk ? `ขาด ${tons(goalOk - tonsOk)} ตัน` : `เกิน ${tons(tonsOk - goalOk)} ตัน`

  return (
    <Section
      title="ประสิทธิภาพการผลิต (OEE) และเป้า"
      description="สูตรเดียวกับหน้า Performance การผลิตของ webweight · %A = เวลาโม่หินจริง ÷ (เวลาทำงาน − Uncontrol) · %P = ตัน/ชม.จริง ÷ กำลังการผลิตเป้า · OEE = A × P · ตามช่วงเดือนที่เลือก"
    >
      <KpiStrip>
        <Kpi headline label="OEE รวม" value={pct1(t.oee)}
          meter={t.oee == null ? null : Math.min(t.oee, 1) * 100}
          note={`ระดับที่ดี ${num(GOOD * 100, 0)}% ขึ้นไป`} />
        <Kpi label="%A ความพร้อมเดินเครื่อง" value={pct1(t.availability)}
          note="ส่วนที่หายคือเวลาหยุดทุกสาเหตุ (ไม่รวม Uncontrol)" />
        <Kpi label="%P ความเร็วเทียบเป้า" value={pct1(t.performance)}
          note={`เฉพาะ ${ok.length} โรงที่ตาชั่งครบ`} />
        <Kpi label="ผลิตได้ตามเป้า" value={pct1(t.goal_attainment)}
          note={`${tons(tonsOk)} / ${tons(goalOk)} ตัน · ${gapText}`} />
      </KpiStrip>

      {/* OEE กับ %ตามเป้า รายเดือน: แกนเดียวกัน (%) สลับในกราฟเดียว */}
      {view === 'oee' ? (
        <ChartCard
          title={oee?.title ?? 'OEE รายเดือน'}
          warnKey="oee"
          unit="%"
          actions={toggle}
          description={`${oee ? 'OEE รายเดือน · สีเทา = โรงอื่น · ' : ''}เส้นขาด = เดือนที่ตาชั่งไม่ครบ คิด %P ไม่ได้`}
          aside={oee && <DecisionAside note={oee} />}
          empty={oeeSeries.every((s) => s.data.every((v) => v == null))}
          rows={seriesRows(labels, oeeSeries)}
        >
          <Chart key="oee" type="line" height={300} series={oeeSeries}
            options={lineOptions(oeeSeries, GOOD * 100, `${num(GOOD * 100, 0)}%`, oee)} />
        </ChartCard>
      ) : (
        <ChartCard
          title={goal?.title ?? 'ผลิตได้ตามเป้า รายเดือน'}
          warnKey="goal"
          unit="%"
          actions={toggle}
          description={`${goal ? 'ผลิตได้ตามเป้า รายเดือน · สีเทา = โรงอื่น · ' : ''}ตันจริง ÷ เป้ารายวันของวันที่ผลิตและมีตาชั่ง`}
          aside={goal && <DecisionAside note={goal} />}
          empty={goalSeries.every((s) => s.data.every((v) => v == null))}
          rows={seriesRows(labels, goalSeries)}
        >
          <Chart key="goal" type="line" height={300} series={goalSeries} options={lineOptions(goalSeries, 100, 'เป้า', goal)} />
        </ChartCard>
      )}
    </Section>
  )
}
