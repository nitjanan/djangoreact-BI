import { ArrowRight, ChevronDown, CircleAlert, Info, TrendingDown, TriangleAlert, type LucideIcon } from 'lucide-react'
import { useId, useState, type ReactNode } from 'react'

import type { PoSpendInsight } from '@/api/hooks'
import { cn } from '@/lib/utils'
import { Section } from '@/pages/dashboard/Section'

import { poSectionId } from './po-spend-data'

type Severity = PoSpendInsight['severity']

/**
 * สีของแต่ละระดับ (สีทึบ = เด่น อ่านระดับได้ก่อนอ่านข้อความ)
 * ส้มปะการังเข้ม #c4462a แทน --signal เพราะตัวหนังสือขาวบน #ff7a59 อ่านยาก (contrast ไม่ถึง 4.5)
 */
const SEVERITY: Record<
  Severity,
  {
    label: string
    short: string
    icon: LucideIcon
    solid: string
    value: string
    bar: string
  }
> = {
  high: {
    label: 'ต้องดูด่วน',
    short: 'ด่วน',
    icon: CircleAlert,
    solid: 'bg-[#c4462a] text-white',
    value: 'text-[#a33a1c]',
    bar: 'shadow-[inset_4px_0_0_#c4462a]',
  },
  medium: {
    label: 'ควรตรวจสอบ',
    short: 'ตรวจ',
    icon: TriangleAlert,
    solid: 'bg-[#eda100] text-[#3d2900]',
    value: 'text-[#7a5300]',
    bar: 'shadow-[inset_4px_0_0_#eda100]',
  },
  good: {
    label: 'ดี',
    short: 'ดี',
    icon: TrendingDown,
    solid: 'bg-primary text-primary-foreground',
    value: 'text-primary',
    bar: 'shadow-[inset_4px_0_0_var(--color-primary)]',
  },
  info: {
    label: 'ข้อสังเกต',
    short: 'สังเกต',
    icon: Info,
    solid: 'bg-muted text-muted-foreground',
    value: 'text-foreground',
    bar: 'shadow-[inset_4px_0_0_var(--color-border)]',
  },
}

/** ระดับที่แสดงเป็นแถวทันที ที่เหลือ (ดี / ข้อสังเกต) พับไว้ใต้ "อีก N ข้อ" */
const URGENT: Severity[] = ['high', 'medium']

const SECTION_LABEL: Record<string, string> = {
  types: 'หัวข้อ 1',
  mines: 'หัวข้อ 2',
  table: 'หัวข้อ 4',
  oil: 'หัวข้อ 5',
  bands: 'หัวข้อ 6',
}

function scrollToSection(section: string) {
  const el = document.getElementById(poSectionId(section))
  if (!el) return
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
}

/**
 * สรุปและข้อสังเกตอัตโนมัติ (คำนวณตามกฎที่ backend: dbapp/services/po_spend_insights.py)
 * แบบพีระมิด: เรื่องสำคัญที่สุดเป็นการ์ดใหญ่ (พบ / ควรทำ / ไปที่) ที่เหลือเป็นรายการสั้น กดเพื่อดูรายละเอียด
 * รายการเรียงตามความรุนแรงมาจาก backend แล้ว
 */
