/** รายงานผู้บริหารแบบ PDF (หน้าพิมพ์ตามต้นแบบ R6.4)
 *
 * A4 แนวนอน (คอลัมน์หมวดมากกว่าต้นแบบ 1 คอลัมน์: วัตถุระเบิด)
 * แสดงในหน้า Preview (iframe) จัดเป็นแผ่น A4 ทีละหน้า ตารางยาวแบ่งต่อหน้าถัดไปพร้อมหัวตาราง
 * ดาวน์โหลด = ถ่ายภาพแต่ละแผ่นด้วย html2canvas แล้วรวมเป็น .pdf ด้วย jsPDF (ตัวอักษรไทยแสดงเหมือนบนจอ)
 * หน้าแรก: ภาพรวม (การ์ดสรุป, เทียบแห่ง, รายเดือน + กราฟ, ตามกลุ่มเครื่องจักร)
 * หน้าถัดไป (รูปแบบ full): รายละเอียดทีละแห่ง
 */
import type { IssueKindCode, MachineMaintenance, MmRegistry } from '@/api/hooks'
import { todayText } from '@/lib/excel-report'

import {
  KIND_HEAD,
  byMonth,
  groupStats,
  maintenanceOf,
  monthFull,
  rangeText,
  stats,
  type Stats,
} from './exports'
import { KIND_COLOR } from './shared'

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)
const money = (v: number) =>
  v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** คอลัมน์ตัวเลขของตาราง (ตรงกับ KIND_HEAD) */
const cellValues = (s: Stats) => [
  s.parts,
  s.service,
  s.lube,
  s.grease,
  maintenanceOf(s),
  s.explosive,
  s.fuel,
  s.litres,
]
/** คอลัมน์ "ค่าซ่อมบำรุงรวม" ตัวหนา */
const BOLD_COL = 4

type Line = { label: string; sub?: string; st?: Stats }

function emptyStats(): Stats {
  return { parts: 0, service: 0, lube: 0, grease: 0, fuel: 0, explosive: 0, litres: 0 }
}

function tableHTML(first: string, rows: Line[], totalText = 'รวม') {
  const tot = emptyStats()
  for (const r of rows)
    if (r.st) for (const k of Object.keys(tot) as (keyof Stats)[]) tot[k] += r.st[k]
  const cells = (s: Stats) =>
    cellValues(s)
      .map((v, i) => `<td class="n">${i === BOLD_COL ? `<b>${money(v)}</b>` : money(v)}</td>`)
      .join('')
  return (
    `<table class="pt"><thead><tr><th>${first}</th>${KIND_HEAD.map((h) => `<th class="n">${h}</th>`).join('')}</tr></thead><tbody>` +
    rows
      .map(
        (r) =>
          `<tr><td>${esc(r.label)}${r.sub ? `<small> · ${esc(r.sub)}</small>` : ''}</td>${
            r.st ? cells(r.st) : `<td colspan="${KIND_HEAD.length}" class="muted">ไม่มีข้อมูล</td>`
          }</tr>`,
      )
      .join('') +
    `</tbody><tfoot><tr><td>${totalText}</td>${cells(tot)}</tr></tfoot></table>`
  )
}

/** หมวดในกราฟแท่งซ้อน (ล้านบาท) */
const CHART_KINDS: [IssueKindCode, string][] = [
  ['parts', 'อะไหล่และวัสดุ'],
  ['service', 'ค่าบริการ'],
  ['lube', 'น้ำมันหล่อลื่น'],
  ['grease', 'จารบี'],
  ['fuel', 'น้ำมันเชื้อเพลิง'],
]

