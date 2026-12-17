/** ส่งออก Excel ของหน้า Machine Maintenance (รูปแบบตามต้นแบบ R6.4)
 *
 * - รายงานผู้บริหาร: ชีท "สรุปผู้บริหาร" (เทียบแห่ง / รายเดือน / ตามกลุ่มเครื่องจักร) + ชีทรายแห่ง
 * - ทะเบียนข้อมูล: เดือน × แห่ง (หรือกลุ่มเครื่องจักร) แยกคอลัมน์ตามหมวด
 * - MACHINE_REPORT: สรุป / ชีทรายหมวด (กลุ่มพัสดุ + รายสินค้า จำนวน|บาท รายเดือน) / รายการเบิก
 * - รายการใบเบิก, การ์ดสรุป, กลุ่มสินค้า
 */
import type { Worksheet } from 'exceljs'

import type {
  IssueKindCode,
  MachineMaintenance,
  MachineReport,
  MachineReportLine,
  MaterialItem,
  Materials,
  MmRegistry,
} from '@/api/hooks'
import {
  FONT,
  NUM,
  addTable,
  download,
  fileDate,
  finishSheet,
  isoDate,
  newWorkbook,
  safeFile,
  safeSheet,
  sectionTitle,
  sheetMeta,
  todayText,
  type TableRow,
} from '@/lib/excel-report'

import { COST_CENTRE, MAINTENANCE_KINDS, NO_GROUP, monthLabel } from './shared'

type RegRow = MmRegistry['rows'][number]

/** "2026-03" -> "มี.ค. 2569" */
export const monthFull = (m: string) => `${monthLabel(m)} ${Number(m.slice(0, 4)) + 543}`

const r2 = (v: number) => Math.round(v * 100) / 100

// ---------------------------------------------------------------- หมวดค่าใช้จ่าย

/** คอลัมน์ยอดแยกหมวด: ค่าซ่อม / หล่อลื่น / จารบี / น้ำมัน ไม่รวมเป็นยอดเดียว
 * ค่าซ่อมบำรุงรวม = อะไหล่ + ค่าบริการ + หล่อลื่น + จารบี (ตรงกับตารางบนหน้า) */
export const KIND_HEAD = [
  'อะไหล่/วัสดุ (บาท)',
  'ค่าบริการ (บาท)',
  'น้ำมันหล่อลื่น (บาท)',
  'จารบี (บาท)',
  'ค่าซ่อมบำรุงรวม (บาท)',
  'วัตถุระเบิด (บาท)',
  'น้ำมันเชื้อเพลิง (บาท)',
  'น้ำมันเชื้อเพลิง (ลิตร)',
]
/** คอลัมน์ตัวเลข (เริ่มคอลัมน์ C หลังชื่อ + คอลัมน์ที่ 2) */
const NC = KIND_HEAD.map((_, i) => i + 3)
const WIDTHS = [34, 16, 18, 16, 18, 14, 20, 18, 20, 20]

export type Stats = Record<IssueKindCode, number> & { litres: number }

export function stats(rows: RegRow[]): Stats {
  const s: Stats = { parts: 0, service: 0, lube: 0, grease: 0, fuel: 0, explosive: 0, litres: 0 }
  for (const r of rows) {
    for (const [k, v] of Object.entries(r.amounts)) s[k as IssueKindCode] += v ?? 0
    s.litres += r.fuel_litres
  }
  return s
}
export const maintenanceOf = (s: Stats) => MAINTENANCE_KINDS.reduce((t, k) => t + s[k], 0)
const statValues = (s: Stats) =>
  [s.parts, s.service, s.lube, s.grease, maintenanceOf(s), s.explosive, s.fuel, s.litres].map(r2)

