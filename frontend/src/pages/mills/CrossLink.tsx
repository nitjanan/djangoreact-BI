import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, type To } from 'react-router'

/** แถบลิงก์เด่นระหว่างหน้าโรงโม่ (การผลิต) กับแท็บเครื่องจักรโรงโม่ (งานซ่อม) */
export function CrossLink({
  to,
  icon,
  title,
  detail,
  action,
}: {
  to: To
  icon: ReactNode
  title: string
  detail: string
  action: string
}) {
  return (
    <Link
      to={to}
      className="group/cross flex flex-wrap items-center gap-4 rounded-2xl bg-primary px-5 py-4 text-primary-foreground shadow-sm transition-colors hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary-foreground/15 [&_svg]:size-6">
        {icon}
      </span>
      <span className="min-w-[12rem] flex-1">
        <span className="block text-lg font-semibold">{title}</span>
        <span className="block text-sm text-primary-foreground/80">{detail}</span>
      </span>
      <span className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-signal px-4 py-2 text-sm font-semibold text-signal-foreground">
        {action}
        <ArrowRight className="size-4 transition-transform group-hover/cross:translate-x-0.5" aria-hidden />
      </span>
    </Link>
  )
}
