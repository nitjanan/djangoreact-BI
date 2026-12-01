import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { cn } from '@/lib/utils'

import { lastMonthOf, PERIOD_OPTIONS, periodKey, periodLabel, type MonthRange } from './period'

const PERIOD_GROUPS = ['', 'ครึ่งปี', 'ไตรมาส', 'เดือน']

/**
 * เลือกช่วงเดือน (ทั้งปี / ครึ่งปี / ไตรมาส / เดือน) บนแผงหัวสีเข้ม
 * onSelect(null, null) = ทั้งปี · ใช้ทั้งหน้า Maintenance และหน้า Mills
 */
export function MonthRangeSelect({
  year,
  range,
  wholeYear,
  onSelect,
  className,
}: {
  year: number
  range: MonthRange
  wholeYear: boolean
  onSelect: (from: number | null, to: number | null) => void
  className?: string
}) {
  const lastMonth = lastMonthOf(year)
  const selectedKey = periodKey(range, lastMonth, wholeYear)
  return (
    <Select
      value={selectedKey}
      onValueChange={(key) => {
        const o = PERIOD_OPTIONS.find((p) => p.key === key)
        if (!o) return
        if (o.key === 'all') onSelect(null, null)
        else onSelect(o.from, Math.min(o.to, lastMonth))
      }}
    >
      <SelectTrigger
        className={cn(
          'w-52 border-white/20 bg-white/5 text-white hover:bg-white/10 [&_svg]:text-plate-muted',
          className,
        )}
        aria-label="ช่วงเดือน"
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {selectedKey === 'custom' && (
          <SelectItem value="custom" disabled>
            {periodLabel(year, range, false)}
          </SelectItem>
        )}
        {PERIOD_GROUPS.map((group) => (
          <SelectGroup key={group || 'all'}>
            {group && <SelectLabel>{group}</SelectLabel>}
            {PERIOD_OPTIONS.filter((o) => o.group === group).map((o) => (
              <SelectItem key={o.key} value={o.key} disabled={o.from > lastMonth}>
                {o.label}
              </SelectItem>
            ))}
          </SelectGroup>
        ))}
      </SelectContent>
    </Select>
  )
}