const KIND_NAME: Record<IssueKindCode, string> = {
  parts: 'อะไหล่และวัสดุ',
  service: 'ค่าบริการ',
  lube: 'น้ำมันหล่อลื่น',
  grease: 'จารบี',
  fuel: 'น้ำมันเชื้อเพลิง',
  explosive: 'วัตถุระเบิด',
}
/** หมวดในรายการใบเบิก: อะไหล่ + บริการ = ค่าซ่อมบำรุง */
const kindText = (k: IssueKindCode) => (k === 'parts' || k === 'service' ? 'ค่าซ่อมบำรุง' : KIND_NAME[k])

export function groupStats(reg: MmRegistry, rows: RegRow[]) {
  const map = new Map<number | null, RegRow[]>()
  for (const r of rows) map.set(r.machine_group_id, [...(map.get(r.machine_group_id) ?? []), r])
  const name = (id: number | null) =>
    id === null ? NO_GROUP : (reg.machine_groups.find((d) => d.id === id)?.name ?? `กลุ่ม #${id}`)
  return [...map.entries()]
    .map(([id, rs]) => ({ label: name(id), st: stats(rs) }))
    .sort((a, b) => maintenanceOf(b.st) + b.st.fuel - (maintenanceOf(a.st) + a.st.fuel))
}

export const byMonth = (months: string[], rows: RegRow[]) =>
  months.map((m) => ({ label: monthFull(m), st: stats(rows.filter((r) => r.month === m)) }))

export const rangeText = (months: string[]) =>
  months.length ? `${monthFull(months[0])} – ${monthFull(months.at(-1)!)}` : '—'

// ---------------------------------------------------------------- รายงานผู้บริหาร