export function PoSpendInsights({
  items,
  isAll,
  onSelectMine,
}: {
  items: PoSpendInsight[]
  isAll: boolean
  onSelectMine: (code: string) => void
}) {
  const [showAll, setShowAll] = useState(false)
  // กดกล่องนับ = ดูเฉพาะระดับนั้น (กดซ้ำเพื่อล้าง) · เปลี่ยนเหมือง/ช่วงเวลาแล้วระดับนั้นไม่มี = กลับไปดูทั้งหมด
  const [picked, setPicked] = useState<Severity | null>(null)
  const filter = picked && items.some((it) => it.severity === picked) ? picked : null
  const list = filter ? items.filter((it) => it.severity === filter) : items
  const [lead, ...rest] = list
  const shown = filter ? rest : rest.filter((it) => URGENT.includes(it.severity))
  const folded = filter ? [] : rest.filter((it) => !URGENT.includes(it.severity))
  const rows = showAll ? rest : shown

  return (
    <Section title="สรุปและข้อสังเกต" description="คำนวณจากตัวเลขในหน้านี้ตามกฎ เทียบกับเดือนปกติของแต่ละเหมือง">
      {!lead ? (
        <p className="rounded-xl border bg-card px-4 py-3 text-sm text-muted-foreground">ยังไม่มีเรื่องที่ต้องระวังในช่วงนี้</p>
      ) : (
        <div className="grid gap-3">
          <Counts items={items} filter={filter} onFilter={setPicked} />
          {filter && (
            <p className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
              แสดงเฉพาะ {SEVERITY[filter].label} {list.length} ข้อ
              <button
                type="button"
                onClick={() => setPicked(null)}
                className="font-medium text-primary hover:underline"
              >
                ดูทั้งหมด {items.length} ข้อ
              </button>
            </p>
          )}
          <LeadCard item={lead} total={list.length} isAll={isAll} onSelectMine={onSelectMine} />
          {rest.length > 0 && (
            <ul className="divide-y overflow-hidden rounded-xl border bg-card">
              {rows.map((it, i) => (
                <InsightRow key={i} item={it} isAll={isAll} onSelectMine={onSelectMine} />
              ))}
              {folded.length > 0 && (
                <li>
                  <button
                    type="button"
                    onClick={() => setShowAll((v) => !v)}
                    aria-expanded={showAll}
                    className="flex w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-sm text-muted-foreground hover:bg-muted/50"
                  >
                    {showAll ? 'ซ่อนข้อสังเกตทั่วไป' : `+ ข้อสังเกตทั่วไปอีก ${folded.length} ข้อ`}
                    <ChevronDown className={cn('size-4 transition-transform', showAll && 'rotate-180')} aria-hidden />
                  </button>
                </li>
              )}
            </ul>
          )}
        </div>
      )}
    </Section>
  )
}

