import { ChevronDown, CircleHelp } from 'lucide-react'
import { useId, useState } from 'react'

import { cn } from '@/lib/utils'
import type { ChartHelp } from '@/pages/dashboard/chart-help'

/** ปุ่ม "วิธีอ่านกราฟ" แบบเดียวกับใน ChartCard สำหรับส่วนที่ไม่ใช่ ChartCard (กราฟเล็กแยกเหมือง, ตาราง) */
export function ReadHelp({ help, label = 'วิธีอ่านกราฟ' }: { help: ChartHelp; label?: string }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <div className="grid gap-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={id}
        className="inline-flex w-fit items-center gap-1 rounded text-sm font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring"
      >
        <CircleHelp className="size-3.5" aria-hidden />
        {label}
        <ChevronDown className={cn('size-3.5 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div id={id} className="grid max-w-[80ch] gap-1.5 rounded-lg bg-steel px-3 py-2.5 text-sm">
          <p>
            <span className="font-semibold">{label.endsWith('ตาราง') ? 'ตารางนี้คือ ' : 'กราฟนี้คือ '}</span>
            {help.meaning}
          </p>
          <ul className="grid list-disc gap-0.5 pl-5 text-muted-foreground marker:text-primary">
            {help.read.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