export async function exportExecutive({
  data,
  reg,
  siteIds,
  mode,
  filterText,
  groupId,
}: {
  data: MachineMaintenance
  reg: MmRegistry
  siteIds: string[]
  /** full = ภาพรวม + ชีทรายแห่ง, overview = ภาพรวมอย่างเดียว */
  mode: 'full' | 'overview'
  filterText: string
  groupId: number | null
}) {
  const wb = await newWorkbook()
  const SUMMARY = 'สรุปผู้บริหาร'
  const used = new Set([SUMMARY])
  const rows = reg.rows.filter((r) => groupId === null || r.machine_group_id === groupId)
  const sites = data.sites
    .filter((s) => siteIds.includes(s.id))
    .map((s) => {
      const rs = rows.filter((r) => r.site_id === s.id)
      const last = rs.reduce((m, r) => (r.month > m ? r.month : m), '')
      return { site: s, rows: rs, latest: last ? monthFull(last) : '', st: stats(rs) }
    })
  const loaded = sites.filter((s) => s.rows.length)
  const all = loaded.flatMap((s) => s.rows)
  const range = rangeText(reg.months)
  const latestText = loaded.map((s) => `${s.site.name} ${s.latest}`).join(' · ') || '—'
  const sheetNames = sites.map((s) =>
    mode === 'full' && s.rows.length ? safeSheet(s.site.name, used) : undefined,
  )

  const ws = wb.addWorksheet(SUMMARY)
  sheetMeta(ws, 'รายงานการซ่อมบำรุงเครื่องจักร', [
    ['ช่วงเดือน', range],
    ['สถานประกอบการ', sites.map((s) => s.site.name).join(', ')],
    ['ตัวกรอง', filterText],
    ['วันที่ข้อมูลล่าสุด', latestText],
    ['วันที่ส่งออก', todayText()],
  ])
  sectionTitle(ws, '1) เปรียบเทียบสถานประกอบการ')
  addTable(
    ws,
    ['สถานประกอบการ', 'ข้อมูลถึง', ...KIND_HEAD],
    sites.map((s, i) =>
      s.rows.length
        ? { values: [s.site.name, s.latest, ...statValues(s.st)], link: sheetNames[i] }
        : { values: [s.site.name, 'ไม่มีข้อมูล'] },
    ),
    { sumCols: NC, numCols: NC, totalText: 'รวมทุกแห่ง' },
  )
  sectionTitle(ws, '2) ยอดรายเดือน รวมทุกแห่ง')
  addTable(
    ws,
    ['เดือน', '', ...KIND_HEAD],
    byMonth(reg.months, all).map((m) => ({ values: [m.label, '', ...statValues(m.st)] })),
    { sumCols: NC, numCols: NC },
  )
  sectionTitle(ws, '3) ยอดตามกลุ่มเครื่องจักร รวมทุกแห่ง')
  addTable(
    ws,
    ['กลุ่มเครื่องจักร', '', ...KIND_HEAD],
    groupStats(reg, all).map((g) => ({ values: [g.label, '', ...statValues(g.st)] })),
    { sumCols: NC, numCols: NC },
  )
  finishSheet(ws, WIDTHS)

  if (mode === 'full')
    sites.forEach((s, i) => {
      const name = sheetNames[i]
      if (!name) return
      const sh = wb.addWorksheet(name)
      sheetMeta(sh, `รายละเอียด – ${s.site.name}`, [
        ['ช่วงเดือน', range],
        ['สถานประกอบการ', s.site.name],
        ['วันที่ข้อมูลล่าสุด', s.latest],
        ['กลับหน้าสรุป', SUMMARY],
      ])
      const back = sh.getCell('B5')
      back.value = { text: SUMMARY, hyperlink: `#'${SUMMARY}'!A1` }
      back.font = { ...FONT, color: { argb: 'FF0563C1' }, underline: true }
      sh.addRow(['สรุปยอด', '', ...KIND_HEAD]).eachCell((c) => {
        c.font = { ...FONT, bold: true }
        c.border = { bottom: { style: 'thin' } }
        c.alignment = { wrapText: true, vertical: 'middle' }
      })
      const r = sh.addRow([s.site.name, '', ...statValues(s.st)])
      NC.forEach((c) => (r.getCell(c).numFmt = NUM))
      sh.addRow([])
      sectionTitle(sh, '1) ยอดรายเดือน')
      addTable(
        sh,
        ['เดือน', '', ...KIND_HEAD],
        byMonth(reg.months, s.rows).map((m) => ({ values: [m.label, '', ...statValues(m.st)] })),
        { sumCols: NC, numCols: NC },
      )
      sectionTitle(sh, '2) ยอดตามกลุ่มเครื่องจักร')
      addTable(
        sh,
        ['กลุ่มเครื่องจักร', '', ...KIND_HEAD],
        groupStats(reg, s.rows).map((g) => ({ values: [g.label, '', ...statValues(g.st)] })),
        { sumCols: NC, numCols: NC },
      )
      finishSheet(sh, WIDTHS)
    })

  await download(wb, `รายงานการซ่อมบำรุงเครื่องจักร_${fileDate()}.xlsx`)
}

// ---------------------------------------------------------------- ทะเบียนข้อมูล

export async function exportRegistry({
  mode,
  siteText,
  monthText,
  groupText,
  latestText,
  entries,
  entityHead,
}: {
  mode: string
  siteText: string
  monthText: string
  groupText: string
  latestText: string
  entityHead: string
  entries: { month: string; name: string; rows: RegRow[] }[]
}) {
  const wb = await newWorkbook()
  const ws = wb.addWorksheet('ทะเบียนข้อมูล')
  sheetMeta(ws, 'ทะเบียนข้อมูลเบิกพัสดุ', [
    ['รูปแบบ', mode],
    ['สถานประกอบการ', siteText],
    ['กลุ่มเครื่องจักร', groupText],
    ['ช่วงเดือน', monthText],
    ['วันที่ข้อมูลล่าสุด', latestText],
    ['วันที่ส่งออก', todayText()],
  ])
  addTable(
    ws,
    ['เดือน', entityHead, ...KIND_HEAD],
    entries.map((e) => ({ values: [monthFull(e.month), e.name, ...statValues(stats(e.rows))] })),
    { sumCols: NC, numCols: NC },
  )
  finishSheet(ws, [16, 30, 18, 16, 18, 14, 20, 18, 20, 20])
  await download(wb, `ทะเบียนข้อมูล_${fileDate()}.xlsx`)
}

