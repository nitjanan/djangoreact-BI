import { ChevronRight, FileSpreadsheet } from "lucide-react";
import { useState } from "react";

import type { Schemas } from "@/api/client";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { downloadExcel } from "@/lib/export-excel";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";

import { SortHead, type Sort } from "./CarTable";
import { useExportFilters } from "./export-context";
import { PartPricesBody } from "./FleetOps";
import { Kpi, KpiStrip } from "./Kpi";

type Parts = Schemas["Parts"];
type Part = Schemas["Part"];
type TopPart = Schemas["TopPart"];
type PartPrices = Schemas["PartPrices"];
type PartPrice = Schemas["PartPrice"];
type PriceHistory = Schemas["PartPriceHistory"];

const TITLE = "อะไหล่ที่ใช้มากที่สุด";
const PRICES_TITLE = "ราคาอะไหล่ที่เปลี่ยนไป";
const ALL_TYPES = "__all__";

/** คอลัมน์ที่กดเรียงได้ (หัวคอลัมน์ = key ของ Sort) */
const SORT_COLUMNS = [
  { label: "จำนวน", value: (p: TopPart) => p.qty },
  { label: "ใช้ใน", value: (p: TopPart) => p.jobs },
  { label: "มูลค่า", unit: "บาท", value: (p: TopPart) => p.amount },
];

/** ชื่ออะไหล่ ถ้าไม่มีในรายการสินค้าของ webstock แสดงรหัสแทน */
function partName(p: { name: string; stkcod: string }) {
  return p.name || p.stkcod;
}

