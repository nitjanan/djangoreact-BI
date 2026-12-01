import { ArrowRight, CircleAlert, Info, TrendingDown, TriangleAlert, type LucideIcon } from 'lucide-react'

import type { PoSpendInsight } from '@/api/hooks'
import { cn } from '@/lib/utils'
import { Section } from '@/pages/dashboard/Section'

import { poSectionId } from './po-spend-data'

const SEVERITY: Record<PoSpendInsight['severity'], { label: string; icon: LucideIcon; tone: string; accent: string }> = {
  high: {
    label: 'ต้องดูด่วน',
    icon: CircleAlert,
    tone: 'bg-signal/15 text-[#a33a1c]',
    accent: 'shadow-[inset_3px_0_0_var(--color-signal)]',
  },
  medium: {
    label: 'ควรตรวจสอบ',
    icon: TriangleAlert,
    tone: 'bg-[#eda100]/15 text-[#7a5300]',
    accent: 'shadow-[inset_3px_0_0_#eda100]',
  },
  good: {
    label: 'ดี',
    icon: TrendingDown,
    tone: 'bg-primary/10 text-primary',
    accent: 'shadow-[inset_3px_0_0_var(--color-primary)]',
  },
  info: {
    label: 'ข้อสังเกต',
    icon: Info,
    tone: 'bg-muted text-muted-foreground',
    accent: 'shadow-[inset_3px_0_0_var(--color-border)]',
  },
}

const SECTION_LABEL: Record<string, string> = {
  types: 'ดูหัวข้อ 1',
  mines: 'ดูหัวข้อ 2',
  table: 'ดูหัวข้อ 4',
  oil: 'ดูหัวข้อ 5',
  bands: 'ดูหัวข้อ 6',
}

function scrollToSection(section: string) {
  const el = document.getElementById(poSectionId(section))
  if (!el) return
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
}

/**
 * สรุปและข้อสังเกตอัตโนมัติ (คำนวณตามกฎที่ backend: dbapp/services/po_spend_insights.py)
 * การ์ดแต่ละใบ: เกิดอะไรขึ้น -> ตัวเลขประกอบ -> ควรดูอะไรต่อ -> ปุ่มไปที่เหมือง/หัวข้อที่เกี่ยวข้อง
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
  return (
    <Section title="สรุปและข้อสังเกต" description="คำนวณจากตัวเลขในหน้านี้ตามกฎ เทียบกับเดือนปกติของแต่ละเหมือง">
      {items.length === 0 ? (
        <p className="rounded-xl border bg-card px-4 py-3 text-sm text-muted-foreground">
          ยังไม่มีเรื่องที่ต้องระวังในช่วงนี้
        </p>
      ) : (
        <ul className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {items.map((it, i) => {
            const sev = SEVERITY[it.severity]
            const Icon = sev.icon
            return (
              <li key={i} className={cn('flex flex-col gap-2 rounded-xl border bg-card px-4 py-3', sev.accent)}>
                <div className="flex items-start gap-2">
                  <span className={cn('inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium', sev.tone)}>
                    <Icon className="size-3.5" aria-hidden />
                    {sev.label}
                  </span>
                  <h3 className="font-sans text-sm font-semibold leading-snug">{it.title}</h3>
                </div>
                <p className="text-sm text-muted-foreground">{it.detail}</p>
                {(it.hint || it.section || (it.mine && isAll)) && (
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                    {it.hint && <span className="text-foreground">ควรดู: {it.hint}</span>}
                    {it.mine && isAll && (
                      <button
                        type="button"
                        onClick={() => onSelectMine(it.mine!)}
                        className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                      >
                        ดูเฉพาะเหมืองนี้ <ArrowRight className="size-3.5" aria-hidden />
                      </button>
                    )}
                    {it.section && SECTION_LABEL[it.section] && (
                      <button
                        type="button"
                        onClick={() => scrollToSection(it.section!)}
                        className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                      >
                        {SECTION_LABEL[it.section]} <ArrowRight className="size-3.5" aria-hidden />
                      </button>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </Section>
  )
}