// ---------------------------------------------------------------- รายการใบเบิก

export type LineRow = {
  date: string
  docnum: string
  site: string
  code: string
  name: string
  kind: IssueKindCode
  group: string
  group_name: string
  stkcod: string
  stkdes: string
  qty: number
  unit: string
  amount: number
}

function lineTable(ws: Worksheet, rows: LineRow[]) {
  const list = [...rows].sort(
    (a, b) => a.date.localeCompare(b.date) || a.docnum.localeCompare(b.docnum),
  )
  addTable(
    ws,
    [
      'วันที่',
      'เลขใบเบิก',
      'สถานประกอบการ',
      'รหัสเครื่อง',
      'ชื่อเครื่อง / ศูนย์ต้นทุน',
      'หมวด',
      'กลุ่มพัสดุ',
      'ชื่อกลุ่มพัสดุ',
      'รหัสสินค้า',
      'รายละเอียด',
      'จำนวน',
      'หน่วย',
      'มูลค่า (บาท)',
    ],
    list.map((r) => ({
      values: [
        isoDate(r.date),
        r.docnum,
        r.site,
        r.code,
        r.name,
        kindText(r.kind),
        r.group,
        r.group_name,
        r.stkcod,
        r.stkdes,
        r.qty,
        r.unit,
        r.amount,
      ],
    })),
    {
      sumCols: [13],
      numCols: [11, 13],
      dateCols: [1],
      totalText: `รวม ${list.length.toLocaleString('en-US')} รายการ`,
    },
  )
  // ตรึงหัวตาราง
  ws.views = [{ state: 'frozen', ySplit: ws.rowCount - list.length - 2 }]
  finishSheet(ws, [13, 14, 20, 14, 30, 16, 9, 26, 14, 36, 11, 9, 15])
}

export async function exportLines(rows: LineRow[], title: string, scope: string) {
  const wb = await newWorkbook()
  const ws = wb.addWorksheet('รายการใบเบิก')
  sheetMeta(ws, `รายการใบเบิก – ${title}`, [
    ['ขอบเขต', scope],
    ['จำนวนรายการ', `${rows.length.toLocaleString('en-US')} รายการ (ทุกหน้า)`],
    ['วันที่ส่งออก', todayText()],
  ])
  lineTable(ws, rows)
  await download(wb, `รายการใบเบิก_${fileDate()}.xlsx`)
}

// ---------------------------------------------------------------- MACHINE_REPORT

const isLitre = (unit: string) => /^(?:ลิตร|ล\.?|l|ltr|litres?|liters?)$/i.test(unit.trim())
const unitOf = (l: MachineReportLine) => (isLitre(l.unit) ? 'ลิตร' : l.unit.trim() || 'ไม่ระบุหน่วย')
const sumAmount = (ls: MachineReportLine[]) => ls.reduce((t, l) => t + l.amount, 0)

