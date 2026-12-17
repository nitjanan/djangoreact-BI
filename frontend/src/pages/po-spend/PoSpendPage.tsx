import { useMemo, useState } from 'react'
import { Clock, Info } from 'lucide-react'
import Chart from 'react-apexcharts'

import { usePoSpend, type PoSpend, type PoSpendMine } from '@/api/hooks'
import { ChartWarningsContext } from '@/lib/chart-warnings'
import { Alert, AlertDescription } from '@/components/ui/alert'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useCurrentUser } from '@/layout/RequireAuth'
import { useDashboardParams } from '@/lib/dashboard-params'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'
import { ChartCard } from '@/pages/dashboard/ChartCard'
import { Kpi, KpiStrip } from '@/pages/dashboard/Kpi'
import { Section } from '@/pages/dashboard/Section'
import { DecisionAside } from '@/pages/dashboard/DecisionAside'
import type { ChartHelp } from '@/pages/dashboard/chart-help'
import { COLOR, TEXT, TEXT_MUTED, baseOptions } from '@/pages/dashboard/chart-theme'
import { MONTHS_SHORT, PERIOD_OPTIONS, periodKey } from '@/pages/dashboard/period'

import { PoSpendInsights } from './PoSpendInsights'
import { PO_HELP } from './po-spend-help'
import { ReadHelp } from './ReadHelp'

import {
  BAND_LABELS,
  MARKET_COLOR,
  NON_OIL_COLOR,
  OIL_COLOR,
  combineMines,
  millions,
  mineTypeTotal,
  monthLabels,
  poSectionId,
  sum,
  typeColor,
} from './po-spend-data'
import { bandSummary, monthSummary, monthTotalNote, oilPriceNote, smallPoNote } from './po-spend-notes'

const ALL = 'ALL'
/** เดือนที่จบแล้วน้อยกว่านี้หาค่าปกติไม่ได้ (MIN_BASELINE_MONTHS ของ backend) */
const MIN_BASELINE_MONTHS = 3
const PERIOD_GROUPS = ['', 'ครึ่งปี', 'ไตรมาส', 'เดือน']

export default function PoSpendPage() {
  const me = useCurrentUser()
  const params = useDashboardParams(me)
  const { data, isLoading, error } = usePoSpend(params.company, params.year, params.monthFrom, params.monthTo)

  if (!params.company) {
    return (
      <main className="p-4 md:p-6">
        <Alert>
          <AlertDescription>
            บัญชีนี้ยังไม่ได้รับสิทธิ์ดูข้อมูลบริษัทใด ให้ผู้ดูแลระบบเพิ่มบริษัทในหน้า Admin
          </AlertDescription>
        </Alert>
      </main>
    )
  }

  const company = me.companies.find((c) => c.code === params.company)

  return (
    <main className="mx-auto grid w-full max-w-[1600px] grid-cols-1 gap-8 p-4 md:p-6">
      <header className="grid gap-3">
        <div>
          <p className="text-sm text-muted-foreground">ใบสั่งซื้อ (PO) จากระบบ Stock</p>
          <h1 className="font-heading text-3xl font-semibold tracking-tight">Mine PO Spend</h1>
        </div>
        {/* แถบควบคุม: กำลังดูอะไร (บริษัท + ช่วงเดือน) ซ้าย · เปลี่ยนปี/ช่วงเวลา ขวา */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-3 py-2">
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <span className="rounded-lg bg-primary/10 px-2.5 py-1 font-semibold text-primary">
              {params.company === ALL
                ? `ทั้งหมด${data ? ` · ${data.mines.length} เหมือง` : ''}`
                : (company?.name ?? params.company)}
            </span>
            {data && <span className="text-muted-foreground">{periodSummary(data)}</span>}
            {data && <SyncedAt at={data.last_synced_at} />}
          </div>
          {data && <PeriodPicker data={data} onChange={params.selectPeriod} />}
        </div>
        <p className="flex items-start gap-1.5 text-sm text-muted-foreground">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
          นับเฉพาะ PO ที่อนุมัติแล้วและไม่ถูกยกเลิก · ยอดเงินรวม VAT · เดือนนับตามวันที่ PO ·
          แยกน้ำมัน/ไม่ใช่น้ำมันและประเภทค่าใช้จ่าย
        </p>
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error.message}</AlertDescription>
          </Alert>
        )}
        {isLoading && <Skeleton className="h-28 w-full rounded-xl" />}
        {data && <Kpis data={data} />}
      </header>

      {data && data.mines.length === 0 && (
        <Alert>
          <AlertDescription>
            ยังไม่มีข้อมูล PO ในช่วงนี้ ลองเลือกช่วงเดือนอื่น หรือให้ผู้ดูแลระบบกด "อัปเดตข้อมูล"
          </AlertDescription>
        </Alert>
      )}

      {data && data.mines.length > 0 && (
        <ChartWarningsContext.Provider value={data.chart_warnings ?? {}}>
        <PoSpendSections
          data={data}
          isAll={params.company === ALL}
          onSelectMine={params.selectCompany}
        />
        </ChartWarningsContext.Provider>
      )}

      {data && data.mines.length > 0 && <SourceFooter data={data} />}
    </main>
  )
}

/** เวลาอัปเดตข้อมูลจาก webstock ล่าสุด (ยอด PO อัปเดตพร้อมกัน) */
export function SyncedAt({ at }: { at: string | null }) {
  return (
    <span className="inline-flex items-center gap-1 text-muted-foreground">
      <Clock className="size-3.5" aria-hidden />
      {at ? (
        <>
          ข้อมูลอัปเดต{' '}
          <time dateTime={at} className="tabular-nums text-foreground">
            {new Date(at).toLocaleString('th-TH', {
              day: 'numeric',
              month: 'short',
              year: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
            })}{' '}
            น.
          </time>
        </>
      ) : (
        'ยังไม่เคยอัปเดตข้อมูล'
      )}
    </span>
  )
}

/** ที่มาของข้อมูลท้ายหน้า: PO จากระบบ Stock (จำนวนใบ ยอดรวม) · ราคาตลาด B7 */
function SourceFooter({ data }: { data: PoSpend }) {
  const c = combineMines(data)
  const total = sum(Object.values(c.types).map(sum))
  const count = sum(c.poOil) + sum(c.poNon)
  return (
    <footer className="grid gap-1 border-t pt-4 text-xs text-muted-foreground">
      <p>
        ที่มา: ใบสั่งซื้อ (PO) จากระบบ Stock {num(count, 0)} ใบ ยอดรวม {millions(total)} ล้านบาท (รวม VAT) ·{' '}
        {periodSummary(data)}
      </p>
      <p>ราคาตลาด: ดีเซล B7 (Hi Diesel) ของบางจาก กรุงเทพฯ เฉลี่ยรายเดือน · ไม่รวมภาษีบำรุงท้องถิ่นและค่าขนส่ง</p>
    </footer>
  )
}

