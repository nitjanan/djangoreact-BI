/** ข้อสรุปของกราฟ 1 เรื่อง: พบ / ควรทำ / วัดผล */
export type ChartNote = { title: string; detail: string; hint: string; measure: string }

/** แผงข้างกราฟ: พบ / ควรทำ / วัดผล (Finding → Decision → Measure) */
export function DecisionAside({ note }: { note: Pick<ChartNote, 'detail' | 'hint' | 'measure'> }) {
  const rows = [
    ['พบ', note.detail],
    ['ควรทำ', note.hint],
    ['วัดผล', note.measure],
  ].filter(([, v]) => v)
  return (
    <dl className="grid gap-3 text-sm">
      {rows.map(([k, v]) => (
        <div key={k}>
          <dt className="text-xs font-semibold tracking-wide text-hero dark:text-white/80">{k}</dt>
          <dd className="mt-0.5 leading-snug">{v}</dd>
        </div>
      ))}
    </dl>
  )
}
