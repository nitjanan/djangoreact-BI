import { ChevronDown, TriangleAlert } from 'lucide-react'

import { cn } from '@/lib/utils'

/**
 * แจ้งเตือนข้อมูลไม่พอของกราฟ/ตารางนั้น แบบเล็ก: บรรทัดเดียว กดเพื่อดูรายละเอียด
 * ตัวเลขที่คิดไม่ได้แสดงเป็น - หรือเส้นขาด ส่วนที่คิดจากข้อมูลบางส่วนอาจคลาดเคลื่อน
 */
export function DataWarnings({ warnings, className }: { warnings: string[] | undefined; className?: string }) {
  if (!warnings?.length) return null
  return (
    <details
      role="note"
      aria-label="ข้อมูลไม่เพียงพอ"
      className={cn('group text-xs text-amber-700 dark:text-amber-400', className)}
    >
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 rounded hover:underline focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
        <TriangleAlert className="size-3.5 shrink-0" aria-hidden />
        ข้อมูลไม่เพียงพอ อาจคลาดเคลื่อน{warnings.length > 1 ? ` (${warnings.length})` : ''}
        <ChevronDown className="size-3 transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <ul className={cn('mt-1 space-y-0.5 pl-[1.125rem]', warnings.length > 1 && 'list-disc pl-8')}>
        {warnings.map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ul>
    </details>
  )
}