export async function exportMachineReport(data: MachineReport) {
  const months = data.months
  const before = (m: string) => !!data.data_start && m < data.data_start
  const win = data.lines
  const site = data.site.name
  const code = data.car?.code || ''
  const name = data.car?.name || data.remark
  const machine = [code, name].filter(Boolean).join(' · ')
  const wb = await newWorkbook()
  const meta: [string, string][] = [
    ['เครื่อง', machine],
    ['สถานประกอบการ', site],
    ['กลุ่มเครื่องจักร', data.car ? (data.car.machine_group ?? NO_GROUP) : COST_CENTRE],
    ['ช่วงรายงาน', `${monthFull(months[0])} – ${monthFull(months.at(-1)!)}`],
    [
      'หมายเหตุ',
      `${data.data_start && months[0] < data.data_start ? `เดือนก่อน ${monthFull(data.data_start)} อยู่นอกขอบเขตข้อมูล · ` : ''}จำนวนแยกตามหน่วย น้ำมันเป็นลิตร`,
    ],
    ['วันที่ส่งออก', todayText()],
  ]
  const span = (months.length + 1) * 2

  // หัวตารางเดือน 2 แถว: ชื่อเดือน (รวม 2 ช่อง) / จำนวน | บาท
  const pairHead = (ws: Worksheet, lead: string[]) => {
    const r1 = ws.addRow([...lead.map(() => ''), ...months.flatMap((m) => [monthFull(m), '']), 'ยอดสะสม', ''])
    const r2 = ws.addRow([...lead, ...months.flatMap(() => ['จำนวน', 'บาท']), 'จำนวน', 'บาท'])
    for (let i = 0; i <= months.length; i++) {
      const c = lead.length + 1 + i * 2
      ws.mergeCells(r1.number, c, r1.number, c + 1)
    }
    for (const r of [r1, r2])
      r.eachCell((c) => {
        c.font = { ...FONT, bold: true }
        c.alignment = { horizontal: 'center', vertical: 'middle', wrapText: true }
      })
    r2.eachCell((c) => (c.border = { bottom: { style: 'thin' } }))
    return r2.number + 1
  }
  const pairValues = (ls: MachineReportLine[], withQty: boolean) => {
    const out: (number | null)[] = []
    let tq = 0
    let tb = 0
    for (const m of months) {
      const x = ls.filter((l) => l.month === m)
      const q = x.reduce((t, l) => t + l.qty, 0)
      const b = sumAmount(x)
      out.push(x.length && withQty && !before(m) ? r2(q) : null, x.length && !before(m) ? r2(b) : null)
      tq += q
      tb += b
    }
    out.push(withQty ? r2(tq) : null, r2(tb))
    return out
  }
  const fmtRow = (row: ReturnType<Worksheet['addRow']>, lead: number, fill?: string) => {
    for (let c = lead + 1; c <= lead + span; c++) row.getCell(c).numFmt = NUM
    if (fill)
      row.eachCell({ includeEmpty: true }, (c) => {
        c.font = { ...FONT, bold: true }
        c.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: fill } }
      })
  }

  const ofKinds = (...ks: IssueKindCode[]) => win.filter((l) => ks.includes(l.kind))
  // แยกชีทตามหมวด: ค่าซ่อมบำรุง / น้ำมันหล่อลื่น-จารบี / น้ำมันเชื้อเพลิง (ไม่ปนกัน)
  const CATS: [string, MachineReportLine[]][] = [
    ['ค่าซ่อมบำรุง', ofKinds('parts', 'service')],
    ['น้ำมันหล่อลื่น-จารบี', ofKinds('lube', 'grease')],
    ['น้ำมันเชื้อเพลิง', ofKinds('fuel')],
  ]

  // ชีท สรุป: ยอด 4 หมวดแยกบรรทัด
  const s0 = wb.addWorksheet('สรุป')
  sheetMeta(s0, 'MACHINE_REPORT – สรุปแยกหมวด (บาท)', meta)
  const f0 = pairHead(s0, ['หมวด', ''])
  const summary: [string, MachineReportLine[]][] = [
    ['ค่าซ่อมบำรุง (บาท)', CATS[0][1]],
    ['น้ำมันหล่อลื่น (บาท)', ofKinds('lube')],
    ['จารบี (บาท)', ofKinds('grease')],
    ['น้ำมันเชื้อเพลิง (บาท)', CATS[2][1]],
  ]
  const explosive = ofKinds('explosive')
  if (explosive.length) summary.push(['วัตถุระเบิด (บาท)', explosive])
  for (const [t, ls] of summary) fmtRow(s0.addRow([t, '', ...pairValues(ls, false)]), 2)
  s0.views = [{ state: 'frozen', xSplit: 2, ySplit: f0 - 1 }]
  finishSheet(s0, [30, 4, ...Array(span).fill(12)])

  // กลุ่มของบรรทัด: หล่อลื่น/จารบี แยกตามหมวด ที่เหลือตามกลุ่มพัสดุ
  const groupKey = (l: MachineReportLine) =>
    l.kind === 'lube' || l.kind === 'grease' ? `#${l.kind}` : l.group
  const groupLabel = (k: string, l: MachineReportLine) =>
    k === '#lube'
      ? 'น้ำมันหล่อลื่น'
      : k === '#grease'
        ? 'จารบี'
        : [l.group, l.group_name].filter(Boolean).join(' · ') || 'ไม่ระบุกลุ่ม'

  for (const [cat, ls] of CATS) {
    if (!ls.length) continue
    // หน้าเดียวต่อหมวด: บรรทัดรวมกลุ่ม (ตัวหนา) แล้วตามด้วยรายสินค้าในกลุ่มนั้น
    const sb = wb.addWorksheet(cat)
    sheetMeta(sb, `MACHINE_REPORT – ${cat} · กลุ่มพัสดุและรายสินค้า (จำนวน คู่ บาท)`, meta)
    const fb = pairHead(sb, ['กลุ่มพัสดุ', 'รหัสสินค้า', 'รายละเอียด', 'หน่วย'])
    fmtRow(sb.addRow([`รวม${cat} (บาท)`, '', '', '', ...pairValues(ls, false)]), 4, 'FFEAF5F2')
    const groups = new Map<string, MachineReportLine[]>()
    for (const l of ls) groups.set(groupKey(l), [...(groups.get(groupKey(l)) ?? []), l])
    for (const [g, gl] of [...groups.entries()].sort((a, b) => sumAmount(b[1]) - sumAmount(a[1]))) {
      fmtRow(sb.addRow([groupLabel(g, gl[0]), '', 'รวมกลุ่ม', '', ...pairValues(gl, false)]), 4, 'FFF4F7FA')
      const items = new Map<string, MachineReportLine[]>()
      for (const l of gl) {
        const k = JSON.stringify([l.stkcod, l.stkdes, unitOf(l)])
        items.set(k, [...(items.get(k) ?? []), l])
      }
      for (const [k, il] of [...items.entries()].sort((a, b) => sumAmount(b[1]) - sumAmount(a[1]))) {
        const [sku, desc, unit] = JSON.parse(k) as string[]
        fmtRow(sb.addRow(['', sku, desc, unit, ...pairValues(il, true)]), 4)
      }
    }
    sb.views = [{ state: 'frozen', xSplit: 4, ySplit: fb - 1 }]
    finishSheet(sb, [30, 14, 34, 10, ...Array(span).fill(12)])
  }

  // ชีท รายการเบิก (ทุกหมวด มีคอลัมน์หมวดกำกับ)
  const s3 = wb.addWorksheet('รายการเบิก')
  sheetMeta(s3, 'MACHINE_REPORT – รายการใบเบิก', meta)
  lineTable(
    s3,
    win
      .filter((l) => !before(l.month))
      .map((l) => ({
        ...l,
        site,
        code,
        name,
        stkdes: l.note ? `${l.stkdes} (${l.note})` : l.stkdes,
      })),
  )
  await download(wb, `MACHINE_REPORT_${safeFile(code || name).replace(/\s+/g, '_')}.xlsx`)
}

