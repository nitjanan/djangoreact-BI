import { useState } from 'react'

import type { Schemas } from '@/api/client'
import { Button } from '@/components/ui/button'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Section } from '@/pages/dashboard/Section'
import { MONTHS_SHORT } from '@/pages/dashboard/period'

import { pct } from './mills-format'

type Mills = Schemas['Mills']
type Ticket = Schemas['MillTicket']

const MA_TYPE: Record<string, string> = { '01': 'สั่งทำ', '02': 'ซ่อม', '03': 'ติดตั้ง', '04': 'PM' }
// ค่าซ่อมก้อนใหญ่แต่โรงโม่บันทึกเวลาเสียของเครื่องนี้แทบไม่มี
const HIGH_REPAIR = 100_000
const LOW_LOSS_HOURS = 10
const TICKET_PREVIEW = 10

function thDate(value: string | null) {
  if (!value) return '-'
  return new Date(value).toLocaleDateString('th-TH', { day: 'numeric', month: 'short', year: '2-digit' })
}

function siteNames(data: Mills) {
  return Object.fromEntries(data.mills.map((m) => [m.site_id, m.name]))
}

// --------------------------------------------------------- 4) รายเครื่องจักร

export function Machines({ data }: { data: Mills }) {
  const rows = data.machines
  return (
    <Section
      title="รายเครื่องจักร"
      description="เฉพาะเครื่องที่จับคู่ใน Admin · ค่าซ่อม = ช่วงเดือนที่เลือกของเครื่องในบริษัทนั้น · ค่าซ่อม/ชม. ใช้ชั่วโมงเดินเครื่องของทั้งโรงโม่ (ไม่มีเลขชั่วโมงรายเครื่อง)"
    >
      {rows.length === 0 ? (
        <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">
          ยังไม่มีเครื่องจักรที่จับคู่กับโรงโม่ในบริษัทนี้ (Admin › โรงโม่ webweight › ตารางเครื่องจักร) ·
          โรงโม่ที่ลงค่าซ่อมไว้ระดับโรงโม่ (เช่น ศิลาชัย) ดูได้จากการ์ดด้านบน
        </p>
      ) : (
        <div className="overflow-x-auto rounded-xl border bg-card">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="bg-muted/60 text-left text-muted-foreground">
              <tr>
                <th className="px-4 py-2 font-medium">เครื่องจักร</th>
                <th className="px-4 py-2 font-medium">โรงโม่</th>
                <th className="px-4 py-2 text-right font-medium">ค่าซ่อม (บาท)</th>
                <th className="px-4 py-2 text-right font-medium">เวลาเสีย (ชม.)</th>
                <th className="px-4 py-2 text-right font-medium">ครั้ง</th>
                <th className="px-4 py-2 text-right font-medium">ค่าซ่อม/ชม.เดินเครื่อง</th>
                <th className="px-4 py-2 font-medium">ข้อสังเกต</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const notes = [
                  r.repair >= HIGH_REPAIR && r.loss_hours < LOW_LOSS_HOURS
                    ? 'ค่าซ่อมสูงแต่บันทึกเวลาเสียน้อย: เวลาเสียอาจบันทึกไม่ครบ หรือเป็นงานซ่อมตอนหยุดเครื่องตามแผน'
                    : null,
                  r.shared_with.length > 0
                    ? `จับคู่กับ ${r.shared_with.join(', ')} ด้วย ค่าซ่อมนับซ้ำ`
                    : null,
                ].filter(Boolean)
                return (
                  <tr key={`${r.site_id}:${r.branch_company_id}:${r.car_id}`} className="border-t align-top">
                    <td className="px-4 py-2">
                      <div className="font-medium">{[r.car_code, r.car_name].filter(Boolean).join(' - ')}</div>
                      <div className="text-xs text-muted-foreground">{r.machine_types.join(', ')}</div>
                    </td>
                    <td className="px-4 py-2 text-muted-foreground">{r.site_name}</td>
                    <td className="px-4 py-2 text-right font-medium tabular-nums">{num(r.repair, 0)}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{num(r.loss_hours, 1)}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{num(r.loss_count, 0)}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{num(r.repair_per_run_hour, 0)}</td>
                    <td className="px-4 py-2 text-xs text-muted-foreground">
                      {notes.length ? notes.map((n) => <p key={n}>{n}</p>) : '-'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  )
}

// --------------------------------------------------------- 5) ไทม์ไลน์ซ่อม

type DayState = 'none' | 'run' | 'machine' | 'idle'

const DAY_STYLE: Record<DayState, string> = {
  none: 'bg-muted',
  idle: 'bg-[#cfe3e3]',
  run: 'bg-chart-1',
  machine: 'bg-[#ff7a59]',
}

export function Timeline({ data }: { data: Mills }) {
  const names = siteNames(data)
  const [picked, setPicked] = useState<string | null>(null)
  const [showAll, setShowAll] = useState(false)
  const sites = data.timeline
  // เริ่มที่โรงโม่ที่มีทั้งวันผลิตและใบแจ้งซ่อม (ตรวจได้มากสุด)
  const site =
    sites.find((s) => s.site_id === picked) ??
    sites.find((s) => s.days.length > 0 && s.tickets.length > 0) ??
    sites.find((s) => s.days.length > 0) ??
    sites[0]
  if (!site) return null

  const byDate = new Map(site.days.map((d) => [d.date, d]))
  const ticketDays = new Map<string, Ticket[]>()
  for (const t of site.tickets) ticketDays.set(t.reported, [...(ticketDays.get(t.reported) ?? []), t])
  const missing = new Set(site.missing_ticket_days)
  const months = Array.from({ length: Math.max(data.months.length, 1) }, (_, i) => i + 1)
  const forgotten = site.tickets.filter((t) => t.full_run_days_while_open > 0)
  const onProduction = site.tickets.filter((t) => t.produced_on_report_day)
  const tickets = [...site.tickets].reverse()

  const state = (iso: string): DayState => {
    const d = byDate.get(iso)
    if (!d) return 'none'
    if (d.machine_loss_hours > 0) return 'machine'
    return d.run_hours > 0 ? 'run' : 'idle'
  }

  return (
    <Section
      title="ไทม์ไลน์ซ่อมเทียบวันผลิต"
      description="แต่ละช่อง = 1 วัน · ใบแจ้งซ่อมของรถโรงโม่และเครื่องที่จับคู่ (บริษัทเดียวกัน) · ใช้ตรวจแจ้งซ่อมตกหล่นและใบที่ลืมปิด"
    >
      <div className="grid gap-4 rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <select
            value={site.site_id}
            onChange={(e) => setPicked(e.target.value)}
            aria-label="เลือกโรงโม่"
            className="h-8 rounded-md border bg-background px-2 text-sm"
          >
            {sites.map((s) => (
              <option key={s.site_id} value={s.site_id}>
                {names[s.site_id] ?? s.site_id}
              </option>
            ))}
          </select>
          <Legend />
        </div>

        <div className="overflow-x-auto">
          <div className="grid min-w-[640px] gap-1" role="img" aria-label="ปฏิทินวันผลิตและวันแจ้งซ่อม">
            {months.map((m) => (
              <div key={m} className="grid grid-cols-[3rem_repeat(31,minmax(0,1fr))] items-center gap-0.5">
                <span className="text-xs text-muted-foreground">{MONTHS_SHORT[m - 1]}</span>
                {Array.from({ length: 31 }, (_, i) => {
                  const day = i + 1
                  const dt = new Date(data.year, m - 1, day)
                  if (dt.getMonth() !== m - 1) return <span key={day} />
                  const iso = `${data.year}-${String(m).padStart(2, '0')}-${String(day).padStart(2, '0')}`
                  const s = state(iso)
                  const ts = ticketDays.get(iso) ?? []
                  const d = byDate.get(iso)
                  const title = [
                    thDate(iso),
                    d
                      ? `เดิน ${num(d.run_hours, 1)}/${num(d.plan_hours, 1)} ชม. · เสีย ${num(d.loss_hours, 1)} ชม.` +
                        (d.machine_loss_hours ? ` (เครื่องจักร ${num(d.machine_loss_hours, 1)} ชม.)` : '')
                      : 'ไม่มีบันทึกการผลิต',
                    ...ts.map((t) => `ใบ${MA_TYPE[t.ma_type] ?? ''} ${t.car_code} ${t.reason}`),
                    missing.has(iso) ? 'เครื่องเสียแต่ไม่มีใบแจ้งซ่อม ±1 วัน' : '',
                  ]
                    .filter(Boolean)
                    .join('\n')
                  return (
                    <span
                      key={day}
                      title={title}
                      className={cn(
                        'relative grid aspect-square place-items-center rounded-[3px]',
                        DAY_STYLE[s],
                        missing.has(iso) && 'ring-2 ring-destructive ring-offset-1',
                      )}
                    >
                      {ts.length > 0 && <span className="size-1.5 rounded-full bg-foreground" aria-hidden />}
                    </span>
                  )
                })}
              </div>
            ))}
          </div>
        </div>

        <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-3">
          <Fact
            label="เครื่องเสียแต่ไม่มีใบแจ้งซ่อม"
            value={`${site.missing_ticket_days.length} วัน`}
            note={site.tickets.length === 0 ? 'โรงโม่นี้ไม่มีใบแจ้งซ่อมเลย (ลงค่าซ่อมจากใบเบิก)' : 'นับใบซ่อมที่แจ้งภายใน ±1 วัน'}
            alert={site.missing_ticket_days.length > 0 && site.tickets.length > 0}
          />
          <Fact
            label="ใบซ่อมที่ยังเปิดแต่โรงโม่เดินเต็มวัน"
            value={`${forgotten.length} ใบ`}
            note="เดิน ≥ 90% ของแผนหลังวันแจ้ง อาจลืมปิดใบ"
            alert={forgotten.length > 0}
          />
          <Fact
            label="แจ้งซ่อมในวันที่โรงโม่ผลิต"
            value={`${onProduction.length} / ${site.tickets.length} ใบ`}
            note="ซ่อมระหว่างเดินเครื่อง หรือเสียระหว่างวัน"
          />
        </dl>

        {tickets.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="text-left text-muted-foreground">
                <tr className="border-b">
                  <th className="py-2 pr-3 font-medium">แจ้ง</th>
                  <th className="py-2 pr-3 font-medium">ปิด</th>
                  <th className="py-2 pr-3 font-medium">ประเภท</th>
                  <th className="py-2 pr-3 font-medium">เครื่อง</th>
                  <th className="py-2 pr-3 font-medium">อาการ</th>
                  <th className="py-2 font-medium">ข้อสังเกต</th>
                </tr>
              </thead>
              <tbody>
                {(showAll ? tickets : tickets.slice(0, TICKET_PREVIEW)).map((t, i) => (
                  <tr key={`${t.ref_no}:${i}`} className="border-b last:border-0">
                    <td className="py-2 pr-3 tabular-nums">{thDate(t.reported)}</td>
                    <td className="py-2 pr-3 tabular-nums">{t.finished ? thDate(t.finished) : 'ยังไม่ปิด'}</td>
                    <td className="py-2 pr-3">{MA_TYPE[t.ma_type] ?? t.ma_type}</td>
                    <td className="py-2 pr-3">{t.car_code}</td>
                    <td className="py-2 pr-3 text-muted-foreground">{t.reason || '-'}</td>
                    <td className="py-2 text-xs text-muted-foreground">
                      {t.full_run_days_while_open > 0
                        ? `ใบยังเปิด แต่โรงโม่เดินเต็มวัน ${t.full_run_days_while_open} วัน`
                        : t.produced_on_report_day
                          ? 'แจ้งในวันที่ผลิต'
                          : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {tickets.length > TICKET_PREVIEW && (
              <Button variant="ghost" size="sm" className="mt-2" onClick={() => setShowAll((v) => !v)}>
                {showAll ? 'แสดงน้อยลง' : `แสดงทั้งหมด ${tickets.length} ใบ`}
              </Button>
            )}
          </div>
        )}
      </div>
    </Section>
  )
}

function Legend() {
  const items: [string, string][] = [
    [DAY_STYLE.run, 'ผลิต'],
    [DAY_STYLE.machine, 'ผลิต + เครื่องจักรเสีย'],
    [DAY_STYLE.idle, 'บันทึกแต่ไม่เดินเครื่อง'],
    [DAY_STYLE.none, 'ไม่มีบันทึก'],
  ]
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map(([cls, label]) => (
        <li key={label} className="flex items-center gap-1.5">
          <span className={cn('size-3 rounded-[3px]', cls)} aria-hidden />
          {label}
        </li>
      ))}
      <li className="flex items-center gap-1.5">
        <span className="grid size-3 place-items-center rounded-[3px] bg-muted">
          <span className="size-1.5 rounded-full bg-foreground" />
        </span>
        วันแจ้งซ่อม
      </li>
      <li className="flex items-center gap-1.5">
        <span className="size-3 rounded-[3px] bg-muted ring-2 ring-destructive ring-offset-1" aria-hidden />
        ไม่มีใบแจ้งซ่อม
      </li>
    </ul>
  )
}

function Fact({ label, value, note, alert }: { label: string; value: string; note?: string; alert?: boolean }) {
  return (
    <div className="rounded-lg bg-muted/50 p-3">
      <dt className={cn('text-muted-foreground', alert && 'text-destructive')}>{label}</dt>
      <dd className={cn('font-heading text-xl font-semibold tabular-nums', alert && 'text-destructive')}>{value}</dd>
      {note && <p className="text-xs text-muted-foreground">{note}</p>}
    </div>
  )
}

// --------------------------------------------------------- 6) ความถูกต้องของข้อมูล

/**
 * repair = การจับคู่โรงโม่/เครื่องกับรถ (ทำให้ค่าซ่อมครบ) อยู่แท็บเครื่องจักรโรงโม่
 * production = ข้อมูลที่กรอกใน webweight (ตาชั่ง ชั่วโมง ประเภทเครื่อง) อยู่หน้าโรงโม่
 */
export function Quality({ data, topic }: { data: Mills; topic: 'repair' | 'production' }) {
  const q = data.quality
  const incomplete = data.mills.filter((m) => m.days > 0 && !m.scale_ok)
  const idle = data.mills.filter((m) => m.days === 0 && m.repair > 0)

  const repairCards: { title: string; hint: string; items: string[] }[] = [
    {
      title: 'โรงโม่ที่ยังไม่ได้จับคู่',
      hint: 'มีข้อมูลผลิตในช่วงที่เลือก แต่ยังไม่ได้เลือกบริษัท/รถ จึงยังไม่มีค่าซ่อม (โรงที่ไม่มีบริษัทแสดงเฉพาะตอนเลือกทั้งหมด) · Admin › โรงโม่ webweight',
      items: q.unmapped_sites.map((s) => `${s.site_id} ${s.name} (${s.company_code || '-'}) · ผลิต ${s.days} วัน`),
    },
    {
      title: 'เครื่องจักรที่ยังไม่ได้จับคู่',
      hint: 'เฉพาะโรงโม่ที่เริ่มจับคู่รายเครื่องแล้ว · เวลาเสียของเครื่องเหล่านี้ยังไม่ผูกกับค่าซ่อม',
      items: q.unmapped_machines.map((m) => `${m.site_name}: ${m.machine_type} · เสีย ${num(m.loss_hours, 1)} ชม.`),
    },
    {
      title: 'มีค่าซ่อมแต่ไม่มีการผลิต',
      hint: 'ตรวจว่าจับคู่ถูกโรงโม่หรือไม่ หรือโรงโม่ปิดทั้งช่วง',
      items: idle.map((m) => `${m.name} → ${m.car_code} (${m.branch_company_name}) · ค่าซ่อม ${num(m.repair, 0)} บาท`),
    },
  ]
  const productionCards: { title: string; hint: string; items: string[] }[] = [
    {
      title: 'ตาชั่งไม่ครบ',
      hint: `ต่ำกว่า ${num(data.min_scale_coverage * 100, 0)}% ของวันผลิต · บาท/ตันจึงไม่คำนวณ`,
      items: incomplete.map((m) => `${m.name}: มีน้ำหนัก ${m.scale_days}/${m.days} วัน (${pct(m.scale_coverage)})`),
    },
    {
      title: `ชั่วโมงติดลบหรือเกิน ${q.max_day_hours} ชม./วัน`,
      hint: 'น่าจะกรอกผิดใน webweight · ทำให้ % เดินเครื่องและ ตัน/ชม. เพี้ยน',
      items: q.abnormal_hours.map(
        (a) => `${a.site_name} ${thDate(a.date)}: แผน ${num(a.plan_hours, 1)} · เดิน ${num(a.run_hours, 1)} · เสีย ${num(a.loss_hours, 1)}`,
      ),
    },
    {
      title: 'ประเภทเครื่องที่ชื่อซ้ำกัน',
      hint: 'โรงโม่เดียวมีประเภทที่น่าจะเป็นเครื่องเดียวกัน · เวลาเสียแยกเป็น 2 กอง',
      items: q.duplicate_machine_types.map((d) => `${d.site_name}: ${d.types.join(' / ')}`),
    },
  ]
  const cards = topic === 'repair' ? repairCards : productionCards
  const description =
    topic === 'repair'
      ? 'การจับคู่โรงโม่/เครื่องจักรกับรถใน Admin › โรงโม่ webweight เพื่อให้ค่าซ่อมครบ'
      : 'สิ่งที่ควรแก้ใน webweight เพื่อให้ตัวเลขการผลิตในหน้านี้ถูกต้อง'

  return (
    <Section title="ความถูกต้องของข้อมูล" description={description}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {cards.map((c) => (
          <QualityCard key={c.title} {...c} />
        ))}
      </div>
    </Section>
  )
}

const QUALITY_PREVIEW = 6

function QualityCard({ title, hint, items }: { title: string; hint: string; items: string[] }) {
  const [open, setOpen] = useState(false)
  const ok = items.length === 0
  return (
    <article className="flex min-w-0 flex-col gap-2 rounded-xl border bg-card p-4">
      <header className="flex items-start justify-between gap-2">
        <h3 className="text-base font-semibold">{title}</h3>
        <span
          className={cn(
            'shrink-0 rounded-md px-2 py-0.5 text-xs font-medium tabular-nums',
            ok ? 'bg-emerald-100 text-emerald-800' : 'bg-[#ffe6dd] text-[#a83a1c]',
          )}
        >
          {ok ? 'ไม่พบ' : `${items.length} รายการ`}
        </span>
      </header>
      <p className="text-xs text-muted-foreground">{hint}</p>
      {!ok && (
        <ul className="grid gap-1 text-sm">
          {(open ? items : items.slice(0, QUALITY_PREVIEW)).map((item) => (
            <li key={item} className="truncate" title={item}>
              {item}
            </li>
          ))}
        </ul>
      )}
      {items.length > QUALITY_PREVIEW && (
        <Button variant="ghost" size="sm" className="self-start" onClick={() => setOpen((v) => !v)}>
          {open ? 'แสดงน้อยลง' : `แสดงทั้งหมด ${items.length}`}
        </Button>
      )}
    </article>
  )
}
