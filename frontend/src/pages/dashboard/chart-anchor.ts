import type { Schemas } from '@/api/client'

type Chart = NonNullable<Schemas['InsightItem']['chart']>

/** id ของกราฟในหน้า dashboard ที่ข้อสังเกตลิงก์ไปได้ */
export const chartAnchorId = (chart: Chart) => `chart-${chart.replaceAll('_', '-')}`

/** เลื่อนไปที่กราฟ แล้วกระพริบกรอบให้เห็นว่าคือกราฟไหน */
export function scrollToChart(chart: Chart) {
  const el = document.getElementById(chartAnchorId(chart))
  if (!el) return
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  el.classList.remove('chart-flash')
  void el.offsetWidth // เริ่มแอนิเมชันใหม่ถ้ากดซ้ำ
  el.classList.add('chart-flash')
}
