import { ChevronDown } from 'lucide-react'
import { createContext, useContext, type ReactNode } from 'react'

import { DataWarnings } from '@/components/DataWarnings'
import { useChartWarnings } from '@/lib/chart-warnings'

/** true = Section ข้างในแสดงแบบพับไว้ (กดหัวข้อเพื่อเปิด) */
const FoldContext = createContext(false)

/** ครอบส่วนรองให้พับไว้ก่อน โดยไม่ต้องแก้ component ข้างใน */
export function FoldedSections({ children }: { children: ReactNode }) {
  return <FoldContext.Provider value>{children}</FoldContext.Provider>
}

/** true = Section ข้างในไม่แสดงหัวข้อ (อยู่ในแท็บที่มีชื่อแล้ว) เหลือคำอธิบาย + เนื้อหา */
const BareContext = createContext(false)

/** ครอบ Section ที่ถูกวางในแท็บ/ส่วนอื่น ให้ไม่มีหัวข้อซ้ำ โดยไม่ต้องแก้ component ข้างใน */
export function BareSections({ children }: { children: ReactNode }) {
  return <BareContext.Provider value>{children}</BareContext.Provider>
}

/** หมวดของหน้า: หัวข้อวางนอกการ์ด เพื่อจัดกลุ่มกราฟที่ตอบคำถามเดียวกัน */
export function Section({
  id,
  title,
  description,
  warnings,
  warnKey,
  children,
}: {
  /** ให้ลิงก์เลื่อนมาที่หัวข้อนี้ได้ */
  id?: string
  title: string
  description?: string
  /** ข้อมูลไม่พอของตาราง/เนื้อหาในหัวข้อนี้ (กรอบสีเหลืองใต้หัวข้อ) */
  warnings?: (string | false | null | undefined)[]
  /** key ใน chart_warnings ของหน้า (ข้อความจาก backend) */
  warnKey?: string
  children: ReactNode
}) {
  const warningList = useChartWarnings(warnKey, warnings)
  const folded = useContext(FoldContext)
  const bare = useContext(BareContext)
  if (bare) {
    return (
      <div className="grid grid-cols-1 gap-4" aria-label={title}>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
        <DataWarnings warnings={warningList} />
        <BareContext.Provider value={false}>{children}</BareContext.Provider>
      </div>
    )
  }
  if (folded) {
    return (
      <details className="group rounded-xl border bg-card" aria-label={title}>
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-4 py-3 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
          <span className="min-w-0">
            <h3 className="font-sans text-base font-semibold">{title}</h3>
            {description && <span className="block text-sm text-muted-foreground">{description}</span>}
          </span>
          <ChevronDown className="size-4 shrink-0 transition-transform group-open:rotate-180" aria-hidden />
        </summary>
        {/* ส่วนที่ซ้อนข้างในไม่ต้องพับซ้ำ */}
        <FoldContext.Provider value={false}>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 px-4 pb-4">
            <DataWarnings warnings={warningList} />
            {children}
          </div>
        </FoldContext.Provider>
      </details>
    )
  }
  return (
    <section id={id} className="grid scroll-mt-20 grid-cols-1 gap-4" aria-label={title}>
      <header className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-foreground/15 pb-2">
        <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </header>
      <DataWarnings warnings={warningList} />
      {children}
    </section>
  )
}