function chartsHTML(months: { label: string; st: Stats }[]) {
  const total = (s: Stats) => CHART_KINDS.reduce((t, [k]) => t + s[k], 0)
  const peak = Math.max(1, ...months.map((m) => total(m.st)))
  const lpeak = Math.max(1, ...months.map((m) => m.st.litres))
  const col = (label: string, inner: string, val: string) =>
    `<div class="pc-col"><div class="pc-bar">${inner}</div><span>${esc(label.replace(/ \d{4}$/, ''))}</span><small>${val}</small></div>`
  const baht = months
    .map((m) =>
      col(
        m.label,
        CHART_KINDS.map(
          ([k]) => `<i style="height:${(Math.max(0, m.st[k]) / peak) * 100}%;background:${KIND_COLOR[k]}"></i>`,
        ).join(''),
        (total(m.st) / 1e6).toFixed(2),
      ),
    )
    .join('')
  const lit = months
    .map((m) =>
      col(
        m.label,
        `<i style="height:${(m.st.litres / lpeak) * 100}%;background:${KIND_COLOR.fuel}"></i>`,
        (m.st.litres / 1e3).toFixed(1),
      ),
    )
    .join('')
  return (
    `<div class="pc-wrap"><div><h4>มูลค่าเบิกรายเดือน (ล้านบาท)</h4><div class="pc">${baht}</div>` +
    `<p class="muted">${CHART_KINDS.map(([k, n]) => `<b style="color:${KIND_COLOR[k]}">■</b> ${n}`).join(' ')}</p></div>` +
    `<div><h4>ปริมาณน้ำมันรายเดือน (พันลิตร)</h4><div class="pc">${lit}</div></div></div>`
  )
}

function cardsHTML(s: Stats) {
  const cards: [string, string][] = [
    ['ค่าซ่อมบำรุงรวม (บาท)', money(maintenanceOf(s))],
    ['น้ำมันหล่อลื่น (บาท)', money(s.lube)],
    ['จารบี (บาท)', money(s.grease)],
    ['น้ำมันเชื้อเพลิง (บาท)', money(s.fuel)],
    ['น้ำมันเชื้อเพลิง (ลิตร)', money(s.litres)],
  ]
  return `<div class="pcards">${cards
    .map(([a, b], i) => `<div class="pcard${i === 0 ? ' strong' : ''}"><span>${a}</span><b>${b}</b></div>`)
    .join('')}</div>`
}

/** ขนาดแผ่น A4 แนวนอนที่ 96 dpi */
const SHEET_W = 1123
const SHEET_H = 794
const PAD = 45 // 12 มม.
const FOOT = 26

const CSS = `
html,body{margin:0}
body{background:#e9eef2;font-family:"Angsana New","Noto Sans Thai",serif;font-size:14pt;color:#112c44;print-color-adjust:exact;-webkit-print-color-adjust:exact}
#source{position:absolute;left:-99999px;top:0;width:${SHEET_W - PAD * 2}px}
#pages{padding:16px 0}
.sheet{position:relative;width:${SHEET_W}px;height:${SHEET_H}px;margin:0 auto 16px;padding:${PAD}px ${PAD}px 0;box-sizing:border-box;background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.18);overflow:hidden}
.sheet .body{height:${SHEET_H - PAD - FOOT - 18}px;overflow:hidden}
.pfoot{position:absolute;left:${PAD}px;right:${PAD}px;bottom:14px;display:flex;justify-content:space-between;font-size:14pt;color:#5b6f80;border-top:.5pt solid #c9d8e4;padding-top:2pt}
h1{font-size:14pt;margin:0;color:#14695e}
h2{font-size:14pt;margin:0 0 6pt}
h3{font-size:14pt;margin:10pt 0 4pt}
h4{font-size:14pt;margin:4pt 0}
p{margin:2pt 0}
table{width:100%;border-collapse:collapse;font-size:14pt}
th,td{padding:1pt 4pt;border-bottom:.5pt solid #c9d8e4;text-align:left;vertical-align:top}
.n{text-align:right;white-space:nowrap}
thead th{border-bottom:1pt solid #112c44;vertical-align:bottom}
tbody td:first-child,tfoot td:first-child{white-space:nowrap}
tfoot td{font-weight:700;border-top:1pt solid #112c44;background:#e3f1ec}
.pmeta{width:auto;margin-bottom:6pt}
.pmeta th{width:110pt}
small,.muted{color:#4b6174}
.pcards{display:grid;grid-template-columns:repeat(5,1fr);gap:4pt;margin:6pt 0}
.pcard{border:.5pt solid #c9d8e4;border-radius:4pt;padding:3pt 5pt}
.pcard span{display:block;color:#4b6174}
.pcard b{font-size:14pt}
.pcard.strong{background:#e3f1ec}
.pc-wrap{display:grid;grid-template-columns:1fr 1fr;gap:10pt;margin-top:6pt}
.pc{display:flex;align-items:flex-end;gap:2pt;height:90pt;border-bottom:.5pt solid #112c44}
.pc-col{flex:1;display:flex;flex-direction:column;align-items:center;height:100%;justify-content:flex-end}
.pc-bar{width:70%;height:70pt;display:flex;flex-direction:column-reverse}
.pc-bar i{display:block}
.pc-col span,.pc-col small{font-size:12pt;line-height:1}
@page{size:A4 landscape;margin:0}
@media print{body{background:#fff}#pages{padding:0}.sheet{margin:0;box-shadow:none;break-after:page}.sheet:last-child{break-after:auto}}
`

