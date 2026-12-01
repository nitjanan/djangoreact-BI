import { ChevronDown, Clock } from 'lucide-react'

import type { Schemas } from '@/api/client'
import { cn } from '@/lib/utils'

type Freshness = Schemas['MillFreshness']

const DAY_MS = 86_400_000
/** ไม่ได้คีย์เกินนี้ = น่าจะเลิกเดินแล้ว พับไว้ ไม่นับเป็นข้อมูลค้าง */
const RETIRED_DAYS = 365
const BAD = 'border-[#a83a1c]/40 bg-[#a83a1c]/5 text-[#a83a1c] dark:border-[#ff9b80]/40 dark:text-[#ff9b80]'

/** "2026-09-19" -> 19 ก.ย. 2569 (อ่านเป็นวันที่ท้องถิ่น ไม่ใช่ UTC) */
const thDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('th-TH', { day: 'numeric', month: 'short', year: 'numeric' })

/**
 * ข้อมูลผลิตสดแค่ไหน: วันที่คีย์ล่าสุดของแต่ละโรงโม่ + เวลา sync webweight ล่าสุด
 * แยกให้เห็นว่าข้อมูลค้างเพราะ sync ไม่ได้รัน หรือเพราะยังไม่ได้คีย์ใน webweight
 */
export function Freshness({ data }: { data: Freshness | undefined }) {
  // response เก่าใน cache อาจยังไม่มี freshness
  if (!data || data.sites.length === 0) return null
  const today = new Date(`${data.today}T00:00:00`)
  const synced = data.synced_at ? new Date(data.synced_at) : null
  const syncDays = synced ? Math.floor((today.getTime() - synced.getTime()) / DAY_MS) + 1 : null
  const syncStale = syncDays == null || syncDays > 1
  const active = data.sites.filter((s) => s.days_behind <= RETIRED_DAYS)
  const retired = data.sites.filter((s) => s.days_behind > RETIRED_DAYS)
  const stale = active.filter((s) => s.stale)
  const oldest = active.reduce<Freshness['sites'][number] | null>(
    (a, s) => (a == null || s.days_behind > a.days_behind ? s : a),
    null,
  )

  let message: string
  if (syncStale) {
    message = synced
      ? `sync จาก webweight ไม่ได้รันมา ${syncDays} วัน ข้อมูลในหน้านี้อาจไม่ครบ — รัน sync_webweight`
      : 'ยังไม่เคย sync ข้อมูลผลิตจาก webweight — รัน sync_webweight'
  } else if (stale.length > 0) {
    message = `${stale.length} จาก ${active.length} โรงไม่มีข้อมูลผลิตเกิน ${data.stale_days} วัน — sync ทำงานปกติ แต่ยังไม่ได้คีย์ใน webweight ตัวเลขช่วงหลังจึงยังไม่ครบ`
  } else {
    message = 'ทุกโรงมีข้อมูลผลิตเป็นปัจจุบัน'
  }
  const warn = syncStale || stale.length > 0

  return (
    <section
      aria-label="ความสดของข้อมูลผลิต"
      className={cn('grid gap-3 rounded-xl border bg-card px-4 py-3', warn && BAD)}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="flex items-center gap-2 font-semibold">
          <Clock className="size-4 shrink-0" aria-hidden />
          {message}
        </p>
        <p className="text-sm text-muted-foreground">
          sync ล่าสุด{' '}
          {synced ? (
            <time dateTime={data.synced_at!} className="tabular-nums">
              {synced.toLocaleString('th-TH', {
                day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
              })}{' '}
              น.
            </time>
          ) : (
            'ยังไม่เคย'
          )}
        </p>
      </div>
      {/* รายโรงพับไว้ก่อน (โรงเยอะจะกินที่หลายบรรทัด) */}
      <details className="group text-sm">
        <summary className="flex cursor-pointer list-none items-center gap-1 text-muted-foreground hover:text-foreground [&::-webkit-details-marker]:hidden">
          <ChevronDown className="size-4 transition-transform group-open:rotate-180" aria-hidden />
          ดูวันที่คีย์ล่าสุดรายโรง ({active.length} โรง
          {oldest && oldest.stale ? ` · ค้างนานสุด ${oldest.name} ${oldest.days_behind} วัน` : ''}
          {retired.length > 0 ? ` · เลิกเดินแล้ว ${retired.length} โรง` : ''})
        </summary>
        <div className="grid gap-3 pt-2">
          <SiteList sites={active} label="วันที่คีย์ข้อมูลผลิตล่าสุดของแต่ละโรงโม่" />
          {retired.length > 0 && (
            <details>
              <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
                ไม่ได้คีย์เกิน 1 ปี {retired.length} โรง (น่าจะเลิกเดินแล้ว)
              </summary>
              <div className="pt-2">
                <SiteList sites={retired} label="โรงที่ไม่ได้คีย์ข้อมูลผลิตเกิน 1 ปี" />
              </div>
            </details>
          )}
        </div>
      </details>
    </section>
  )
}

function SiteList({ sites, label }: { sites: Freshness['sites']; label: string }) {
  return (
    <ul className="flex flex-wrap gap-2 text-sm" aria-label={label}>
      {sites.map((s) => (
        <li
          key={s.site_id}
          className={cn('rounded-lg border px-2.5 py-1 text-foreground', s.stale && 'border-[#a83a1c]/40 bg-background')}
        >
          <span className="font-medium">{s.name}</span>
          {!s.mapped && <span className="text-muted-foreground"> (ยังไม่จับคู่โรงโม่)</span>}
          <span className="text-muted-foreground"> · {thDate(s.last_date)}</span>
          {s.stale ? (
            <span className="font-semibold text-[#a83a1c] dark:text-[#ff9b80]"> · ค้าง {s.days_behind} วัน</span>
          ) : (
            s.days_behind > 0 && <span className="text-muted-foreground"> · {s.days_behind} วันก่อน</span>
          )}
        </li>
      ))}
    </ul>
  )
}