/** รายการอะไหล่ในใบแจ้งซ่อมหนึ่งใบ (ย่อไว้ กดเพื่อดู) */
export function PartsDetails({
  parts,
  amount,
  defaultOpen = false,
}: {
  parts: Part[];
  amount: number;
  defaultOpen?: boolean;
}) {
  return (
    <details className="group text-sm" open={defaultOpen}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 rounded text-xs text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
        <ChevronRight
          className="size-3.5 transition-transform group-open:rotate-90"
          aria-hidden
        />
        อะไหล่ที่ใช้ {parts.length} รายการ · {num(amount, 0)} บาท
      </summary>
      <ul className="mt-1.5 grid gap-1 border-l-2 border-primary/25 pl-3">
        {parts.map((p, i) => (
          <li
            key={`${p.docnum}-${p.stkcod}-${i}`}
            className="flex flex-wrap items-baseline gap-x-2"
          >
            <span className="min-w-0 flex-1">
              {/* รหัสสินค้านำหน้าชื่อ (ไม่มีชื่อ partName แสดงรหัสอยู่แล้ว) */}
              {p.name && p.stkcod && (
                <span className="mr-1.5 font-mono text-xs text-muted-foreground">
                  {p.stkcod}
                </span>
              )}
              {partName(p)}
              <span className="ml-1 text-xs text-muted-foreground">
                {p.docnum}
              </span>
            </span>
            <span className="text-muted-foreground tabular-nums">
              {num(p.qty, p.qty % 1 ? 2 : 0)} {p.unit}
            </span>
            <span className="w-24 text-right tabular-nums">
              {num(p.amount, 2)}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

const thaiDate = (iso: string) =>
  new Date(iso).toLocaleDateString("th-TH", {
    day: "numeric",
    month: "short",
    year: "2-digit",
  });

/** ราคาเดิม/ล่าสุดตามรหัสสินค้า (ไม่มี = ราคาตามงาน เช่น ค่าแรง เทียบไม่ได้) */
function priceHistory(prices?: PartPrices) {
  return new Map(
    (prices?.history ?? []).map((h) => [h.stkcod.toUpperCase(), h]),
  );
}

function priceExportRows(prices: PartPrices) {
  const row = (p: PartPrice) => [
    p.stkcod, p.name, p.unit, p.first_date, p.first_price, p.last_date, p.last_price, p.change, p.period_qty, p.impact,
  ]; // prettier-ignore
  return [
    [
      "รหัส",
      "ชื่ออะไหล่",
      "หน่วย",
      "จ่ายครั้งแรก",
      "ราคาเดิม/หน่วย",
      "จ่ายล่าสุด",
      "ราคาล่าสุด/หน่วย",
      "เปลี่ยน (%)",
      "จำนวนที่ใช้ในช่วงนี้",
      "จ่ายเพิ่ม/ลด (บาท)",
    ],
    ...prices.up.map(row),
    ...prices.down.map(row),
  ];
}

export function PartsSummary({
  data,
  prices,
}: {
  data: Parts;
  /** ราคาอะไหล่ที่เปลี่ยนไป แสดงเป็นอีกมุมมองในการ์ดเดียวกัน */
  prices?: PartPrices;
}) {
  const filters = useExportFilters();
  const [view, setView] = useState<"top" | "prices">("top");
  const history = priceHistory(prices);
  const minChange = prices?.min_change ?? 5;
  const priceCount = prices ? prices.up_count + prices.down_count : 0;
  // null = ลำดับจาก server (ใช้บ่อยที่สุดก่อน)
  const [sort, setSort] = useState<Sort>(null);
  // ประเภทการซ่อม (ของใบจ่าย) null = ทุกประเภท
  const [typeName, setTypeName] = useState<string | null>(null);
  const type = data.by_type.find((t) => t.name === typeName) ?? null;
  const list = type ? type.top : data.top;
  const onSort = (key: string) =>
    setSort((s) =>
      s?.key === key
        ? { key, dir: s.dir === "asc" ? "desc" : "asc" }
        : { key, dir: "desc" },
    );
  const column = SORT_COLUMNS.find((c) => c.label === sort?.key);
  const top =
    sort && column
      ? [...list].sort((a, b) =>
          sort.dir === "asc"
            ? column.value(a) - column.value(b)
            : column.value(b) - column.value(a),
        )
      : list;
  const coverage = data.job_count
    ? (data.jobs_with_parts / data.job_count) * 100
    : 0;

  if (data.jobs_with_parts === 0 && data.doc_count === 0) {
    return (
      <p className="rounded-xl border bg-card px-4 py-6 text-center text-sm text-muted-foreground">
        ยังไม่มีข้อมูลอะไหล่ของใบแจ้งซ่อมในตัวกรองนี้
        <span className="mt-1 block text-xs">
          อะไหล่มาจากใบจ่ายสินค้าภายใน-อะไหล่ใน Express (คลังกรอกเลขที่ใบแจ้งซ่อมในช่อง
          note3 · รถที่ไม่มีใบแจ้งซ่อมใช้ใบจ่ายที่ระบุรถในช่อง remark)
        </span>
      </p>
    );
  }

  const exportExcel = () =>
    view === "prices" && prices
      ? downloadExcel({
          title: PRICES_TITLE,
          unit: "บาท",
          filters,
          rows: priceExportRows(prices),
        })
      : downloadExcel({
          title: TITLE,
          unit: "บาท",
          filters: type ? [...filters, ["ประเภทการซ่อม", type.name]] : filters,
          rows: [
            [
              "รหัส",
              "ชื่ออะไหล่",
              "จำนวน",
              "หน่วย",
              "ใช้ในการซ่อม (ครั้ง)",
              "มูลค่า (บาท)",
              "จ่ายครั้งแรก",
              "ราคาเดิม/หน่วย",
              "จ่ายล่าสุด",
              "ราคาล่าสุด/หน่วย",
              "ราคาเปลี่ยน (%)",
            ],
            ...list.map((p) => [
              p.stkcod,
              p.name,
              p.qty,
              p.unit,
              p.jobs,
              p.amount,
              ...(() => {
                const h = history.get(p.stkcod.toUpperCase());
                return h
                  ? [
                      h.first_date,
                      h.first_price,
                      h.last_date,
                      h.last_price,
                      h.change,
                    ]
                  : ["", "", "", "", ""];
              })(),
            ]),
          ],
        });

  return (
    <div className="grid grid-cols-1 gap-4">
      <KpiStrip className="sm:grid-cols-3 xl:grid-cols-3">
        <Kpi
          label="ค่าอะไหล่รวม"
          value={num(data.amount, 0)}
          unit="บาท"
          note={
            data.doc_count > 0
              ? `รวม ${num(data.doc_amount, 0)} บาทจากใบจ่ายอะไหล่ของรถที่ไม่มีใบแจ้งซ่อม (${num(data.doc_count, 0)} ครั้ง)`
              : "จากใบจ่ายสินค้าภายใน (ของที่ซื้อมาเข้าคลังก่อนเสมอ)"
          }
        />
        <Kpi
          label="ค่าอะไหล่เฉลี่ยต่อการซ่อม"
          value={num(data.amount_per_job, 0)}
          unit="บาท/ครั้ง"
        />
        <Kpi
          label="ใบแจ้งซ่อมที่มีข้อมูลอะไหล่"
          value={`${num(data.jobs_with_parts, 0)} / ${num(data.job_count, 0)}`}
          unit="ใบ"
          meter={coverage}
          note={
            data.doc_count > 0
              ? "นับเฉพาะใบจ่ายที่คลังกรอกเลขที่ใบแจ้งซ่อม · รถที่ไม่มีใบแจ้งซ่อมนับจากใบจ่ายอะไหล่แทน"
              : "นับเฉพาะใบจ่ายอะไหล่ที่คลังกรอกเลขที่ใบแจ้งซ่อม"
          }
        />
      </KpiStrip>

      <div className="overflow-hidden rounded-xl border bg-card">
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5">
          {prices ? (
            <div
              className="inline-flex rounded-lg border bg-muted p-0.5 text-sm"
              role="group"
              aria-label="มุมมองอะไหล่"
            >
              {(
                [
                  ["top", "ใช้มากที่สุด", null],
                  ["prices", "ราคาเปลี่ยน", priceCount],
                ] as const
              ).map(([key, label, count]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={view === key}
                  onClick={() => setView(key)}
                  className={cn(
                    "rounded-md px-2.5 py-1 whitespace-nowrap",
                    view === key
                      ? "bg-card font-semibold shadow-sm"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {label}
                  {count != null && (
                    <span className="ml-1 tabular-nums opacity-70">
                      {num(count, 0)}
                    </span>
                  )}
                </button>
              ))}
            </div>
          ) : (
            <h3 className="text-sm font-semibold">{TITLE}</h3>
          )}
          {view === "top" && (
            <span className="text-sm text-muted-foreground">
              เรียงตามจำนวนครั้งที่ใช้ {list.length} อันดับแรก
              {type &&
                ` · ${type.name} ${num(type.amount, 0)} บาท (${num(type.jobs, 0)} ครั้ง)`}
            </span>
          )}
          {view === "top" && data.by_type.length > 1 && (
            <Select
              value={type?.name ?? ALL_TYPES}
              onValueChange={(v) => setTypeName(v === ALL_TYPES ? null : v)}
            >
              <SelectTrigger
                className="ml-auto w-full bg-card sm:w-64"
                aria-label="กรองอะไหล่ตามประเภทการซ่อม"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_TYPES}>ทุกประเภทการซ่อม</SelectItem>
                {data.by_type.map((t) => (
                  <SelectItem key={t.name} value={t.name}>
                    {t.name} · {num(t.amount, 0)} บาท
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={exportExcel}
            className={
              view === "top" && data.by_type.length > 1
                ? "text-muted-foreground"
                : "ml-auto text-muted-foreground"
            }
            aria-label={`ดาวน์โหลด Excel: ${view === "prices" ? PRICES_TITLE : TITLE}`}
          >
            <FileSpreadsheet />
            Excel
          </Button>
        </div>
        {view === "prices" && prices ? (
          <>
            <p className="px-4 pt-3 text-sm text-muted-foreground">
              ราคาต่อหน่วยจากใบจ่ายสินค้าภายใน · ราคาเดิม/ล่าสุด = ค่ากลางของการจ่าย 3
              ครั้งแรก/ล่าสุด (ย้อนไปถึงปีก่อน) · ไม่นับรายการราคาตามงาน (ค่าแรง จ้างทำ)
              และที่เปลี่ยนไม่ถึง {num(prices.min_change, 0)}%
            </p>
            <PartPricesBody data={prices} />
          </>
        ) : (
          <Table className="text-sm">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-10">#</TableHead>
                <TableHead>อะไหล่</TableHead>
                {SORT_COLUMNS.map((c) => (
                  <SortHead
                    key={c.label}
                    label={c.label}
                    unit={c.unit}
                    numeric
                    sort={sort}
                    onSort={onSort}
                  />
                ))}
                {prices && (
                  <>
                    <TableHead className="text-right">ราคาเดิม/หน่วย</TableHead>
                    <TableHead className="text-right">ล่าสุด/หน่วย</TableHead>
                    <TableHead className="text-right">เปลี่ยน</TableHead>
                  </>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {top.map((p, i) => (
                <TableRow key={p.stkcod || p.name}>
                  <TableCell className="text-muted-foreground tabular-nums">
                    {i + 1}
                  </TableCell>
                  <TableCell className="max-w-[28rem] whitespace-normal">
                    {partName(p)}
                    {p.name && p.stkcod && (
                      <span className="ml-1.5 text-xs text-muted-foreground">
                        {p.stkcod}
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap tabular-nums">
                    {num(p.qty, p.qty % 1 ? 2 : 0)} {p.unit}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap tabular-nums">
                    {p.jobs} ครั้ง
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {num(p.amount, 2)}
                  </TableCell>
                  {prices && (
                    <PriceCells
                      history={history.get(p.stkcod.toUpperCase())}
                      minChange={minChange}
                    />
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
    </div>
  );
}

/** ราคาเดิม/ล่าสุดพร้อมวันที่ และ % ที่เปลี่ยน · เปลี่ยนไม่ถึง minChange = ถือว่าคงที่ (สีจาง) */
function PriceCells({
  history,
  minChange,
}: {
  history: PriceHistory | undefined;
  minChange: number;
}) {
  if (!history) {
    return (
      <TableCell
        colSpan={3}
        className="text-right text-xs text-muted-foreground"
        title="ไม่พบราคาต่อหน่วยในใบจ่ายสินค้าภายใน"
      >
        -
      </TableCell>
    );
  }
  const h = history;
  const moved = h.steady && Math.abs(h.change) >= minChange;
  const date = (iso: string) => (
    <div className="text-xs text-muted-foreground">{thaiDate(iso)}</div>
  );
  return (
    <>
      <TableCell className="text-right whitespace-nowrap tabular-nums">
        {num(h.first_price, 2)}
        {date(h.first_date)}
      </TableCell>
      <TableCell className="text-right whitespace-nowrap tabular-nums">
        {h.times > 1 ? (
          <>
            {num(h.last_price, 2)}
            {date(h.last_date)}
          </>
        ) : (
          <span className="text-xs text-muted-foreground">จ่ายครั้งเดียว</span>
        )}
      </TableCell>
      <TableCell
        title={
          h.steady
            ? undefined
            : `ราคาต่อหน่วยแต่ละครั้งต่างกันเกิน 2 เท่า (ราคาตามงาน หรือคนละยี่ห้อ/ผู้ขาย) · เดิม→ล่าสุด ${h.change > 0 ? "+" : ""}${num(h.change, 1)}%`
        }
        className={cn(
          "text-right whitespace-nowrap tabular-nums",
          !moved
            ? "text-muted-foreground"
            : h.change > 0
              ? "font-medium text-destructive"
              : "font-medium text-chart-1",
        )}
      >
        {h.times < 2
          ? "-"
          : !h.steady
            ? "ราคาแกว่ง"
            : moved
              ? `${h.change > 0 ? "▲ +" : "▼ "}${num(h.change, 1)}%`
              : "คงที่"}
      </TableCell>
    </>
  );
}
