import { Download, Loader2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import Chart from 'react-apexcharts'

import { toast } from 'sonner'

import { usePoSpend, useSyncAll, type PoSpend, type PoSpendMine } from '@/api/hooks'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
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
import { TEXT, TEXT_MUTED, baseOptions } from '@/pages/dashboard/chart-theme'
import { MONTHS_SHORT, PERIOD_OPTIONS, periodKey } from '@/pages/dashboard/period'

import { PoSpendInsights } from './PoSpendInsights'

import {
  BAND_LABELS,
  MARKET_COLOR,
  NON_OIL_COLOR,
  OIL_COLOR,
  combineMines,
  millions,
  mineTypeTotal,
  monthLabels,
  monthName,
  poSectionId,
  sum,
  typeColor,
} from './po-spend-data'

const ALL = 'ALL'
const PERIOD_GROUPS = ['', 'ครึ่งปี', 'ไตรมาส', 'เดือน']

export default function PoSpendPage() {
  const me = useCurrentUser()
  const params = useDashboardParams(me)
  const { data, isLoading, error } = usePoSpend(params.company, params.year, params.monthFrom, params.monthTo)
  const sync = useSyncAll()

  // ปุ่ม "อัปเดตข้อมูล" (เฉพาะ superuser) ดึงทุกอย่างจาก webstock เหมือนหน้า Maintenance แล้วบอกผลของยอด PO
  const runSync = () =>
    toast.promise(sync.mutateAsync(), {
      loading: 'กำลังดึงข้อมูลจาก webstock…',
      success: (res) => {
        const summary = (res.result as { summary?: Record<string, boolean> }).summary ?? {}
        return summary.po_spend === false
          ? 'อัปเดตข้อมูลอื่นแล้ว แต่ยอด PO ดึงไม่ได้ (webstock ยังไม่มี API ยอด PO หรือไม่ส่งข้อมูลมา)'
          : 'อัปเดตข้อมูลแล้ว'
      },
      error: (err: Error) => `อัปเดตข้อมูลไม่สำเร็จ: ${err.message}`,
    })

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
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm text-muted-foreground">ใบสั่งซื้อ (PO) จากระบบ Stock</p>
            <h1 className="font-heading text-2xl font-semibold tracking-tight">
              Mine PO Spend · {company?.name ?? params.company}
            </h1>
            <p className="max-w-[80ch] text-sm text-muted-foreground">
              ยอด PO ที่อนุมัติแล้วและไม่ถูกยกเลิก แยกน้ำมัน/ไม่ใช่น้ำมันและประเภทค่าใช้จ่าย
              ยอดเงินรวม VAT เดือนนับตามวันที่ PO
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
          {me.user.is_superuser && (
            <Button
              onClick={runSync}
              disabled={sync.isPending}
              className="bg-signal text-signal-foreground hover:bg-signal/90"
            >
              {sync.isPending ? <Loader2 className="animate-spin" /> : <Download />}
              อัปเดตข้อมูล
            </Button>
          )}
          {data && <PeriodPicker data={data} onChange={params.selectPeriod} />}
          </div>
        </div>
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
        <PoSpendSections
          data={data}
          isAll={params.company === ALL}
          onSelectMine={params.selectCompany}
        />
      )}
    </main>
  )
}