export type ExecArgs = {
  data: MachineMaintenance
  reg: MmRegistry
  siteIds: string[]
  mode: 'full' | 'overview'
  filterText: string
  groupId: number | null
}

export const pdfFileName = () => `รายงานการซ่อมบำรุงเครื่องจักร_${todayText().replace(/\//g, '-')}.pdf`

/** เอกสาร HTML ของรายงาน: #source = บล็อกต้นฉบับแยกตามส่วน (ภาพรวม / รายแห่ง) รอจัดลงแผ่นใน #pages */
export function buildExecutiveHtml({ data, reg, siteIds, mode, filterText, groupId }: ExecArgs) {
  const rows = reg.rows.filter((r) => groupId === null || r.machine_group_id === groupId)
  const sites = data.sites
    .filter((s) => siteIds.includes(s.id))
    .map((s) => {
      const rs = rows.filter((r) => r.site_id === s.id)
      const last = rs.reduce((m, r) => (r.month > m ? r.month : m), '')
      return { name: s.name, rows: rs, latest: last ? monthFull(last) : '', st: stats(rs) }
    })
  const loaded = sites.filter((s) => s.rows.length)
  const all = loaded.flatMap((s) => s.rows)
  const range = rangeText(reg.months)
  const latestText = loaded.map((s) => `${s.name} ${s.latest}`).join(' · ') || '—'

  const meta = (site?: (typeof sites)[number]) =>
    `<table class="pmeta"><tr><th>ช่วงเดือน</th><td>${esc(range)}</td></tr>` +
    `<tr><th>สถานประกอบการ</th><td>${esc(site ? site.name : sites.map((s) => s.name).join(', '))}</td></tr>` +
    (site ? '' : `<tr><th>ตัวกรอง</th><td>${esc(filterText)}</td></tr>`) +
    `<tr><th>วันที่ข้อมูลล่าสุด</th><td>${esc(site ? site.latest || '—' : latestText)}</td></tr>` +
    `<tr><th>วันที่จัดทำ</th><td>${todayText()}</td></tr></table>`
  // บล็อกหนึ่งไม่ถูกตัดกลาง (ยกเว้นตารางยาว แบ่งตามแถว)
  const block = (title: string, table: string) => `<div class="pblock"><h3>${title}</h3>${table}</div>`

  const mAll = byMonth(reg.months, all)
  let html =
    `<section><div><h1>Machine Maintenance</h1><h2>รายงานการซ่อมบำรุงเครื่องจักร</h2>${meta()}</div>${cardsHTML(stats(all))}` +
    block(
      '1) เปรียบเทียบสถานประกอบการ',
      tableHTML(
        'สถานประกอบการ',
        sites.map((s) =>
          s.rows.length ? { label: s.name, sub: `ข้อมูลถึง ${s.latest}`, st: s.st } : { label: s.name },
        ),
        'รวมทุกแห่ง',
      ),
    ) +
    block('2) ยอดรายเดือน รวมทุกแห่ง', tableHTML('เดือน', mAll)) +
    chartsHTML(mAll) +
    block('3) ยอดตามกลุ่มเครื่องจักร รวมทุกแห่ง', tableHTML('กลุ่มเครื่องจักร', groupStats(reg, all))) +
    '</section>'
  if (mode === 'full')
    for (const s of loaded) {
      const ms = byMonth(reg.months, s.rows)
      html +=
        `<section><div><h2>รายละเอียด – ${esc(s.name)}</h2>${meta(s)}</div>${cardsHTML(s.st)}` +
        block('1) ยอดรายเดือน', tableHTML('เดือน', ms)) +
        chartsHTML(ms) +
        block('2) ยอดตามกลุ่มเครื่องจักร', tableHTML('กลุ่มเครื่องจักร', groupStats(reg, s.rows))) +
        '</section>'
    }
  return `<!DOCTYPE html><html lang="th"><head><meta charset="utf-8"><title>${esc(pdfFileName())}</title><style>${CSS}</style></head><body><div id="source">${html}</div><div id="pages"></div></body></html>`
}