/** "ม.ค.–ธ.ค. 2569" (+ เดือนล่าสุดยังไม่จบ) */
function periodSummary(data: PoSpend) {
  const { month_from: from, month_to: to } = data
  const months = from === to ? MONTHS_SHORT[from - 1] : `${MONTHS_SHORT[from - 1]}–${MONTHS_SHORT[to - 1]}`
  return `${months} ${data.year + 543}${data.partial_month ? ` · ${MONTHS_SHORT[to - 1]} ยังไม่จบเดือน` : ''}`
}

const GROUP_LABEL: Record<string, string> = { '': 'ทั้งปี', ครึ่งปี: 'ครึ่งปี', ไตรมาส: 'ไตรมาส', เดือน: 'เดือน' }

/**
 * ปี + ช่วงเวลา: ปุ่มเลือกแบบ (ทั้งปี / ครึ่งปี / ไตรมาส / เดือน) แล้วเลือกช่วงย่อยในแบบนั้น
 * ตัวเลือกช่วงเดือนเดียวกับหน้า Maintenance (PERIOD_OPTIONS)
 */
export function PeriodPicker({
  data,
  onChange,
  compact = false,
}: {
  /** ใช้ได้กับทุกหน้าที่ backend ส่งปี/ช่วงเดือนแบบเดียวกับ /api/po-spend/ */
  data: Pick<PoSpend, 'year' | 'years' | 'month_from' | 'month_to' | 'last_month'>
  onChange: (year: number, from: number | null, to: number | null) => void
  /** แถบตัวกรองแคบ (Machine Maintenance): ช่องเลือกเล็กลง ซ่อนคำว่า "ปี" (ยังอ่านได้ด้วยโปรแกรมอ่านหน้าจอ) */
  compact?: boolean
}) {
  const wholeYear = data.month_from === 1 && data.month_to === data.last_month
  const range = { from: data.month_from, to: data.month_to }
  const selected = periodKey(range, data.last_month, wholeYear)
  const current = PERIOD_OPTIONS.find((o) => o.key === selected)
  // ช่วงที่ไม่ตรงตัวเลือกสำเร็จรูป (custom) ไม่เน้นปุ่มไหน
  const group = current?.group ?? null
  const pick = (key: string) => {
    const o = PERIOD_OPTIONS.find((p) => p.key === key)
    if (!o) return
    if (o.key === 'all') onChange(data.year, null, null)
    else onChange(data.year, o.from, Math.min(o.to, data.last_month))
  }
  // กดแบบใหม่: เลือกช่วงล่าสุดที่มีข้อมูลในแบบนั้น (เช่น ไตรมาส -> ไตรมาสล่าสุด)
  const pickGroup = (g: string) => {
    if (g === '') return pick('all')
    const options = PERIOD_OPTIONS.filter((o) => o.group === g && o.from <= data.last_month)
    if (options.length) pick(options[options.length - 1].key)
  }
  const inGroup = group ? PERIOD_OPTIONS.filter((o) => o.group === group) : []

  return (
    <div
      role="group"
      aria-label="ช่วงเวลา"
      className={cn('flex items-center gap-2 text-sm', compact ? 'flex-wrap lg:flex-nowrap' : 'flex-wrap')}
    >
      <span className={compact ? 'sr-only' : 'text-muted-foreground'}>ปี</span>
      <Select
        value={String(data.year)}
        onValueChange={(v) => {
          const y = Number(v)
          // ปีใหม่ยังไม่ถึงช่วงที่เลือก (เช่น ปีปัจจุบัน) -> กลับไปดูทั้งปี
          if (wholeYear || y > data.year) onChange(y, null, null)
          else onChange(y, range.from, range.to)
        }}
      >
        <SelectTrigger className={compact ? 'w-24 lg:w-20' : 'w-24'} aria-label="เลือกปี">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {data.years.map((y) => (
            <SelectItem key={y} value={String(y)}>
              {y + 543}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <span className="inline-flex overflow-hidden rounded-lg border">
        {PERIOD_GROUPS.map((g) => (
          <button
            key={g || 'all'}
            type="button"
            aria-pressed={group === g}
            onClick={() => pickGroup(g)}
            className={cn(
              'px-3 py-1.5 transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring',
              group === g ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
            )}
          >
            {GROUP_LABEL[g]}
          </button>
        ))}
      </span>
      {inGroup.length > 0 && (
        <Select value={selected} onValueChange={pick}>
          <SelectTrigger
            className={compact ? 'w-52 lg:w-36' : 'w-52'}
            aria-label={`เลือก${GROUP_LABEL[group!]}`}
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {inGroup.map((o) => (
              <SelectItem key={o.key} value={o.key} disabled={o.from > data.last_month}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </div>
  )
}

function Kpis({ data }: { data: PoSpend }) {
  const c = combineMines(data)
  const total = sum(Object.values(c.types).map(sum))
  const oil = sum(c.oilAmount)
  const litres = sum(c.litres)
  const poOil = sum(c.poOil)
  const poNon = sum(c.poNon)
  const paid = litres ? oil / litres : null
  const market = data.market.filter((v): v is number => v !== null)
  const marketAvg = market.length ? sum(market) / market.length : null
  const pct = (v: number) => (total ? `${num((v / total) * 100, 0)}% ของยอดทั้งหมด` : undefined)
  // เหมืองที่ไม่มี PO น้ำมันเลย (ซื้อน้ำมันผ่านที่อื่น) แสดงคำอธิบายแทน "-"
  const noOil = !oil && !litres
  return (
    <KpiStrip>
      <Kpi headline label="ยอด PO ทั้งหมด" value={millions(total)} unit="ล้านบาท" />
      <Kpi
        label="PO น้ำมัน"
        value={millions(oil)}
        unit="ล้านบาท"
        note={noOil ? 'ไม่มี PO น้ำมัน · ซื้อน้ำมันที่อื่น' : pct(oil)}
      />
      <Kpi label="PO ไม่ใช่น้ำมัน" value={millions(total - oil)} unit="ล้านบาท" note={pct(total - oil)} />
      <Kpi
        label="จำนวน PO"
        value={num(poOil + poNon, 0)}
        unit="ใบ"
        note={`น้ำมัน ${num(poOil, 0)} · อื่น ๆ ${num(poNon, 0)}`}
      />
      <Kpi
        label="ราคาน้ำมันที่จ่ายเฉลี่ย"
        value={noOil ? 'ไม่มี' : num(paid, 2)}
        unit={noOil ? undefined : 'บาท/ลิตร'}
        note={
          noOil
            ? `ไม่มี PO น้ำมัน · ตลาด B7 เฉลี่ย ${num(marketAvg, 2)}`
            : `${num(litres / 1000, 0)} พันลิตร · ตลาด B7 เฉลี่ย ${num(marketAvg, 2)}`
        }
      />
    </KpiStrip>
  )
}

function PoSpendSections({
  data,
  isAll,
  onSelectMine,
}: {
  data: PoSpend
  isAll: boolean
  onSelectMine: (code: string) => void
}) {
  const labels = monthLabels(data)
  const c = useMemo(() => combineMines(data), [data])
  const monthNote = useMemo(() => monthTotalNote(data, c, isAll), [data, c, isAll])
  const priceNote = useMemo(() => oilPriceNote(data, c), [data, c])
  const smallNote = useMemo(() => smallPoNote(c), [c])
  const monthLine = useMemo(() => monthSummary(data, c), [data, c])
  const bandLine = useMemo(() => bandSummary(c), [c])
  // ยอดรวม / น้ำมัน รายเดือน ไว้ใส่หัว tooltip
  const oilCodes = data.types.filter((t) => t.is_oil).map((t) => t.code)
  const monthTotals = labels.map((_, i) => sum(data.types.map((t) => c.types[t.code][i])))
  const monthOil = labels.map((_, i) => sum(oilCodes.map((code) => c.types[code][i])))

  return (
    <>
      <PoSpendInsights items={data.insights ?? []} isAll={isAll} onSelectMine={onSelectMine} />

      <Section id={poSectionId('types')} title="1 · ยอด PO รายเดือน แยกตามประเภทค่าใช้จ่าย">
        <ChartCard
          title={monthNote?.title ?? 'ยอด PO รายเดือน'}
          warnKey="types"
          unit="ล้านบาท"
          help={PO_HELP.types}
          description={
            [monthLine, monthNote && `เส้นประ = เดือนปกติ ${millions(monthNote.usual)} ล้านบาท`]
              .filter(Boolean)
              .join(' · ') ||
            undefined
          }
          aside={monthNote && <DecisionAside note={monthNote} />}
          rows={[
            ['ประเภท', ...labels],
            ...data.types.map((t) => [t.name, ...c.types[t.code]]),
          ]}
        >
          <Chart
            type="bar"
            height={320}
            series={data.types.map((t) => ({ name: t.name, data: c.types[t.code] }))}
            options={baseOptions({
              chart: { stacked: true },
              colors: data.types.map((t, i) => typeColor(t.code, i)),
              xaxis: { categories: labels },
              yaxis: { labels: { formatter: millions } },
              dataLabels: { enabled: false },
              plotOptions: {
                bar: {
                  columnWidth: '60%',
                  borderRadius: 4,
                  borderRadiusApplication: 'end',
                  borderRadiusWhenStacked: 'last',
                  dataLabels: {
                    total: {
                      enabled: true,
                      formatter: (v) => (Number(v) ? millions(Number(v)) : ''),
                      style: { fontSize: '11px', fontWeight: 500, color: TEXT },
                    },
                  },
                },
              },
              tooltip: {
                x: {
                  formatter: (label, opts) => {
                    const i = opts?.dataPointIndex ?? -1
                    if (i < 0) return String(label)
                    return `${label} · รวม ${millions(monthTotals[i])} ล้าน (น้ำมัน ${millions(monthOil[i])} · อื่น ๆ ${millions(monthTotals[i] - monthOil[i])})`
                  },
                },
                y: { formatter: (v) => `${num(v, 0)} บาท` },
              },
              annotations: monthNote
                ? {
                    yaxis: [
                      {
                        y: monthNote.usual,
                        borderColor: TEXT_MUTED,
                        strokeDashArray: 4,
                      },
                    ],
                    points: [
                      {
                        x: labels[monthNote.focus],
                        y: monthNote.total,
                        marker: { size: 0, strokeWidth: 0, fillColor: 'transparent', strokeColor: 'transparent' },
                        label: {
                          text: `${monthNote.change >= 0 ? '+' : ''}${num(monthNote.change * 100, 0)}% จากปกติ`,
                          offsetY: -14,
                          borderWidth: 0,
                          style: { background: COLOR.highlight, color: '#fff', fontSize: '11px', fontWeight: 600 },
                        },
                      },
                    ],
                  }
                : // ไม่มีประเด็น: ส่ง array ว่าง ApexCharts จึงลบป้ายเก่าตอนเปลี่ยนเหมือง (undefined = คงของเดิมไว้)
                  { yaxis: [], points: [] },
            })}
          />
        </ChartCard>
      </Section>

      {/* เลือกเหมืองเดียวยังแสดง: แผงของเหมืองนั้นเต็มความกว้าง (แท็กเดือนที่พุ่ง รายการใหญ่สุด เครื่องจักร) */}
      {data.mines.length > 0 && (
        <Section
          id={poSectionId('mines')}
          warnKey="mines"
          title={data.mines.length > 1 ? '2 · แยกตามเหมือง' : '2 · รายละเอียดรายเดือนของเหมือง'}
          description={
            data.mines.length > 1
              ? 'ยอดที่ไม่ใช่น้ำมันแยกประเภท (ล้านบาท) แต่ละเหมืองใช้สเกลของตัวเอง ป้ายตัวอักษรบนแท่ง = ประเภทที่ยอดพุ่งในเดือนนั้น'
              : 'ยอดที่ไม่ใช่น้ำมันแยกประเภท (ล้านบาท) ป้ายตัวอักษรบนแท่ง = ประเภทที่ยอดพุ่งในเดือนนั้น'
          }
        >
          <ReadHelp help={PO_HELP.mines} />
          <TagKey data={data} />
          <div className={cn('grid grid-cols-1 gap-4', data.mines.length > 1 && 'lg:grid-cols-2 2xl:grid-cols-3')}>
            {data.mines.map((mine) => (
              <MinePanel
                key={mine.code}
                data={data}
                mine={mine}
                labels={labels}
                onSelect={isAll ? onSelectMine : undefined}
                single={data.mines.length === 1}
              />
            ))}
          </div>
          <p className="text-xs text-muted-foreground">
            กติกาแท็ก: ประเภทที่ยอดเดือนนั้น ≥ 1.8 เท่าของมัธยฐานรายเดือนของประเภทนั้นในเหมือง
            และสูงกว่ามัธยฐาน ≥ 0.3 ล้านบาท (หรือ 15% ของยอดไม่ใช่น้ำมันปกติของเหมือง ถ้ามากกว่า)
            เดือนละไม่เกิน 2 ประเภท · D = ลิตรน้ำมันเกิน 1.25 เท่าของมัธยฐาน · มัธยฐานไม่นับเดือนที่ยังไม่จบ
            · เครื่องจักร = จำนวนรถ/เครื่องจักรที่ไม่ซ้ำกันในรายการ PO ของเดือน
          </p>
        </Section>
      )}

      <Section title="3 · จำนวน PO รายเดือน น้ำมัน / ไม่ใช่น้ำมัน">
        <ChartCard
          title="จำนวน PO"
          unit="ใบ"
          help={PO_HELP.poCount}
          description="1 PO นับ 1 ใบ PO น้ำมัน = ใบที่มีรายการประเภทน้ำมันอย่างน้อย 1 บรรทัด"
          rows={[
            ['', ...labels],
            ['PO น้ำมัน', ...c.poOil],
            ['PO ไม่ใช่น้ำมัน', ...c.poNon],
          ]}
        >
          <Chart
            type="bar"
            height={280}
            series={[
              { name: 'PO น้ำมัน', data: c.poOil },
              { name: 'PO ไม่ใช่น้ำมัน', data: c.poNon },
            ]}
            options={baseOptions({
              chart: { stacked: true },
              colors: [OIL_COLOR, NON_OIL_COLOR],
              xaxis: { categories: labels },
              dataLabels: { enabled: false },
              plotOptions: {
                bar: {
                  columnWidth: '60%',
                  borderRadius: 4,
                  borderRadiusApplication: 'end',
                  borderRadiusWhenStacked: 'last',
                  dataLabels: {
                    total: {
                      enabled: true,
                      formatter: (v) => (Number(v) ? num(Number(v), 0) : ''),
                      style: { fontSize: '11px', fontWeight: 500, color: TEXT },
                    },
                  },
                },
              },
              tooltip: { y: { formatter: (v) => `${num(v, 0)} ใบ` } },
            })}
          />
        </ChartCard>
      </Section>

      <Section
        id={poSectionId('table')}
        warnKey="table"
        title="4 · ยอด PO ตามเหมืองและประเภทค่าใช้จ่าย"
        description={isAll ? 'ล้านบาท ทุกเดือน · กดแถวเพื่อดูเฉพาะเหมืองนั้น' : 'ล้านบาท ทุกเดือน'}
      >
        <ReadHelp help={PO_HELP.table} label="วิธีอ่านตาราง" />
        <MineTypeTable data={data} onSelect={isAll ? onSelectMine : undefined} />
      </Section>

      <Section id={poSectionId('oil')} title="5 · น้ำมัน: ลิตรที่ซื้อ และราคาที่จ่าย">
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartCard
            title="น้ำมันที่ซื้อ"
            warnKey="litres"
            unit="พันลิตร"
            help={PO_HELP.litres}
            description="ผลรวมจำนวนในรายการ PO ประเภทน้ำมัน"
            rows={[['', ...labels], ['พันลิตร', ...c.litres.map((v) => v / 1000)]]}
          >
            <Chart
              type="bar"
              height={260}
              series={[{ name: 'พันลิตร', data: c.litres.map((v) => Math.round(v / 100) / 10) }]}
              options={baseOptions({
                colors: [OIL_COLOR],
                xaxis: { categories: labels },
                tooltip: {
                  x: {
                    formatter: (label, opts) => {
                      const i = opts?.dataPointIndex ?? -1
                      return i >= 0 && c.litres[i]
                        ? `${label} · ราคาที่จ่าย ${num(c.oilAmount[i] / c.litres[i], 2)} บาท/ลิตร`
                        : String(label)
                    },
                  },
                  y: { formatter: (v) => `${num(v, 1)} พันลิตร` },
                },
                plotOptions: { bar: { columnWidth: '55%', borderRadius: 4, dataLabels: { position: 'top' } } },
                dataLabels: {
                  enabled: true,
                  formatter: (v) => (Number(v) ? String(v) : ''),
                  offsetY: -18,
                  style: { fontSize: '11px', colors: [TEXT] },
                },
              })}
            />
          </ChartCard>
          <PriceChart data={data} labels={labels} oilAmount={c.oilAmount} litres={c.litres} note={priceNote} />
        </div>
        <LitresTable data={data} labels={labels} />
      </Section>

      <Section
        id={poSectionId('bands')}
        title="6 · PO ตามช่วงมูลค่า"
        description="จัด PO แต่ละใบลงช่วงตามยอดรวมทั้งสิ้น (รวม VAT) ขอบบนนับอยู่ในช่วงนั้น"
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <BandChart
            title={smallNote?.title ?? 'จำนวน PO ต่อช่วง'}
            unit="ใบ"
            oil={c.bands.oil.cnt}
            non={c.bands.non.cnt}
            note={smallNote}
            help={PO_HELP.bandCount}
            focusLabel={smallNote && `${num(smallNote.countShare * 100, 0)}% ของใบ`}
          />
          <BandChart
            title={smallNote ? `แต่ PO ใบเล็กเป็นเงินแค่ ${num(smallNote.valueShare * 100, 0)}% ของยอด` : 'ยอด PO ต่อช่วง'}
            unit="ล้านบาท"
            help={PO_HELP.bandValue}
            focusLabel={smallNote && `${num(smallNote.valueShare * 100, 0)}% ของเงิน`}
            oil={c.bands.oil.val.map((v) => v / 1e6)}
            non={c.bands.non.val.map((v) => v / 1e6)}
            digits={2}
          />
        </div>
        {bandLine && <p className="text-sm text-muted-foreground">{bandLine}</p>}
        {isAll && data.mines.length > 1 && <BandTable data={data} onSelect={onSelectMine} />}
      </Section>
    </>
  )
}

function TagKey({ data }: { data: PoSpend }) {
  const tags = new Map<string, string>()
  for (const mine of data.mines) for (const d of mine.drivers) if (d.code !== 'litres') tags.set(d.tag, d.code)
  const names = Object.fromEntries(data.types.map((t) => [t.code, t.name]))
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
      {[...tags].map(([tag, code], i) => (
        <span key={tag} className="inline-flex items-center gap-1.5">
          <Tag tag={tag} color={typeColor(code, i)} />
          {names[code] ?? code}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <Tag tag="D" color={OIL_COLOR} /> ลิตรน้ำมัน
      </span>
    </div>
  )
}

function Tag({ tag, color }: { tag: string; color: string }) {
  return (
    <span
      className="inline-flex size-5 items-center justify-center rounded text-[11px] font-semibold text-white"
      style={{ background: color }}
    >
      {tag}
    </span>
  )
}

function MinePanel({
  data,
  mine,
  labels,
  onSelect,
  single = false,
}: {
  data: PoSpend
  mine: PoSpendMine
  labels: string[]
  /** ไม่ส่ง = ชื่อเหมืองไม่ใช่ปุ่ม (กำลังดูเหมืองนี้อยู่แล้ว) */
  onSelect?: (code: string) => void
  /** แสดงเหมืองเดียวเต็มความกว้าง: กราฟสูงขึ้น */
  single?: boolean
}) {
  const nonOil = data.types.filter((t) => !t.is_oil)
  const names = Object.fromEntries(data.types.map((t) => [t.code, t.name]))
  const colorOf = Object.fromEntries(data.types.map((t, i) => [t.code, typeColor(t.code, i)]))
  // แท็กเดือนที่ประเภทพุ่ง วาดเป็นป้ายสีบนแท่ง (D = ลิตร อยู่ที่แถบลิตรด้านล่างแทน)
  const typeTags = mine.drivers.filter((d) => d.code !== 'litres')
  const litreTags = new Set(mine.drivers.filter((d) => d.code === 'litres').map((d) => d.month))
  const oilCodes = data.types.filter((t) => t.is_oil).map((t) => t.code)
  const oilMonthly = labels.map((_, i) => sum(oilCodes.map((c) => mine.types[c]?.[i] ?? 0)))
  const nonOilTotal = sum(nonOil.map((t) => mineTypeTotal(mine, t.code)))
  const oilTotal = sum(oilMonthly)
  const litreMax = Math.max(1, ...mine.litres)
  const [plot, setPlot] = useState<{ left: number; width: number } | null>(null)
  const syncPlot = (chart: unknown) => {
    // ApexCharts ไม่มี type ของ w.globals: translateX = ระยะจากซ้ายถึงพื้นที่กราฟ, gridWidth = ความกว้างพื้นที่กราฟ
    const { translateX: left, gridWidth: width } = (chart as { w: { globals: { translateX: number; gridWidth: number } } })
      .w.globals
    setPlot((p) => (p && p.left === left && p.width === width ? p : { left, width }))
  }
  // ทศนิยมของแกนเท่ากันทั้งกราฟ ตามยอดสูงสุดของเหมือง (เหมืองยอดน้อยไม่ขึ้นเป็น 0.0 ทุกช่อง)
  const monthly = labels.map((_, i) => sum(nonOil.map((t) => mine.types[t.code][i])))
  const peak = Math.max(0, ...monthly) / 1e6
  const digits = peak >= 1 ? 1 : peak >= 0.1 ? 2 : 3
  return (
    <figure className="m-0 flex min-w-0 flex-col rounded-xl border bg-card">
      <figcaption className="flex items-baseline justify-between gap-2 px-4 pt-3">
        {onSelect ? (
          <button type="button" className="text-left font-semibold hover:underline" onClick={() => onSelect(mine.code)}>
            {mine.name} <span className="font-normal text-muted-foreground">({mine.code})</span>
          </button>
        ) : (
          <span className="font-semibold">
            {mine.name} <span className="font-normal text-muted-foreground">({mine.code})</span>
          </span>
        )}
        <span className="text-right text-xs text-muted-foreground">
          ไม่ใช่น้ำมัน <b className="font-semibold text-foreground tabular-nums">{millions(nonOilTotal)}</b> ล้าน · น้ำมัน{' '}
          <b className="font-semibold text-foreground tabular-nums">{millions(oilTotal)}</b> ล้าน
          {mine.baseline_months < MIN_BASELINE_MONTHS ? (
            <span className="block text-amber-700 dark:text-amber-400" title="แสดงเฉพาะยอดรายเดือน ไม่ติดแท็กยอดพุ่ง">
              ข้อมูลไม่พอหาค่าปกติ ({mine.baseline_months} เดือน)
            </span>
          ) : (
            <span className="block">ปกติ (ไม่ใช่น้ำมัน) {millions(mine.nf_med)} ล้าน/เดือน</span>
          )}
        </span>
      </figcaption>
      {/* ยอดรวมแต่ละประเภท (ไม่ใช่น้ำมัน) ทั้งช่วง */}
      <ul className="flex flex-wrap gap-x-3 gap-y-1 px-4 pt-2 text-xs text-muted-foreground">
        {nonOil
          .filter((t) => mineTypeTotal(mine, t.code) >= 5_000)
          .map((t) => (
            <li key={t.code} className="inline-flex items-center gap-1">
              <span className="inline-block size-2 rounded-sm" style={{ background: colorOf[t.code] }} />
              {t.name} <b className="font-semibold text-foreground tabular-nums">{millions(mineTypeTotal(mine, t.code))}</b>
            </li>
          ))}
      </ul>
      <Chart
        type="bar"
        height={single ? 280 : 200}
        series={nonOil.map((t) => ({ name: t.name, data: mine.types[t.code].map((v) => v / 1e6) }))}
        options={baseOptions({
          chart: {
            stacked: true,
            sparkline: { enabled: false },
            // จับตำแหน่งพื้นที่กราฟ ให้แถบลิตร/เครื่องจักรด้านล่างตรงกับแท่งแต่ละเดือน
            events: { mounted: syncPlot, updated: syncPlot },
          },
          colors: nonOil.map((t) => colorOf[t.code]),
          legend: { show: single },
          xaxis: { categories: labels, labels: { style: { fontSize: single ? '12px' : '10px' } } },
          yaxis: {
            min: 0,
            tickAmount: 4,
            labels: { formatter: (v) => (v == null ? '' : v.toFixed(digits)) },
          },
          dataLabels: { enabled: false },
          plotOptions: { bar: { columnWidth: '65%' } },
          tooltip: {
            x: {
              formatter: (label, opts) => {
                const i = opts?.dataPointIndex ?? -1
                if (i < 0) return String(label)
                const litres = mine.litres[i] ? ` · ${num(mine.litres[i] / 1000, 0)} พันลิตร` : ''
                return `${mine.name} · ${label} — ไม่ใช่น้ำมัน ${millions(monthly[i])} ล้าน · น้ำมัน ${millions(oilMonthly[i])} ล้าน${litres} · เครื่องจักร ${mine.machines[i]}`
              },
            },
            y: { formatter: (v) => (v == null ? '-' : `${num(v * 1e6, 0)} บาท`) },
          },
          annotations: {
            // ป้ายแท็กซ้อนขึ้นไปเหนือแท่ง (เดือนละไม่เกิน 2 ประเภท)
            points: typeTags.map((d) => {
              const k = typeTags.filter((x) => x.month === d.month).indexOf(d)
              const color = colorOf[d.code] ?? TEXT_MUTED
              return {
                x: labels[d.month],
                y: monthly[d.month] / 1e6, // กราฟนี้ใช้หน่วยล้านบาท
                marker: { size: 0, strokeWidth: 0, fillColor: 'transparent', strokeColor: 'transparent' },
                label: {
                  text: d.tag,
                  offsetY: -6 - k * 20,
                  borderWidth: 0,
                  style: { background: color, color: '#fff', fontSize: '10px', fontWeight: 700, padding: { left: 4, right: 4, top: 1, bottom: 1 } },
                },
              }
            }),
          },
        })}
      />
      {/*
        แถบใต้กราฟ: ลิตรน้ำมัน + จำนวนเครื่องจักรของแต่ละเดือน วางตรงใต้แท่งของเดือนนั้นพอดี
        ใช้ตำแหน่ง/ความกว้างของพื้นที่กราฟจริงจาก ApexCharts (plot) ชื่อแถวอยู่ในช่องว่างของแกน Y ด้านซ้าย
      */}
      {plot && (
        <div className="relative -mt-4 text-[10px] leading-none tabular-nums">
          <div
            className="grid"
            style={{ marginLeft: plot.left, width: plot.width, gridTemplateColumns: `repeat(${labels.length}, minmax(0, 1fr))` }}
          >
            {mine.litres.map((v, i) => (
              <div key={i} className="flex h-8 flex-col items-center justify-end gap-0.5">
                <span style={{ color: OIL_COLOR }} className={cn(litreTags.has(i) && 'font-bold')}>
                  {v ? num(v / 1000, 0) : '·'}
                  {litreTags.has(i) && <sup className="ml-px">D</sup>}
                </span>
                {/* แท่งเล็กสูงตามลิตร เทียบเดือนสูงสุดของเหมือง · เดือนที่ลิตรสูงผิดปกติสีเข้ม */}
                <span
                  className="w-3/5 max-w-6 rounded-t-sm"
                  style={{
                    height: `${Math.max(v ? 2 : 0, (v / litreMax) * 14)}px`,
                    background: OIL_COLOR,
                    opacity: litreTags.has(i) ? 0.9 : 0.4,
                  }}
                />
              </div>
            ))}
            {mine.machines.map((v, i) => (
              <div key={i} className="pt-1 text-center text-muted-foreground">
                {v || '·'}
              </div>
            ))}
          </div>
          <div
            className="absolute top-0 left-0 grid h-full grid-rows-[2rem_auto] pr-1.5 text-right text-muted-foreground"
            style={{ width: plot.left }}
          >
            <span className="self-end" title="น้ำมันที่สั่งซื้อในเดือนนั้น หน่วยพันลิตร (kL) · D = ซื้อมากกว่าปกติ">
              Fuel kL
            </span>
            <span className="pt-1" title="จำนวนรถ/เครื่องจักรที่ไม่ซ้ำกันซึ่งมีในรายการ PO ของเดือนนั้น">
              Machines
            </span>
          </div>
        </div>
      )}
      {mine.drivers.length === 0 && (
        <p className="px-4 pt-2 pb-3 text-xs text-muted-foreground">ไม่มีเดือนที่ยอดพุ่งผิดปกติในเหมืองนี้</p>
      )}
      {mine.drivers.length > 0 && (
        <ul className={cn('grid gap-1 px-4 pt-2 pb-3', single ? 'text-sm' : 'text-xs')}>
          {mine.drivers.map((d, i) => (
            <li key={i} className="flex gap-2">
              <span className="w-10 shrink-0 text-muted-foreground">{labels[d.month]}</span>
              <Tag tag={d.tag} color={d.code === 'litres' ? OIL_COLOR : colorOf[d.code] ?? TEXT_MUTED} />
              <span className="min-w-0">
                {d.code === 'litres'
                  ? `น้ำมัน ${num(d.amount / 1000, 0)} พันลิตร (ปกติ ${num(d.usual / 1000, 0)})`
                  : `${names[d.code] ?? d.code} ${millions(d.amount)} ล้าน (ปกติ ${millions(d.usual)})` +
                    (d.product ? ` · รายการใหญ่สุด: ${d.product} ${millions(d.product_amount ?? 0)} ล้าน` : '')}
              </span>
            </li>
          ))}
        </ul>
      )}
    </figure>
  )
}

/** ยอดน้ำมันทั้งช่วงของเหมือง (บาท) */
function mineOil(data: PoSpend, m: PoSpendMine) {
  return sum(data.types.filter((t) => t.is_oil).map((t) => mineTypeTotal(m, t.code)))
}

/** แถวตารางที่กดเพื่อกรองเหมืองได้ (เมาส์ + คีย์บอร์ด) */
function pickRow(code: string, onSelect?: (code: string) => void) {
  if (!onSelect) return {}
  return {
    tabIndex: 0,
    role: 'button',
    onClick: () => onSelect(code),
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        onSelect(code)
      }
    },
    className:
      'cursor-pointer hover:bg-muted/50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring',
  }
}

function MineTypeTable({ data, onSelect }: { data: PoSpend; onSelect?: (code: string) => void }) {
  const totals = data.types.map((t) => sum(data.mines.map((m) => mineTypeTotal(m, t.code))))
  const rows = data.mines.map((m) => {
    const oil = mineOil(data, m)
    return { m, oil, non: m.total - oil, po: sum(m.po.oil) + sum(m.po.non) }
  })
  const all = {
    total: sum(totals),
    oil: sum(rows.map((r) => r.oil)),
    non: sum(rows.map((r) => r.non)),
    po: sum(rows.map((r) => r.po)),
  }
  const pct = (part: number, total: number) => (total ? `${num((part / total) * 100, 0)}%` : '·')
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full min-w-[960px] text-sm tabular-nums">
        <thead className="border-b text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">เหมือง</th>
            {data.types.map((t, i) => (
              <th key={t.code} className="px-3 py-2 text-right font-medium">
                <span className="mr-1 inline-block size-2.5 rounded-sm" style={{ background: typeColor(t.code, i) }} />
                {t.name}
              </th>
            ))}
            <th className="border-l px-3 py-2 text-right font-medium">ไม่ใช่น้ำมัน</th>
            <th className="px-3 py-2 text-right font-semibold text-foreground">รวม</th>
            <th className="px-3 py-2 text-right font-medium">% น้ำมัน</th>
            <th className="px-3 py-2 text-right font-medium">จำนวน PO</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ m, oil, non, po }) => {
            const pick = pickRow(m.code, onSelect)
            return (
              <tr key={m.code} {...pick} className={cn('border-b last:border-0', pick.className)}>
                <td className="px-3 py-1.5">
                  {m.name} <span className="text-muted-foreground">({m.code})</span>
                </td>
                {data.types.map((t) => (
                  <td key={t.code} className="px-3 py-1.5 text-right">
                    {mineTypeTotal(m, t.code) ? millions(mineTypeTotal(m, t.code)) : '·'}
                  </td>
                ))}
                <td className="border-l px-3 py-1.5 text-right">{millions(non)}</td>
                <td className="px-3 py-1.5 text-right font-semibold">{millions(m.total)}</td>
                <td className="px-3 py-1.5 text-right text-muted-foreground">{pct(oil, m.total)}</td>
                <td className="px-3 py-1.5 text-right">{num(po, 0)}</td>
              </tr>
            )
          })}
        </tbody>
        {data.mines.length > 1 && (
          <tfoot className="border-t font-semibold">
            <tr>
              <td className="px-3 py-2">รวม</td>
              {totals.map((v, i) => (
                <td key={i} className="px-3 py-2 text-right">
                  {millions(v)}
                </td>
              ))}
              <td className="border-l px-3 py-2 text-right">{millions(all.non)}</td>
              <td className="px-3 py-2 text-right">{millions(all.total)}</td>
              <td className="px-3 py-2 text-right">{pct(all.oil, all.total)}</td>
              <td className="px-3 py-2 text-right">{num(all.po, 0)}</td>
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}

function PriceChart({
  data,
  labels,
  oilAmount,
  litres,
  note,
}: {
  data: PoSpend
  labels: string[]
  oilAmount: number[]
  litres: number[]
  note: ReturnType<typeof oilPriceNote>
}) {
  const paid = oilAmount.map((v, i) => (litres[i] ? Math.round((v / litres[i]) * 100) / 100 : null))
  return (
    <ChartCard
      title={note?.title ?? 'ราคาต่อลิตร'}
      warnKey="price"
      unit="บาท/ลิตร"
      help={PO_HELP.price}
      aside={note && <DecisionAside note={note} />}
      description="ราคาที่จ่าย = ยอด PO น้ำมัน ÷ ลิตร (รวม VAT) · ราคาตลาด = ดีเซล B7 บางจาก กทม. เฉลี่ยรายเดือน (ไม่รวมภาษีบำรุงท้องถิ่น)"
      empty={paid.every((v) => v === null) && data.market.every((v) => v === null)}
      rows={[['', ...labels], ['ราคาที่จ่ายใน PO', ...paid], ['ราคาตลาด B7', ...data.market]]}
    >
      <Chart
        type="line"
        height={260}
        series={[
          { name: 'ราคาที่จ่ายใน PO', data: paid },
          { name: 'ราคาตลาด B7', data: data.market },
        ]}
        options={baseOptions({
          colors: [OIL_COLOR, MARKET_COLOR],
          stroke: { width: [3, 2], dashArray: [0, 5], curve: 'straight' },
          xaxis: { categories: labels },
          yaxis: { labels: { formatter: (v) => (v == null ? '' : v.toFixed(0)) } },
          tooltip: { shared: true, y: { formatter: (v) => (v == null ? '-' : `${num(v, 2)} บาท`) } },
        })}
      />
    </ChartCard>
  )
}

function LitresTable({ data, labels }: { data: PoSpend; labels: string[] }) {
  const mines = data.mines.filter((m) => sum(m.litres) > 0)
  if (mines.length === 0) return null
  // ราคาเฉลี่ยต่อลิตรของเหมือง = ยอด PO น้ำมัน ÷ ลิตร (ทั้งช่วงที่เลือก)
  const perLitre = (oil: number, litres: number) => (litres ? num(oil / litres, 2) : '·')
  const monthTotals = labels.map((_, i) => sum(mines.map((m) => m.litres[i])))
  const allLitres = sum(monthTotals)
  const allOil = sum(mines.map((m) => mineOil(data, m)))
  return (
    <ChartCard title="ลิตรแยกเหมืองและเดือน" warnKey="litres" unit="พันลิตร" help={PO_HELP.litresTable} description="ไม่แสดงเหมืองที่ไม่มี PO น้ำมัน · เฉลี่ย บาท/ลิตร = ยอด PO น้ำมัน ÷ ลิตร ทั้งช่วงที่เลือก (รวม VAT)">
      <div className="overflow-x-auto px-2 pb-2">
        <table className="w-full min-w-[720px] text-sm tabular-nums">
          <thead className="border-b text-muted-foreground">
            <tr>
              <th className="px-2 py-1.5 text-left font-medium">เหมือง</th>
              {labels.map((l) => (
                <th key={l} className="px-2 py-1.5 text-right font-medium">
                  {l}
                </th>
              ))}
              <th className="px-2 py-1.5 text-right font-semibold text-foreground">รวม</th>
              <th className="border-l px-2 py-1.5 text-right font-medium">เฉลี่ย บาท/ลิตร</th>
            </tr>
          </thead>
          <tbody>
            {mines.map((m) => (
              <tr key={m.code} className="border-b last:border-0">
                <td className="px-2 py-1">{m.name}</td>
                {m.litres.map((v, i) => (
                  <td key={i} className="px-2 py-1 text-right">
                    {v ? num(v / 1000, 1) : '·'}
                  </td>
                ))}
                <td className="px-2 py-1 text-right font-semibold">{num(sum(m.litres) / 1000, 1)}</td>
                <td className="border-l px-2 py-1 text-right">{perLitre(mineOil(data, m), sum(m.litres))}</td>
              </tr>
            ))}
          </tbody>
          {mines.length > 1 && (
            <tfoot className="border-t font-semibold">
              <tr>
                <td className="px-2 py-1.5">รวม</td>
                {monthTotals.map((v, i) => (
                  <td key={i} className="px-2 py-1.5 text-right">
                    {v ? num(v / 1000, 1) : '·'}
                  </td>
                ))}
                <td className="px-2 py-1.5 text-right">{num(allLitres / 1000, 1)}</td>
                <td className="border-l px-2 py-1.5 text-right">{perLitre(allOil, allLitres)}</td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </ChartCard>
  )
}

function BandChart({
  title,
  unit,
  oil,
  non,
  digits = 0,
  note,
  focusLabel,
  help,
}: {
  title: string
  unit: string
  oil: number[]
  non: number[]
  digits?: number
  /** พบ/ควรทำ/วัดผล ข้างกราฟ */
  note?: ReturnType<typeof smallPoNote>
  /** ป้ายบนแท่งช่วงแรก (0–10K) เมื่อ PO ใบเล็กเป็นประเด็น */
  focusLabel?: string | null
  help?: ChartHelp
}) {
  return (
    <ChartCard
      title={title}
      unit={unit}
      help={help}
      rows={[['ช่วงมูลค่า', ...BAND_LABELS], ['PO น้ำมัน', ...oil], ['PO ไม่ใช่น้ำมัน', ...non]]}
      aside={note && <DecisionAside note={note} />}
    >
      <Chart
        type="bar"
        height={260}
        series={[
          { name: 'PO น้ำมัน', data: oil },
          { name: 'PO ไม่ใช่น้ำมัน', data: non },
        ]}
        options={baseOptions({
          chart: { stacked: true },
          colors: [OIL_COLOR, NON_OIL_COLOR],
          xaxis: { categories: BAND_LABELS, labels: { style: { fontSize: '10px' } } },
          yaxis: { labels: { formatter: (v) => num(v, digits) } },
          dataLabels: { enabled: false },
          plotOptions: {
            bar: {
              columnWidth: '65%',
              borderRadius: 3,
              borderRadiusApplication: 'end',
              borderRadiusWhenStacked: 'last',
              dataLabels: {
                total: {
                  enabled: true,
                  formatter: (v) => (Number(v) ? num(Number(v), digits) : ''),
                  style: { fontSize: '10px', fontWeight: 500, color: TEXT },
                },
              },
            },
          },
          tooltip: { y: { formatter: (v) => `${num(v, digits)} ${unit}` } },
          annotations: focusLabel
            ? {
                points: [
                  {
                    x: BAND_LABELS[0],
                    y: oil[0] + non[0],
                    marker: { size: 0, strokeWidth: 0, fillColor: 'transparent', strokeColor: 'transparent' },
                    label: {
                      text: focusLabel,
                      offsetY: -14,
                      borderWidth: 0,
                      style: { background: COLOR.highlight, color: '#fff', fontSize: '11px', fontWeight: 600 },
                    },
                  },
                ],
              }
            : { points: [] },
        })}
      />
    </ChartCard>
  )
}

type Measure = 'cnt' | 'val' | 'pcnt' | 'pval'
type Scope = 'all' | 'oil' | 'non'

function BandTable({ data, onSelect }: { data: PoSpend; onSelect?: (code: string) => void }) {
  const [measure, setMeasure] = useState<Measure>('cnt')
  const [scope, setScope] = useState<Scope>('all')
  const percent = measure === 'pcnt' || measure === 'pval'
  const isValue = measure === 'val' || measure === 'pval'

  /** ค่าจริงของเหมืองต่อช่วง (ใบ หรือ ล้านบาท) */
  const raw = (mine: PoSpendMine) => {
    const key = isValue ? 'val' : 'cnt'
    const parts = scope === 'all' ? [mine.bands.oil, mine.bands.non] : [mine.bands[scope]]
    const values = BAND_LABELS.map((_, i) => sum(parts.map((p) => p[key][i])))
    return isValue ? values.map((v) => v / 1e6) : values
  }
  // เหมืองที่มี PO ในขอบเขตนี้ เรียงจากมากไปน้อย
  const rows = data.mines
    .map((m) => {
      const values = raw(m)
      return { m, values, total: sum(values) }
    })
    .filter((r) => r.total > 0)
    .sort((a, b) => b.total - a.total)
  const columnTotals = BAND_LABELS.map((_, i) => sum(rows.map((r) => r.values[i])))
  const grand = sum(columnTotals)

  const amount = (v: number) => (v === 0 ? '·' : isValue ? num(v, 2) : num(v, 0))
  const share = (v: number, total: number) => {
    const p = total ? (v / total) * 100 : 0
    return p === 0 ? '·' : `${num(p, p < 10 ? 1 : 0)}%`
  }
  // โหมด %: ช่องที่สัดส่วนสูงมีพื้นสีเข้มขึ้น (สูงสุด 40%) มองหาช่วงที่กระจุกได้เร็ว
  const shade = (v: number, total: number) => {
    const p = total ? (v / total) * 100 : 0
    return p > 0 ? { background: `color-mix(in srgb, var(--color-primary) ${Math.min(40, Math.round(p * 0.5))}%, transparent)` } : undefined
  }

  return (
    <div className="rounded-xl border bg-card">
      <div className="px-4 pt-3">
        <ReadHelp help={PO_HELP.bandTable} label="วิธีอ่านตาราง" />
      </div>
      <div className="flex flex-wrap gap-4 px-4 pt-3 text-sm">
        <Segment
          label="แสดง"
          value={measure}
          onChange={setMeasure}
          options={[
            ['cnt', 'จำนวนใบ'],
            ['val', 'ยอด (ล้านบาท)'],
            ['pcnt', '% ของจำนวนใบในเหมือง'],
            ['pval', '% ของยอดในเหมือง'],
          ]}
        />
        <Segment
          label="PO"
          value={scope}
          onChange={setScope}
          options={[
            ['all', 'ทั้งหมด'],
            ['oil', 'น้ำมัน'],
            ['non', 'ไม่ใช่น้ำมัน'],
          ]}
        />
      </div>
      <div className="overflow-x-auto p-2">
        <table className="w-full min-w-[820px] text-sm tabular-nums">
          <thead className="border-b text-muted-foreground">
            <tr>
              <th className="px-2 py-1.5 text-left font-medium">เหมือง</th>
              {BAND_LABELS.map((l) => (
                <th key={l} className="px-2 py-1.5 text-right font-medium">
                  {l}
                </th>
              ))}
              <th className="border-l px-2 py-1.5 text-right font-semibold text-foreground">รวม</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ m, values, total }) => {
              const pick = pickRow(m.code, onSelect)
              return (
                <tr key={m.code} {...pick} className={cn('border-b last:border-0', pick.className)}>
                  <td className="px-2 py-1">
                    {m.name} <span className="text-muted-foreground">({m.code})</span>
                  </td>
                  {values.map((v, i) => (
                    <td key={i} className="px-2 py-1 text-right" style={percent ? shade(v, total) : undefined}>
                      {percent ? share(v, total) : amount(v)}
                    </td>
                  ))}
                  <td className="border-l px-2 py-1 text-right font-semibold">{percent ? '100%' : amount(total)}</td>
                </tr>
              )
            })}
          </tbody>
          {rows.length > 1 && (
            <tfoot className="border-t font-semibold">
              <tr>
                <td className="px-2 py-1.5">รวมทุกเหมือง</td>
                {columnTotals.map((v, i) => (
                  <td key={i} className="px-2 py-1.5 text-right">
                    {percent ? share(v, grand) : amount(v)}
                  </td>
                ))}
                <td className="border-l px-2 py-1.5 text-right">{percent ? '100%' : amount(grand)}</td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </div>
  )
}

function Segment<T extends string>({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: T
  onChange: (v: T) => void
  options: [T, string][]
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-muted-foreground">{label}</span>
      <span className="inline-flex overflow-hidden rounded-md border">
        {options.map(([v, text]) => (
          <button
            key={v}
            type="button"
            aria-pressed={value === v}
            onClick={() => onChange(v)}
            className={cn(
              'px-2.5 py-1 text-xs transition-colors',
              value === v ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
            )}
          >
            {text}
          </button>
        ))}
      </span>
    </div>
  )
}
