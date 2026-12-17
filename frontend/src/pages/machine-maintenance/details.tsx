/** หน้าต่างรายละเอียดของ Machine Maintenance (เปิดเมื่อกดการ์ด/แห่ง/เครื่อง/กลุ่มสินค้า)
 *
 * การ์ดสรุป: แห่ง -> กลุ่มเครื่องจักร -> เครื่อง -> รายงานเครื่องจักร (ช่วงรายงานไม่เกิน 12 เดือน x กลุ่มสินค้า)
 * กลุ่มสินค้า: ภาพรวมทุกแห่ง รายเดือน รายแห่ง และรายการสินค้าพร้อมราคาต่ำสุด–สูงสุด
 * เทียบกลุ่มเครื่องจักร: แห่ง -> เครื่องในกลุ่มนั้น -> รายงานเครื่องจักร
 */
import { useMemo, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  ChevronRight,
  ExternalLink,
  FileSpreadsheet,
  Search,
} from "lucide-react";
import { Link } from "react-router";

import Chart from "react-apexcharts";

import {
  useMachineReport,
  useMaterials,
  useMmRegistry,
  useMmRegistryLines,
  type IssueKindCode,
  type MachineEfficiency,
  type MachineMaintenance,
  type MachineMoves,
  type MachineRef,
  type MachineReportLine,
  type MmMachineRow,
  type MmMachines,
  type MmSite,
} from "@/api/hooks";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { carHistoryPath } from "@/lib/car-path";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ChartCard } from "@/pages/dashboard/ChartCard";
import { baseOptions } from "@/pages/dashboard/chart-theme";

import { exportCard, exportLines, exportMachineReport, exportMaterial, exportRegistry, monthFull } from "./exports";
import {
  BUSINESS_COLOR,
  COST_CENTRE,
  KIND_COLOR,
  MAINTENANCE_KINDS,
  NO_GROUP,
  monthLabel,
  monthYear,
  thaiDate,
} from "./shared";

export type CardId =
  | "maintenance"
  | "parts"
  | "service"
  | "lube"
  | "grease"
  | "lubes"
  | "fuel"
  | "explosive";

export type DetailView =
  | { type: "card"; card: CardId; site?: string; dep?: string }
  /** end/start = ช่วงรายงาน (null ทั้งคู่ = 12 เดือนล่าสุด) */
  | { type: "machine"; ref: MachineRef; end: string | null; start?: string | null }
  | { type: "material"; group: string }
  | { type: "compare"; site: string; dep: number }
  | { type: "site"; site: string }
  | { type: "allMachines" }
  | { type: "registry"; company: string };

export type Period = {
  /** บริษัทที่เลือกบนหน้า (ALL = ทุกบริษัท) */
  company: string | null;
  year: number | null;
  monthFrom: number | null;
  monthTo: number | null;
  /** ประเภทยานพาหนะที่กรองบนหน้า (null = ทุกประเภท) */
  carType: number | null;
  /** กลุ่มเครื่องจักรที่กรองบนหน้า (null = ทุกกลุ่ม) */
  groupId: number | null;
};

type Nav = {
  push: (v: DetailView) => void;
  replace: (v: DetailView) => void;
};

const CARDS: Record<
  CardId,
  { title: string; kinds: IssueKindCode[]; color: string }
> = {
  maintenance: {
    title: "ค่าซ่อมบำรุงรวม (ไม่รวมน้ำมัน)",
    kinds: MAINTENANCE_KINDS,
    color: KIND_COLOR.parts,
  },
  parts: { title: "อะไหล่และวัสดุ", kinds: ["parts"], color: KIND_COLOR.parts },
  service: {
    title: "ค่าบริการ",
    kinds: ["service"],
    color: KIND_COLOR.service,
  },
  lube: { title: "น้ำมันหล่อลื่น", kinds: ["lube"], color: KIND_COLOR.lube },
  grease: { title: "จารบี", kinds: ["grease"], color: KIND_COLOR.grease },
  lubes: {
    title: "น้ำมันหล่อลื่น + จารบี",
    kinds: ["lube", "grease"],
    color: KIND_COLOR.lube,
  },
  fuel: { title: "น้ำมันเชื้อเพลิง", kinds: ["fuel"], color: KIND_COLOR.fuel },
  explosive: {
    title: "วัตถุระเบิด",
    kinds: ["explosive"],
    color: KIND_COLOR.explosive,
  },
};

const th = "px-3 py-2 text-right font-medium whitespace-nowrap";
const td = "px-3 py-2 text-right tabular-nums whitespace-nowrap";
const PAGE = 25;
// ตารางยาวในหน้าต่างรายละเอียด (ใบเบิกทะเบียนข้อมูล, รายการสินค้า): หน้าสั้น ไม่ต้องเลื่อนยาว
const SHORT_PAGE = 10;

const sumKinds = (m: MmMachineRow, kinds: IssueKindCode[]) =>
  kinds.reduce((t, k) => t + (m.amounts[k] ?? 0), 0);

function depKey(m: MmMachineRow) {
  if (m.machine_group_id) return String(m.machine_group_id);
  return m.is_cost_centre ? "cc" : "none";
}

function depName(machines: MmMachines | undefined, key: string) {
  if (key === "cc") return COST_CENTRE;
  if (key === "none") return NO_GROUP;
  return (
    machines?.machine_groups.find((d) => String(d.id) === key)?.name ?? `กลุ่ม #${key}`
  );
}

function machineRef(m: MmMachineRow): MachineRef {
  return { site: m.site_id, car: m.car_id, remark: m.remark };
}

function MiniBar({
  value,
  max,
  color,
}: {
  value: number;
  max: number;
  color: string;
}) {
  return (
    <div className="h-2 w-full min-w-16 overflow-hidden rounded-full bg-muted">
      <span
        className="block h-full rounded-full"
        style={{
          width: `${max > 0 ? Math.max(1, (value / max) * 100) : 0}%`,
          background: color,
        }}
      />
    </div>
  );
}

/** ปุ่มส่งออก Excel (รูปแบบตามต้นแบบ ดู ./exports) */
function ExportButton({
  onExport,
  label = "ส่งออก Excel",
  disabled,
}: {
  onExport: () => Promise<void>;
  label?: string;
  disabled?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={disabled || busy}
      onClick={() => {
        setBusy(true);
        void onExport().finally(() => setBusy(false));
      }}
    >
      <FileSpreadsheet className="size-4" aria-hidden />
      {busy ? "กำลังสร้างไฟล์…" : label}
    </Button>
  );
}

function Pager({
  page,
  total,
  onPage,
  size = PAGE,
}: {
  page: number;
  total: number;
  onPage: (p: number) => void;
  size?: number;
}) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-end gap-2 pt-2 text-sm">
      <Button
        variant="outline"
        size="sm"
        disabled={page === 0}
        onClick={() => onPage(page - 1)}
      >
        ก่อนหน้า
      </Button>
      <span className="tabular-nums">
        หน้า {page + 1} / {pages}
      </span>
      <Button
        variant="outline"
        size="sm"
        disabled={page + 1 >= pages}
        onClick={() => onPage(page + 1)}
      >
        ถัดไป
      </Button>
    </div>
  );
}

// ---------------------------------------------------------------- panel

