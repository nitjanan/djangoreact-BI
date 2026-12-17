/** สร้างไฟล์ .xlsx แบบรายงาน (ตามต้นแบบ Machine Maintenance)
 *
 * ฟอนต์ Angsana New 14 ทั้งไฟล์ · หัวไฟล์ = ชื่อรายงาน + บรรทัด "หัวข้อ | ค่า" ·
 * หัวตารางตัวหนาเส้นใต้ · ตัวเลข #,##0.00 · แถวรวมเป็นสูตร SUM · วันที่เป็นวันที่จริงแสดง พ.ศ.
 * ExcelJS โหลดเมื่อกดปุ่มเท่านั้น
 */
import type { Workbook, Worksheet } from 'exceljs'

export const FONT = { name: 'Angsana New', size: 14 }
export const NUM = '#,##0.00'
export const DATE_FMT = 'dd/mm/bbbb'

export type CellValue = string | number | Date | null
export type TableRow = {
  values: CellValue[]
  /** ชื่อชีทที่คอลัมน์แรกลิงก์ไป */
  link?: string
  /** แถวเน้น (ตัวหนา + พื้นสี argb) */
  fill?: string
  bold?: boolean
}

export async function newWorkbook(): Promise<Workbook> {
  const mod = (await import('exceljs')) as unknown as {
    Workbook?: new () => Workbook
    default?: { Workbook: new () => Workbook }
  }
  const Ctor = mod.Workbook ?? mod.default!.Workbook
  const wb = new Ctor()
  wb.creator = 'Machine Maintenance'
  wb.created = new Date()
  return wb
}

/** วันนี้ "dd/mm/พ.ศ." */
export function todayText() {
  const n = new Date()
  return `${String(n.getDate()).padStart(2, '0')}/${String(n.getMonth() + 1).padStart(2, '0')}/${n.getFullYear() + 543}`
}

/** "2026-08-07" -> วันที่ (UTC) ให้ Excel เก็บเป็นวันที่จริง */
export function isoDate(iso: string): Date | string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return y && m && d ? new Date(Date.UTC(y, m - 1, d)) : iso
}

/** ชื่อชีท: ตัดอักขระต้องห้าม ไม่เกิน 31 ตัว ไม่ซ้ำ */
export function safeSheet(name: string, used: Set<string>) {
  const clean = name.replace(/[\\/?*[\]:]/g, ' ')
  let n = clean.slice(0, 31)
  let i = 2
  while (used.has(n)) n = `${clean.slice(0, 28)} ${i++}`
  used.add(n)
  return n
}

export const fileDate = () => todayText().replace(/\//g, '-')
export const safeFile = (s: string) => s.replace(/[\\/?*[\]:"<>|]/g, ' ').trim()

/** ชื่อรายงาน (ตัวหนา) + บรรทัดหัวข้อ | ค่า (หัวข้อตัวหนา) + บรรทัดว่าง */
export function sheetMeta(ws: Worksheet, title: string, meta: [string, string][]) {
  ws.addRow([title]).font = { ...FONT, bold: true }
  for (const [k, v] of meta) ws.addRow([k, v]).getCell(1).font = { ...FONT, bold: true }
  ws.addRow([])
}

/** หัวข้อย่อยในชีท เช่น "1) ยอดรายเดือน" */
export function sectionTitle(ws: Worksheet, text: string) {
  ws.addRow([text]).font = { ...FONT, bold: true }
}

/** ตาราง: หัวตัวหนาเส้นใต้ แถวข้อมูล แถวรวมเป็นสูตร SUM (ถ้ากำหนด sumCols) แล้วเว้น 1 บรรทัด */
export function addTable(
  ws: Worksheet,
  headers: string[],
  rows: TableRow[],
  opt: {
    sumCols?: number[]
    numCols?: number[]
    dateCols?: number[]
    totalText?: string
  } = {},
) {
  const head = ws.addRow(headers)
  head.eachCell((c) => {
    c.font = { ...FONT, bold: true }
    c.border = { bottom: { style: 'thin' } }
    c.alignment = { wrapText: true, vertical: 'middle' }
  })
  const first = ws.rowCount + 1
  for (const r of rows) {
    const row = ws.addRow(r.values)
    if (r.link) {
      row.getCell(1).value = { text: String(r.values[0] ?? ''), hyperlink: `#'${r.link}'!A1` }
      row.getCell(1).font = { ...FONT, color: { argb: 'FF0563C1' }, underline: true }
    }
    if (r.bold || r.fill)
      row.eachCell({ includeEmpty: true }, (c) => {
        if (r.bold) c.font = { ...FONT, bold: true }
        if (r.fill) c.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: r.fill } }
      })
  }
  const last = ws.rowCount
  if (opt.sumCols && rows.length) {
    const tr = ws.addRow([opt.totalText ?? 'รวม'])
    for (const col of opt.sumCols) {
      const L = ws.getColumn(col).letter
      const result = rows.reduce((n, r) => {
        const v = r.values[col - 1]
        return n + (typeof v === 'number' ? v : 0)
      }, 0)
      tr.getCell(col).value = {
        formula: `SUM(${L}${first}:${L}${last})`,
        result: Math.round(result * 1000) / 1000,
      }
    }
    tr.eachCell((c) => {
      c.font = { ...FONT, bold: true }
      c.border = { top: { style: 'thin' } }
    })
  }
  for (const col of opt.numCols ?? [])
    for (let i = first; i <= ws.rowCount; i++) ws.getRow(i).getCell(col).numFmt = NUM
  for (const col of opt.dateCols ?? [])
    for (let i = first; i <= last; i++) ws.getRow(i).getCell(col).numFmt = DATE_FMT
  ws.addRow([])
  return { first, last }
}

/** ความกว้างคอลัมน์ + บังคับฟอนต์ Angsana New 14 ทุกเซลล์ (คงตัวหนา/สี/ขีดเส้นใต้ไว้) */
export function finishSheet(ws: Worksheet, widths: number[]) {
  widths.forEach((w, i) => (ws.getColumn(i + 1).width = w))
  ws.eachRow((row) =>
    row.eachCell((c) => {
      c.font = { ...FONT, ...(c.font ?? {}), name: FONT.name, size: FONT.size }
    }),
  )
}

export async function download(wb: Workbook, name: string) {
  const buf = await wb.xlsx.writeBuffer()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob([buf], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }),
  )
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
