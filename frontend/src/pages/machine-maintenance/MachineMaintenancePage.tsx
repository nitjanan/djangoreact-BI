import { useMemo, useState } from "react";
import { ExternalLink, Filter, Info } from "lucide-react";
import Chart from "react-apexcharts";
import { Link } from "react-router";

import {
  useMachineMaintenance,
  useMmMachines,
  type BusinessCode,
  type IssueKindCode,
  type MachineMaintenance,
  type MmMachine,
} from "@/api/hooks";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/layout/RequireAuth";
import { carHistoryPath } from "@/lib/car-path";
import { useDashboardParams } from "@/lib/dashboard-params";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ChartCard } from "@/pages/dashboard/ChartCard";
import { Section } from "@/pages/dashboard/Section";
import { TEXT, baseOptions } from "@/pages/dashboard/chart-theme";
import { MONTHS_SHORT } from "@/pages/dashboard/period";
import { PeriodPicker, SyncedAt } from "@/pages/po-spend/PoSpendPage";

import {
  ALL,
  ALL_KINDS,
  BUSINESS_COLOR,
  COST_CENTRE,
  KIND_COLOR,
  MAINTENANCE_KINDS,
  NO_GROUP,
  millions,
  monthLabel,
  monthYear,
} from "./shared";
import {
  DetailSheet,
  SiteTrend,
  type CardId,
  type DetailView,
} from "./details";
import { ExecExport } from "./ExecExport";
import { MachineGroupCompare, MaterialGroups } from "./sections";

export default function MachineMaintenancePage() {
  const me = useCurrentUser();
  const params = useDashboardParams(me);
  const [groupId, setGroupId] = useState<number | null>(null);
  const [carType, setCarType] = useState<number | null>(null);
  const [kind, setKind] = useState<string>(ALL_KINDS);
  const { data, isLoading, error } = useMachineMaintenance(
    params.company,
    params.year ?? null,
    params.monthFrom ?? null,
    params.monthTo ?? null,
    groupId,
    carType,
  );
  const machines = useMmMachines(
    params.company,
    params.year ?? null,
    params.monthFrom ?? null,
    params.monthTo ?? null,
    groupId,
    carType,
  ).data;
  // หน้าต่างรายละเอียดซ้อนกันได้ (การ์ด -> เครื่อง) ปุ่ม "กลับ" ย้อนทีละชั้น
  const [stack, setStack] = useState<DetailView[]>([]);
  const open = (v: DetailView) => setStack([v]);
  const period = {
    company: params.company,
    year: params.year ?? null,
    monthFrom: params.monthFrom ?? null,
    monthTo: params.monthTo ?? null,
    carType,
    groupId,
  };

  if (!params.company) {
    return (
      <main className="p-4 md:p-6">
        <Alert>
          <AlertDescription>
            บัญชีนี้ยังไม่ได้รับสิทธิ์ดูข้อมูลบริษัทใด ให้ผู้ดูแลระบบเพิ่มบริษัทในหน้า Admin
          </AlertDescription>
        </Alert>
      </main>
    );
  }

  const company = me.companies.find((c) => c.code === params.company);
  const isAll = params.company === ALL;

  return (
    <main className="mx-auto grid w-full max-w-[1600px] grid-cols-1 gap-8 p-4 md:p-6">
      <header className="grid gap-3">
        {/* แผงหัวสีเข้ม: ชื่อหน้า ตัวกรอง และยอดสรุป อยู่ในแผงเดียว */}
        <div className="grid gap-4 rounded-2xl bg-plate p-4 text-white md:p-5">
          <div>
            <p className="text-sm text-plate-muted">
              ค่าซ่อมบำรุงเครื่องจักร แยกตามสถานประกอบการและเครื่องจักรรายตัว
            </p>
            <h1 className="font-heading text-3xl font-semibold tracking-tight">
              Machine Maintenance
            </h1>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-3 py-2 text-foreground">
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="rounded-lg bg-primary/10 px-2.5 py-1 font-semibold text-primary">
                {isAll
                  ? `ทั้งหมด${data ? ` · ${data.sites.length} แห่ง` : ""}`
                  : (company?.name ?? params.company)}
              </span>
              {data && (
                <span className="text-muted-foreground">
                  {periodSummary(data)}
                </span>
              )}
            </div>
            {data && (
              <div className="flex flex-wrap items-center gap-2">
                <Filters
                  data={data}
                  groupId={groupId}
                  onGroupId={(v) => {
                    // ประเภทย่อยเป็นชั้นที่ 2 ของกลุ่ม เปลี่ยนกลุ่มแล้วเริ่มเลือกประเภทย่อยใหม่
                    setGroupId(v);
                    setCarType(null);
                  }}
                  carType={carType}
                  onCarType={setCarType}
                  kind={kind}
                  onKind={setKind}
                />
                <PeriodPicker data={data} onChange={params.selectPeriod} />
                <ExecExport
                  company={params.company}
                  data={data}
                  period={period}
                  groupId={groupId}
                  filterText={[
                    periodSummary(data),
                    groupId
                      ? `กลุ่มเครื่องจักร ${data.machine_groups.find((d) => d.id === groupId)?.name ?? groupId}`
                      : "ทุกกลุ่มเครื่องจักร",
                    carType
                      ? `ประเภท ${data.car_types.find((t) => t.id === carType)?.name ?? carType}`
                      : "ทุกประเภทย่อย",
                  ].join(" · ")}
                />
              </div>
            )}
          </div>
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error.message}</AlertDescription>
            </Alert>
          )}
          {isLoading && (
            <Skeleton className="h-28 w-full rounded-xl bg-white/10" />
          )}
          {data && (
            <Kpis data={data} onOpen={(card) => open({ type: "card", card })} />
          )}
          <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 text-sm text-plate-muted [&_.text-foreground]:text-white [&_.text-muted-foreground]:text-plate-muted">
            <p className="flex items-start gap-1.5">
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
              ยอดเบิกจากใบจ่ายสินค้าภายในของระบบ Stock
              ค่าซ่อมบำรุงไม่รวมน้ำมันเชื้อเพลิงและวัตถุระเบิด ตันมาจากระบบชั่ง เหมืองใช้ตาชั่งผลิต
              ท่าเรือใช้ตาชั่งขาย
            </p>
            {data && <SyncedAt at={data.last_synced} />}
          </div>
        </div>
        {data && data.sites.length > 0 && <JumpNav />}
      </header>

      {data && data.sites.length === 0 && (
        <Alert>
          <AlertDescription>
            ยังไม่มีข้อมูลเบิกในช่วงนี้ ลองเลือกช่วงเดือนหรือกลุ่มเครื่องจักรอื่น หรือให้ผู้ดูแลระบบกด
            "อัปเดตข้อมูล"
          </AlertDescription>
        </Alert>
      )}

      {data && data.sites.length > 0 && (
        <>
          <SiteSummary
            data={data}
            kind={kind}
            onOpen={open}
            onRegistry={() =>
              open({ type: "registry", company: params.company! })
            }
            onSelect={isAll ? params.selectCompany : undefined}
          />
          <Trend data={data} kind={kind} />
          <TopMachines
            data={data}
            onViewAll={() => open({ type: "allMachines" })}
            onOpen={(m) =>
              open({
                type: "machine",
                ref: {
                  site: m.site_id,
                  car: m.car_id,
                  remark: m.car_id ? "" : m.name,
                },
                end: null,
              })
            }
          />
          <Efficiency data={data} />
          <MachineGroupCompare
            data={data}
            machines={machines}
            fuel={kind === "fuel"}
            onOpen={open}
          />
          <MaterialGroups period={period} onOpen={open} />
          <DetailSheet
            stack={stack}
            onStack={setStack}
            data={data}
            machines={machines}
            period={period}
          />
        </>
      )}
    </main>
  );
}

