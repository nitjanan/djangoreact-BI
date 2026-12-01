import type { PoSpend, PoSpendMine } from '@/api/hooks'

// สีของประเภทค่าใช้จ่าย (รหัสมาจาก PoSpendType ใน webstock) ประเภทที่เพิ่มทีหลังใช้สีสำรองตามลำดับ
export const TYPE_COLORS: Record<string, string> = {
  fuel: '#7c6fe0',
  parts: '#2a78d6',
  capex: '#199e70',
  expl: '#d95926',
  const: '#c98500',
  office: '#6b7371',
  serv: '#d661a6',
  unmapped: '#b8c4c8',
}
const SPARE_COLORS = ['#0b4f5a', '#8fd3d1', '#a5a8f5', '#f2a48f']

export const OIL_COLOR = TYPE_COLORS.fuel
export const NON_OIL_COLOR = '#0e8a8f'
export const MARKET_COLOR = '#ff7a59'

export function typeColor(code: string, index: number) {
  return TYPE_COLORS[code] ?? SPARE_COLORS[index % SPARE_COLORS.length]
}

const MONTHS_TH = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.']

/** '2026-03' -> 'มี.ค.' */
export const monthName = (month: string) => MONTHS_TH[Number(month.slice(5, 7)) - 1]

/** ป้ายเดือนของแกนกราฟ (เดือนสุดท้ายที่ยังไม่จบมี * ต่อท้าย) */
export function monthLabels(data: PoSpend) {
  return data.months.map((m, i) => {
    const label = monthName(m)
    return data.partial_month && i === data.months.length - 1 ? `${label}*` : label
  })
}

export const BAND_LABELS = [
  '0–10K', '10–20K', '20–30K', '30–40K', '40–50K', '50–60K',
  '60–70K', '70–80K', '80–90K', '90–100K', '>100K',
]  // prettier-ignore

export const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)

export function addArrays(arrays: number[][], length: number) {
  const out = new Array<number>(length).fill(0)
  for (const arr of arrays) arr.forEach((v, i) => (out[i] += v))
  return out
}

/** รวมทุกเหมืองที่อยู่ในตัวกรอง (เลือกบริษัทเดียว = เหมืองเดียว) */
export function combineMines(data: PoSpend) {
  const n = data.months.length
  const mines = data.mines
  const types = Object.fromEntries(
    data.types.map((t) => [t.code, addArrays(mines.map((m) => m.types[t.code] ?? []), n)]),
  )
  const oilCodes = data.types.filter((t) => t.is_oil).map((t) => t.code)
  const oilAmount = addArrays(oilCodes.map((c) => types[c]), n)
  return {
    types,
    oilAmount,
    litres: addArrays(mines.map((m) => m.litres), n),
    poOil: addArrays(mines.map((m) => m.po.oil), n),
    poNon: addArrays(mines.map((m) => m.po.non), n),
    bands: {
      oil: {
        cnt: addArrays(mines.map((m) => m.bands.oil.cnt), BAND_LABELS.length),
        val: addArrays(mines.map((m) => m.bands.oil.val), BAND_LABELS.length),
      },
      non: {
        cnt: addArrays(mines.map((m) => m.bands.non.cnt), BAND_LABELS.length),
        val: addArrays(mines.map((m) => m.bands.non.val), BAND_LABELS.length),
      },
    },
  }
}

export function mineTypeTotal(mine: PoSpendMine, code: string) {
  return sum(mine.types[code] ?? [])
}

/** บาท -> ล้านบาท 2 ตำแหน่ง */
export const millions = (v: number) => (v / 1_000_000).toFixed(2)

/** id ของหัวข้อในหน้า Mine PO Spend ที่ข้อสังเกตลิงก์ไปได้ (types, mines, table, oil, bands) */
export const poSectionId = (section: string) => `po-${section}`
