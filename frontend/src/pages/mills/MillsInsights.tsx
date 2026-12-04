import { ChevronDown } from 'lucide-react'
import Chart from 'react-apexcharts'
import { Fragment, useState, type ReactNode } from 'react'

import type { Schemas } from '@/api/client'
import { seriesRows } from '@/lib/export-excel'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { CATEGORY_COLORS, PALETTE, baseOptions } from '@/pages/dashboard/chart-theme'
import { Kpi, KpiStrip } from '@/pages/dashboard/Kpi'
import { Section } from '@/pages/dashboard/Section'

import { pct, tons } from './mills-format'

type Mills = Schemas['Mills']
type SelectCar = (carId: number, branchCompanyId: string) => void

const MONTHS = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.']
// สีตามความหมาย: ตามแผน = เขียว, เสีย = ปะการัง, รอ = เหลือง, กระบวนการ = ม่วงฟ้า, อื่นๆ = เทา
const STOP_COLORS: Record<string, string> = {
  planned: PALETTE[7], breakdown: PALETTE[1], waiting: PALETTE[3], process: PALETTE[4], other: PALETTE[6],
}  // prettier-ignore
const TICKET_COLORS = [PALETTE[7], PALETTE[1], PALETTE[2], PALETTE[4], PALETTE[6]]
const monthLabel = (m: number) => MONTHS[m - 1] ?? String(m)
const million = (v: number) => num(v / 1e6, 2)

