import { ChevronDown } from 'lucide-react'
import type { ReactNode } from 'react'

/** ปุ่มสลับมุมมองของกราฟ (วางใน actions ของ ChartCard) */
export function ViewToggle<K extends string>({
  label,
  views,
  value,
  onChange,
}: {
  /** aria-label ของกลุ่มปุ่ม */
  label: string
  views: readonly { key: K; label: string }[]
  value: K
  onChange: (key: K) => void
}) {
  return (
    <div className="inline-flex rounded-lg border bg-muted p-0.5 text-sm" role="group" aria-label={label}>
      {views.map((v) => (
        <button
          key={v.key}
          type="button"
          aria-pressed={value === v.key}
          onClick={() => onChange(v.key)}
          className={
            value === v.key
              ? 'rounded-md bg-card px-2.5 py-1 font-medium shadow-sm'
              : 'rounded-md px-2.5 py-1 text-muted-foreground hover:text-foreground'
          }
        >
          {v.label}
        </button>
      ))}
    </div>
  )
}

/** ส่วนรองที่พับไว้ก่อน กดเปิดเมื่ออยากดูรายละเอียด */
export function Fold({
  title,
  hint,
  children,
}: {
  title: string
  hint?: string
  children: ReactNode
}) {
  return (
    <details className="group grid gap-4 rounded-xl border bg-card [&[open]]:pb-4">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-4 py-3 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
        <span className="min-w-0">
          <span className="block text-base font-semibold">{title}</span>
          {hint && <span className="block text-sm text-muted-foreground">{hint}</span>}
        </span>
        <ChevronDown className="size-4 shrink-0 transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 px-4">{children}</div>
    </details>
  )
}
