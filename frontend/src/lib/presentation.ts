/** โหมดนำเสนอ: เต็มจอ ซ่อนเมนูด้านข้างและแถบบนของแอป (CSS: html[data-presenting] ใน index.css)
 *
 * เก็บสถานะไว้ระดับแอป ไม่ผูกกับหน้าใดหน้าหนึ่ง: เปิดหน้าอื่น (เช่น ประวัติซ่อมรายคัน) แล้วยังอยู่ในโหมดนำเสนอ
 * ออกจากโหมดได้จากปุ่มลอยใน AppLayout หรือกด Esc ออกจากเต็มจอ
 */
import { useSyncExternalStore } from 'react'

let on = false
const listeners = new Set<() => void>()

function set(next: boolean) {
  if (on === next) return
  on = next
  const root = document.documentElement
  if (on) root.dataset.presenting = ''
  else {
    delete root.dataset.presenting
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
  }
  listeners.forEach((l) => l())
}

// ออกจากเต็มจอด้วย Esc / ปุ่มของเบราว์เซอร์ = ออกจากโหมดนำเสนอ
document.addEventListener('fullscreenchange', () => {
  if (!document.fullscreenElement) set(false)
})

function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}

export function usePresentation() {
  const value = useSyncExternalStore(subscribe, () => on)
  return {
    on: value,
    // เบราว์เซอร์ที่ไม่ให้เต็มจอ (เช่นเปิดใน iframe) ยังซ่อนเมนูได้
    start: () => {
      set(true)
      document.documentElement.requestFullscreen?.().catch(() => {})
    },
    stop: () => set(false),
  }
}