function periodSummary(data: MachineMaintenance) {
  if (!data.months.length) return `ปี ${data.year + 543}`;
  const from = MONTHS_SHORT[data.month_from - 1];
  const to = MONTHS_SHORT[data.month_to - 1];
  const months = from === to ? from : `${from}–${to}`;
  return `${months} ${data.year + 543}${data.partial_month ? ` · ${to} ยังไม่จบเดือน` : ""}`;
}

function Filters({
  data,
  groupId,
  onGroupId,
  carType,
  onCarType,
  kind,
  onKind,
}: {
  data: MachineMaintenance;
  groupId: number | null;
  onGroupId: (v: number | null) => void;
  carType: number | null;
  onCarType: (v: number | null) => void;
  kind: string;
  onKind: (v: string) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <Select
        value={groupId ? String(groupId) : "all"}
        onValueChange={(v) => onGroupId(v === "all" ? null : Number(v))}
      >
        <SelectTrigger
          className="w-52"
          aria-label="กลุ่มเครื่องจักร"
          title="กลุ่มเครื่องจักร"
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="all">ทุกกลุ่มเครื่องจักร</SelectItem>
          {data.machine_groups.map((d) => (
            <SelectItem key={d.id} value={String(d.id)}>
              <span
                aria-hidden
                className="inline-block size-2.5 rounded-full"
                style={{ background: d.color || "var(--muted-foreground)" }}
              />
              {d.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select
        value={carType ? String(carType) : "all"}
        onValueChange={(v) => onCarType(v === "all" ? null : Number(v))}
      >
        <SelectTrigger
          className="w-52"
          aria-label="ประเภทย่อย"
          title="ประเภทย่อยในกลุ่มที่เลือก (เลือกแล้วไม่นับศูนย์ต้นทุนที่ไม่ผูกรถ)"
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="all">ทุกประเภทย่อย</SelectItem>
          {data.car_types.map((t) => (
            <SelectItem key={t.id} value={String(t.id)}>
              {t.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select value={kind} onValueChange={onKind}>
        <SelectTrigger
          className="w-48"
          aria-label="ประเภทค่าใช้จ่าย"
          title="ประเภทค่าใช้จ่าย"
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL_KINDS}>ทุกประเภทค่าใช้จ่าย</SelectItem>
          {data.kinds.map((k) => (
            <SelectItem key={k.code} value={k.code}>
              {k.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function Kpis({
  data,
  onOpen,
}: {
  data: MachineMaintenance;
  onOpen: (card: CardId) => void;
}) {
  const t = data.totals;
  const a = t.amounts;
  const share = (v: number) => (t.maintenance ? (v / t.maintenance) * 100 : 0);
  const parts: { card: CardId; label: string; value: number; color: string }[] =
    [
      {
        card: "parts",
        label: "อะไหล่และวัสดุ",
        value: a.parts,
        color: KIND_COLOR.parts,
      },
      {
        card: "service",
        label: "ค่าบริการ",
        value: a.service,
        color: KIND_COLOR.service,
      },
      {
        card: "lube",
        label: "น้ำมันหล่อลื่น",
        value: a.lube,
        color: KIND_COLOR.lube,
      },
      {
        card: "grease",
        label: "จารบี",
        value: a.grease,
        color: KIND_COLOR.grease,
      },
    ];
  const others: {
    card: CardId;
    label: string;
    value: number;
    note?: string;
    color: string;
  }[] = [
    {
      card: "fuel",
      label: "น้ำมันเชื้อเพลิง",
      value: a.fuel,
      note: `${num(t.fuel_litres, 2)} ลิตร`,
      color: KIND_COLOR.fuel,
    },
    {
      card: "explosive",
      label: "วัตถุระเบิด",
      value: a.explosive,
      note: "ต้นทุนการผลิต",
      color: KIND_COLOR.explosive,
    },
  ];
  const hit =
    "rounded-md text-left hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-white";
  const unit = (
    <small className="ml-1 font-sans text-xs font-normal text-plate-muted">
      บาท
    </small>
  );
  return (
    // แบบงบการเงิน: ยอดรวมบรรทัดบน แยกประเภทด้านล่าง | รายการที่ไม่นับเป็นค่าซ่อมอยู่คอลัมน์ขวา
    // วางตามความกว้างของกล่องเอง (container query) ไม่ใช่ความกว้างจอ: เปิด sidebar แล้วกล่องแคบลงจะไม่ล้นทับกัน
    <section
      aria-label="สรุปค่าใช้จ่าย"
      className="@container rounded-xl bg-white/[0.06] p-5 ring-1 ring-white/10"
    >
      <div className="grid gap-5 @4xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="@container/kpi grid min-w-0 content-start gap-2">
          <button
            type="button"
            className={`${hit} flex flex-wrap items-baseline justify-between gap-x-4 border-b-2 border-white/30 px-2 pb-2`}
            onClick={() => onOpen("maintenance")}
          >
            <span className="grid">
              <span className="text-base font-semibold">ค่าซ่อมบำรุงรวม</span>
              <span className="text-xs text-plate-muted">
                กดเพื่อดูรายแห่ง/รายเครื่อง
              </span>
            </span>
            <span className="font-heading text-3xl font-semibold tracking-tight tabular-nums @lg/kpi:text-4xl">
              {num(t.maintenance, 2)}
              {unit}
            </span>
          </button>
          <ul className="grid">
            {parts.map((p) => (
              <li key={p.card}>
                <button
                  type="button"
                  className={`${hit} grid w-full grid-cols-[minmax(0,1fr)_auto_4rem] items-center gap-3 @xl/kpi:grid-cols-[9rem_minmax(3rem,1fr)_auto_4.5rem] px-2 py-1.5 text-sm`}
                  onClick={() => onOpen(p.card)}
                >
                  <span className="flex items-center gap-2 truncate">
                    <span
                      className="size-2.5 shrink-0 rounded-sm brightness-150"
                      style={{ background: p.color }}
                      aria-hidden
                    />
                    {p.label}
                  </span>
                  <span
                    className="hidden h-2 overflow-hidden rounded-full bg-white/15 @xl/kpi:block"
                    aria-hidden
                  >
                    <span
                      className="block h-full rounded-full brightness-150"
                      style={{
                        width: `${share(p.value)}%`,
                        background: p.color,
                      }}
                    />
                  </span>
                  <span className="text-right font-heading text-lg font-semibold tabular-nums">
                    {num(p.value, 2)}
                  </span>
                  <span className="text-right text-plate-muted tabular-nums">
                    {num(share(p.value), 2)}%
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div className="grid min-w-0 gap-2 border-t border-dashed border-white/30 pt-4 @xl:grid-cols-2 @4xl:grid-cols-1 @4xl:grid-rows-[auto_1fr_1fr] @4xl:border-t-0 @4xl:border-l @4xl:pt-0 @4xl:pl-5">
          <h2 className="px-2 text-sm text-plate-muted @xl:col-span-2 @4xl:col-span-1">
            แยกจากค่าซ่อมบำรุง
          </h2>
          {others.map((o) => (
            <button
              key={o.card}
              type="button"
              className={`${hit} grid content-center gap-0.5 bg-white/[0.05] px-3 py-2 ring-1 ring-white/10`}
              onClick={() => onOpen(o.card)}
            >
              <span className="flex items-center gap-2 text-sm">
                <span
                  className="size-2.5 shrink-0 rounded-sm brightness-150"
                  style={{ background: o.color }}
                  aria-hidden
                />
                {o.label}
              </span>
              <span className="font-heading text-2xl font-semibold break-all tabular-nums">
                {num(o.value, 2)}
                {unit}
              </span>
              {o.note && (
                <span className="text-xs text-plate-muted">{o.note}</span>
              )}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}

const JUMPS = [
  ["mm-sites", "รายแห่ง"],
  ["mm-trend", "แนวโน้มรายเดือน"],
  ["mm-top", "เครื่องจักรต้นทุนสูง"],
  ["mm-efficiency", "บาท/ตัน"],
  ["mm-compare", "เทียบกลุ่มเครื่องจักร"],
  ["mm-materials", "กลุ่มสินค้า"],
] as const;

/** ทางลัดไปแต่ละหัวข้อของหน้า (หน้ายาว) */
function JumpNav() {
  const go = (id: string) => {
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)")
      .matches;
    document
      .getElementById(id)
      ?.scrollIntoView({ behavior: smooth ? "smooth" : "auto" });
  };
  return (
    <nav
      aria-label="ไปยังหัวข้อ"
      className="flex flex-wrap items-center gap-2 text-sm"
    >
      <span className="text-muted-foreground">ไปที่</span>
      {JUMPS.map(([id, label]) => (
        <button
          key={id}
          type="button"
          className="rounded-full border bg-card px-3 py-1 hover:border-primary hover:text-primary focus-visible:outline-2 focus-visible:outline-ring"
          onClick={() => go(id)}
        >
          {label}
        </button>
      ))}
    </nav>
  );
}

/** ต้นทุนค่าซ่อมต่อตัน: แท่งแนวนอนต่อแห่ง กดแท่งเพื่อดูแนวโน้มรายเดือนของแห่งนั้น */
function Efficiency({ data }: { data: MachineMaintenance }) {
  const rated = data.sites.filter((s) => s.baht_per_ton !== null);
  const missing = data.sites.filter((s) => s.baht_per_ton === null);
  const [picked, setPicked] = useState<string | null>(null);
  const site = rated.find((s) => s.id === picked) ?? null;
  // ค่าเริ่มต้น: รวมทุกแห่ง บาท/ตันรายเดือนคิดเฉพาะแห่งที่มีตันในเดือนนั้น
  const combined = useMemo(() => {
    const byMonth = new Map<
      string,
      { maintenance: number; tons: number; rated: number }
    >();
    for (const s of data.sites)
      for (const m of s.monthly) {
        const c = byMonth.get(m.month) ?? { maintenance: 0, tons: 0, rated: 0 };
        c.maintenance += m.maintenance;
        c.tons += m.tons;
        if (m.tons > 0) c.rated += m.maintenance;
        byMonth.set(m.month, c);
      }
    return [...byMonth.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([month, c]) => ({
        month,
        maintenance: c.maintenance,
        tons: c.tons,
        baht_per_ton: c.tons > 0 ? c.rated / c.tons : null,
      }));
  }, [data]);
  const sitePicker = (
    <Select
      value={site ? site.id : ALL}
      onValueChange={(v) => setPicked(v === ALL ? null : v)}
    >
      <SelectTrigger className="w-48" aria-label="เลือกแห่ง">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>รวมทุกแห่ง</SelectItem>
        {rated.map((s) => (
          <SelectItem key={s.id} value={s.id}>
            {s.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );

  const options = baseOptions({
    chart: {
      type: "bar",
      events: {
        dataPointSelection: (_e, _c, cfg) => {
          const s = cfg ? rated[cfg.dataPointIndex] : undefined;
          if (s) setPicked((p) => (p === s.id ? null : s.id));
        },
      },
    },
    plotOptions: {
      bar: {
        horizontal: true,
        distributed: true,
        borderRadius: 3,
        barHeight: "78%",
        // ตัวเลขต่อท้ายแท่ง (นอกแท่ง) อ่านง่ายกว่าตัวเลขเทาบนแท่งสีเข้ม
        dataLabels: { position: "top" },
      },
    },
    colors: rated.map((s) => BUSINESS_COLOR[s.business]),
    legend: { show: false },
    dataLabels: {
      enabled: true,
      formatter: (v: number) => num(v, 2),
      style: { colors: [TEXT], fontWeight: 600 },
      offsetX: 30,
    },
    grid: { padding: { right: 40 } },
    xaxis: {
      categories: rated.map((s) => s.name),
      min: 0,
      // เผื่อที่ท้ายแกนให้ตัวเลขของแท่งที่ยาวที่สุดไม่ทับแท่ง
      max: Math.max(1, ...rated.map((s) => s.baht_per_ton ?? 0)) * 1.15,
      labels: { formatter: (v: string) => num(Number(v), 0) },
    },
    tooltip: {
      y: {
        formatter: (v: number, o?: { dataPointIndex: number }) => {
          const s = o ? rated[o.dataPointIndex] : undefined;
          return s
            ? `${num(v, 2)} บาท/ตัน · ค่าซ่อม ${millions(s.maintenance)} ล้าน ÷ ${num(s.tons, 2)} ตัน`
            : `${num(v, 2)} บาท/ตัน`;
        },
      },
    },
  });

  // แท่งละ ~22px พอให้อ่านชื่อแห่งได้ กราฟรายเดือนด้านขวาสูงเท่ากัน
  const chartHeight = Math.max(220, rated.length * 22 + 50);

  return (
    <Section
      id="mm-efficiency"
      title="ต้นทุนค่าซ่อม (บาท/ตัน)"
      description="ค่าซ่อมบำรุง ÷ ตันของแต่ละแห่ง ใช้วัดประสิทธิภาพการซ่อมบำรุง ไม่ใช่ต้นทุนสินค้าต่อตันขาย กดแท่งเพื่อดูแนวโน้มของแห่งนั้น"
      warnings={[
        missing.length > 0 &&
          `ไม่มียอดผลิตหรือยอดเบิกในช่วงนี้ จึงคิดบาท/ตันไม่ได้: ${missing.map((s) => s.name).join(", ")}`,
      ]}
    >
      <BusinessStrip data={data} />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[3fr_2fr]">
        <ChartCard
          title="บาท/ตัน แยกตามแห่ง"
          unit="บาท/ตัน"
          empty={rated.length === 0}
          rows={[
            ["แห่ง", "กลุ่ม", "ค่าซ่อมบำรุง (บาท)", "ตัน", "ที่มาของตัน", "บาท/ตัน"],
            ...data.sites.map((s) => [
              s.name,
              businessName(data, s.business),
              s.maintenance,
              s.tons,
              s.ton_source === "sell" ? "ตาชั่งขาย" : "ตาชั่งผลิต",
              s.baht_per_ton,
            ]),
          ]}
        >
          <Chart
            type="bar"
            height={chartHeight}
            options={options}
            series={[
              { name: "บาท/ตัน", data: rated.map((s) => s.baht_per_ton ?? 0) },
            ]}
          />
        </ChartCard>
        {site ? (
          <SiteTrend site={site} height={chartHeight} actions={sitePicker} />
        ) : (
          <SiteTrend
            site={{
              name: "รวมทุกแห่ง",
              business: data.sites[0]?.business ?? "stone",
              ton_source: "mill",
              monthly: combined,
            }}
            title="รวมทุกแห่ง · รายเดือน"
            description={`${data.sites.length} แห่ง · บาท/ตันคิดเฉพาะแห่งที่มีตันในเดือนนั้น · เลือกแห่งหรือกดแท่งด้านซ้ายเพื่อดูรายแห่ง`}
            color="#E9B824"
            height={chartHeight}
            actions={sitePicker}
          />
        )}
      </div>
    </Section>
  );
}

function businessName(data: MachineMaintenance, code: BusinessCode) {
  return data.businesses.find((b) => b.code === code)?.name ?? code;
}

/** สรุปรายกลุ่มธุรกิจ: ยิปซัม / หิน / โดโลไมท์ / ท่าเรือ */
function BusinessStrip({ data }: { data: MachineMaintenance }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-[repeat(auto-fit,minmax(11rem,1fr))]">
      {data.businesses.map((b) => (
        <div
          key={b.code}
          className="rounded-xl border bg-card px-3 py-2"
          style={{ borderLeft: `4px solid ${BUSINESS_COLOR[b.code]}` }}
        >
          <div className="flex items-baseline justify-between gap-2">
            <span className="truncate text-sm text-muted-foreground">
              {b.name} · {b.sites} แห่ง
            </span>
            <span className="shrink-0 font-heading text-xl font-semibold tabular-nums">
              {b.baht_per_ton === null ? "—" : num(b.baht_per_ton, 2)}
              <small className="ml-1 font-sans text-xs font-normal text-muted-foreground">
                บาท/ตัน
              </small>
            </span>
          </div>
          <div className="text-xs text-muted-foreground">
            ค่าซ่อม {millions(b.maintenance)} ล้าน ·{" "}
            {b.tons ? `${num(b.tons, 2)} ตัน` : "ไม่มียอดผลิต"}
          </div>
        </div>
      ))}
    </div>
  );
}

/** ตัวเลขในตารางที่กดเปิดรายละเอียดได้ (0 = ไม่มีอะไรให้ดู แสดงเฉย ๆ) */
function Cell({
  value,
  text,
  digits = 2,
  onClick,
}: {
  value: number;
  text?: string;
  /** ทศนิยม: บาท/ลิตร/ตัน 2 ตำแหน่งตามต้นแบบ จำนวนเครื่อง 0 */
  digits?: number;
  onClick: () => void;
}) {
  const label = text ?? num(value, digits);
  // 0 = ไม่มียอด: ขีดจาง ๆ ให้ตัวเลขจริงเด่นกว่า
  if (!value)
    return text ? (
      <>{text}</>
    ) : (
      <span className="text-muted-foreground/50">–</span>
    );
  return (
    <button
      type="button"
      className="rounded px-1 tabular-nums hover:bg-primary/10 hover:text-primary hover:underline"
      onClick={onClick}
    >
      {label}
    </button>
  );
}

/** แถว "รวมกลุ่ม…" ท้ายกลุ่มธุรกิจ (ตามต้นแบบ: แสดงเมื่อกลุ่มมีมากกว่า 1 แห่ง) */
function GroupSubtotal({
  group,
  cols,
  cls,
}: {
  group: Omit<MachineMaintenance["businesses"][number], "sites"> & {
    sites: MachineMaintenance["sites"];
  };
  cols: { key: IssueKindCode }[];
  cls: { td: string; sep: string; totalCol: string; pin: string };
}) {
  const sum = (f: (s: MachineMaintenance["sites"][number]) => number) =>
    group.sites.reduce((t, s) => t + f(s), 0);
  const show = (v: number, digits = 2) =>
    v ? num(v, digits) : <span className="text-muted-foreground/50">–</span>;
  const { td, sep, totalCol, pin } = cls;
  return (
    <tr className="border-t border-foreground/25 bg-muted/30 font-semibold">
      <td className={cn(pin, "bg-muted px-3 py-2 whitespace-nowrap")}>
        รวมกลุ่ม{group.name}
      </td>
      {cols.map((c, i) => (
        <td key={c.key} className={cn(td, i === 0 && sep)}>
          {show(sum((s) => s.amounts[c.key]))}
        </td>
      ))}
      <td className={cn(td, totalCol)}>{show(group.maintenance)}</td>
      <td className={cn(td, sep)}>{show(sum((s) => s.amounts.explosive))}</td>
      <td className={td}>{show(sum((s) => s.amounts.fuel))}</td>
      <td className={td}>{show(sum((s) => s.fuel_litres))}</td>
      <td className={cn(td, sep)}>{show(group.tons)}</td>
      <td className={td}>
        {group.baht_per_ton === null ? "—" : num(group.baht_per_ton, 2)}
      </td>
      <td className={td}>
        {show(
          sum((s) => s.machines),
          0,
        )}
      </td>
    </tr>
  );
}

/** ตารางสรุปรายแห่ง แยกหมวด (ไม่รวมน้ำมันเข้ากับค่าซ่อม) พร้อมรวมรายกลุ่มธุรกิจ */
function SiteSummary({
  data,
  kind,
  onOpen,
  onSelect,
  onRegistry,
}: {
  data: MachineMaintenance;
  kind: string;
  onOpen: (view: DetailView) => void;
  onSelect?: (code: string) => void;
  /** เปิดทะเบียนข้อมูลเบิกพัสดุ (ยอดรายเดือน + ใบเบิก) */
  onRegistry: () => void;
}) {
  const cols = data.kinds
    .filter((k) => MAINTENANCE_KINDS.includes(k.code))
    .map((k) => ({ key: k.code, name: k.name }));
  const highlight = (k: string) =>
    kind !== ALL_KINDS && kind === k && "bg-primary/10 font-semibold";
  const groups = useMemo(
    () =>
      data.businesses.map((b) => ({
        ...b,
        sites: data.sites.filter((s) => s.business === b.code),
      })),
    [data],
  );
  const td = "px-3 py-2 text-right tabular-nums whitespace-nowrap";
  // เส้นแบ่งกลุ่มคอลัมน์: ค่าซ่อมบำรุง | แยกจากค่าซ่อมบำรุง | ตันและประสิทธิภาพ
  const sep = "border-l border-border";
  // คอลัมน์ยอดรวมค่าซ่อมบำรุง: ตัวเลขหลักของตาราง
  const totalCol = "bg-primary/[0.06] font-semibold text-foreground";
  // ชื่อแห่งตรึงไว้ซ้ายเมื่อเลื่อนตารางแนวนอน
  const pin = "sticky left-0 z-10 bg-card";
  // หัวตารางบนพื้นเข้ม
  const hth = "px-3 py-2.5 text-right font-medium whitespace-nowrap";
  const hsep = "border-l border-white/20";
  const hhl = (k: string) =>
    kind !== ALL_KINDS && kind === k && "bg-white/25 font-semibold";

  return (
    <Section
      id="mm-sites"
      title="สรุปค่าซ่อมบำรุงแยกตามแห่ง"
      description="วัตถุระเบิดและน้ำมันเชื้อเพลิงแสดงแยก ไม่รวมในค่าซ่อมบำรุง กดตัวเลขเพื่อดูรายกลุ่มเครื่องจักรและรายเครื่องของหมวดนั้น กดตันหรือบาท/ตันเพื่อดูรายเดือน"
    >
      <ChartCard
        title="ค่าซ่อมบำรุงรายแห่ง"
        unit="บาท"
        rows={[
          [
            "แห่ง",
            "กลุ่ม",
            ...cols.map((c) => c.name),
            "ค่าซ่อมบำรุงรวม",
            "วัตถุระเบิด",
            "น้ำมันเชื้อเพลิง (บาท)",
            "น้ำมันเชื้อเพลิง (ลิตร)",
            "ตัน",
            "บาท/ตัน",
            "เครื่องที่มียอดเบิก",
          ],
          ...data.sites.flatMap((s) => [
            [
              s.name,
              businessName(data, s.business),
              ...cols.map((c) => s.amounts[c.key]),
              s.maintenance,
              s.amounts.explosive,
              s.amounts.fuel,
              s.fuel_litres,
              s.tons,
              s.baht_per_ton,
              s.machines,
            ],
            // เหมืองย่อย: ตันเป็นส่วนหนึ่งของแถวแม่ ค่าซ่อมแยกไม่ได้
            ...s.sub_sites.map((sub) => [
              `${sub.name} (รวมอยู่ใน${s.name})`,
              businessName(data, s.business),
              ...cols.map(() => null),
              null,
              sub.doc_amount,
              null,
              null,
              sub.tons,
              null,
              null,
            ]),
          ]),
        ]}
        actions={
          <Button size="sm" onClick={onRegistry}>
            ดูทะเบียนข้อมูล
          </Button>
        }
      >
        <div className="overflow-x-auto pb-2">
          <table className="w-full min-w-[960px] border-collapse text-sm">
            {/* หัวตารางสีเข้มโทนเดียวกับแผงหัวหน้า: แถบกลุ่มคอลัมน์ด้านบน ชื่อคอลัมน์ด้านล่าง */}
            <thead className="bg-plate text-white">
              <tr className="text-xs">
                <th
                  rowSpan={2}
                  className="sticky left-0 z-10 rounded-tl-lg bg-plate px-3 py-2 text-left align-bottom text-sm font-semibold"
                >
                  แห่ง
                </th>
                <th
                  colSpan={cols.length + 1}
                  className={cn(
                    hsep,
                    "bg-white/10 px-3 py-1.5 font-semibold tracking-wide",
                  )}
                >
                  ค่าซ่อมบำรุง (บาท)
                </th>
                <th
                  colSpan={3}
                  className={cn(
                    hsep,
                    "px-3 py-1.5 font-semibold text-plate-muted",
                  )}
                >
                  แยกจากค่าซ่อมบำรุง
                </th>
                <th
                  colSpan={3}
                  className={cn(
                    hsep,
                    "rounded-tr-lg px-3 py-1.5 font-semibold text-plate-muted",
                  )}
                >
                  ตันและประสิทธิภาพ
                </th>
              </tr>
              <tr className="border-t border-white/15">
                {cols.map((c, i) => (
                  <th
                    key={c.key}
                    className={cn(
                      hth,
                      "bg-white/10",
                      i === 0 && hsep,
                      hhl(c.key),
                    )}
                  >
                    {c.name}
                  </th>
                ))}
                <th className={cn(hth, "bg-white/20 font-semibold")}>รวม</th>
                <th className={cn(hth, hsep, hhl("explosive"))}>
                  วัตถุระเบิด (บาท)
                </th>
                <th className={cn(hth, hhl("fuel"))}>น้ำมัน (บาท)</th>
                <th className={hth}>น้ำมัน (ลิตร)</th>
                <th className={cn(hth, hsep)}>ตัน</th>
                <th className={hth}>บาท/ตัน</th>
                <th className={hth}>เครื่อง</th>
              </tr>
            </thead>
            {groups.map((g) => (
              <tbody key={g.code} className="border-b">
                <tr className="bg-[#F4F7FA] text-[#14695e] dark:bg-muted/50 dark:text-foreground">
                  <th
                    colSpan={cols.length + 8}
                    className="p-0 pt-0.5 text-left text-sm font-bold"
                  >
                    {/* หัวกลุ่มตรึงซ้ายเหมือนคอลัมน์แห่ง เลื่อนตารางแนวนอนแล้วยังอ่านได้ */}
                    <span className="sticky left-0 inline-block px-3 py-1.5 whitespace-nowrap">
                      <span
                        className="mr-2 inline-block size-2.5 rounded-full align-middle"
                        style={{ background: BUSINESS_COLOR[g.code] }}
                        aria-hidden
                      />
                      กลุ่ม{g.name} · {g.sites.length} แห่ง
                    </span>
                  </th>
                </tr>
                {g.sites.flatMap((s) => [
                  <tr key={s.id} className="border-t hover:bg-muted/40">
                    <td className={cn(pin, "px-3 py-2 whitespace-nowrap")}>
                      <button
                        type="button"
                        className="text-left font-medium text-primary hover:underline"
                        onClick={() =>
                          onOpen({
                            type: "card",
                            card: "maintenance",
                            site: s.id,
                          })
                        }
                      >
                        {s.name}
                      </button>
                      {onSelect && (
                        <button
                          type="button"
                          title="กรองทั้งหน้าเฉพาะแห่งนี้"
                          aria-label={`กรองทั้งหน้าเฉพาะ ${s.name}`}
                          className="ml-1.5 align-middle text-muted-foreground hover:text-foreground"
                          onClick={() => onSelect(s.code)}
                        >
                          <Filter className="size-3.5" />
                        </button>
                      )}
                    </td>
                    {cols.map((c, i) => (
                      <td
                        key={c.key}
                        className={cn(td, i === 0 && sep, highlight(c.key))}
                      >
                        <Cell
                          value={s.amounts[c.key]}
                          onClick={() =>
                            onOpen({ type: "card", card: c.key, site: s.id })
                          }
                        />
                      </td>
                    ))}
                    <td className={cn(td, totalCol)}>
                      <Cell
                        value={s.maintenance}
                        onClick={() =>
                          onOpen({
                            type: "card",
                            card: "maintenance",
                            site: s.id,
                          })
                        }
                      />
                    </td>
                    <td className={cn(td, sep, highlight("explosive"))}>
                      <Cell
                        value={s.amounts.explosive}
                        onClick={() =>
                          onOpen({
                            type: "card",
                            card: "explosive",
                            site: s.id,
                          })
                        }
                      />
                    </td>
                    <td className={cn(td, highlight("fuel"))}>
                      <Cell
                        value={s.amounts.fuel}
                        onClick={() =>
                          onOpen({ type: "card", card: "fuel", site: s.id })
                        }
                      />
                    </td>
                    <td className={td}>
                      <Cell
                        value={s.fuel_litres}
                        onClick={() =>
                          onOpen({ type: "card", card: "fuel", site: s.id })
                        }
                      />
                    </td>
                    <td className={cn(td, sep)}>
                      <Cell
                        value={s.tons}
                        text={s.tons ? undefined : "—"}
                        onClick={() => onOpen({ type: "site", site: s.id })}
                      />
                    </td>
                    <td className={td}>
                      <Cell
                        value={s.baht_per_ton ?? 0}
                        text={
                          s.baht_per_ton === null ? "—" : num(s.baht_per_ton, 2)
                        }
                        onClick={() => onOpen({ type: "site", site: s.id })}
                      />
                    </td>
                    <td className={td}>
                      <Cell
                        value={s.machines}
                        digits={0}
                        onClick={() =>
                          onOpen({
                            type: "card",
                            card: "maintenance",
                            site: s.id,
                          })
                        }
                      />
                    </td>
                  </tr>,
                  ...s.sub_sites.map((sub) => (
                    <tr
                      key={`${s.id}-${sub.name}`}
                      className="border-t bg-muted/20 text-muted-foreground"
                    >
                      <td
                        className={cn(pin, "py-2 pr-3 pl-7 whitespace-nowrap")}
                      >
                        └ {sub.name}
                      </td>
                      <td
                        colSpan={cols.length + 1}
                        className={cn(sep, "px-3 py-2 text-left text-xs")}
                      >
                        อะไหล่และน้ำมันใช้เครื่องจักรร่วมกับ{s.name} แยกไม่ได้ (รวมอยู่ในแถว
                        {s.name})
                      </td>
                      <td
                        className={cn(td, sep)}
                        title={`${sub.doc_label}จากใบเบิกชุด ${sub.doc_prefix} (รวมอยู่ในแถว${s.name}แล้ว)`}
                      >
                        {sub.doc_amount ? num(sub.doc_amount, 2) : "—"}
                      </td>
                      <td colSpan={2} />
                      <td className={cn(td, sep)}>
                        <Cell
                          value={sub.tons}
                          text={sub.tons ? undefined : "—"}
                          onClick={() => onOpen({ type: "site", site: s.id })}
                        />
                      </td>
                      <td className={td}>—</td>
                      <td className={td} />
                    </tr>
                  )),
                ])}
                {g.sites.length > 1 && (
                  <GroupSubtotal
                    group={g}
                    cols={cols}
                    cls={{ td, sep, totalCol, pin }}
                  />
                )}
              </tbody>
            ))}
            <tfoot>
              {/* ยอดรวมทุกแห่ง: พื้นสีอ่อน เส้นหนาสีเข้มด้านบน เส้นคู่ด้านล่างแบบงบการเงิน */}
              <tr className="border-t-[3px] border-plate bg-primary/[0.08] text-[15px] font-bold text-plate [&>td]:border-b-[3px] [&>td]:border-double [&>td]:border-b-plate [&>td]:py-3">
                <td className="sticky left-0 z-10 bg-[color-mix(in_oklab,var(--primary)_8%,var(--card))] px-3 py-3">
                  รวมทุกแห่ง
                </td>
                {cols.map((c, i) => (
                  <td
                    key={c.key}
                    className={cn(td, i === 0 && sep, highlight(c.key))}
                  >
                    <Cell
                      value={data.totals.amounts[c.key]}
                      onClick={() => onOpen({ type: "card", card: c.key })}
                    />
                  </td>
                ))}
                <td className={cn(td, "bg-primary/15 text-base")}>
                  <Cell
                    value={data.totals.maintenance}
                    onClick={() =>
                      onOpen({ type: "card", card: "maintenance" })
                    }
                  />
                </td>
                <td className={cn(td, sep, highlight("explosive"))}>
                  <Cell
                    value={data.totals.amounts.explosive}
                    onClick={() => onOpen({ type: "card", card: "explosive" })}
                  />
                </td>
                <td className={cn(td, highlight("fuel"))}>
                  <Cell
                    value={data.totals.amounts.fuel}
                    onClick={() => onOpen({ type: "card", card: "fuel" })}
                  />
                </td>
                <td className={td}>
                  <Cell
                    value={data.totals.fuel_litres}
                    onClick={() => onOpen({ type: "card", card: "fuel" })}
                  />
                </td>
                <td className={cn(td, sep)}>{num(data.totals.tons, 2)}</td>
                <td className={td}>
                  {data.totals.baht_per_ton === null
                    ? "—"
                    : num(data.totals.baht_per_ton, 2)}
                </td>
                <td className={td} />
              </tr>
            </tfoot>
          </table>
        </div>
      </ChartCard>
    </Section>
  );
}

function Trend({ data, kind }: { data: MachineMaintenance; kind: string }) {
  // ทุกประเภท = แสดงหมวดค่าซ่อมบำรุง (น้ำมันเชื้อเพลิงยอดใหญ่จะบังหมวดอื่น เลือกดูแยกได้)
  const shown =
    kind === ALL_KINDS ? MAINTENANCE_KINDS : [kind as IssueKindCode];
  const names = Object.fromEntries(data.kinds.map((k) => [k.code, k.name]));
  const rowTotal = (t: MachineMaintenance["trend"][number]) =>
    shown.reduce((sum, k) => sum + t[k], 0);
  return (
    <Section
      id="mm-trend"
      title="แนวโน้มรายเดือน"
      description="ยอดเบิกรายเดือนตามประเภทค่าใช้จ่าย ตัวเลขบนแท่งคือยอดรวมของเดือนเป็นล้านบาท"
    >
      <ChartCard
        title={
          kind === ALL_KINDS
            ? "ค่าซ่อมบำรุงรายเดือน (ไม่รวมน้ำมัน)"
            : `${names[kind]} รายเดือน`
        }
        unit="ล้านบาท"
        rows={[
          ["เดือน", ...shown.map((k) => names[k])],
          ...data.trend.map((t) => [t.month, ...shown.map((k) => t[k])]),
        ]}
      >
        <Chart
          type="bar"
          height={320}
          series={shown.map((k) => ({
            name: names[k],
            data: data.trend.map((t) => t[k] / 1_000_000),
          }))}
          options={baseOptions({
            chart: { stacked: true },
            colors: shown.map((k) => KIND_COLOR[k]),
            plotOptions: {
              bar: {
                columnWidth: "55%",
                borderRadius: 2,
                // ยอดรวมของเดือนบนหัวแท่ง (แท่งย่อยไม่ใส่ตัวเลข จะรก)
                dataLabels: {
                  total: {
                    enabled: shown.length > 1,
                    formatter: (v?: string) => num(Number(v), 2),
                    style: { fontSize: "11px", fontWeight: 600, color: TEXT },
                  },
                },
              },
            },
            dataLabels: {
              enabled: shown.length === 1,
              formatter: (v: number) => num(v, 2),
              offsetY: -18,
              style: { fontSize: "11px", colors: [TEXT] },
            },
            xaxis: { categories: data.trend.map((t) => monthLabel(t.month)) },
            yaxis: { min: 0, labels: { formatter: (v: number) => num(v, 1) } },
            tooltip: { y: { formatter: (v: number) => `${num(v, 2)} ล้านบาท` } },
          })}
        />
        <details className="group px-2 pb-2">
          <summary className="cursor-pointer px-1 py-1 text-sm text-muted-foreground hover:text-foreground">
            ตัวเลขรายเดือน (บาท)
          </summary>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-sm">
              <thead className="border-b text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">เดือน</th>
                  {shown.map((k) => (
                    <th key={k} className="px-3 py-2 text-right font-medium">
                      <span
                        className="mr-1.5 inline-block size-2 rounded-sm align-middle"
                        style={{ background: KIND_COLOR[k] }}
                        aria-hidden
                      />
                      {names[k]}
                    </th>
                  ))}
                  {shown.length > 1 && (
                    <th className="bg-primary/[0.06] px-3 py-2 text-right font-semibold text-foreground">
                      รวม
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {data.trend.map((t) => (
                  <tr key={t.month} className="border-t hover:bg-muted/40">
                    <td className="px-3 py-1.5">{monthYear(t.month)}</td>
                    {shown.map((k) => (
                      <td
                        key={k}
                        className="px-3 py-1.5 text-right tabular-nums"
                      >
                        {t[k] ? (
                          num(t[k], 2)
                        ) : (
                          <span className="text-muted-foreground/50">–</span>
                        )}
                      </td>
                    ))}
                    {shown.length > 1 && (
                      <td className="bg-primary/[0.06] px-3 py-1.5 text-right font-semibold tabular-nums">
                        {num(rowTotal(t), 2)}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t-2 border-foreground/40 font-semibold [&>td]:border-b-[3px] [&>td]:border-double [&>td]:border-b-foreground/40">
                  <td className="px-3 py-2">รวม</td>
                  {shown.map((k) => (
                    <td key={k} className="px-3 py-2 text-right tabular-nums">
                      {num(
                        data.trend.reduce((sum, t) => sum + t[k], 0),
                        2,
                      )}
                    </td>
                  ))}
                  {shown.length > 1 && (
                    <td className="bg-primary/[0.06] px-3 py-2 text-right tabular-nums">
                      {num(
                        data.trend.reduce((sum, t) => sum + rowTotal(t), 0),
                        2,
                      )}
                    </td>
                  )}
                </tr>
              </tfoot>
            </table>
          </div>
        </details>
      </ChartCard>
    </Section>
  );
}

/** กลุ่มเครื่องจักร: ไม่ผูกรถ = ศูนย์ต้นทุน, รถที่ยังไม่ได้ตั้งแผนก = ไม่ระบุกลุ่ม */
function machineGroup(m: MmMachine) {
  if (m.machine_group) return m.machine_group;
  return m.is_cost_centre ? COST_CENTRE : NO_GROUP;
}

const RANK_GROUPS = [
  {
    key: "crusher",
    title: "โรงโม่",
    color: "#c98500",
    // สีกลุ่มเป็นค่าคงที่ ใส่เป็นคลาสตรง ๆ ให้ Tailwind สร้างได้
    card: "border-t-4 border-t-[#c98500]",
    perTon: "บาท/ตันผลิตของแห่ง",
  },
  {
    key: "other",
    title: "เครื่องจักรอื่น",
    color: "#2a78d6",
    card: "border-t-4 border-t-[#2a78d6]",
    perTon: "บาท/ตันผลิตของแห่ง",
  },
] as const;

/** เครื่องจักรต้นทุนสูง: 2 การ์ด โรงโม่ / เครื่องจักรอื่น สลับเรียงตามบาท (ค่าเริ่มต้น) หรือบาท/ตัน */
function TopMachines({
  data,
  onOpen,
  onViewAll,
}: {
  data: MachineMaintenance;
  onOpen: (m: MmMachine) => void;
  /** เปิดรายการเครื่องและศูนย์ต้นทุนทั้งหมด (ค้นหาได้) */
  onViewAll: () => void;
}) {
  const [by, setBy] = useState<"per_ton" | "amount">("amount");
  const value = (m: MmMachine) =>
    by === "per_ton" ? (m.baht_per_ton ?? 0) : m.maintenance;
  return (
    <Section
      id="mm-top"
      title="เครื่องจักรต้นทุนสูง · โรงโม่ / เครื่องจักรอื่น"
      description="10 อันดับแรกตามค่าซ่อมบำรุง ไม่นับศูนย์ต้นทุน บาท/ตันคือค่าซ่อมของเครื่องหารด้วยตันผลิตของแห่ง กดชื่อเครื่องเพื่อเปิดรายงาน 12 เดือน"
    >
      <div className="flex flex-wrap items-center justify-end gap-2">
        <div className="inline-flex rounded-lg border p-0.5 text-sm">
          {(
            [
              ["amount", "บาท"],
              ["per_ton", "บาท/ตัน"],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={by === k}
              className={cn(
                "rounded-md px-3 py-1",
                by === k && "bg-primary text-primary-foreground",
              )}
              onClick={() => setBy(k)}
            >
              {label}
            </button>
          ))}
        </div>
        <Button size="sm" onClick={onViewAll}>
          ดูทั้งหมด
        </Button>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {RANK_GROUPS.map((g) => {
          const ranking = data.top_machines[g.key];
          const list = ranking[by];
          const max = list.length ? value(list[0]) || 1 : 1;
          return (
            <ChartCard
              key={g.key}
              className={g.card}
              title={g.title}
              description={`10 อันดับแรกจาก ${num(ranking.count, 0)} เครื่อง · ${by === "per_ton" ? g.perTon : "บาท"}`}
              unit={by === "per_ton" ? "บาท/ตัน" : "บาท"}
              empty={list.length === 0}
              rows={[
                [
                  "อันดับ",
                  "เครื่อง",
                  "รหัส",
                  "กลุ่มเครื่องจักร",
                  "แห่ง",
                  "ค่าซ่อมบำรุง (บาท)",
                  "บาท/ตัน",
                  "น้ำมัน (บาท)",
                  "น้ำมัน (ลิตร)",
                ],
                ...list.map((m, i) => [
                  i + 1,
                  m.name,
                  m.code,
                  machineGroup(m),
                  m.site_name,
                  m.maintenance,
                  m.baht_per_ton,
                  m.fuel,
                  m.fuel_litres,
                ]),
              ]}
            >
              {/* ตารางอันดับ: แถวละบรรทัด อันดับ | เครื่อง · แห่ง | แท่ง | ตัวเลข */}
              <div className="px-2 pb-3 text-sm">
                <div
                  className="grid grid-cols-[1.75rem_minmax(0,1fr)_8.5rem] items-center gap-3 rounded-md px-2 py-1.5 text-xs font-semibold @md:grid-cols-[1.75rem_minmax(0,1fr)_6rem_8.5rem]"
                  style={{ background: `${g.color}1f`, color: g.color }}
                  aria-hidden
                >
                  <span>#</span>
                  <span>เครื่องจักร · แห่ง</span>
                  <span className="hidden @md:block" />
                  <span className="text-right">
                    {by === "per_ton" ? "บาท/ตัน" : "บาท"}
                  </span>
                </div>
                <ol>
                  {list.map((m, i) => (
                    <li
                      key={`${m.site_id}-${m.car_id}`}
                      className="grid grid-cols-[1.75rem_minmax(0,1fr)_8.5rem] items-center gap-3 rounded-md px-2 py-2 hover:brightness-95 @md:grid-cols-[1.75rem_minmax(0,1fr)_6rem_8.5rem]"
                      // แถวสลับสีอ่อนของกลุ่ม
                      style={{
                        background: i % 2 ? `${g.color}0d` : undefined,
                      }}
                    >
                      <span
                        className="inline-flex size-6 items-center justify-center rounded-full text-xs font-semibold tabular-nums"
                        style={
                          i < 3
                            ? { background: g.color, color: "#fff" }
                            : { background: `${g.color}1f`, color: g.color }
                        }
                      >
                        {i + 1}
                      </span>
                      <span className="flex min-w-0 items-center gap-1.5">
                        <button
                          type="button"
                          className="truncate text-left font-medium text-primary hover:underline"
                          title={m.name}
                          onClick={() => onOpen(m)}
                        >
                          {m.name}
                        </button>
                        {m.car_id && (
                          <Link
                            to={carHistoryPath(m.car_id, m.site_id)}
                            title="ประวัติซ่อมรายคัน"
                            aria-label={`ประวัติซ่อมรายคัน ${m.name}`}
                            className="shrink-0 text-muted-foreground hover:text-foreground"
                          >
                            <ExternalLink className="size-3.5" />
                          </Link>
                        )}
                        <span className="truncate text-xs text-muted-foreground">
                          {m.site_name}
                          {m.code ? ` · ${m.code}` : ""}
                        </span>
                      </span>
                      <span
                        className="hidden h-2 overflow-hidden rounded-full @md:block"
                        style={{ background: `${g.color}1a` }}
                        aria-hidden
                      >
                        <span
                          className="block h-full rounded-full"
                          style={{
                            width: `${(value(m) / max) * 100}%`,
                            background: g.color,
                            opacity: i < 3 ? 1 : 0.6,
                          }}
                        />
                      </span>
                      <span
                        className="text-right font-semibold tabular-nums"
                        style={i < 3 ? { color: g.color } : undefined}
                        title={
                          by === "per_ton"
                            ? `ค่าซ่อม ${num(m.maintenance, 2)} บาท`
                            : undefined
                        }
                      >
                        {by === "per_ton" ? (
                          m.baht_per_ton === null ? (
                            <span className="text-xs font-normal text-muted-foreground">
                              ยังไม่มียอดผลิต
                            </span>
                          ) : (
                            num(m.baht_per_ton, 2)
                          )
                        ) : (
                          num(m.maintenance, 2)
                        )}
                      </span>
                    </li>
                  ))}
                </ol>
              </div>
            </ChartCard>
          );
        })}
      </div>
    </Section>
  );
}