// ---------------------------------------------------------------- การ์ดสรุป

export type CardTable = {
  title: string
  rows: { label: string; amount: number; litres: number }[]
}

/** การ์ดสรุป: ตารางตามสถานประกอบการ / กลุ่มเครื่องจักร / เดือน */
export async function exportCard({
  title,
  scope,
  fuel,
  tables,
  latest,
}: {
  title: string
  scope: string
  fuel: boolean
  tables: CardTable[]
  latest: string
}) {
  const wb = await newWorkbook()
  const ws = wb.addWorksheet(safeSheet(title, new Set()))
  sheetMeta(ws, `Machine Maintenance – ${title}`, [
    ['ขอบเขต', scope],
    ['ข้อมูล ณ เดือน', latest],
    ['วันที่ส่งออก', todayText()],
  ])
  for (const t of tables) {
    const list = t.rows.filter((r) => r.amount || r.litres)
    const total = list.reduce((s, r) => s + r.amount, 0)
    const litres = list.reduce((s, r) => s + r.litres, 0)
    sectionTitle(ws, t.title)
    const head = t.title.replace(/^ตาม/, '')
    if (fuel) {
      addTable(
        ws,
        [head, 'บาท', 'ลิตร', 'บาท/ลิตร'],
        list.map((r) => ({
          values: [r.label, r2(r.amount), r2(r.litres), r.litres ? r2(r.amount / r.litres) : null],
        })),
        { sumCols: [2, 3], numCols: [2, 3, 4] },
      )
      // แถวรวม: บาท/ลิตร เฉลี่ยทั้งตาราง
      if (list.length) {
        const tr = ws.getRow(ws.rowCount - 1)
        tr.getCell(4).value = litres ? r2(total / litres) : 0
        tr.getCell(4).numFmt = NUM
      }
    } else {
      addTable(
        ws,
        [head, 'บาท', '% ของยอด'],
        list.map((r) => ({
          values: [r.label, r2(r.amount), total ? r2((r.amount / total) * 100) : 0],
        })),
        { sumCols: [2, 3], numCols: [2, 3] },
      )
    }
  }
  finishSheet(ws, [40, 18, 18, 14])
  await download(wb, `${safeFile(title)}_${fileDate()}.xlsx`)
}