/** จัดบล็อกใน #source ลงแผ่น A4: แต่ละส่วนขึ้นแผ่นใหม่ บล็อกที่ไม่พอย้ายไปแผ่นถัดไป
 * ตารางยาวแบ่งแถวต่อแผ่นถัดไป (หัวตาราง "(ต่อ)" ซ้ำ แถวรวมอยู่ท้ายตาราง) */
export function paginate(doc: Document) {
  const out = doc.getElementById('pages')!
  out.textContent = ''
  const sheets: HTMLElement[] = []
  const newSheet = () => {
    const sheet = doc.createElement('div')
    sheet.className = 'sheet'
    const body = doc.createElement('div')
    body.className = 'body'
    sheet.append(body)
    out.append(sheet)
    sheets.push(sheet)
    return body
  }
  const fits = (body: HTMLElement) => body.scrollHeight <= body.clientHeight + 1
  // สำเนาบล็อกตารางสำหรับแผ่นถัดไป: หัวข้อ (ต่อ) + หัวตาราง + tbody ว่าง
  const continuation = (blk: HTMLElement) => {
    const c = blk.cloneNode(true) as HTMLElement
    const h = c.querySelector('h3')
    if (h && !h.textContent!.endsWith('(ต่อ)')) h.textContent += ' (ต่อ)'
    c.querySelector('tbody')!.textContent = ''
    c.querySelector('tfoot')?.remove()
    return c
  }

  for (const sec of doc.querySelectorAll<HTMLElement>('#source > section')) {
    let body = newSheet()
    for (const blk of [...sec.children] as HTMLElement[]) {
      body.append(blk)
      if (fits(body)) continue
      const table = blk.querySelector<HTMLTableElement>('table.pt')
      if (!table) {
        if (body.children.length > 1) {
          body = newSheet()
          body.append(blk)
        }
        continue
      }
      // ตาราง: ใส่ทีละแถวจนเต็มแผ่น
      const tbody = table.tBodies[0]
      const rows = [...tbody.rows]
      const tfoot = table.tFoot
      tbody.textContent = ''
      tfoot?.remove()
      if (!fits(body) && body.children.length > 1) {
        body = newSheet()
        body.append(blk)
      }
      let cur = blk
      for (const r of rows) {
        cur.querySelector('tbody')!.append(r)
        if (fits(body)) continue
        r.remove()
        body = newSheet()
        cur = continuation(blk)
        body.append(cur)
        cur.querySelector('tbody')!.append(r)
      }
      if (tfoot) {
        cur.querySelector('table')!.append(tfoot)
        if (!fits(body)) {
          // แถวรวมไม่พอ: ยกแถวสุดท้ายไปพร้อมแถวรวม
          tfoot.remove()
          const last = cur.querySelector('tbody')!.lastElementChild
          last?.remove()
          body = newSheet()
          cur = continuation(blk)
          body.append(cur)
          if (last) cur.querySelector('tbody')!.append(last)
          cur.querySelector('table')!.append(tfoot)
        }
      }
    }
  }
  sheets.forEach((sheet, i) => {
    const foot = doc.createElement('div')
    foot.className = 'pfoot'
    // ช่องซ้ายเว้นว่าง ให้เลขหน้าชิดขวาเหมือนเดิม (justify-content: space-between)
    const a = doc.createElement('span')
    const b = doc.createElement('span')
    b.textContent = `หน้า ${i + 1} / ${sheets.length}`
    foot.append(a, b)
    sheet.append(foot)
  })
  return sheets
}

/** ถ่ายภาพแต่ละแผ่นแล้วรวมเป็นไฟล์ PDF A4 แนวนอน */
export async function downloadPdf(
  sheets: HTMLElement[],
  name: string,
  onProgress?: (done: number, total: number) => void,
) {
  const [{ jsPDF }, { default: html2canvas }] = await Promise.all([
    import('jspdf'),
    import('html2canvas-pro'),
  ])
  const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4', compress: true })
  for (const [i, sheet] of sheets.entries()) {
    onProgress?.(i, sheets.length)
    const canvas = await html2canvas(sheet, {
      scale: 2,
      backgroundColor: '#ffffff',
      width: SHEET_W,
      height: SHEET_H,
      windowWidth: SHEET_W,
    })
    if (i) pdf.addPage('a4', 'landscape')
    pdf.addImage(canvas.toDataURL('image/jpeg', 0.92), 'JPEG', 0, 0, 297, 210)
  }
  onProgress?.(sheets.length, sheets.length)
  pdf.save(name)
}