/** ตัวนับเรื่องแต่ละระดับ: ด่วน / ควรตรวจสอบ / (ดี) / ข้อสังเกต · กดเพื่อกรอง กดซ้ำเพื่อล้าง */
function Counts({
  items,
  filter,
  onFilter,
}: {
  items: PoSpendInsight[]
  filter: Severity | null
  onFilter: (s: Severity | null) => void
}) {
  const count = (s: Severity) => items.filter((it) => it.severity === s).length
  const tiles: Severity[] = ['high', 'medium', ...(count('good') ? (['good'] as const) : []), 'info']
  return (
    <ul className={cn('grid gap-2', tiles.length === 4 ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-3')}>
      {tiles.map((s) => {
        const n = count(s)
        const sev = SEVERITY[s]
        const Icon = sev.icon
        const active = filter === s
        const body = (
          <>
            <span>
              <span className="block font-heading text-2xl leading-tight font-semibold tabular-nums">{n}</span>
              <span className="text-xs font-medium">{sev.label}</span>
            </span>
            <Icon className="hidden size-5 opacity-80 sm:block" aria-hidden />
          </>
        )
        const look = cn(
          'flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left',
          n && s !== 'info' ? sev.solid : 'border bg-card text-muted-foreground',
        )
        return (
          <li key={s}>
            {n ? (
              <button
                type="button"
                onClick={() => onFilter(active ? null : s)}
                aria-pressed={active}
                title={active ? 'กดอีกครั้งเพื่อดูทั้งหมด' : `ดูเฉพาะ${sev.label}`}
                className={cn(
                  look,
                  'transition hover:brightness-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                  active && 'ring-2 ring-foreground ring-offset-2 ring-offset-background',
                  filter && !active && 'opacity-50',
                )}
              >
                {body}
              </button>
            ) : (
              // ไม่มีเรื่องในระดับนี้: ไม่ใช่ปุ่ม (กดแล้วไม่มีอะไรให้ดู)
              <div className={cn(look, filter && 'opacity-50')}>{body}</div>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function SeverityPill({ severity, short }: { severity: Severity; short?: boolean }) {
  const sev = SEVERITY[severity]
  const Icon = sev.icon
  return (
    <span
      className={cn('inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium', sev.solid)}
    >
      <Icon className="size-3.5" aria-hidden />
      {short ? sev.short : sev.label}
    </span>
  )
}

/** ปุ่มไปที่เหมือง / หัวข้อที่เกี่ยวข้อง */
function Links({
  item,
  isAll,
  onSelectMine,
}: {
  item: PoSpendInsight
  isAll: boolean
  onSelectMine: (code: string) => void
}) {
  const mine = item.mine && isAll
  const section = item.section && SECTION_LABEL[item.section]
  if (!mine && !section) return null
  return (
    <span className="flex flex-wrap gap-x-3 gap-y-1">
      {mine && (
        <button
          type="button"
          onClick={() => onSelectMine(item.mine!)}
          className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
        >
          ดูเฉพาะเหมืองนี้ <ArrowRight className="size-3.5" aria-hidden />
        </button>
      )}
      {section && (
        <button
          type="button"
          onClick={() => scrollToSection(item.section!)}
          className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
        >
          ดู{section} <ArrowRight className="size-3.5" aria-hidden />
        </button>
      )}
    </span>
  )
}

/** ตัวเลข + หน่วย ในข้อความ detail (ทำตัวหนาให้สะดุดตา) เช่น 7.52 ล้านบาท, 40.21 บาท/ลิตร, +8% */
const AMOUNT = /([+-]?\d[\d,]*(?:\.\d+)?\s*(?:ล้านบาท|ล้าน|พันลิตร|บาท\/ลิตร|บาท|ใบ|%))/

/**
 * แยก detail จาก backend เป็นข้อสั้น ๆ: คั่นด้วย " · " และรายการหลายเหมือง "ชื่อ X (ปกติ Y), ชื่อ ..."
 * ข้อที่ขึ้นต้นด้วย "หัวข้อ: ..." แยกหัวข้อออกมาเป็นตัวจาง
 */
function splitDetail(detail: string) {
  return detail
    .split(' · ')
    .flatMap((part) => part.split(/(?<=\)),\s+/))
    .map((part) => {
      const colon = part.indexOf(': ')
      return colon > 0 && colon < 30
        ? { label: part.slice(0, colon), text: part.slice(colon + 2) }
        : { label: '', text: part }
    })
    .filter((f) => f.text)
}

function Emphasis({ text }: { text: string }) {
  return (
    <>
      {text.split(AMOUNT).map((piece, i) =>
        i % 2 ? (
          <strong key={i} className="font-semibold whitespace-nowrap text-foreground tabular-nums">
            {piece}
          </strong>
        ) : (
          piece
        ),
      )}
    </>
  )
}

/** "พบ" เป็นข้อ ๆ ตัวเลขตัวหนา */
function Facts({ detail }: { detail: string }) {
  const facts = splitDetail(detail)
  if (facts.length === 1 && !facts[0].label) return <Emphasis text={facts[0].text} />
  return (
    <ul className="grid gap-1">
      {facts.map((f, i) => (
        <li key={i} className="flex gap-2">
          <span className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground" aria-hidden />
          <span>
            {f.label && <span className="text-muted-foreground">{f.label}: </span>}
            <Emphasis text={f.text} />
          </span>
        </li>
      ))}
    </ul>
  )
}

/** พบ / ควรทำ / ไปที่ ของข้อสังเกต 1 ข้อ · wide = วางเป็นคอลัมน์ข้างกัน (การ์ดหลัก) */
function Breakdown({
  item,
  isAll,
  onSelectMine,
  wide,
}: {
  item: PoSpendInsight
  isAll: boolean
  onSelectMine: (code: string) => void
  wide?: boolean
}) {
  const links = Boolean(item.section || (item.mine && isAll))
  const rows: [string, ReactNode][] = [
    ['พบ', <Facts detail={item.detail} />],
    ...(item.hint ? ([['ควรทำ', item.hint]] as [string, ReactNode][]) : []),
    ...(links
      ? ([['ไปที่', <Links item={item} isAll={isAll} onSelectMine={onSelectMine} />]] as [string, ReactNode][])
      : []),
  ]
  return (
    <dl
      className={cn(
        'grid gap-3 text-sm leading-relaxed',
        wide
          ? 'md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_auto] md:gap-6'
          : 'sm:grid-cols-[4.5rem_minmax(0,1fr)] sm:gap-x-4 sm:gap-y-2.5',
      )}
    >
      {rows.map(([k, v]) => (
        <div key={k} className={cn(!wide && 'sm:contents')}>
          <dt className={cn('text-xs font-semibold text-muted-foreground', !wide && 'sm:pt-0.5')}>{k}</dt>
          <dd className="mt-0.5 sm:mt-0">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

function LeadCard({
  item,
  total,
  isAll,
  onSelectMine,
}: {
  item: PoSpendInsight
  total: number
  isAll: boolean
  onSelectMine: (code: string) => void
}) {
  const urgent = URGENT.includes(item.severity)
  const sev = SEVERITY[item.severity]
  const Icon = sev.icon
  return (
    <article className="overflow-hidden rounded-xl border bg-card">
      <header className={cn('flex flex-wrap items-center justify-between gap-2 px-5 py-2 text-sm', sev.solid)}>
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <Icon className="size-4" aria-hidden />
          {sev.label}
          {urgent && <span className="font-normal opacity-90">· เรื่องที่ต้องดูก่อน</span>}
        </span>
        <span className="text-xs opacity-90">1 จาก {total} ข้อ</span>
      </header>
      <div className="grid gap-3 px-5 py-4">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <h3 className="max-w-[60ch] font-sans text-lg leading-snug font-semibold">{item.title}</h3>
          {item.value && (
            <div className="text-right">
              <div className={cn('font-heading text-3xl leading-none font-semibold tabular-nums', sev.value)}>
                {item.value}
              </div>
              {item.value_note && <div className="mt-1 text-xs text-muted-foreground">{item.value_note}</div>}
            </div>
          )}
        </div>
        <div className="border-t pt-3">
          <Breakdown item={item} isAll={isAll} onSelectMine={onSelectMine} wide />
        </div>
      </div>
    </article>
  )
}

function InsightRow({
  item,
  isAll,
  onSelectMine,
}: {
  item: PoSpendInsight
  isAll: boolean
  onSelectMine: (code: string) => void
}) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const sev = SEVERITY[item.severity]
  return (
    <li className={sev.bar}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={id}
        className="grid w-full grid-cols-[auto_minmax(0,1fr)_auto_auto] items-center gap-3 px-4 py-2.5 text-left text-sm hover:bg-muted/50"
      >
        <SeverityPill severity={item.severity} short />
        <span className="line-clamp-2 font-medium">{item.title}</span>
        <span className="text-right">
          <span className={cn('block font-semibold tabular-nums', sev.value)}>{item.value}</span>
          {item.value_note && <span className="hidden text-xs text-muted-foreground sm:block">{item.value_note}</span>}
        </span>
        <ChevronDown
          className={cn('size-4 text-muted-foreground transition-transform', open && 'rotate-180')}
          aria-hidden
        />
      </button>
      {open && (
        <div id={id} className="border-t border-dashed bg-muted/30 px-4 py-3.5">
          <Breakdown item={item} isAll={isAll} onSelectMine={onSelectMine} />
        </div>
      )}
    </li>
  )
}