// ---------------------------------------------------------------- กลุ่มสินค้า

export async function exportMaterial({
  data,
  items,
  range,
}: {
  data: Materials
  items: MaterialItem[]
  range: string
}) {
  const g = data.group!
  const name = g.name
  const siteName = (code: string) => g.sites.find((s) => s.code === code)?.name ?? code
  const wb = await newWorkbook()
  const ws = wb.addWorksheet('รายการ')
  sheetMeta(ws, `Machine Maintenance – กลุ่มสินค้า ${[g.code, name].filter(Boolean).join(' ')}`, [
    ['ขอบเขต', 'ทุกแห่งรวมกัน · อะไหล่และวัสดุ'],
    ['ช่วงเวลา', range],
    ['วันที่ส่งออก', todayText()],
  ])
  const rows: TableRow[] = items.map((x) => ({
    values: [
      x.stkcod,
      x.stkdes,
      x.sites.length,
      x.sites.map(siteName).join(', '),
      r2(x.qty),
      x.unit,
      r2(x.amount),
      x.avg_price === null ? null : r2(x.avg_price),
      x.min_price === null ? null : r2(x.min_price),
      x.max_price === null ? null : r2(x.max_price),
      r2(x.saving),
    ],
  }))
  addTable(
    ws,
    [
      'รหัสสินค้า',
      'รายการ',
      'จำนวนแห่ง',
      'แห่งที่ใช้',
      'จำนวน',
      'หน่วย',
      'มูลค่า (บาท)',
      'ราคาเฉลี่ย',
      'ราคาต่ำสุด',
      'ราคาสูงสุด',
      'ประหยัดได้ (บาท)',
    ],
    rows,
    { sumCols: [7, 11], numCols: [5, 7, 8, 9, 10, 11] },
  )
  finishSheet(ws, [16, 40, 10, 40, 12, 10, 16, 14, 14, 14, 16])
  await download(wb, `กลุ่มสินค้า_${safeFile(name)}_${fileDate()}.xlsx`)
}
