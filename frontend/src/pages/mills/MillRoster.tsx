import { ChevronDown } from 'lucide-react'
import { useState } from 'react'

import type { Schemas } from '@/api/client'
import { num } from '@/lib/format'
import { cn } from '@/lib/utils'

type Mills = Schemas['Mills']
type Mill = Schemas['Mill']

const BAD_TEXT = 'text-[#a83a1c] dark:text-[#ff9b80]'

/**
 * รายชื่อโรงโม่ตาม webweight (ตัวตั้งของแท็บเครื่องจักรโรงโม่)
 * ทุกโรงที่ webweight มีข้อมูลผลิตในช่วงที่เลือก แม้ยังไม่จับคู่โรงโม่ — โรงที่จับคู่แล้วกดดูงานซ่อมของรถนั้นได้
 * เรียงค่าซ่อมมากไปน้อย โรงที่ยังไม่จับคู่ (ไม่รู้ค่าซ่อม) พับไว้ท้ายตาราง เรียงตามตันผลิต
 */
export function MillRoster({
  data,
  onSelectCar,
}: {
  data: Mills
  onSelectCar: (carId: number, branchCompanyId: string) => void
}) {
  const [showUnmapped, setShowUnmapped] = useState(false)
  if (data.mills.length === 0) return null
  const mapped = data.mills.filter((m) => m.mapped).sort((a, b) => b.repair - a.repair)
  const unmapped = data.mills.filter((m) => !m.mapped).sort((a, b) => b.tons - a.tons)

  return (
    <div className="grid gap-2">
      <div className="overflow-x-auto rounded-xl border bg-card">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="bg-muted/60 text-left text-muted-foreground">
            <tr>
              <th className="px-4 py-2 font-medium">โรงโม่ (webweight)</th>
              <th className="px-4 py-2 font-medium">รถที่จับคู่ (webstock)</th>
              <th className="px-4 py-2 text-right font-medium">ค่าซ่อม (บาท)</th>
              <th className="px-4 py-2 text-right font-medium">บาท/ตัน</th>
            </tr>
          </thead>
          <tbody>
            {mapped.map((m) => (
              <Row key={m.site_id} m={m} onSelectCar={onSelectCar} />
            ))}
            {unmapped.length > 0 && (
              <tr className="border-t bg-muted/30">
                <td colSpan={4} className="px-4 py-2">
                  <button
                    type="button"
                    aria-expanded={showUnmapped}
                    onClick={() => setShowUnmapped((v) => !v)}
                    className="flex items-center gap-1 rounded text-sm font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring"
                  >
                    {showUnmapped ? 'ซ่อน' : 'ดู'}โรงที่ยังไม่จับคู่โรงโม่ ({unmapped.length} โรง)
                    <ChevronDown
                      className={cn('size-4 transition-transform', showUnmapped && 'rotate-180')}
                      aria-hidden
                    />
                  </button>
                  <span className="block text-xs text-muted-foreground">
                    ยังไม่มีค่าซ่อมในแท็บนี้ — จับคู่ได้ที่ Admin › โรงโม่ webweight
                  </span>
                </td>
              </tr>
            )}
            {showUnmapped &&
              unmapped.map((m) => <Row key={m.site_id} m={m} onSelectCar={onSelectCar} />)}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function Row({
  m,
  onSelectCar,
}: {
  m: Mill
  onSelectCar: (carId: number, branchCompanyId: string) => void
}) {
  const car = [m.car_code, m.car_name].filter(Boolean).join(' - ')
  // โรงที่จับคู่รถแล้ว กดทั้งแถวเพื่อกรองทั้งหน้าเป็นรถคันนั้น
  const select =
    m.mapped && m.car_id != null && m.branch_company_id
      ? () => onSelectCar(m.car_id!, m.branch_company_id!)
      : undefined
  return (
    <tr
      className={cn(
        'border-t',
        select &&
          'cursor-pointer hover:bg-muted/50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring',
      )}
      tabIndex={select ? 0 : undefined}
      title={select ? 'กดเพื่อดูข้อมูลทั้งหน้าของโรงนี้' : undefined}
      onClick={select}
      onKeyDown={
        select
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                select()
              }
            }
          : undefined
      }
    >
      <td className="px-4 py-2">
        <span className="block font-medium">{m.name}</span>
        <span className="block text-xs text-muted-foreground">
          {m.site_id} · {m.branch_company_name || m.company_code}
        </span>
      </td>
      <td className="px-4 py-2">
        {select ? (
          <span className="font-medium text-primary">{car}</span>
        ) : (
          <span className={BAD_TEXT}>ยังไม่จับคู่โรงโม่</span>
        )}
      </td>
      <td className="px-4 py-2 text-right tabular-nums">{m.mapped ? num(m.repair, 0) : '-'}</td>
      <td className="px-4 py-2 text-right tabular-nums"
        title={m.baht_per_ton == null && m.mapped && m.days > 0 ? 'ตาชั่งไม่ครบ' : undefined}>
        {m.baht_per_ton == null ? '-' : num(m.baht_per_ton, 2)}
      </td>
    </tr>
  )
}