export function DetailSheet({
  stack,
  onStack,
  data,
  machines,
  period,
}: {
  stack: DetailView[];
  onStack: (s: DetailView[]) => void;
  data: MachineMaintenance;
  machines: MmMachines | undefined;
  period: Period;
}) {
  const view = stack.at(-1);
  const nav: Nav = {
    push: (v) => onStack([...stack, v]),
    replace: (v) => onStack([...stack.slice(0, -1), v]),
  };
  return (
    <Sheet open={!!view} onOpenChange={(open) => !open && onStack([])}>
      <SheetContent
        side="right"
        className="w-full gap-0 overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-[min(1500px,96vw)]"
      >
        {view && (
          <div className="grid gap-4 p-4 pt-10 md:p-6 md:pt-10">
            {stack.length > 1 && (
              <Button
                variant="ghost"
                size="sm"
                className="w-fit"
                onClick={() => onStack(stack.slice(0, -1))}
              >
                <ArrowLeft className="size-4" aria-hidden /> กลับ
              </Button>
            )}
            {view.type === "card" && (
              <CardDrill
                view={view}
                data={data}
                machines={machines}
                period={period}
                nav={nav}
              />
            )}
            {view.type === "machine" && (
              <MachineReportPanel
                key={`${view.ref.site}-${view.ref.car}-${view.ref.remark}`}
                view={view}
                nav={nav}
              />
            )}
            {view.type === "material" && (
              <MaterialPanel group={view.group} period={period} />
            )}
            {view.type === "site" && <SiteMonthly view={view} data={data} />}
            {view.type === "registry" && (
              <RegistryPanel
                company={view.company}
                data={data}
                period={period}
                nav={nav}
              />
            )}
            {view.type === "allMachines" && (
              <AllMachinesPanel data={data} machines={machines} nav={nav} />
            )}
            {view.type === "compare" && (
              <CompareSite
                view={view}
                data={data}
                machines={machines}
                nav={nav}
              />
            )}
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

// สีชุดของทะเบียนข้อมูล (แห่ง/กลุ่มเครื่องจักร) แยกกันได้ชัดบนพื้นขาว
const REGISTRY_COLORS = [
  "#2a78d6", "#199e70", "#d95926", "#7c6fe0", "#c98500", "#d661a6",
  "#0e8a8f", "#ff7a59", "#0b4f5a", "#a5a8f5", "#8fd3d1", "#f2a48f",
  "#6b7371", "#e0b400", "#4fb3e8", "#b8c4c8",
]; // prettier-ignore

type RegistryLineKey = {
  month: string;
  site: string;
  groupId: number | null;
  label: string;
};

/** ปุ่ม "ดูทะเบียนข้อมูล": ยอดเบิกพัสดุรายเดือน เทียบแห่ง หรือดูรายแห่งแยกกลุ่มเครื่องจักร
 * กดเดือนบนกราฟเพื่อกรองเดือน กด "ดูใบเบิก" เพื่อดูบรรทัดใบเบิก */
function RegistryPanel({
  company,
  data,
  period,
  nav,
}: {
  company: string;
  data: MachineMaintenance;
  period: Period;
  nav: Nav;
}) {
  const query = useMmRegistry(
    company,
    period.year,
    period.monthFrom,
    period.monthTo,
    period.carType,
  );
  const reg = query.data;
  const single = data.sites.length === 1;
  const [mode, setMode] = useState<"compare" | "site">(
    single ? "site" : "compare",
  );
  const [site, setSite] = useState(data.sites[0]?.id ?? "");
  const [group, setGroup] = useState("all");
  const [month, setMonth] = useState("all");
  const [measure, setMeasure] = useState<"baht" | "litres">("baht");
  const [lineKey, setLineKey] = useState<RegistryLineKey | null>(null);
  const [page, setPage] = useState(0);
  const compare = mode === "compare";
  const siteName = (id: string) =>
    data.sites.find((s) => s.id === id)?.name ?? id;
  const depName = (id: number | null) =>
    id === null
      ? NO_GROUP
      : (reg?.machine_groups.find((d) => d.id === id)?.name ?? NO_GROUP);

  const view = useMemo(() => {
    if (!reg) return null;
    const rows = reg.rows.filter(
      (r) =>
        (compare || r.site_id === site) &&
        (group === "all" ||
          (group === "0"
            ? r.machine_group_id === null
            : r.machine_group_id === Number(group))),
    );
    const total = (r: (typeof rows)[number]) =>
      Object.values(r.amounts).reduce((t, v) => t + (v ?? 0), 0);
    // แถวแยก: เทียบแห่ง = แห่ง, รายแห่ง = กลุ่มเครื่องจักร
    const entityOf = (r: (typeof rows)[number]) =>
      compare ? r.site_id : String(r.machine_group_id ?? 0);
    const order = compare
      ? data.sites.map((s) => s.id)
      : [...reg.machine_groups.map((d) => String(d.id)), "0"];
    const present = new Set(rows.map(entityOf));
    const entities = order
      .filter((e) => present.has(e))
      .map((e, i) => ({
        key: e,
        name: compare ? siteName(e) : depName(e === "0" ? null : Number(e)),
        color: REGISTRY_COLORS[i % REGISTRY_COLORS.length],
      }));
    const months = reg.months.filter((m) => month === "all" || m === month);
    const cells = new Map<
      string,
      {
        baht: number;
        fuel: number;
        litres: number;
        lines: number;
        rows: typeof rows;
      }
    >();
    for (const r of rows) {
      if (!months.includes(r.month)) continue;
      const k = `${r.month}|${entityOf(r)}`;
      const c = cells.get(k) ?? {
        baht: 0,
        fuel: 0,
        litres: 0,
        lines: 0,
        rows: [],
      };
      c.baht += total(r);
      c.fuel += r.amounts.fuel ?? 0;
      c.litres += r.fuel_litres;
      c.lines += r.lines;
      c.rows.push(r);
      cells.set(k, c);
    }
    const entries = months.flatMap((m) =>
      entities.flatMap((e) => {
        const c = cells.get(`${m}|${e.key}`);
        return c ? [{ month: m, entity: e, ...c }] : [];
      }),
    );
    const sum = (f: (e: (typeof entries)[number]) => number) =>
      entries.reduce((t, e) => t + f(e), 0);
    return {
      entities,
      months,
      entries,
      cells,
      totals: {
        baht: sum((e) => e.baht),
        fuel: sum((e) => e.fuel),
        litres: sum((e) => e.litres),
        lines: sum((e) => e.lines),
      },
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reg, data, compare, site, group, month]);

  const lineQuery = useMmRegistryLines(
    lineKey && {
      site: lineKey.site,
      month: lineKey.month,
      groupId: lineKey.groupId,
      carType: period.carType,
    },
  );
  const lines = lineQuery.data?.lines ?? [];
  const reset = () => {
    setLineKey(null);
    setPage(0);
  };
  const litres = measure === "litres";
  const fmt = (v: number) => `${num(v, 2)} ${litres ? "ลิตร" : "บาท"}`;
  const groupFilter = group === "all" ? null : Number(group);
  const scope = [
    compare ? "เทียบสถานประกอบการ" : siteName(site),
    group === "all" ? "ทุกกลุ่มเครื่องจักร" : depName(groupFilter || null),
    month === "all" ? "ทุกเดือน" : monthYear(month),
  ].join(" · ");

  const field = (label: string, control: ReactNode) => (
    <label className="grid gap-1 text-sm font-medium text-muted-foreground">
      {label}
      {control}
    </label>
  );

  return (
    <>
      <PanelHeader
        title="ทะเบียนข้อมูลเบิกพัสดุ"
        description="ยอดเบิกพัสดุรายเดือนจากใบเบิก Express รวมทุกหมวด (อะไหล่ ค่าบริการ หล่อลื่น จารบี น้ำมัน วัตถุระเบิด) กดแท่งบนกราฟเพื่อกรองเดือน กด “ดูใบเบิก” เพื่อดูบรรทัดใบเบิก"
      />
      <div className="flex flex-wrap items-end gap-3 rounded-xl border bg-muted/40 p-3">
        {field(
          "รูปแบบ",
          <Select
            value={mode}
            onValueChange={(v) => {
              setMode(v as "compare" | "site");
              reset();
            }}
          >
            <SelectTrigger className="w-52 bg-card">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {!single && (
                <SelectItem value="compare">เทียบสถานประกอบการ</SelectItem>
              )}
              <SelectItem value="site">ดูรายสถานประกอบการ</SelectItem>
            </SelectContent>
          </Select>,
        )}
        {!compare &&
          field(
            "สถานประกอบการ",
            <Select
              value={site}
              onValueChange={(v) => {
                setSite(v);
                reset();
              }}
            >
              <SelectTrigger className="w-48 bg-card">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {data.sites.map((s) => (
                  <SelectItem key={s.id} value={s.id}>
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>,
          )}
        {field(
          "กลุ่มเครื่องจักร",
          <Select
            value={group}
            onValueChange={(v) => {
              setGroup(v);
              reset();
            }}
          >
            <SelectTrigger className="w-56 bg-card">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">ทุกกลุ่มเครื่องจักร</SelectItem>
              {reg?.machine_groups.map((d) => (
                <SelectItem key={d.id} value={String(d.id)}>
                  {d.name}
                </SelectItem>
              ))}
              <SelectItem value="0">{NO_GROUP}</SelectItem>
            </SelectContent>
          </Select>,
        )}
        {field(
          "เดือน",
          <Select
            value={month}
            onValueChange={(v) => {
              setMonth(v);
              reset();
            }}
          >
            <SelectTrigger className="w-36 bg-card">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">ทุกเดือน</SelectItem>
              {reg?.months.map((m) => (
                <SelectItem key={m} value={m}>
                  {monthYear(m)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>,
        )}
        {field(
          "กราฟ",
          <Select
            value={measure}
            onValueChange={(v) => setMeasure(v as "baht" | "litres")}
          >
            <SelectTrigger className="w-56 bg-card">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="baht">มูลค่าเบิกพัสดุ (บาท)</SelectItem>
              <SelectItem value="litres">ปริมาณน้ำมัน (ลิตร)</SelectItem>
            </SelectContent>
          </Select>,
        )}
      </div>

      {query.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            โหลดทะเบียนข้อมูลไม่สำเร็จ ลองเปิดใหม่อีกครั้ง
          </AlertDescription>
        </Alert>
      )}
      {!view ? (
        !query.isError && <Skeleton className="h-96 w-full" />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            {(
              [
                ["มูลค่าเบิกพัสดุ", view.totals.baht, "บาท"],
                ["น้ำมันเชื้อเพลิง", view.totals.fuel, "บาท"],
                ["ปริมาณน้ำมัน", view.totals.litres, "ลิตร"],
                ["รายการใบเบิก", view.totals.lines, "รายการ"],
              ] as const
            ).map(([label, v, unit], i) => (
              <div
                key={label}
                className={cn(
                  "rounded-xl border px-4 py-3",
                  i === 0 && "border-plate bg-plate text-white",
                )}
              >
                <div
                  className={cn(
                    "text-sm",
                    i === 0 ? "text-plate-muted" : "text-muted-foreground",
                  )}
                >
                  {label}
                </div>
                <div className="text-2xl font-semibold tabular-nums">
                  {num(v, unit === "รายการ" ? 0 : 2)}{" "}
                  <span className="text-sm font-normal opacity-75">{unit}</span>
                </div>
              </div>
            ))}
          </div>

          <ChartCard
            title={litres ? "ปริมาณน้ำมันรายเดือน" : "มูลค่าเบิกพัสดุรายเดือน"}
            unit={litres ? "ลิตร" : "บาท"}
            description={`${scope} · แยกตาม${compare ? "สถานประกอบการ" : "กลุ่มเครื่องจักร"}`}
          >
            {view.entries.length === 0 ? (
              <p className="px-3 py-10 text-center text-sm text-muted-foreground">
                ไม่มีรายการตามตัวกรอง ลองเลือกกลุ่มเครื่องจักรหรือเดือนอื่น
              </p>
            ) : (
              <Chart
                type="bar"
                height={Math.max(220, view.months.length * 34 + 90)}
                series={view.entities.map((e) => ({
                  name: e.name,
                  data: view.months.map((m) => {
                    const c = view.cells.get(`${m}|${e.key}`);
                    return c ? (litres ? c.litres : c.baht) : 0;
                  }),
                }))}
                options={baseOptions({
                  chart: {
                    stacked: true,
                    events: {
                      dataPointSelection: (_e, _c, opts) => {
                        const m = view.months[opts?.dataPointIndex ?? -1];
                        if (m) {
                          setMonth((cur) => (cur === m ? "all" : m));
                          reset();
                        }
                      },
                    },
                  },
                  colors: view.entities.map((e) => e.color),
                  plotOptions: {
                    bar: {
                      horizontal: true,
                      barHeight: "70%",
                      dataLabels: {
                        total: {
                          enabled: true,
                          formatter: (v?: string) =>
                            litres
                              ? `${num(Number(v ?? 0), 0)} ล.`
                              : `${num(Number(v ?? 0) / 1_000_000, 2)} ลบ.`,
                          style: { fontSize: "12px", fontWeight: 600 },
                        },
                      },
                    },
                  },
                  dataLabels: { enabled: false },
                  xaxis: {
                    categories: view.months.map(monthYear),
                    labels: {
                      formatter: (v: string) =>
                        litres
                          ? num(Number(v), 0)
                          : `${num(Number(v) / 1_000_000, 1)} ล้าน`,
                    },
                  },
                  legend: { position: "bottom" },
                  // เว้นขวาให้ป้ายยอดรวมท้ายแท่ง
                  grid: { padding: { right: 48 } },
                  tooltip: { y: { formatter: (v: number) => fmt(v) } },
                })}
              />
            )}
          </ChartCard>

          <ChartCard
            title="สรุปตามเดือน"
            unit="บาท"
            description={`${view.entries.length} แถว · ${scope}`}
            actions={
              <ExportButton
                disabled={view.entries.length === 0}
                onExport={() => {
                  const latest = reg?.rows
                    .filter((r) => compare || r.site_id === site)
                    .reduce((m, r) => (r.month > m ? r.month : m), "");
                  return exportRegistry({
                    mode: compare ? "เทียบสถานประกอบการ" : "ดูรายสถานประกอบการ",
                    siteText: compare ? "ทุกแห่ง" : siteName(site),
                    groupText:
                      group === "all"
                        ? "ทุกกลุ่มเครื่องจักร"
                        : depName(groupFilter || null),
                    monthText:
                      month === "all"
                        ? view.months.length
                          ? `${monthFull(view.months[0])} – ${monthFull(view.months.at(-1)!)}`
                          : "—"
                        : monthFull(month),
                    latestText: latest ? monthFull(latest) : "—",
                    entityHead: compare ? "สถานประกอบการ" : "กลุ่มเครื่องจักร",
                    entries: view.entries.map((e) => ({
                      month: e.month,
                      name: e.entity.name,
                      rows: e.rows,
                    })),
                  });
                }}
              />
            }
          >
            <div className="max-h-[32rem] overflow-auto px-1 pb-2">
              <table className="w-full min-w-[820px] border-collapse text-sm">
                <thead className="sticky top-0 z-10 bg-plate text-white">
                  <tr>
                    <th className="px-3 py-2.5 text-left font-medium">เดือน</th>
                    <th className="px-3 py-2.5 text-left font-medium">
                      {compare ? "สถานประกอบการ" : "กลุ่มเครื่องจักร"}
                    </th>
                    <th className="bg-white/15 px-3 py-2.5 text-right font-semibold">
                      มูลค่าเบิกพัสดุ (บาท)
                    </th>
                    <th className="px-3 py-2.5 text-right font-medium">
                      น้ำมัน (บาท)
                    </th>
                    <th className="px-3 py-2.5 text-right font-medium">
                      น้ำมัน (ลิตร)
                    </th>
                    <th className="px-3 py-2.5 text-right font-medium">
                      รายการ
                    </th>
                    <th className="px-3 py-2.5 font-medium">ใบเบิก</th>
                  </tr>
                </thead>
                <tbody>
                  {view.entries.map((e, i) => {
                    const key: RegistryLineKey = {
                      month: e.month,
                      site: compare ? e.entity.key : site,
                      groupId: compare ? groupFilter : Number(e.entity.key),
                      label: `${monthYear(e.month)} · ${compare ? e.entity.name : `${siteName(site)} · ${e.entity.name}`}${compare && groupFilter !== null ? ` · ${depName(groupFilter || null)}` : ""}`,
                    };
                    const active =
                      lineKey?.month === key.month &&
                      lineKey.site === key.site &&
                      lineKey.groupId === key.groupId;
                    const newMonth =
                      i === 0 || view.entries[i - 1].month !== e.month;
                    return (
                      <tr
                        key={`${e.month}-${e.entity.key}`}
                        className={cn(
                          "hover:bg-primary/5",
                          newMonth
                            ? "border-t-2 border-t-plate/20"
                            : "border-t",
                          active && "bg-primary/10",
                        )}
                      >
                        <td className="px-3 py-2 font-medium whitespace-nowrap">
                          {newMonth ? monthYear(e.month) : ""}
                        </td>
                        <td className="px-3 py-2">
                          <span className="inline-flex items-center gap-2">
                            <i
                              className="size-2.5 rounded-sm"
                              style={{ background: e.entity.color }}
                              aria-hidden
                            />
                            {e.entity.name}
                          </span>
                        </td>
                        <td className="bg-primary/[0.06] px-3 py-2 text-right font-semibold tabular-nums">
                          {num(e.baht, 2)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {e.fuel ? num(e.fuel, 2) : "—"}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {e.litres ? num(e.litres, 2) : "—"}
                        </td>
                        <td className="px-3 py-2 text-right text-muted-foreground tabular-nums">
                          {num(e.lines, 0)}
                        </td>
                        <td className="px-3 py-1.5 text-center">
                          <Button
                            variant={active ? "default" : "outline"}
                            size="sm"
                            onClick={() => {
                              setLineKey(active ? null : key);
                              setPage(0);
                            }}
                          >
                            ดูใบเบิก
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
                {view.entries.length > 0 && (
                  <tfoot>
                    <tr className="border-t-[3px] border-plate bg-primary/[0.08] font-bold text-plate [&>td]:border-b-[3px] [&>td]:border-double [&>td]:border-b-plate">
                      <td className="px-3 py-2.5" colSpan={2}>
                        รวม
                      </td>
                      <td className="bg-primary/15 px-3 py-2.5 text-right tabular-nums">
                        {num(view.totals.baht, 2)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {num(view.totals.fuel, 2)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {num(view.totals.litres, 2)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {num(view.totals.lines, 0)}
                      </td>
                      <td />
                    </tr>
                  </tfoot>
                )}
              </table>
              {view.entries.length === 0 && (
                <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                  ไม่มีรายการตามตัวกรอง
                </p>
              )}
            </div>
          </ChartCard>

          {lineKey && (
            <section
              className="grid gap-2 rounded-xl border p-3"
              ref={(el) => el?.scrollIntoView({ block: "nearest" })}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-plate">
                  รายการใบเบิก · {lineKey.label}
                  {lineQuery.data && ` · ${num(lines.length, 0)} รายการ`}
                </h3>
                {lines.length > 0 && (
                  <ExportButton
                    label={`ส่งออก Excel (${lines.length} รายการ)`}
                    onExport={() =>
                      exportLines(
                        lines.map((l) => ({ ...l, site: siteName(lineKey.site) })),
                        lineKey.label,
                        `ทะเบียนข้อมูล · ${siteName(lineKey.site)}`,
                      )
                    }
                  />
                )}
              </div>
              {lineQuery.isPending ? (
                <Skeleton className="h-64 w-full" />
              ) : lines.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  ยังไม่มีบรรทัดใบเบิกของเดือนนี้ในระบบ
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[960px] border-collapse text-sm">
                    <thead className="bg-muted text-left">
                      <tr>
                        {[
                          "วันที่",
                          "เลขใบเบิก",
                          "เครื่อง / ศูนย์ต้นทุน",
                          "รหัสสินค้า",
                          "รายละเอียด",
                        ].map((h) => (
                          <th key={h} className="px-3 py-2 font-medium">
                            {h}
                          </th>
                        ))}
                        <th className="px-3 py-2 text-right font-medium">
                          จำนวน
                        </th>
                        <th className="px-3 py-2 font-medium">หน่วย</th>
                        <th className="px-3 py-2 text-right font-medium">
                          มูลค่า (บาท)
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {lines
                        .slice(page * SHORT_PAGE, (page + 1) * SHORT_PAGE)
                        .map((l, i) => (
                          <tr key={i} className="border-t odd:bg-muted/30">
                            <td className="px-3 py-2 whitespace-nowrap tabular-nums">
                              {thaiDate(l.date)}
                            </td>
                            <td className="px-3 py-2 whitespace-nowrap">
                              {l.docnum}
                            </td>
                            <td className="max-w-72 px-3 py-2">
                              <button
                                type="button"
                                className="block max-w-full truncate text-left text-primary hover:underline"
                                title={[l.name, l.code]
                                  .filter(Boolean)
                                  .join(" · ")}
                                onClick={() =>
                                  nav.push({
                                    type: "machine",
                                    ref: {
                                      site: lineKey.site,
                                      car: l.car_id,
                                      remark: l.remark,
                                    },
                                    end: null,
                                  })
                                }
                              >
                                {[l.name, l.code].filter(Boolean).join(" · ")}
                              </button>
                            </td>
                            <td className="px-3 py-2 whitespace-nowrap text-muted-foreground">
                              {l.stkcod}
                            </td>
                            <td className="px-3 py-2">{l.stkdes}</td>
                            <td className="px-3 py-2 text-right tabular-nums">
                              {num(l.qty, 2)}
                            </td>
                            <td className="px-3 py-2">{l.unit}</td>
                            <td className="px-3 py-2 text-right font-medium tabular-nums">
                              {num(l.amount, 2)}
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              )}
              <Pager
                page={page}
                total={lines.length}
                onPage={setPage}
                size={SHORT_PAGE}
              />
            </section>
          )}
        </>
      )}
    </>
  );
}

/** "ดูทั้งหมด": เครื่องและศูนย์ต้นทุนทุกตัวในช่วงที่เลือก ค้นหาได้ เรียงตามค่าซ่อมบำรุงสูงสุด */
function AllMachinesPanel({
  data,
  machines,
  nav,
}: {
  data: MachineMaintenance;
  machines: MmMachines | undefined;
  nav: Nav;
}) {
  const [query, setQuery] = useState("");
  const rows = useMemo(() => {
    if (!machines) return [];
    const sites = new Map(data.sites.map((s) => [s.id, s]));
    const deps = new Map(machines.machine_groups.map((d) => [d.id, d.name]));
    return machines.machines
      .map((m) => {
        const site = sites.get(m.site_id);
        const maintenance = MAINTENANCE_KINDS.reduce(
          (t, k) => t + (m.amounts[k] ?? 0),
          0,
        );
        return {
          m,
          site: site?.name ?? m.site_id,
          group: m.machine_group_id
            ? (deps.get(m.machine_group_id) ?? NO_GROUP)
            : m.is_cost_centre
              ? COST_CENTRE
              : NO_GROUP,
          maintenance,
          perTon: site?.tons ? maintenance / site.tons : null,
          fuel: m.amounts.fuel ?? 0,
          litres: m.fuel_litres,
        };
      })
      .filter((r) => r.maintenance || r.fuel)
      .sort((a, b) => b.maintenance - a.maintenance || b.fuel - a.fuel);
  }, [data, machines]);
  const q = query.trim().toLocaleLowerCase("th");
  const shown = q
    ? rows.filter((r) =>
        [r.m.name, r.m.code, r.site, r.group].some((v) =>
          v.toLocaleLowerCase("th").includes(q),
        ),
      )
    : rows;
  return (
    <>
      <PanelHeader
        title="เครื่องและศูนย์ต้นทุนทั้งหมด"
        description={`${data.sites.length} แห่ง · ${monthYear(data.months[0] ?? "")}${data.months.length > 1 ? ` – ${monthYear(data.months.at(-1) ?? "")}` : ""} · กดชื่อเพื่อเปิดรายงานเครื่องจักร`}
      />
      {!machines ? (
        <Skeleton className="h-96 w-full" />
      ) : (
        <ChartCard
          title="รายการทั้งหมด"
          unit="บาท"
          description={`${num(shown.length, 0)} รายการ · เรียงตามค่าซ่อมบำรุงสูงสุด`}
          rows={[
            [
              "อันดับ",
              "เครื่อง",
              "รหัส",
              "แห่ง",
              "กลุ่มเครื่องจักร",
              "ค่าซ่อมบำรุง (บาท)",
              "บาท/ตัน",
              "น้ำมัน (บาท)",
              "น้ำมัน (ลิตร)",
            ],
            ...shown.map((r, i) => [
              i + 1,
              r.m.name,
              r.m.code,
              r.site,
              r.group,
              r.maintenance,
              r.perTon,
              r.fuel,
              r.litres,
            ]),
          ]}
          actions={
            <label className="relative">
              <Search
                className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden
              />
              <Input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="ค้นหาชื่อ รหัส แห่ง หรือกลุ่มเครื่องจักร"
                aria-label="ค้นหาเครื่อง"
                className="w-72 pl-8"
              />
            </label>
          }
        >
          <div className="overflow-x-auto px-1 pb-2">
            <table className="w-full min-w-[900px] border-collapse text-sm">
              <thead className="bg-plate text-white">
                <tr>
                  <th className="w-12 rounded-tl-lg px-3 py-2.5 text-right font-medium">
                    #
                  </th>
                  <th className="px-3 py-2.5 text-left font-medium">เครื่อง</th>
                  <th className="px-3 py-2.5 text-left font-medium">แห่ง</th>
                  <th className="px-3 py-2.5 text-left font-medium">
                    กลุ่มเครื่องจักร
                  </th>
                  <th className="bg-white/15 px-3 py-2.5 text-right font-semibold">
                    ค่าซ่อมบำรุง (บาท)
                  </th>
                  <th className="px-3 py-2.5 text-right font-medium">บาท/ตัน</th>
                  <th className="px-3 py-2.5 text-right font-medium">
                    น้ำมัน (บาท)
                  </th>
                  <th className="rounded-tr-lg px-3 py-2.5 text-right font-medium">
                    น้ำมัน (ลิตร)
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((r, i) => (
                  <tr
                    key={`${r.m.site_id}-${r.m.car_id}-${r.m.remark}`}
                    className="border-t odd:bg-muted/30 hover:bg-primary/5"
                  >
                    <td className="px-3 py-2 text-right text-muted-foreground tabular-nums">
                      {i + 1}
                    </td>
                    <td className="max-w-80 px-3 py-2">
                      <button
                        type="button"
                        className="block max-w-full truncate text-left font-medium text-primary hover:underline"
                        title={r.m.name}
                        onClick={() =>
                          nav.push({
                            type: "machine",
                            ref: machineRef(r.m),
                            end: null,
                          })
                        }
                      >
                        {r.m.name}
                      </button>
                      {r.m.code && (
                        <span className="text-xs text-muted-foreground">
                          {r.m.code}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">{r.site}</td>
                    <td className="px-3 py-2 text-muted-foreground">
                      {r.group}
                    </td>
                    <td className="bg-primary/[0.06] px-3 py-2 text-right font-semibold tabular-nums">
                      {num(r.maintenance, 2)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.perTon === null ? "—" : num(r.perTon, 2)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.fuel ? num(r.fuel, 2) : "—"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.litres ? num(r.litres, 2) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {shown.length === 0 && (
              <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                ไม่พบรายการ ลองค้นด้วยคำอื่น
              </p>
            )}
          </div>
        </ChartCard>
      )}
    </>
  );
}

function PanelHeader({
  title,
  description,
  children,
}: {
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <SheetHeader className="gap-1.5 border-l-4 border-plate p-0 pl-4">
      <SheetTitle className="font-heading text-3xl font-bold tracking-tight text-plate dark:text-foreground">
        {title}
      </SheetTitle>
      {description && (
        <SheetDescription className="text-base text-foreground/75">
          {description}
        </SheetDescription>
      )}
      {children}
    </SheetHeader>
  );
}

// ------------------------------------------------------------ card drill

type Row = {
  key: string;
  label: ReactNode;
  text: string;
  sub?: string;
  amount: number;
  litres: number;
  business?: boolean;
  /** สีแถบ/ป้าย % (แถวแห่งใช้สีกลุ่มธุรกิจ ชั้นในใช้สีหมวด) */
  color?: string;
  onClick?: () => void;
};

function CardDrill({
  view,
  data,
  machines,
  period,
  nav,
}: {
  view: Extract<DetailView, { type: "card" }>;
  data: MachineMaintenance;
  machines: MmMachines | undefined;
  period: Period;
  nav: Nav;
}) {
  const card = CARDS[view.card];
  const fuel = view.card === "fuel";
  // ยอดรายเดือนของการ์ด (ใช้ในไฟล์ Excel ตาราง "ตามเดือน")
  const reg = useMmRegistry(
    period.company,
    period.year,
    period.monthFrom,
    period.monthTo,
    period.carType,
  ).data;
  if (!machines) return <Skeleton className="h-96 w-full" />;

  const value = (m: MmMachineRow) => sumKinds(m, card.kinds);
  const litres = (m: MmMachineRow) => (fuel ? m.fuel_litres : 0);
  const agg = (ms: MmMachineRow[]) => ({
    amount: ms.reduce((t, m) => t + value(m), 0),
    litres: ms.reduce((t, m) => t + litres(m), 0),
  });
  const site = data.sites.find((s) => s.id === view.site);
  const inSite = machines.machines.filter(
    (m) => m.site_id === view.site && value(m) > 0,
  );
  const inDep = inSite.filter((m) => depKey(m) === view.dep);

  let rows: Row[] = [];
  let heading = "สถานประกอบการ";
  let scoped: MmMachineRow[] = machines.machines;
  if (!site) {
    for (const b of data.businesses) {
      const sites = data.sites.filter((s) => s.business === b.code);
      const ms = machines.machines.filter((m) =>
        sites.some((s) => s.id === m.site_id),
      );
      const siteRows = sites
        .map((s) => ({
          key: s.id,
          label: s.name,
          text: s.name,
          ...agg(machines.machines.filter((m) => m.site_id === s.id)),
          color: BUSINESS_COLOR[b.code],
          onClick: () => nav.replace({ ...view, site: s.id, dep: undefined }),
        }))
        .filter((r) => r.amount > 0)
        .sort((a, b) => (fuel ? b.litres - a.litres : b.amount - a.amount));
      rows.push({
        key: `b-${b.code}`,
        label: `กลุ่ม${b.name}`,
        text: `กลุ่ม${b.name}`,
        sub: `${siteRows.length} แห่ง`,
        business: true,
        color: BUSINESS_COLOR[b.code],
        ...agg(ms),
      });
      rows.push(...siteRows);
    }
  } else if (!view.dep) {
    heading = "กลุ่มเครื่องจักร";
    scoped = inSite;
    const groups = new Map<string, MmMachineRow[]>();
    for (const m of inSite) {
      const k = depKey(m);
      groups.set(k, [...(groups.get(k) ?? []), m]);
    }
    rows = [...groups.entries()].map(([k, ms]) => ({
      key: k,
      label: depName(machines, k),
      text: depName(machines, k),
      sub: `${ms.length} เครื่อง`,
      ...agg(ms),
      onClick: () => nav.replace({ ...view, dep: k }),
    }));
  } else {
    heading = "เครื่อง/ศูนย์ต้นทุน";
    scoped = inDep;
    rows = inDep.map((m) => ({
      key: `${m.car_id ?? m.remark}`,
      label: m.name || "(ไม่มีชื่อ)",
      text: m.name,
      sub: m.code,
      ...agg([m]),
      onClick: () =>
        nav.push({ type: "machine", ref: machineRef(m), end: null }),
    }));
  }
  if (site) {
    rows.sort((a, b) => (fuel ? b.litres - a.litres : b.amount - a.amount));
  }
  const total = site
    ? agg(scoped)
    : agg(
        machines.machines.filter((m) =>
          data.sites.some((s) => s.id === m.site_id),
        ),
      );
  const max = Math.max(
    1,
    ...rows.filter((r) => !r.business).map((r) => (fuel ? r.litres : r.amount)),
  );
  const groupMax = Math.max(
    1,
    ...rows.filter((r) => r.business).map((r) => (fuel ? r.litres : r.amount)),
  );
  const hasGroups = rows.some((r) => r.business);
  const bar = (r: Row, color: string, of: number) => (
    <span
      className="block h-1.5 overflow-hidden rounded-full bg-muted"
      aria-hidden
    >
      <span
        className="block h-full rounded-full"
        style={{
          width: `${Math.max(1, ((fuel ? r.litres : r.amount) / of) * 100)}%`,
          background: color,
        }}
      />
    </span>
  );
  // pill = % ของยอด แสดงเป็นป้ายสีตามกลุ่ม
  const cols: [
    string,
    (r: { amount: number; litres: number }) => string | number,
    "pill"?,
  ][] = fuel
    ? [
        ["ลิตร", (r) => num(r.litres, 2)],
        ["บาท", (r) => num(r.amount, 2)],
        ["บาท/ลิตร", (r) => (r.litres ? num(r.amount / r.litres, 2) : "—")],
      ]
    : [
        ["บาท", (r) => num(r.amount, 2)],
        [
          "% ของยอด",
          (r) =>
            total.amount ? `${num((r.amount / total.amount) * 100, 2)}%` : "—",
          "pill",
        ],
      ];
  const crumbs = [
    "ทุกแห่ง",
    site?.name,
    view.dep ? depName(machines, view.dep) : undefined,
  ].filter(Boolean) as string[];

  return (
    <>
      <PanelHeader
        title={card.title}
        description="กดแถวเพื่อดูชั้นถัดไป: แห่ง → กลุ่มเครื่องจักร → เครื่อง → รายงานเครื่องจักร"
      >
        <nav className="flex flex-wrap items-center gap-1 pt-1 text-sm">
          {crumbs.map((c, i) => (
            <span key={c} className="flex items-center gap-1">
              {i > 0 && (
                <ChevronRight className="size-3.5 text-muted-foreground" />
              )}
              <button
                type="button"
                disabled={i === crumbs.length - 1}
                className="rounded px-1.5 py-0.5 text-primary hover:underline disabled:font-semibold disabled:text-foreground disabled:no-underline"
                onClick={() =>
                  nav.replace({
                    ...view,
                    site: i >= 1 ? view.site : undefined,
                    dep: i >= 2 ? view.dep : undefined,
                  })
                }
              >
                {c}
              </button>
            </span>
          ))}
        </nav>
      </PanelHeader>
      <div className="flex justify-end">
        <ExportButton
          onExport={async () => {
            // ขอบเขตตามชั้นที่เปิดอยู่: ทุกแห่ง / แห่ง / กลุ่มเครื่องจักรในแห่ง
            const inScope = machines.machines.filter(
              (m) =>
                data.sites.some((s) => s.id === m.site_id) &&
                (!site || m.site_id === site.id) &&
                (!view.dep || depKey(m) === view.dep),
            );
            const bySite = data.sites
              .filter((s) => !site || s.id === site.id)
              .map((s) => ({
                label: s.name,
                ...agg(inScope.filter((m) => m.site_id === s.id)),
              }));
            const deps = new Map<string, MmMachineRow[]>();
            for (const m of inScope)
              deps.set(depKey(m), [...(deps.get(depKey(m)) ?? []), m]);
            const byDep = [...deps.entries()]
              .map(([k, ms]) => ({ label: depName(machines, k), ...agg(ms) }))
              .sort((a, b) =>
                fuel ? b.litres - a.litres : b.amount - a.amount,
              );
            const depId = view.dep && /^\d+$/.test(view.dep) ? Number(view.dep) : null;
            const regRows = (reg?.rows ?? []).filter(
              (r) =>
                data.sites.some((s) => s.id === r.site_id) &&
                (!site || r.site_id === site.id) &&
                (period.groupId === null || r.machine_group_id === period.groupId) &&
                (!view.dep ||
                  (depId === null ? r.machine_group_id === null : r.machine_group_id === depId)),
            );
            const byMonth = (reg?.months ?? []).map((m) => {
              const rs = regRows.filter((r) => r.month === m);
              return {
                label: monthFull(m),
                amount: rs.reduce(
                  (t, r) =>
                    t + card.kinds.reduce((u, k) => u + (r.amounts[k] ?? 0), 0),
                  0,
                ),
                litres: fuel ? rs.reduce((t, r) => t + r.fuel_litres, 0) : 0,
              };
            });
            await exportCard({
              title: card.title,
              scope: crumbs.join(" > "),
              fuel,
              latest: data.latest_month ? monthFull(data.latest_month) : "—",
              tables: [
                { title: "ตามสถานประกอบการ", rows: bySite },
                { title: "ตามกลุ่มเครื่องจักร", rows: byDep },
                { title: "ตามเดือน", rows: byMonth },
              ],
            });
          }}
        />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead className="text-xs text-muted-foreground">
            <tr>
              <th className="px-3 py-2 text-left font-medium">{heading}</th>
              <th className="w-1/4" />
              {cols.map(([name]) => (
                <th key={name} className={th}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const color = r.color ?? card.color;
              return r.business ? (
                <tr
                  key={r.key}
                  className="border-t-8 border-t-background font-semibold"
                  style={{
                    background: `color-mix(in srgb, ${color} 12%, transparent)`,
                  }}
                >
                  <td
                    className="px-3 py-2"
                    style={{ boxShadow: `inset 4px 0 0 ${color}` }}
                  >
                    {r.label}
                    {r.sub && (
                      <span className="ml-2 text-xs font-normal text-muted-foreground">
                        {r.sub}
                      </span>
                    )}
                  </td>
                  <td className="px-3">{bar(r, color, groupMax)}</td>
                  {cols.map(([name, f]) => (
                    <td key={name} className={td}>
                      {f(r)}
                    </td>
                  ))}
                </tr>
              ) : (
                <tr
                  key={r.key}
                  className="cursor-pointer border-b last:border-b-0 hover:bg-muted/40"
                  onClick={r.onClick}
                >
                  <td className={cn("py-2 pr-3", hasGroups ? "pl-7" : "pl-3")}>
                    <span className="font-medium text-primary">{r.label}</span>
                    {r.sub && (
                      <span className="ml-2 text-xs text-muted-foreground">
                        {r.sub}
                      </span>
                    )}
                  </td>
                  <td className="px-3">{bar(r, color, max)}</td>
                  {cols.map(([name, f, kind]) => (
                    <td key={name} className={td}>
                      {kind === "pill" ? (
                        <span
                          className="rounded-md px-2 py-0.5 text-xs font-medium"
                          style={{
                            color,
                            background: `color-mix(in srgb, ${color} 13%, transparent)`,
                          }}
                        >
                          {f(r)}
                        </span>
                      ) : (
                        f(r)
                      )}
                    </td>
                  ))}
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td
                  colSpan={2 + cols.length}
                  className="p-6 text-center text-muted-foreground"
                >
                  ไม่มียอดในหมวดนี้
                </td>
              </tr>
            )}
          </tbody>
          <tfoot className="border-t-2 font-semibold">
            <tr>
              <td className="px-3 py-2.5" colSpan={2}>
                รวม
              </td>
              {cols.map(([name, f]) => (
                <td key={name} className={cn(td, "py-2.5")}>
                  {f(total)}
                </td>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
    </>
  );
}

// -------------------------------------------------------- machine report

type ReportLine = {
  id: string;
  label: string;
  lines: MachineReportLine[];
  total?: boolean;
  /** หมวดที่แยกจากกลุ่มพัสดุ (หล่อลื่น จารบี น้ำมันเชื้อเพลิง): เน้นเป็นหัวข้อ */
  section?: IssueKindCode;
  items?: ReportLine[];
};

const REPAIR_KINDS = new Set<IssueKindCode>(["parts", "service"]);

function itemLines(
  id: string,
  lines: MachineReportLine[],
  measure: (l: MachineReportLine[]) => number,
) {
  const items = new Map<string, MachineReportLine[]>();
  for (const l of lines) {
    const k = l.stkcod || l.stkdes;
    items.set(k, [...(items.get(k) ?? []), l]);
  }
  return [...items.entries()]
    .map(([k, ls]) => ({
      id: `${id}|${k}`,
      label:
        [ls[0].stkcod, ls[0].stkdes].filter(Boolean).join(" · ") || "ไม่ระบุสินค้า",
      lines: ls,
    }))
    .sort((a, b) => Math.abs(measure(b.lines)) - Math.abs(measure(a.lines)));
}

const amountOf = (ls: MachineReportLine[]) =>
  ls.reduce((t, l) => t + l.amount, 0);
const qtyOf = (ls: MachineReportLine[]) => ls.reduce((t, l) => t + l.qty, 0);
const isLitre = (unit: string) =>
  /^(?:ลิตร|ล\.?|l|ltr|litres?|liters?)$/i.test(unit.trim());

function shiftMonth(m: string, by: number) {
  const d = new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1 + by, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

const REPORT_MAX_MONTHS = 12;

/**
 * ตัวกรองช่วงรายงานเครื่องจักร: ปุ่มลัด (12 เดือนล่าสุด / ปีนี้ / ปีที่แล้ว) + เลือกปี + เลือกรายเดือน
 * ปีปัจจุบันตัดถึงเดือนนี้ (ไม่แสดงเดือนที่ยังไม่ถึง) ช่วงรายเดือนยาวสูงสุด 12 เดือน
 */
function ReportRange({
  months,
  dataStart,
  start,
  end,
  onChange,
}: {
  /** เดือนของรายงานที่แสดงอยู่ */
  months: string[];
  dataStart: string | null;
  start: string | null;
  end: string | null;
  onChange: (range: { start: string | null; end: string | null }) => void;
}) {
  const now = shiftMonth(`${new Date().getFullYear()}-01`, new Date().getMonth());
  const thisYear = Number(now.slice(0, 4));
  const yearRange = (y: number) => ({
    start: `${y}-01`,
    end: y === thisYear ? now : `${y}-12`,
  });
  const presets = [
    ["latest", "12 เดือนล่าสุด", { start: null, end: null }],
    ["this", "ปีนี้", yearRange(thisYear)],
    ["last", "ปีที่แล้ว", yearRange(thisYear - 1)],
  ] as const;
  const active = presets.find(([, , r]) => r.start === start && r.end === end)?.[0];

  // อย่างน้อยถึงปีที่แล้ว (ปุ่มลัด "ปีที่แล้ว" ต้องเห็นปีในตัวเลือกด้วย แม้ข้อมูลเริ่มปีนี้)
  const lastYearStart = `${thisYear - 1}-01`;
  const firstMonth = dataStart && dataStart < lastYearStart ? dataStart : lastYearStart;
  const firstYear = Number(firstMonth.slice(0, 4));
  const years = Array.from({ length: thisYear - firstYear + 1 }, (_, i) => thisYear - i);
  const pickedYear =
    start && end && start.slice(0, 4) === end.slice(0, 4) &&
    start === yearRange(Number(start.slice(0, 4))).start &&
    end === yearRange(Number(start.slice(0, 4))).end
      ? start.slice(0, 4)
      : "";

  // เดือนให้เลือก: ตั้งแต่ firstMonth ถึงเดือนนี้ ใหม่สุดอยู่บน
  const monthOptions: string[] = [];
  for (let m = now; m >= firstMonth; m = shiftMonth(m, -1)) monthOptions.push(m);
  const from = months[0];
  const to = months.at(-1)!;
  // เลือกเดือนข้างหนึ่งแล้วกลับด้าน -> อีกข้างขยายเป็น 12 เดือน (ไม่เกินเดือนนี้)
  // ช่วงเกิน 12 เดือน -> ตัดอีกข้างให้เหลือ 12 เดือน
  const pickFrom = (m: string) => {
    const max = shiftMonth(m, REPORT_MAX_MONTHS - 1);
    let e = to < m ? max : to > max ? max : to;
    if (e > now) e = now < m ? m : now;
    onChange({ start: m, end: e });
  };
  const pickTo = (m: string) => {
    const min = shiftMonth(m, -(REPORT_MAX_MONTHS - 1));
    onChange({ start: from > m || from < min ? min : from, end: m });
  };
  const monthSelect = (value: string, onPick: (m: string) => void, label: string) => (
    <Select value={value} onValueChange={onPick}>
      <SelectTrigger size="sm" className="w-28 bg-card tabular-nums" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {!monthOptions.includes(value) && (
          <SelectItem value={value}>{monthYear(value)}</SelectItem>
        )}
        {monthOptions.map((m) => (
          <SelectItem key={m} value={m}>
            {monthYear(m)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );

  return (
    <>
      <div className="inline-flex rounded-lg border p-0.5" role="group" aria-label="ช่วงรายงาน">
        {presets.map(([k, label, range]) => (
          <button
            key={k}
            type="button"
            aria-pressed={active === k}
            className={cn(
              "rounded-md px-3 py-1",
              active === k && "bg-primary text-primary-foreground",
            )}
            onClick={() => onChange(range)}
          >
            {label}
          </button>
        ))}
      </div>
      <Select
        value={pickedYear}
        onValueChange={(y) => onChange(yearRange(Number(y)))}
      >
        <SelectTrigger size="sm" className="w-28 bg-card" aria-label="เลือกปี">
          <SelectValue placeholder="เลือกปี" />
        </SelectTrigger>
        <SelectContent>
          {years.map((y) => (
            <SelectItem key={y} value={String(y)}>
              ปี {y + 543}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <span className="text-muted-foreground">เดือน</span>
      {monthSelect(from, pickFrom, "เดือนเริ่ม")}
      <span className="text-muted-foreground">–</span>
      {monthSelect(to, pickTo, "เดือนสิ้นสุด")}
    </>
  );
}

function MachineReportPanel({
  view,
  nav,
}: {
  view: Extract<DetailView, { type: "machine" }>;
  nav: Nav;
}) {
  const { data, isLoading, error } = useMachineReport(view.ref, view.end, view.start ?? null);
  const [measure, setMeasure] = useState<"amount" | "qty">("amount");
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [cell, setCell] = useState<{ id: string; month: string } | null>(null);
  const [page, setPage] = useState(0);

  const lines = useMemo<ReportLine[]>(() => {
    if (!data) return [];
    const all = data.lines;
    const measureOf = measure === "amount" ? amountOf : qtyOf;
    const withItems = (r: ReportLine): ReportLine => ({
      ...r,
      items: itemLines(r.id, r.lines, measureOf),
    });
    if (measure === "amount") {
      const repair = all.filter((l) => REPAIR_KINDS.has(l.kind));
      const groups = new Map<string, MachineReportLine[]>();
      for (const l of repair)
        groups.set(l.group, [...(groups.get(l.group) ?? []), l]);
      return [
        {
          id: "total",
          label: "ค่าซ่อมบำรุงรวม ไม่รวมน้ำมันเชื้อเพลิง (บาท)",
          lines: all.filter((l) => l.kind !== "fuel"),
          total: true,
        },
        ...[...groups.entries()]
          .sort((a, b) => amountOf(b[1]) - amountOf(a[1]))
          .map(([g, ls]) =>
            withItems({
              id: `g:${g}`,
              label: g ? `${g} · ${ls[0].group_name}` : ls[0].group_name,
              lines: ls,
            }),
          ),
        withItems({
          id: "lube",
          section: "lube",
          label: "น้ำมันหล่อลื่น (บาท)",
          lines: all.filter((l) => l.kind === "lube"),
        }),
        withItems({
          id: "grease",
          section: "grease",
          label: "จารบี (บาท)",
          lines: all.filter((l) => l.kind === "grease"),
        }),
        withItems({
          id: "fuel",
          section: "fuel",
          label: "น้ำมันเชื้อเพลิง (บาท)",
          lines: all.filter((l) => l.kind === "fuel"),
        }),
      ].filter((r) => r.total || r.lines.length > 0);
    }
    const groups = new Map<string, MachineReportLine[]>();
    for (const l of all) {
      const unit = isLitre(l.unit) ? "ลิตร" : l.unit.trim() || "ไม่ระบุหน่วย";
      const k = `${l.kind === "fuel" ? "น้ำมันเชื้อเพลิง" : l.group ? `${l.group} · ${l.group_name}` : l.group_name} (${unit})`;
      groups.set(k, [...(groups.get(k) ?? []), l]);
    }
    return [...groups.entries()]
      .sort((a, b) => a[0].localeCompare(b[0], "th"))
      .map(([k, ls]) => withItems({ id: `q:${k}`, label: k, lines: ls }));
  }, [data, measure]);

  if (isLoading || !data) {
    return error ? (
      <Alert variant="destructive">
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    ) : (
      <Skeleton className="h-96 w-full" />
    );
  }

  const measureOf = measure === "amount" ? amountOf : qtyOf;
  const fmt = (v: number) => num(v, 2);
  const before = (m: string) => !!data.data_start && m < data.data_start;
  const byMonth = (ls: MachineReportLine[], m: string) =>
    ls.filter((l) => l.month === m);
  const kindTotal = (k: IssueKindCode) =>
    amountOf(data.lines.filter((l) => l.kind === k));
  const fuelLitres = qtyOf(
    data.lines.filter((l) => l.kind === "fuel" && isLitre(l.unit)),
  );

  // กราฟ: บาท = ค่าซ่อมบำรุงรวม / จำนวน = ลิตรน้ำมันเชื้อเพลิง
  const chartLines =
    measure === "amount"
      ? data.lines.filter((l) => l.kind !== "fuel")
      : data.lines.filter((l) => l.kind === "fuel" && isLitre(l.unit));
  const chart = data.months.map((m) => measureOf(byMonth(chartLines, m)));
  const chartMax = Math.max(1, ...chart.map(Math.abs));

  const visible: ReportLine[] = lines.flatMap((r) =>
    open.has(r.id) ? [r, ...(r.items ?? [])] : [r],
  );
  const selected = cell && visible.find((r) => r.id === cell.id);
  const entries = selected
    ? [...byMonth(selected.lines, cell.month)].sort((a, b) =>
        a.date.localeCompare(b.date),
      )
    : [];
  const title = data.car
    ? `${data.car.code ? `${data.car.code} · ` : ""}${data.car.name}`
    : data.remark;

  return (
    <>
      <PanelHeader
        title={title}
        description={
          <>
            รายงานเครื่องจักร · {data.site.name}
            {data.car
              ? ` · ${data.car.machine_group ?? NO_GROUP}`
              : ` · ${COST_CENTRE}`}
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2 pt-1 text-sm">
          <ReportRange
            months={data.months}
            dataStart={data.data_start}
            start={view.start ?? null}
            end={view.end}
            onChange={(range) => nav.replace({ ...view, ...range })}
          />
          {data.car && (
            <Link
              to={carHistoryPath(data.car.id, data.site.id)}
              className="ml-auto inline-flex items-center gap-1 text-primary hover:underline"
            >
              ประวัติซ่อมรายคัน <ExternalLink className="size-3.5" aria-hidden />
            </Link>
          )}
        </div>
        {data.data_start && data.months[0] < data.data_start && (
          <p className="text-xs text-muted-foreground">
            เดือนก่อน {monthYear(data.data_start)} อยู่ก่อนขอบเขตข้อมูล แสดงเป็น —
          </p>
        )}
      </PanelHeader>

      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-4">
        {(
          [
            [
              "ค่าซ่อมบำรุง (อะไหล่ + บริการ)",
              kindTotal("parts") + kindTotal("service"),
              "บาท",
            ],
            ["น้ำมันหล่อลื่น", kindTotal("lube"), "บาท"],
            ["จารบี", kindTotal("grease"), "บาท"],
            [
              "น้ำมันเชื้อเพลิง",
              kindTotal("fuel"),
              `บาท · ${num(fuelLitres, 2)} ลิตร`,
            ],
          ] as const
        ).map(([label, v, unit]) => (
          <div key={label} className="bg-card px-4 py-3">
            <div className="text-xs text-muted-foreground">{label}</div>
            <div className="font-heading text-xl font-semibold tabular-nums">
              {num(v, 2)}
            </div>
            <div className="text-xs text-muted-foreground">{unit}</div>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="inline-flex rounded-lg border p-0.5 text-sm">
          {(
            [
              ["amount", "มูลค่า (บาท)"],
              ["qty", "จำนวนเบิก"],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={measure === k}
              className={cn(
                "rounded-md px-3 py-1",
                measure === k && "bg-primary text-primary-foreground",
              )}
              onClick={() => {
                setMeasure(k);
                setOpen(new Set());
                setCell(null);
              }}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="ml-auto">
          <ExportButton
            label="ส่งออก Excel (MACHINE_REPORT)"
            onExport={() => exportMachineReport(data)}
          />
        </div>
      </div>

      <section className="grid gap-1 rounded-xl border p-3">
        <h3 className="text-sm font-semibold">
          {measure === "amount"
            ? "ค่าซ่อมบำรุงรวมรายเดือน (บาท)"
            : "น้ำมันเชื้อเพลิงรายเดือน (ลิตร)"}
        </h3>
        {data.months.map((m, i) => (
          <div
            key={m}
            className="grid grid-cols-[4.5rem_1fr_7rem] items-center gap-2 text-sm"
          >
            <button
              type="button"
              className="text-left text-primary hover:underline"
              onClick={() => {
                setCell({ id: lines[0]?.id ?? "total", month: m });
                setPage(0);
              }}
            >
              {monthYear(m)}
            </button>
            <div className="h-3 overflow-hidden rounded bg-muted">
              <span
                className="block h-full rounded"
                style={{
                  width: `${(Math.abs(chart[i]) / chartMax) * 100}%`,
                  background: chart[i] < 0 ? "#d95926" : "#199e70",
                }}
              />
            </div>
            <span className="text-right tabular-nums">
              {before(m) || !chart[i] ? "—" : fmt(chart[i])}
            </span>
          </div>
        ))}
      </section>

      <div className="overflow-x-auto rounded-xl border">
        <table className="w-full min-w-[1400px] border-collapse text-sm">
          <thead className="border-b bg-muted/40 text-muted-foreground">
            <tr>
              <th className="sticky left-0 min-w-80 bg-muted px-3 py-2 text-left font-medium whitespace-nowrap">
                กลุ่มพัสดุ / รายการสินค้า
              </th>
              {data.months.map((m) => (
                <th
                  key={m}
                  className="px-3 py-2.5 text-right font-medium whitespace-nowrap"
                >
                  {monthYear(m)}
                </th>
              ))}
              <th className="px-3 py-2 text-right font-medium">ยอดสะสม</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((r) => {
              const child = r.id.includes("|");
              const canOpen = !child && (r.items?.length ?? 0) > 0;
              return (
                <tr
                  key={r.id}
                  className={cn(
                    "border-t",
                    // ยอดรวม: แถบเน้นสีหลัก ตัวหนา เส้นหนาคั่นด้านล่าง
                    r.total &&
                      "border-b-2 border-b-plate/50 bg-primary/10 text-[15px] font-bold text-plate dark:text-foreground",
                    // หมวดแยก: พื้นเทา เส้นหนาด้านบน ตัวหนา
                    r.section &&
                      "border-t-2 border-t-plate/30 bg-muted font-semibold",
                    child && "text-muted-foreground",
                  )}
                >
                  <th
                    scope="row"
                    className={cn(
                      "sticky left-0 max-w-[28rem] min-w-80 bg-card px-3 py-2 text-left font-normal whitespace-nowrap",
                      r.total &&
                        "bg-[color-mix(in_oklab,var(--primary)_10%,var(--card))] font-bold",
                      r.section && "bg-muted font-semibold",
                      child && "pl-8",
                    )}
                  >
                    {canOpen ? (
                      <button
                        type="button"
                        aria-expanded={open.has(r.id)}
                        className="max-w-full truncate text-left hover:underline"
                        title={r.label}
                        onClick={() => {
                          const next = new Set(open);
                          if (next.has(r.id)) next.delete(r.id);
                          else next.add(r.id);
                          setOpen(next);
                        }}
                      >
                        {open.has(r.id) ? "▾" : "▸"} {r.label}
                      </button>
                    ) : (
                      <span className="block truncate" title={r.label}>
                        {r.label}
                      </span>
                    )}
                  </th>
                  {data.months.map((m) => {
                    const ls = byMonth(r.lines, m);
                    const active = cell?.id === r.id && cell.month === m;
                    return (
                      <td
                        key={m}
                        className="px-3 py-2 text-right tabular-nums whitespace-nowrap"
                      >
                        {before(m) || ls.length === 0 ? (
                          "—"
                        ) : (
                          <button
                            type="button"
                            className={cn(
                              "rounded px-1 text-primary hover:underline",
                              active && "bg-primary text-primary-foreground",
                            )}
                            onClick={() => {
                              setCell({ id: r.id, month: m });
                              setPage(0);
                            }}
                          >
                            {fmt(measureOf(ls))}
                          </button>
                        )}
                      </td>
                    );
                  })}
                  <td className="px-3 py-2 text-right font-semibold tabular-nums whitespace-nowrap">
                    {fmt(measureOf(r.lines))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {selected && cell && (
        <section className="grid gap-2 rounded-xl border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">
              {monthYear(cell.month)} · {selected.label} · {entries.length}{" "}
              รายการ
            </h3>
            {entries.length > 0 && (
              <ExportButton
                label={`ส่งออก Excel (${entries.length} รายการ)`}
                onExport={() =>
                  exportLines(
                    entries.map((l) => ({
                      ...l,
                      site: data.site.name,
                      code: data.car?.code ?? "",
                      name: data.car?.name ?? data.remark,
                      stkdes: l.note ? `${l.stkdes} (${l.note})` : l.stkdes,
                    })),
                    `${title} · ${monthFull(cell.month)} · ${selected.label}`,
                    `รายงานเครื่องจักร · ${data.site.name}`,
                  )
                }
              />
            )}
          </div>
          {entries.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              ไม่พบรายการใบเบิกในเดือนนี้
            </p>
          ) : (
            <LinesTable lines={entries.slice(page * PAGE, (page + 1) * PAGE)} />
          )}
          <Pager page={page} total={entries.length} onPage={setPage} />
        </section>
      )}

      <MachineEfficiencySection
        eff={data.efficiency}
        moves={data.moves}
        siteName={data.site.name}
      />
    </>
  );
}

/** ตัวชี้วัดประสิทธิภาพ: ลิตร/ชม., ลิตร/ตัน และประวัติย้ายเครื่อง */
function MachineEfficiencySection({
  eff,
  moves,
  siteName,
}: {
  eff: MachineEfficiency;
  moves: MachineMoves | null;
  siteName: string;
}) {
  const perHour = (litres: number, hours: number | null) =>
    hours && litres ? litres / hours : null;
  const perTon = (litres: number, tons: number) =>
    tons && litres ? litres / tons : null;
  const dash = (v: number | null, d = 2) => (v === null ? "—" : num(v, d));
  const truck = eff.ton_basis === "truck";
  const spans = moves?.spans ?? [];
  const current = spans.at(-1);
  const card = "grid content-start gap-1 rounded-xl border bg-card p-4";
  const label = "text-sm font-medium text-muted-foreground";
  const value = "text-3xl font-semibold tabular-nums text-plate";
  const note = "text-xs text-muted-foreground";

  return (
    <section className="grid gap-3 rounded-xl border-t-4 border-t-plate bg-muted/30 p-4">
      <h3 className="text-lg font-semibold text-plate">ตัวชี้วัดประสิทธิภาพ</h3>
      <div className="grid gap-3 md:grid-cols-3">
        <div className={card}>
          <span className={label}>ลิตร/ชม.</span>
          {eff.litres_per_hour !== null ? (
            <>
              <span className={value}>{num(eff.litres_per_hour, 2)}</span>
              <span className={note}>
                {num(eff.timed_litres, 2)} ลิตร ÷ {num(eff.timed_hours, 1)} ชม. ·{" "}
                {eff.hour_source}
              </span>
              <span className={note}>คิดเฉพาะเดือนที่มีทั้งชั่วโมงและน้ำมัน</span>
            </>
          ) : (
            <>
              <span className={value}>—</span>
              <span className={note}>
                {eff.hours === null
                  ? "ศูนย์ต้นทุนไม่มีชั่วโมงทำงาน"
                  : !eff.litres
                    ? "ไม่มีการเบิกน้ำมันในช่วงนี้"
                    : `ยังไม่มีบันทึกชั่วโมงทำงาน (${eff.hour_source})`}
              </span>
            </>
          )}
        </div>
        <div className={card}>
          <span className={label}>ลิตร/ตัน</span>
          {eff.litres_per_ton !== null ? (
            <>
              <span className={value}>{num(eff.litres_per_ton, 3)}</span>
              <span className={note}>
                {num(eff.ton_litres, 2)} ลิตร ÷ {num(eff.ton_tons, 1)} ตัน
              </span>
              <span className={note}>
                {truck
                  ? `ตัน = ที่รถคันนี้บรรทุกเองทุกแห่ง (${eff.ton_source}) · น้ำมันของรถทุกแห่ง`
                  : `ตัน = ${eff.ton_source}ของ${siteName} (เครื่องไม่มีตันของตัวเอง)`}
              </span>
              <span className={note}>คิดเฉพาะเดือนที่มีทั้งตันและน้ำมัน</span>
            </>
          ) : (
            <>
              <span className={value}>—</span>
              <span className={note}>
                {!eff.tons
                  ? `${siteName}ไม่มียอดตันในช่วงนี้`
                  : "ไม่มีการเบิกน้ำมันในเดือนที่มีตัน"}
              </span>
            </>
          )}
        </div>
        <div className={card}>
          <span className={label}>ประวัติย้ายเครื่อง</span>
          {!moves ? (
            <>
              <span className={value}>—</span>
              <span className={note}>ศูนย์ต้นทุนไม่ผูกกับเครื่อง</span>
            </>
          ) : spans.length === 0 ? (
            <>
              <span className={value}>—</span>
              <span className={note}>ยังไม่มีรายการเบิกหรือบันทึกชั่วโมง</span>
            </>
          ) : (
            <>
              <span className="text-xl font-semibold text-plate">
                {spans.length === 1
                  ? `อยู่ที่${current!.site_name}ตลอด`
                  : `ย้าย ${spans.length - 1} ครั้ง`}
              </span>
              <ol className="grid gap-1 text-sm">
                {spans.map((s, i) => (
                  <li
                    key={`${s.site_id}-${s.first}`}
                    className="flex items-center gap-2"
                  >
                    <span
                      className={cn(
                        "size-2.5 shrink-0 rounded-full",
                        i === spans.length - 1 ? "bg-plate" : "bg-plate/30",
                      )}
                      aria-hidden
                    />
                    <span className="font-medium">{s.site_name}</span>
                    <span className="text-muted-foreground tabular-nums">
                      {monthYear(s.first)}
                      {s.last !== s.first && ` – ${monthYear(s.last)}`}
                    </span>
                    <span className="ml-auto rounded bg-muted px-1.5 text-xs text-muted-foreground">
                      {s.sources.includes("weigh")
                        ? s.sources.includes("stock")
                          ? "ตาชั่ง + ใบเบิก"
                          : "ตาชั่ง"
                        : "ใบเบิก"}
                    </span>
                  </li>
                ))}
              </ol>
              <span className={note}>
                {moves.plate
                  ? `ดูจากตาชั่งผลิตว่าทะเบียน ${moves.plate} ชั่งที่แห่งไหนมากเที่ยวที่สุดในแต่ละเดือน เดือนที่ไม่ได้ขึ้นตาชั่งใช้แห่งที่มีรายการเบิกหรือบันทึกชั่วโมง`
                  : "อนุมานจากแห่งที่มีรายการเบิกหรือบันทึกชั่วโมงในแต่ละเดือน (ยังไม่มีทะเบียนย้ายเครื่องจากระบบต้นทาง)"}
                {moves.registered.length > 0 &&
                  ` · ทะเบียนเครื่องอยู่ที่ ${moves.registered.map((r) => r.site_name).join(", ")}`}
              </span>
            </>
          )}
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border bg-card">
        <table className="w-full min-w-[720px] border-collapse text-sm">
          <thead className="bg-plate text-white">
            <tr>
              <th className="px-3 py-2 text-left font-medium">เดือน</th>
              <th className="px-3 py-2 text-right font-medium">น้ำมัน (ลิตร)</th>
              <th className="px-3 py-2 text-right font-medium">ชั่วโมงทำงาน</th>
              <th className="bg-white/15 px-3 py-2 text-right font-semibold">
                ลิตร/ชม.
              </th>
              {truck && (
                <th className="px-3 py-2 text-right font-medium">
                  น้ำมันรถทุกแห่ง
                </th>
              )}
              <th className="px-3 py-2 text-right font-medium">
                {truck ? "ตันที่รถบรรทุก" : "ตันของแห่ง"}
              </th>
              <th className="bg-white/15 px-3 py-2 text-right font-semibold">
                ลิตร/ตัน
              </th>
            </tr>
          </thead>
          <tbody>
            {eff.monthly.map((m) => (
              <tr key={m.month} className="border-t odd:bg-muted/30">
                <td className="px-3 py-1.5 whitespace-nowrap">
                  {monthYear(m.month)}
                </td>
                <td className="px-3 py-1.5 text-right tabular-nums">
                  {m.litres ? num(m.litres, 2) : "—"}
                </td>
                <td className="px-3 py-1.5 text-right tabular-nums">
                  {m.hours ? num(m.hours, 1) : "—"}
                </td>
                <td className="bg-primary/[0.06] px-3 py-1.5 text-right font-medium tabular-nums">
                  {dash(perHour(m.litres, m.hours))}
                </td>
                {truck && (
                  <td className="px-3 py-1.5 text-right tabular-nums">
                    {m.ton_litres ? num(m.ton_litres, 2) : "—"}
                  </td>
                )}
                <td className="px-3 py-1.5 text-right tabular-nums">
                  {m.tons ? num(m.tons, 1) : "—"}
                </td>
                <td className="bg-primary/[0.06] px-3 py-1.5 text-right font-medium tabular-nums">
                  {dash(perTon(m.ton_litres, m.tons), 3)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function LinesTable({ lines }: { lines: MachineReportLine[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead className="border-b text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">วันที่</th>
            <th className="px-3 py-2 text-left font-medium">ใบเบิก</th>
            <th className="px-3 py-2 text-left font-medium">รหัสสินค้า</th>
            <th className="px-3 py-2 text-left font-medium">ชื่อสินค้า</th>
            <th className="px-3 py-2 text-left font-medium">หมายเหตุ</th>
            <th className={th}>จำนวน</th>
            <th className="px-3 py-2 text-left font-medium">หน่วย</th>
            <th className={th}>มูลค่า (บาท)</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={`${l.docnum}-${i}`} className="border-t">
              <td className="px-3 py-1.5 whitespace-nowrap tabular-nums">
                {thaiDate(l.date)}
              </td>
              <td className="px-3 py-1.5 whitespace-nowrap">{l.docnum}</td>
              <td className="px-3 py-1.5 whitespace-nowrap">{l.stkcod}</td>
              <td className="px-3 py-1.5">{l.stkdes}</td>
              <td className="px-3 py-1.5 text-muted-foreground">{l.note}</td>
              <td className={cn(td, "py-1.5")}>{num(l.qty, 2)}</td>
              <td className="px-3 py-1.5">{l.unit}</td>
              <td className={cn(td, "py-1.5")}>{num(l.amount, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------- material group

type ItemSort = "sites" | "amount" | "saving";

function MaterialPanel({ group, period }: { group: string; period: Period }) {
  const { data, isLoading, error } = useMaterials(
    period.year,
    period.monthFrom,
    period.monthTo,
    group,
    period.carType,
  );
  const [sort, setSort] = useState<ItemSort>("sites");
  const [page, setPage] = useState(0);
  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    );
  }
  const g = data?.group;
  if (isLoading || !data || !g || g.code !== group) {
    return <Skeleton className="h-96 w-full" />;
  }
  const items = [...g.items].sort((a, b) =>
    sort === "amount"
      ? b.amount - a.amount
      : sort === "saving"
        ? b.saving - a.saving
        : b.sites.length - a.sites.length || b.amount - a.amount,
  );
  const shared = g.items.filter((i) => i.sites.length >= 2);
  const saving = g.items.reduce((t, i) => t + i.saving, 0);
  const peak = Math.max(1, ...g.monthly.map((m) => m.amount));
  const siteMax = Math.max(1, ...g.sites.map((s) => s.amount));
  const range = data.months.length
    ? `${monthYear(data.months[0])} – ${monthYear(data.months.at(-1)!)}`
    : "";

  return (
    <>
      <PanelHeader
        title={
          <>
            {g.name}{" "}
            {g.code && (
              <span className="rounded bg-muted px-1.5 text-base font-normal">
                {g.code}
              </span>
            )}
          </>
        }
        description={`อะไหล่และวัสดุ · ทุกแห่งรวมกัน · ${range}`}
      />
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-5">
        {(
          [
            ["มูลค่ารวม", `${num(g.amount, 2)}`, "บาท"],
            ["ใช้ที่", `${g.sites.length} / ${data.site_count}`, "แห่ง"],
            ["จำนวนรายการ", num(g.items.length, 0), "รายการ"],
            [
              "รายการที่ใช้ตั้งแต่ 2 แห่ง",
              num(shared.length, 0),
              `${num(
                shared.reduce((t, i) => t + i.amount, 0),
                2,
              )} บาท`,
            ],
            ["ประหยัดได้ถ้าซื้อราคาต่ำสุด", num(saving, 2), "บาท"],
          ] as const
        ).map(([label, v, unit]) => (
          <div key={label} className="bg-card px-4 py-3">
            <div className="text-xs text-muted-foreground">{label}</div>
            <div className="font-heading text-xl font-semibold tabular-nums">
              {v}
            </div>
            <div className="text-xs text-muted-foreground">{unit}</div>
          </div>
        ))}
      </div>

      <section className="grid gap-2 rounded-xl border p-3">
        <h3 className="text-sm font-semibold">แนวโน้มรายเดือน (บาท)</h3>
        <div
          className="grid h-36 items-end gap-1"
          style={{
            gridTemplateColumns: `repeat(${g.monthly.length}, minmax(0, 1fr))`,
          }}
        >
          {g.monthly.map((m) => (
            <div
              key={m.month}
              className="flex h-full flex-col items-center justify-end gap-1 text-xs"
              title={`${monthYear(m.month)} ${num(m.amount, 2)} บาท`}
            >
              <span
                className="w-full max-w-10 rounded-t"
                style={{
                  height: `${(m.amount / peak) * 100}%`,
                  background: KIND_COLOR.parts,
                }}
              />
              <span className="text-muted-foreground">
                {monthYear(m.month)}
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="grid gap-2">
        <h3 className="text-sm font-semibold">แยกตามสถานประกอบการ</h3>
        <table className="w-full border-collapse text-sm">
          <thead className="border-b text-muted-foreground">
            <tr>
              <th className="px-3 py-2 text-left font-medium">สถานประกอบการ</th>
              <th className="w-1/5" />
              <th className={th}>มูลค่า (บาท)</th>
              <th className={th}>% ของกลุ่ม</th>
              <th className={th}>จำนวนรายการ</th>
            </tr>
          </thead>
          <tbody>
            {g.sites.map((s) => (
              <tr key={s.id} className="border-t">
                <td className="px-3 py-2">
                  <span
                    className="mr-2 inline-block size-2.5 rounded-full"
                    style={{ background: BUSINESS_COLOR[s.business] }}
                    aria-hidden
                  />
                  {s.name}
                </td>
                <td className="px-3">
                  <MiniBar
                    value={s.amount}
                    max={siteMax}
                    color={KIND_COLOR.parts}
                  />
                </td>
                <td className={td}>{num(s.amount, 2)}</td>
                <td className={td}>
                  {g.amount ? `${num((s.amount / g.amount) * 100, 2)}%` : "—"}
                </td>
                <td className={td}>{s.items}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="grid gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">รายการสินค้า</h3>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-1">
              เรียงตาม
              <select
                className="rounded-md border bg-background px-2 py-1"
                value={sort}
                onChange={(e) => {
                  setSort(e.target.value as ItemSort);
                  setPage(0);
                }}
              >
                <option value="sites">ใช้หลายแห่งก่อน</option>
                <option value="amount">มูลค่า</option>
                <option value="saving">ประหยัดได้มากสุด</option>
              </select>
            </label>
            <ExportButton
              label={`ส่งออก Excel (${items.length} รายการ)`}
              onExport={() => exportMaterial({ data, items, range })}
            />
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] border-collapse text-sm">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">สินค้า</th>
                <th className="px-3 py-2 text-left font-medium">แห่งที่ใช้</th>
                <th className={th}>จำนวน</th>
                <th className={th}>มูลค่า (บาท)</th>
                <th className={th}>ราคาเฉลี่ย</th>
                <th className={th}>ต่ำสุด – สูงสุด</th>
                <th className={th}>ประหยัดได้</th>
              </tr>
            </thead>
            <tbody>
              {items
                .slice(page * SHORT_PAGE, (page + 1) * SHORT_PAGE)
                .map((i) => (
                  <tr key={i.stkcod} className="border-t align-top">
                    <td className="px-3 py-2">
                      <div className="font-medium">{i.stkdes}</div>
                      <div className="text-xs text-muted-foreground">
                        {i.stkcod}
                      </div>
                    </td>
                    <td className="px-3 py-2 text-xs">
                      <span className="font-semibold">{i.sites.length}</span>{" "}
                      แห่ง ·{" "}
                      <span className="text-muted-foreground">
                        {i.sites.join(" ")}
                      </span>
                    </td>
                    <td className={td}>
                      {num(i.qty, 2)} {i.unit}
                      {i.units > 1 && (
                        <div className="text-xs text-muted-foreground">
                          มี {i.units} หน่วย
                        </div>
                      )}
                    </td>
                    <td className={td}>{num(i.amount, 2)}</td>
                    <td className={td}>
                      {i.avg_price === null ? "—" : num(i.avg_price, 2)}
                    </td>
                    <td className={td}>
                      {i.min_price === null
                        ? "—"
                        : `${num(i.min_price, 2)} – ${num(i.max_price ?? 0, 2)}`}
                    </td>
                    <td
                      className={cn(
                        td,
                        i.saving > 0 && "font-semibold text-signal",
                      )}
                    >
                      {i.saving > 0 ? num(i.saving, 2) : "—"}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        <Pager
          page={page}
          total={items.length}
          onPage={setPage}
          size={SHORT_PAGE}
        />
        <p className="text-xs text-muted-foreground">
          ราคาคิดจากหน่วยหลักของแต่ละรายการ · ประหยัดได้ = (ราคาที่เบิกแต่ละครั้ง −
          ราคาต่ำสุด) × จำนวน
        </p>
      </section>
    </>
  );
}

// ------------------------------------------------ compare: one site/group

function CompareSite({
  view,
  data,
  machines,
  nav,
}: {
  view: Extract<DetailView, { type: "compare" }>;
  data: MachineMaintenance;
  machines: MmMachines | undefined;
  nav: Nav;
}) {
  if (!machines) return <Skeleton className="h-96 w-full" />;
  const site = data.sites.find((s) => s.id === view.site);
  const list = machines.machines
    .filter((m) => m.site_id === view.site && m.machine_group_id === view.dep)
    .map((m) => ({ m, v: sumKinds(m, MAINTENANCE_KINDS) }))
    .sort((a, b) => b.v - a.v);
  const fleet =
    machines.fleet.find(
      (f) => f.site_id === view.site && f.machine_group_id === view.dep,
    )?.count ?? list.length;
  const max = Math.max(1, ...list.map((x) => x.v));
  return (
    <>
      <PanelHeader
        title={`${depName(machines, String(view.dep))} · ${site?.name ?? view.site}`}
        description={`ทะเบียน ${fleet} เครื่อง · มีรายการเบิก ${list.length} เครื่อง · ค่าซ่อมบำรุง (ไม่รวมน้ำมัน) · กดเครื่องเพื่อเปิดรายงานเครื่องจักร`}
      />
      <table className="w-full border-collapse text-sm">
        <thead className="border-b text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">เครื่อง</th>
            <th className="w-1/4" />
            <th className={th}>ค่าซ่อมบำรุง (บาท)</th>
            <th className={th}>น้ำมัน (ลิตร)</th>
          </tr>
        </thead>
        <tbody>
          {list.map(({ m, v }) => (
            <tr
              key={m.car_id ?? m.remark}
              className="cursor-pointer border-t hover:bg-muted/40"
              onClick={() =>
                nav.push({ type: "machine", ref: machineRef(m), end: null })
              }
            >
              <td className="px-3 py-2">
                <span className="font-medium text-primary">{m.name}</span>
                <span className="ml-2 text-xs text-muted-foreground">
                  {m.code}
                </span>
              </td>
              <td className="px-3">
                <MiniBar value={v} max={max} color={KIND_COLOR.parts} />
              </td>
              <td className={td}>{v ? num(v, 2) : "— ไม่มีค่าใช้จ่าย"}</td>
              <td className={td}>
                {m.fuel_litres ? num(m.fuel_litres, 2) : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

// --------------------------------------------- site: monthly baht/ton

function SiteMonthly({
  view,
  data,
}: {
  view: Extract<DetailView, { type: "site" }>;
  data: MachineMaintenance;
}) {
  const site = data.sites.find((s) => s.id === view.site);
  if (!site) return null;
  return (
    <>
      <PanelHeader
        title={`${site.name} · ค่าซ่อมต่อตันรายเดือน`}
        description={`ค่าซ่อมบำรุง (ไม่รวมน้ำมัน) ÷ ตันจาก${site.ton_source === "sell" ? "ตาชั่งขาย" : "ตาชั่งผลิต"} · ทั้งช่วง ${site.baht_per_ton === null ? "คิดบาท/ตันไม่ได้" : `${num(site.baht_per_ton, 2)} บาท/ตัน`}`}
      />
      {site.sub_sites.length > 0 && (
        <p className="text-sm text-muted-foreground">
          ตันของ{site.name}รวม{site.sub_sites.map((sub) => sub.name).join(", ")}
          แล้ว (แยกจากบ่อต้นทางในตาชั่งผลิต) ค่าซ่อมแยกเหมืองไม่ได้ เพราะใบเบิกไม่ได้ระบุเหมือง
        </p>
      )}
      <SiteTrend site={site} />
      <table className="w-full border-collapse text-sm">
        <thead className="border-b text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">เดือน</th>
            <th className={th}>ค่าซ่อมบำรุง (บาท)</th>
            <th className={th}>ตัน</th>
            {site.sub_sites.map((sub) => (
              <th key={sub.name} className={th}>
                ตัน{sub.name.replace(/^เหมือง/, "")}
              </th>
            ))}
            <th className={th}>บาท/ตัน</th>
          </tr>
        </thead>
        <tbody>
          {site.monthly.map((m, i) => (
            <tr key={m.month} className="border-t">
              <td className="px-3 py-2">{monthYear(m.month)}</td>
              <td className={td}>{num(m.maintenance, 2)}</td>
              <td className={td}>{m.tons ? num(m.tons, 2) : "—"}</td>
              {site.sub_sites.map((sub) => (
                <td key={sub.name} className={td}>
                  {sub.monthly[i] ? num(sub.monthly[i], 2) : "—"}
                </td>
              ))}
              <td className={td}>
                {m.baht_per_ton === null ? "—" : num(m.baht_per_ton, 2)}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot className="border-t font-semibold">
          <tr>
            <td className="px-3 py-2">รวม</td>
            <td className={td}>{num(site.maintenance, 2)}</td>
            <td className={td}>{site.tons ? num(site.tons, 2) : "—"}</td>
            {site.sub_sites.map((sub) => (
              <td key={sub.name} className={td}>
                {sub.tons ? num(sub.tons, 2) : "—"}
              </td>
            ))}
            <td className={td}>
              {site.baht_per_ton === null ? "—" : num(site.baht_per_ton, 2)}
            </td>
          </tr>
        </tfoot>
      </table>
    </>
  );
}

export function SiteTrend({
  site,
  height = 300,
  onClose,
  title,
  description,
  color,
  actions,
  fuel = false,
}: {
  site: Pick<MmSite, "name" | "business" | "ton_source" | "monthly">;
  /** มุมมองน้ำมัน: แท่ง = ลิตร เส้น = ลิตร/ตัน */
  fuel?: boolean;
  /** ความสูงกราฟ (ให้เท่ากับกราฟที่วางคู่กัน) */
  height?: number;
  onClose?: () => void;
  title?: string;
  description?: string;
  /** สีแท่งค่าซ่อม (ค่าเริ่มต้น = สีกลุ่มธุรกิจของแห่ง) */
  color?: string;
  /** แทนปุ่ม "ปิด" เช่น ตัวเลือกแห่ง */
  actions?: ReactNode;
}) {
  const months = site.monthly;
  const ratio = fuel ? "ลิตร/ตัน" : "บาท/ตัน";
  return (
    <ChartCard
      title={title ?? `${site.name} · รายเดือน`}
      unit={fuel ? "ลิตร / ลิตรต่อตัน" : "ล้านบาท / บาทต่อตัน"}
      description={
        description ??
        `เทียบกับตัวเอง · ตันจาก${site.ton_source === "sell" ? "ตาชั่งขาย" : "ตาชั่งผลิต"}`
      }
      actions={
        actions ??
        (onClose && (
          <button
            type="button"
            onClick={onClose}
            className="text-sm text-muted-foreground hover:text-foreground"
          >
            ปิด
          </button>
        ))
      }
      rows={
        fuel
          ? [
              ["เดือน", "น้ำมัน (บาท)", "น้ำมัน (ลิตร)", "ตัน", "ลิตร/ตัน"],
              ...months.map((m) => [
                m.month,
                m.fuel,
                m.fuel_litres,
                m.tons,
                m.litres_per_ton,
              ]),
            ]
          : [
              ["เดือน", "ค่าซ่อมบำรุง (บาท)", "ตัน", "บาท/ตัน"],
              ...months.map((m) => [m.month, m.maintenance, m.tons, m.baht_per_ton]),
            ]
      }
    >
      <Chart
        key={ratio}
        type="line"
        height={height}
        series={[
          fuel
            ? {
                name: "น้ำมัน (ลิตร)",
                type: "column",
                data: months.map((m) => m.fuel_litres),
              }
            : {
                name: "ค่าซ่อมบำรุง (ล้านบาท)",
                type: "column",
                data: months.map((m) => m.maintenance / 1_000_000),
              },
          {
            name: ratio,
            type: "line",
            data: months.map((m) => (fuel ? m.litres_per_ton : m.baht_per_ton)),
          },
        ]}
        options={baseOptions({
          colors: [color ?? BUSINESS_COLOR[site.business], "#ff7a59"],
          stroke: { width: [0, 3] },
          xaxis: { categories: months.map((m) => monthLabel(m.month)) },
          yaxis: [
            {
              min: 0,
              labels: { formatter: (v: number) => num(v, fuel ? 0 : 1) },
              title: { text: fuel ? "ลิตร" : "ล้านบาท" },
            },
            {
              opposite: true,
              min: 0,
              labels: { formatter: (v: number) => num(v, fuel ? 2 : 0) },
              title: { text: ratio },
            },
          ],
          tooltip: {
            shared: true,
            y: {
              formatter: (v: number | null) =>
                v === null ? "ไม่มีตัน" : num(v, 2),
            },
          },
        })}
      />
    </ChartCard>
  );
}