function Table({ head, children, minWidth = 640 }: { head: (string | [string, 'right'])[]; children: ReactNode; minWidth?: number }) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full text-sm" style={{ minWidth }}>
        <thead className="bg-muted/60 text-left text-muted-foreground">
          <tr>
            {head.map((h) => {
              const [label, align] = Array.isArray(h) ? h : [h]
              return (
                <th key={label} className={cn('px-4 py-2 font-medium', align === 'right' && 'text-right')}>
                  {label}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

// --------------------------------------------------- 1) อะไหล่สึกหรอต่อตัน

export function WearParts({ data }: { data: Mills }) {
  const w = data.wear_parts
  if (w.total === 0) return null
  const wearIdx = w.wear_groups.map((g) => w.groups.indexOf(g))
  const ok = w.mills.filter((m) => m.scale_ok && m.tons > 0)
  const okTons = ok.reduce((a, m) => a + m.tons, 0)
  const okWear = ok.reduce((a, m) => a + m.wear_total, 0)
  const top = w.wear_groups
    .map((g, i) => ({ g, v: w.amounts[wearIdx[i]] }))
    .sort((a, b) => b.v - a.v)[0]

  const millLabels = ok.map((m) => m.name)
  const perTon = w.wear_groups.map((g, i) => ({ name: g, data: ok.map((m) => m.per_ton[i] ?? 0) }))
  const monthLabels = w.by_month.map((m) => monthLabel(m.month))
  const monthly = w.wear_groups.map((g, i) => ({ name: g, data: w.by_month.map((m) => m.amounts[wearIdx[i]]) }))
  const noScale = w.mills.filter((m) => !m.scale_ok && m.wear_total > 0)

  return (
    <Section
      title="อะไหล่สึกหรอต่อตัน"
      description="จากใบจ่ายสินค้าภายใน-อะไหล่ทุกใบของแผนก (ไม่รวมน้ำมัน) · แยกกลุ่มจากชื่ออะไหล่ · ตามช่วงเดือนที่เลือก"
    >
      <KpiStrip>
        <Kpi headline label="อะไหล่สึกหรอต่อตัน" value={num(okTons ? okWear / okTons : null, 2)} unit="บาท/ตัน"
          note={`${ok.length} โรงโม่ที่ตาชั่งครบ · ${tons(okTons)} ตัน`} />
        <Kpi label="อะไหล่สึกหรอทั้งแผนก" value={million(w.wear_total)} unit="ล้านบาท"
          note={`${pct(w.total ? w.wear_total / w.total : null)} ของยอดใบเบิกทั้งแผนก ${million(w.total)} ล้าน`} />
        <Kpi label="กลุ่มที่จ่ายมากสุด" value={top?.g ?? '-'} note={top ? `${million(top.v)} ล้านบาท` : undefined} />
      </KpiStrip>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ChartCard
          title="บาท/ตัน แยกกลุ่ม รายโรงโม่"
          warnKey="wear_parts"
          warnings={[
            noScale.length > 0 &&
              `ตาชั่งไม่ครบ คิดบาท/ตันไม่ได้ จึงไม่แสดง: ${noScale.map((m) => m.name).join(', ')}`,
          ]}
          unit="บาท/ตัน"
          empty={ok.length === 0}
          rows={seriesRows(millLabels, perTon)}
        >
          <Chart
            type="bar"
            height={Math.max(200, ok.length * 56 + 90)}
            series={perTon}
            options={baseOptions({
              colors: CATEGORY_COLORS,
              chart: { stacked: true },
              plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '60%' } },
              xaxis: { categories: millLabels, labels: { formatter: (v) => num(Number(v), 1) } },
              dataLabels: { enabled: false },
              tooltip: { y: { formatter: (v) => `${num(v, 2)} บาท/ตัน` } },
              legend: { position: 'top', horizontalAlign: 'left' },
            })}
          />
        </ChartCard>
        <ChartCard title="ค่าอะไหล่สึกหรอรายเดือน (ทั้งแผนก)" unit="บาท" empty={monthLabels.length === 0}
          rows={seriesRows(monthLabels, monthly)}>
          <Chart
            type="bar"
            height={300}
            series={monthly}
            options={baseOptions({
              colors: CATEGORY_COLORS,
              chart: { stacked: true },
              plotOptions: { bar: { borderRadius: 3, columnWidth: '55%' } },
              xaxis: { categories: monthLabels },
              yaxis: { labels: { formatter: (v) => `${million(v)}M` } },
              dataLabels: { enabled: false },
              tooltip: { y: { formatter: (v) => `${num(v, 0)} บาท` } },
              legend: { position: 'top', horizontalAlign: 'left' },
            })}
          />
        </ChartCard>
      </div>
      {w.top_parts.length > 0 && (
        <Table head={['อะไหล่สึกหรอที่จ่ายมากสุด', 'กลุ่ม', ['จำนวน', 'right'], ['ครั้งที่เบิก', 'right'], ['บาท', 'right']]}>
          {w.top_parts.map((p) => (
            <tr key={p.name} className="border-t">
              <td className="px-4 py-2 font-medium">{p.name}</td>
              <td className="px-4 py-2 text-muted-foreground">{p.group}</td>
              <td className="px-4 py-2 text-right tabular-nums">{num(p.qty, 0)} {p.unit}</td>
              <td className="px-4 py-2 text-right tabular-nums">{num(p.count, 0)}</td>
              <td className="px-4 py-2 text-right font-medium tabular-nums">{num(p.amount, 0)}</td>
            </tr>
          ))}
        </Table>
      )}
    </Section>
  )
}

// ------------------------------------------- 2) ซ่อมตามแผน (PM) vs ซ่อมเพราะเสีย

export function TicketTypes({ data }: { data: Mills }) {
  const t = data.ticket_types
  if (t.total === 0) return null
  const count = (code: string) => t.types.find((x) => x.code === code)?.count ?? 0
  const labels = t.by_month.map((m) => monthLabel(m.month))
  const series = t.types.map((x, i) => ({ name: x.label, data: t.by_month.map((m) => m.counts[i]) }))
  const typeHead = t.types.map((x) => [x.label, 'right'] as [string, 'right'])

  return (
    <Section
      title="ซ่อมตามแผน (PM) เทียบซ่อมเพราะเสีย"
      description="ประเภทใบแจ้งซ่อมของเครื่องจักรโรงโม่ทั้งแผนก (webstock) · ตามช่วงเดือนที่เลือก"
    >
      <KpiStrip>
        <Kpi headline alert={(t.pm_ratio ?? 0) < 0.2} label="สัดส่วนงาน PM" value={pct(t.pm_ratio)}
          meter={t.pm_ratio == null ? null : t.pm_ratio * 100} note="PM ÷ (PM + ซ่อม) · ยิ่งต่ำ = ซ่อมแบบรอให้เสีย" />
        <Kpi label="ใบซ่อม (เสีย)" value={num(count('02'), 0)} unit="ใบ" />
        <Kpi label="ใบ PM" value={num(count('04'), 0)} unit="ใบ" />
        <Kpi label="ไม่ระบุประเภท" value={num(count(''), 0)} unit="ใบ" note="ควรเลือกประเภทใน webstock" />
        <Kpi label="เขียนว่า PM แต่เลือกเป็นซ่อม" value={num(t.pm_like_count, 0)} unit="ใบ"
          note="ถ้าแก้ประเภทให้ถูก สัดส่วน PM จะสูงขึ้น" />
      </KpiStrip>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ChartCard title="ใบแจ้งซ่อมรายเดือนแยกประเภท" unit="ใบ" empty={labels.length === 0} rows={seriesRows(labels, series)}>
          <Chart
            type="bar"
            height={300}
            series={series}
            options={baseOptions({
              colors: TICKET_COLORS,
              chart: { stacked: true },
              plotOptions: { bar: { borderRadius: 3, columnWidth: '55%' } },
              xaxis: { categories: labels },
              yaxis: { labels: { formatter: (v) => num(v, 0) } },
              dataLabels: { enabled: false },
              legend: { position: 'top', horizontalAlign: 'left' },
            })}
          />
        </ChartCard>
        <Table head={['บริษัท', ...typeHead, ['PM %', 'right']]} minWidth={560}>
          {t.by_company.map((c) => (
            <tr key={c.branch_company_id} className="border-t">
              <td className="px-4 py-2 font-medium">{c.name || c.branch_company_id}</td>
              {c.counts.map((n, i) => (
                <td key={i} className="px-4 py-2 text-right tabular-nums">{n ? num(n, 0) : '–'}</td>
              ))}
              <td className="px-4 py-2 text-right font-medium tabular-nums">{pct(c.pm_ratio)}</td>
            </tr>
          ))}
        </Table>
      </div>
      {t.pm_like.length > 0 && (
        <details className="rounded-xl border bg-card">
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium hover:bg-muted/50">
            ใบที่อาการเขียนว่าเป็นงาน PM แต่ประเภทเป็นซ่อม/ไม่ระบุ ({num(t.pm_like_count, 0)} ใบ
            {t.pm_like_count > t.pm_like.length ? ` แสดง ${t.pm_like.length}` : ''})
          </summary>
          <ul className="grid gap-1 px-4 pb-3 text-sm">
            {t.pm_like.map((x) => (
              <li key={x.ref_no + x.reported} className="flex flex-wrap gap-x-3">
                <span className="tabular-nums text-muted-foreground">{x.reported}</span>
                <span className="font-medium">{x.car_code}</span>
                <span>{x.ref_no}</span>
                <span className="text-muted-foreground">{x.reason}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Section>
  )
}

// -------------------------------------------------------------- 3) ซ่อมซ้ำ

export function RepeatRepairs({ data, onSelectCar }: { data: Mills; onSelectCar?: SelectCar }) {
  const r = data.repeat_repairs
  if (r.tickets === 0) return null
  const parts = r.by_part.slice(0, 8)
  const series = [{ name: 'ซ่อมซ้ำ', data: parts.map((p) => p.count) }]

  return (
    <Section
      title="ซ่อมซ้ำเรื่องเดิม"
      description={`เครื่องเดิมแจ้งซ่อมชิ้นส่วนกลุ่มเดียวกันอีกภายใน ${r.repeat_days} วันหลังปิดใบก่อน · ชิ้นส่วนเดาจากคำในอาการเสีย · ตามช่วงเดือนที่เลือก`}
    >
      <KpiStrip>
        <Kpi headline label="ครั้งที่ซ่อมซ้ำ" value={num(r.repeats, 0)} unit="ครั้ง"
          note={`จากใบซ่อม ${num(r.tickets, 0)} ใบ`} />
        <Kpi label="เครื่องที่ซ่อมซ้ำ" value={num(r.cars_with_repeats, 0)} unit="เครื่อง" />
        <Kpi label="ชิ้นส่วนที่ซ้ำมากสุด" value={r.by_part[0]?.part ?? '-'}
          note={r.by_part[0] ? `${num(r.by_part[0].count, 0)} ครั้ง` : undefined} />
      </KpiStrip>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <ChartCard title="ซ่อมซ้ำแยกชิ้นส่วน" unit="ครั้ง" empty={parts.length === 0}
          rows={seriesRows(parts.map((p) => p.part), series)}>
          <Chart
            type="bar"
            height={Math.max(200, parts.length * 36 + 70)}
            series={series}
            options={baseOptions({
              colors: [PALETTE[1]],
              plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '60%' } },
              xaxis: { categories: parts.map((p) => p.part), labels: { formatter: (v) => num(Number(v), 0) } },
              dataLabels: { enabled: false },
              legend: { show: false },
            })}
          />
        </ChartCard>
        <Table head={['เครื่อง', ['ใบซ่อม', 'right'], ['ซ้ำ', 'right'], 'ชิ้นส่วน', 'ครั้งล่าสุด']} minWidth={720}>
          {r.cars.map((c) => {
            const last = c.pairs[0]
            return (
              <tr key={`${c.branch_company_id}:${c.car_id}`} className="border-t align-top">
                <td className="px-4 py-2">
                  {onSelectCar ? (
                    <button type="button" onClick={() => onSelectCar(c.car_id, c.branch_company_id)}
                      className="text-left font-medium underline-offset-2 hover:underline">
                      {c.car_code} {c.car_name}
                    </button>
                  ) : (
                    <span className="font-medium">{c.car_code} {c.car_name}</span>
                  )}
                  <span className="block text-xs text-muted-foreground">
                    {c.branch_company_name}
                    {c.mill_level && ' · ทั้งโรงโม่ (รวมหลายเครื่อง)'}
                  </span>
                </td>
                <td className="px-4 py-2 text-right tabular-nums">{num(c.tickets, 0)}</td>
                <td className="px-4 py-2 text-right font-medium tabular-nums">{num(c.repeats, 0)}</td>
                <td className="px-4 py-2 text-muted-foreground">
                  {c.parts.slice(0, 3).map((p) => `${p.part} ${p.count}`).join(' · ')}
                </td>
                <td className="px-4 py-2 text-xs text-muted-foreground">
                  {last && (
                    <>
                      <span className="tabular-nums">{last.prev_reported} → {last.reported}</span> (ห่าง {last.gap_days} วัน)
                      <span className="block">{last.prev_reason} → {last.reason}</span>
                    </>
                  )}
                </td>
              </tr>
            )
          })}
        </Table>
      </div>
    </Section>
  )
}

// ------------------------------------------------------ 4) เครื่องคอขวดรายโรงโม่

export function Bottlenecks({ data }: { data: Mills }) {
  const b = data.bottlenecks
  const [open, setOpen] = useState<Set<string>>(() => new Set())
  if (b.length === 0) return null

  // สีต่อชนิดเครื่องให้ตรงกันทุกโรง: ชนิดที่เสียรวมมากสุดได้สีแรก
  const totals = new Map<string, number>()
  for (const s of b) for (const m of s.machines) totals.set(m.machine_type, (totals.get(m.machine_type) ?? 0) + m.hours)
  const types = [...totals.entries()].sort((x, y) => y[1] - x[1]).map(([t]) => t)
  const color = (t: string) => CATEGORY_COLORS[types.indexOf(t) % CATEGORY_COLORS.length]
  const toggle = (id: string) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  return (
    <Section
      title="เครื่องคอขวดของแต่ละโรงโม่"
      description="ประเภทเครื่องที่ทำให้เวลาผลิตหายมากที่สุด (webweight) · กดแถวเพื่อดูรายเครื่อง · ครั้ง = สาเหตุที่บันทึกใน 1 วัน · MTTR = ชม.เสียต่อครั้ง · MTBF = ชม.เดินเครื่องต่อครั้งที่เสีย"
    >
      <div className="overflow-x-auto rounded-xl border bg-card">
        <table className="w-full min-w-[900px] text-sm">
          <thead className="bg-hero/15 text-left text-hero dark:bg-hero/40 dark:text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">โรงโม่</th>
              <th className="px-3 py-3 text-right font-semibold">เครื่องเสีย</th>
              <th className="px-3 py-3 font-semibold">คอขวดอันดับ 1</th>
              <th className="px-3 py-3 font-semibold">สาเหตุหลัก</th>
              <th className="px-3 py-3 font-semibold">สัดส่วนเวลาเสียตามเครื่อง</th>
              <th className="w-10" aria-hidden />
            </tr>
          </thead>
          <tbody>
            {b.map((s) => {
              const top = s.machines[0]
              const isOpen = open.has(s.site_id)
              const rest = Math.max(1 - s.machines.reduce((a, m) => a + m.share, 0), 0)
              return (
                <Fragment key={s.site_id}>
                  <tr
                    className="cursor-pointer border-t align-top transition-colors hover:bg-muted/40"
                    onClick={() => toggle(s.site_id)}
                  >
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        className="text-left text-base font-semibold focus-visible:outline-2 focus-visible:outline-ring"
                        onClick={(e) => {
                          e.stopPropagation()
                          toggle(s.site_id)
                        }}
                      >
                        {s.name}
                      </button>
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">
                      <span className="text-base font-semibold whitespace-nowrap">{num(s.machine_loss_hours, 1)} ชม.</span>
                      <span className="block text-xs text-muted-foreground">≈ {tons(s.lost_tons)} ตัน</span>
                    </td>
                    <td className="px-3 py-3">
                      {top ? (
                        <>
                          <span className="font-medium">
                            {top.machine_type} · {pct(top.share)}
                          </span>
                          <span className="block text-xs text-muted-foreground">
                            {num(top.hours, 1)} ชม. · MTTR {num(top.mttr, 2)} ชม.
                          </span>
                        </>
                      ) : (
                        '-'
                      )}
                    </td>
                    <td className="px-3 py-3">
                      {top ? (
                        <>
                          <span className="font-medium">{top.top_cause || '-'}</span>
                          <span className="block text-xs text-muted-foreground">
                            {num(top.top_cause_hours, 1)} ชม. ({pct(top.hours ? top.top_cause_hours / top.hours : null)}{' '}
                            ของเวลาที่เครื่องนี้เสีย)
                          </span>
                        </>
                      ) : (
                        '-'
                      )}
                    </td>
                    <td className="px-3 py-3 align-middle">
                      <div
                        className="flex h-3 w-full overflow-hidden rounded-full bg-muted"
                        role="img"
                        aria-label={s.machines.map((m) => `${m.machine_type} ${pct(m.share)}`).join(', ')}
                      >
                        {s.machines.map((m) => (
                          <span
                            key={m.machine_type}
                            title={`${m.machine_type}: ${num(m.hours, 1)} ชม. (${pct(m.share)})`}
                            style={{ width: `${m.share * 100}%`, background: color(m.machine_type) }}
                          />
                        ))}
                        {rest > 0.005 && (
                          <span title={`อื่นๆ ${pct(rest)}`} style={{ width: `${rest * 100}%`, background: PALETTE[6] }} />
                        )}
                      </div>
                    </td>
                    <td className="px-2 py-3 text-muted-foreground">
                      <ChevronDown className={cn('size-4 transition-transform', isOpen && 'rotate-180')} aria-hidden />
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="bg-muted/30">
                      <td colSpan={6} className="px-4 py-3">
                        {/* รายเครื่องเป็นตารางย่อย: ตัวเลขแต่ละเรื่องอยู่คอลัมน์ของตัวเอง อ่านไล่ลงได้ */}
                        <div className="overflow-x-auto rounded-lg border bg-card">
                          <table className="w-full min-w-[820px] text-sm">
                            <thead className="text-left text-xs text-muted-foreground">
                              <tr>
                                <th className="px-3 py-2 font-medium">เครื่อง</th>
                                <th className="px-3 py-2 text-right font-medium">ชม.เสีย</th>
                                <th className="w-40 px-3 py-2 font-medium">สัดส่วน</th>
                                <th className="px-3 py-2 text-right font-medium">ครั้ง</th>
                                <th className="px-3 py-2 text-right font-medium" title="ชม.เสียต่อครั้ง (ยิ่งต่ำยิ่งดี)">MTTR</th>
                                <th className="px-3 py-2 text-right font-medium" title="ชม.เดินเครื่องต่อครั้งที่เสีย (ยิ่งสูงยิ่งดี)">MTBF</th>
                                <th className="px-3 py-2 font-medium">สาเหตุหลัก</th>
                              </tr>
                            </thead>
                            <tbody>
                              {s.machines.map((m, i) => (
                                <tr key={m.machine_type} className="border-t align-top">
                                  <td className="px-3 py-2">
                                    <span className="flex items-center gap-2 font-medium">
                                      <span
                                        className="inline-block size-2.5 shrink-0 rounded-sm"
                                        style={{ background: color(m.machine_type) }}
                                        aria-hidden
                                      />
                                      {i + 1}. {m.machine_type}
                                    </span>
                                    <span className="block pl-[18px] text-xs text-muted-foreground">
                                      {m.car_code || 'ยังไม่จับคู่เครื่อง'}
                                    </span>
                                  </td>
                                  <td className="px-3 py-2 text-right font-semibold tabular-nums">{num(m.hours, 1)}</td>
                                  <td className="px-3 py-2">
                                    <div className="flex items-center gap-2">
                                      <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted" aria-hidden>
                                        <div
                                          className="h-full rounded-full"
                                          style={{ width: `${m.share * 100}%`, background: color(m.machine_type) }}
                                        />
                                      </div>
                                      <span className="w-10 text-right text-xs tabular-nums">{pct(m.share)}</span>
                                    </div>
                                  </td>
                                  <td className="px-3 py-2 text-right tabular-nums">
                                    {num(m.events, 0)}
                                    <span className="block text-xs text-muted-foreground">ใน {num(m.days, 0)} วัน</span>
                                  </td>
                                  <td className="px-3 py-2 text-right tabular-nums">{num(m.mttr, 2)} ชม.</td>
                                  <td className="px-3 py-2 text-right tabular-nums">{num(m.mtbf, 0)} ชม.</td>
                                  <td className="px-3 py-2">
                                    {m.top_cause || '-'}
                                    <span className="block text-xs text-muted-foreground tabular-nums">
                                      {num(m.top_cause_hours, 1)} ชม.
                                    </span>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="สีของชนิดเครื่อง">
        {types.slice(0, CATEGORY_COLORS.length).map((t) => (
          <li key={t} className="flex items-center gap-1.5">
            <span className="inline-block size-2.5 rounded-sm" style={{ background: color(t) }} aria-hidden />
            {t}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-sm" style={{ background: PALETTE[6] }} aria-hidden />
          อื่นๆ
        </li>
      </ul>
    </Section>
  )
}

// ------------------------------------------- 5) หยุดตามแผน vs หยุดเพราะเสีย/รอ

export function Stops({ data }: { data: Mills }) {
  const s = data.stops
  const total = s.hours.reduce((a, h) => a + h, 0)
  if (total === 0) return null
  const colors = s.groups.map((g) => STOP_COLORS[g.key] ?? PALETTE[6])
  const names = Object.fromEntries(data.mills.map((m) => [m.site_id, m.name]))
  const sites = s.by_site.filter((x) => x.hours.some((h) => h > 0))
  const siteLabels = sites.map((x) => names[x.site_id] ?? x.name)
  // % ของชั่วโมงแผน เพื่อเทียบโรงโม่ใหญ่/เล็กได้
  const siteSeries = s.groups.map((g, i) => ({
    name: g.label,
    data: sites.map((x) => (x.plan_hours ? (x.hours[i] / x.plan_hours) * 100 : 0)),
  }))
  const monthLabels = s.by_month.map((m) => monthLabel(m.month))
  const monthSeries = s.groups.map((g, i) => ({ name: g.label, data: s.by_month.map((m) => m.hours[i]) }))
  const idx = (key: string) => s.groups.findIndex((g) => g.key === key)

  return (
    <Section
      title="หยุดตามแผน เทียบหยุดเพราะเสีย/รอ"
      description="แยกเวลาที่เสียของโรงโม่ตามสาเหตุที่บันทึกใน webweight · % คิดจากชั่วโมงตามแผน"
    >
      <KpiStrip>
        {s.groups.map((g, i) => (
          <Kpi key={g.key} headline={g.key === 'breakdown'} label={g.label} value={num(s.hours[i], 0)} unit="ชม."
            meter={s.plan_hours ? (s.hours[i] / s.plan_hours) * 100 : null}
            note={`${pct(s.plan_hours ? s.hours[i] / s.plan_hours : null)} ของแผน · ≈ ${tons(s.lost_tons[i])} ตัน`} />
        ))}
      </KpiStrip>
      <p className="text-sm text-muted-foreground">
        เวลาดูแลตามแผน (เช็คเครื่อง/อัดจารบี/ทำ PM) {num(s.pm_hours, 1)} ชม. เทียบเครื่องเสียระหว่างผลิต{' '}
        {num(s.breakdown_hours, 1)} ชม.
        {idx('waiting') >= 0 && s.hours[idx('waiting')] > s.breakdown_hours &&
          ' · เวลารอหิน/รอรถมากกว่าเครื่องเสีย: ตันที่หายส่วนใหญ่ไม่ใช่เรื่องงานซ่อม'}
      </p>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ChartCard title="สัดส่วนเวลาที่เสียรายโรงโม่" unit="% ของชั่วโมงแผน" empty={sites.length === 0}
          rows={seriesRows(siteLabels, siteSeries)}>
          <Chart
            type="bar"
            height={Math.max(200, sites.length * 56 + 90)}
            series={siteSeries}
            options={baseOptions({
              colors,
              chart: { stacked: true },
              plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '60%' } },
              xaxis: { categories: siteLabels, labels: { formatter: (v) => `${num(Number(v), 0)}%` } },
              dataLabels: { enabled: false },
              tooltip: { y: { formatter: (v) => `${num(v, 1)}%` } },
              legend: { position: 'top', horizontalAlign: 'left' },
            })}
          />
        </ChartCard>
        <ChartCard title="เวลาที่เสียรายเดือนแยกประเภท" unit="ชั่วโมง" empty={monthLabels.length === 0}
          rows={seriesRows(monthLabels, monthSeries)}>
          <Chart
            type="bar"
            height={300}
            series={monthSeries}
            options={baseOptions({
              colors,
              chart: { stacked: true },
              plotOptions: { bar: { borderRadius: 3, columnWidth: '55%' } },
              xaxis: { categories: monthLabels },
              yaxis: { labels: { formatter: (v) => num(v, 0) } },
              dataLabels: { enabled: false },
              tooltip: { y: { formatter: (v) => `${num(v, 1)} ชม.` } },
              legend: { position: 'top', horizontalAlign: 'left' },
            })}
          />
        </ChartCard>
      </div>
    </Section>
  )
}