/** ปี + ช่วงเดือน (ตัวเลือกเดียวกับหน้า Maintenance: ทั้งปี / ครึ่งปี / ไตรมาส / เดือน) */
function PeriodPicker({
  data,
  onChange,
}: {
  data: PoSpend
  onChange: (year: number, from: number | null, to: number | null) => void
}) {
  const wholeYear = data.month_from === 1 && data.month_to === data.last_month
  const range = { from: data.month_from, to: data.month_to }
  const selected = periodKey(range, data.last_month, wholeYear)
  const customLabel =
    range.from === range.to
      ? MONTHS_SHORT[range.from - 1]
      : `${MONTHS_SHORT[range.from - 1]}–${MONTHS_SHORT[range.to - 1]}`
  return (
    <div role="group" aria-label="ช่วงเวลา" className="flex flex-wrap items-center gap-2 text-sm">
      <span>ปี</span>
      <Select
        value={String(data.year)}
        onValueChange={(v) => {
          const y = Number(v)
          // ปีใหม่ยังไม่ถึงช่วงที่เลือก (เช่น ปีปัจจุบัน) -> กลับไปดูทั้งปี
          if (wholeYear || y > data.year) onChange(y, null, null)
          else onChange(y, range.from, range.to)
        }}
      >
        <SelectTrigger className="w-24" aria-label="เลือกปี">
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
      <span>เดือน</span>
      <Select
        value={selected}
        onValueChange={(key) => {
          const o = PERIOD_OPTIONS.find((p) => p.key === key)
          if (!o) return
          if (o.key === 'all') onChange(data.year, null, null)
          else onChange(data.year, o.from, Math.min(o.to, data.last_month))
        }}
      >
        <SelectTrigger className="w-52" aria-label="เลือกช่วงเดือน">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {selected === 'custom' && (
            <SelectItem value="custom" disabled>
              {customLabel}
            </SelectItem>
          )}
          {PERIOD_GROUPS.map((group) => (
            <SelectGroup key={group || 'all'}>
              {group && <SelectLabel>{group}</SelectLabel>}
              {PERIOD_OPTIONS.filter((o) => o.group === group).map((o) => (
                <SelectItem key={o.key} value={o.key} disabled={o.from > data.last_month}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectGroup>
          ))}
        </SelectContent>
      </Select>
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
  return (
    <KpiStrip>
      <Kpi headline label="ยอด PO ทั้งหมด" value={millions(total)} unit="ล้านบาท" />
      <Kpi
        label="PO น้ำมัน"
        value={millions(oil)}
        unit="ล้านบาท"
        note={total ? `${num((oil / total) * 100, 0)}% ของยอดทั้งหมด` : undefined}
      />
      <Kpi label="PO ไม่ใช่น้ำมัน" value={millions(total - oil)} unit="ล้านบาท" />
      <Kpi
        label="จำนวน PO"
        value={num(poOil + poNon, 0)}
        unit="ใบ"
        note={`น้ำมัน ${num(poOil, 0)} · อื่น ๆ ${num(poNon, 0)}`}
      />
      <Kpi
        label="ราคาน้ำมันที่จ่ายเฉลี่ย"
        value={num(paid, 2)}
        unit="บาท/ลิตร"
        note={`${num(litres / 1000, 0)} พันลิตร · ตลาด B7 เฉลี่ย ${num(marketAvg, 2)}`}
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
  const partialNote = data.partial_month
    ? `* ${monthName(data.months[data.months.length - 1])} ยังไม่จบเดือน`
    : undefined

  return (
    <>
      <PoSpendInsights items={data.insights ?? []} isAll={isAll} onSelectMine={onSelectMine} />

      <Section id={poSectionId('types')} title="1 · ยอด PO รายเดือน แยกตามประเภทค่าใช้จ่าย">
        <ChartCard
          title="ยอด PO รายเดือน"
          unit="ล้านบาท"
          description={partialNote}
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
              tooltip: { y: { formatter: (v) => `${num(v, 0)} บาท` } },
            })}
          />
        </ChartCard>
      </Section>

      {isAll && data.mines.length > 1 && (
        <Section
          id={poSectionId('mines')}
          title="2 · แยกตามเหมือง"
          description="ยอดที่ไม่ใช่น้ำมันแยกประเภท (ล้านบาท) แต่ละเหมืองใช้สเกลของตัวเอง ตัวอักษรต่อท้ายเดือน = ประเภทที่ยอดพุ่งในเดือนนั้น"
        >
          <TagKey data={data} />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
            {data.mines.map((mine) => (
              <MinePanel key={mine.code} data={data} mine={mine} labels={labels} onSelect={onSelectMine} />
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
        title="4 · ยอด PO ตามเหมืองและประเภทค่าใช้จ่าย"
        description={isAll ? 'ล้านบาท ทุกเดือน · กดแถวเพื่อดูเฉพาะเหมืองนั้น' : 'ล้านบาท ทุกเดือน'}
      >
        <MineTypeTable data={data} onSelect={isAll ? onSelectMine : undefined} />
      </Section>

      <Section id={poSectionId('oil')} title="5 · น้ำมัน: ลิตรที่ซื้อ และราคาที่จ่าย">
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartCard
            title="น้ำมันที่ซื้อ"
            unit="พันลิตร"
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
          <PriceChart data={data} labels={labels} oilAmount={c.oilAmount} litres={c.litres} />
        </div>
        <LitresTable data={data} labels={labels} />
      </Section>

      <Section
        id={poSectionId('bands')}
        title="6 · PO ตามช่วงมูลค่า"
        description="จัด PO แต่ละใบลงช่วงตามยอดรวมทั้งสิ้น (รวม VAT) ขอบบนนับอยู่ในช่วงนั้น"
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <BandChart title="จำนวน PO ต่อช่วง" unit="ใบ" oil={c.bands.oil.cnt} non={c.bands.non.cnt} />
          <BandChart
            title="ยอด PO ต่อช่วง"
            unit="ล้านบาท"
            oil={c.bands.oil.val.map((v) => v / 1e6)}
            non={c.bands.non.val.map((v) => v / 1e6)}
            digits={2}
          />
        </div>
        {isAll && data.mines.length > 1 && <BandTable data={data} />}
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
}: {
  data: PoSpend
  mine: PoSpendMine
  labels: string[]
  onSelect: (code: string) => void
}) {
  const nonOil = data.types.filter((t) => !t.is_oil)
  const names = Object.fromEntries(data.types.map((t) => [t.code, t.name]))
  const colorOf = Object.fromEntries(data.types.map((t, i) => [t.code, typeColor(t.code, i)]))
  const tagged = labels.map((label, i) => {
    const tags = mine.drivers.filter((d) => d.month === i).map((d) => d.tag)
    return tags.length ? `${label} ${tags.join('')}` : label
  })
  // ทศนิยมของแกนเท่ากันทั้งกราฟ ตามยอดสูงสุดของเหมือง (เหมืองยอดน้อยไม่ขึ้นเป็น 0.0 ทุกช่อง)
  const monthly = labels.map((_, i) => sum(nonOil.map((t) => mine.types[t.code][i])))
  const peak = Math.max(0, ...monthly) / 1e6
  const digits = peak >= 1 ? 1 : peak >= 0.1 ? 2 : 3
  return (
    <figure className="m-0 flex min-w-0 flex-col rounded-xl border bg-card">
      <figcaption className="flex items-baseline justify-between gap-2 px-4 pt-3">
        <button
          type="button"
          className="text-left font-semibold hover:underline"
          onClick={() => onSelect(mine.code)}
        >
          {mine.name} <span className="font-normal text-muted-foreground">({mine.code})</span>
        </button>
        <span className="text-xs text-muted-foreground">
          ไม่ใช่น้ำมันปกติ {millions(mine.nf_med)} ล้าน/เดือน
        </span>
      </figcaption>
      <Chart
        type="bar"
        height={200}
        series={nonOil.map((t) => ({ name: t.name, data: mine.types[t.code].map((v) => v / 1e6) }))}
        options={baseOptions({
          chart: { stacked: true, sparkline: { enabled: false } },
          colors: nonOil.map((t) => colorOf[t.code]),
          legend: { show: false },
          xaxis: { categories: tagged, labels: { style: { fontSize: '10px' } } },
          yaxis: {
            min: 0,
            tickAmount: 4,
            labels: { formatter: (v) => (v == null ? '' : v.toFixed(digits)) },
          },
          dataLabels: { enabled: false },
          plotOptions: { bar: { columnWidth: '65%' } },
          tooltip: { y: { formatter: (v) => (v == null ? '-' : `${num(v * 1e6, 0)} บาท`) } },
        })}
      />
      <div className="overflow-x-auto overflow-y-hidden px-4 text-xs tabular-nums">
        <table className="w-full border-collapse">
          <tbody>
            <tr>
              <th className="pr-2 text-left font-normal text-muted-foreground">พันลิตร</th>
              {mine.litres.map((v, i) => (
                <td key={i} className="px-1 text-right" style={{ color: OIL_COLOR }}>
                  {v ? num(v / 1000, 0) : '·'}
                </td>
              ))}
            </tr>
            <tr>
              <th className="pr-2 text-left font-normal text-muted-foreground">เครื่องจักร</th>
              {mine.machines.map((v, i) => (
                <td key={i} className="px-1 text-right text-muted-foreground">
                  {v || '·'}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      {mine.drivers.length > 0 && (
        <ul className="grid gap-1 px-4 pt-2 pb-3 text-xs">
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

function MineTypeTable({ data, onSelect }: { data: PoSpend; onSelect?: (code: string) => void }) {
  const totals = data.types.map((t) => sum(data.mines.map((m) => mineTypeTotal(m, t.code))))
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full min-w-[720px] text-sm tabular-nums">
        <thead className="border-b text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">เหมือง</th>
            {data.types.map((t, i) => (
              <th key={t.code} className="px-3 py-2 text-right font-medium">
                <span className="mr-1 inline-block size-2.5 rounded-sm" style={{ background: typeColor(t.code, i) }} />
                {t.name}
              </th>
            ))}
            <th className="px-3 py-2 text-right font-semibold text-foreground">รวม</th>
          </tr>
        </thead>
        <tbody>
          {data.mines.map((m) => (
            <tr
              key={m.code}
              className={cn('border-b last:border-0', onSelect && 'cursor-pointer hover:bg-muted/50')}
              onClick={onSelect ? () => onSelect(m.code) : undefined}
            >
              <td className="px-3 py-1.5">
                {m.name} <span className="text-muted-foreground">({m.code})</span>
              </td>
              {data.types.map((t) => (
                <td key={t.code} className="px-3 py-1.5 text-right">
                  {mineTypeTotal(m, t.code) ? millions(mineTypeTotal(m, t.code)) : '·'}
                </td>
              ))}
              <td className="px-3 py-1.5 text-right font-semibold">{millions(m.total)}</td>
            </tr>
          ))}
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
              <td className="px-3 py-2 text-right">{millions(sum(totals))}</td>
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
}: {
  data: PoSpend
  labels: string[]
  oilAmount: number[]
  litres: number[]
}) {
  const paid = oilAmount.map((v, i) => (litres[i] ? Math.round((v / litres[i]) * 100) / 100 : null))
  return (
    <ChartCard
      title="ราคาต่อลิตร"
      unit="บาท/ลิตร"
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
  return (
    <ChartCard title="ลิตรแยกเหมืองและเดือน" unit="พันลิตร" description="ไม่แสดงเหมืองที่ไม่มี PO น้ำมัน">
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
              </tr>
            ))}
          </tbody>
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
}: {
  title: string
  unit: string
  oil: number[]
  non: number[]
  digits?: number
}) {
  return (
    <ChartCard
      title={title}
      unit={unit}
      rows={[['ช่วงมูลค่า', ...BAND_LABELS], ['PO น้ำมัน', ...oil], ['PO ไม่ใช่น้ำมัน', ...non]]}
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
        })}
      />
    </ChartCard>
  )
}

type Measure = 'cnt' | 'val' | 'pcnt' | 'pval'
type Scope = 'all' | 'oil' | 'non'

function BandTable({ data }: { data: PoSpend }) {
  const [measure, setMeasure] = useState<Measure>('cnt')
  const [scope, setScope] = useState<Scope>('all')

  const rowOf = (mine: PoSpendMine) => {
    const key = measure === 'cnt' || measure === 'pcnt' ? 'cnt' : 'val'
    const parts = scope === 'all' ? [mine.bands.oil, mine.bands.non] : [mine.bands[scope]]
    const values = BAND_LABELS.map((_, i) => sum(parts.map((p) => p[key][i])))
    if (measure === 'pcnt' || measure === 'pval') {
      const total = sum(values)
      return values.map((v) => (total ? (v / total) * 100 : 0))
    }
    return key === 'val' ? values.map((v) => v / 1e6) : values
  }
  const fmt = (v: number) =>
    v === 0 ? '·' : measure === 'cnt' ? num(v, 0) : measure === 'val' ? num(v, 2) : `${num(v, 0)}%`

  return (
    <div className="rounded-xl border bg-card">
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
            </tr>
          </thead>
          <tbody>
            {data.mines.map((m) => (
              <tr key={m.code} className="border-b last:border-0">
                <td className="px-2 py-1">{m.name}</td>
                {rowOf(m).map((v, i) => (
                  <td key={i} className="px-2 py-1 text-right">
                    {fmt(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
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
