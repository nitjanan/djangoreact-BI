import { toast } from "sonner";

import {
  useCarDepartments,
  useDashboard,
  useMills,
  useSendMonthlyReport,
  useSyncAll,
  useSyncWebweight,
} from "@/api/hooks";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/layout/RequireAuth";
import { useDashboardParams } from "@/lib/dashboard-params";
import { num } from "@/lib/format";

import { CarTable } from "./CarTable";
import {
  CarCostScatterChart,
  RepairBreakdownChart,
  RepairTrendChart,
  UsageByMonthChart,
} from "./Charts";
import { Fold } from "./ViewToggle";
import {
  ExportFiltersContext,
  FuelContext,
  NounContext,
  type Fuel,
} from "./export-context";
import { CompareTabs } from "./CompareTabs";
import { DowntimeTimeline } from "./FleetOps";
import { HeroPanel } from "./HeroPanel";
import { ChartWarningsContext } from "@/lib/chart-warnings";
import { chartAnchorId } from "./chart-anchor";
import { DecisionSummary } from "./DecisionSummary";
import { JobsSummary } from "./Jobs";
import { StatCard, type Change } from "./Kpi";
import { Clock, Droplets, Fuel as FuelIcon, Gauge, Wrench } from "lucide-react";
import { compareLabel, pctChange } from "./period";
import { OpenJobs } from "./OpenJobs";
import { PartsSummary } from "./Parts";
import { Reliability } from "./Reliability";
import { Section } from "./Section";
import { MillFocus } from "./MillFocus";
import { MillStats } from "./MillStats";
import { UnmatchedTable } from "./UnmatchedTable";
import { ModelBenchmark } from "./ModelComparison";
import { Watchlist } from "./Watchlist";

export default function DashboardPage() {
  const me = useCurrentUser();
  const params = useDashboardParams(me);
  const departments = useCarDepartments();
  const dashboard = useDashboard(params.query);
  const sync = useSyncAll();
  const syncWeight = useSyncWebweight();
  const sendReport = useSendMonthlyReport();

  const data = dashboard.data;
  const company = me.companies.find((c) => c.code === params.company);
  const department = departments.data?.find((d) => d.id === params.carDep);
  const carType = data?.car_types.find((t) => t.id === data.filters.car_type);
  const brand = data?.brands.find((b) => b.key === data.filters.brand);
  const model = data?.models.find((m) => m.key === data.filters.model);
  const selectedCar = data?.selected_car ?? null;
  // แท็บ "อื่นๆ" (car_dep = 0): รถที่ไม่มีแผนก + รายการที่จับคู่กับรถไม่ได้
  const isOther = params.carDep === 0;
  // แท็บเครื่องจักรโรงโม่: แสดงยอดผลิตจาก webweight เทียบค่าซ่อม (ส่วนเดียวกับหน้า /mills)
  const isMill = department?.name === "เครื่องจักรโรงโม่";
  // ยังไม่เลือกรายคัน: เฉพาะงานซ่อม การผลิตอยู่ที่หน้าโรงโม่ (MillFocus)
  const millFocus = isMill && !selectedCar && Boolean(data);
  const mills = useMills(
    millFocus && params.company && data
      ? {
          company: params.company,
          year: data.filters.year,
          // ช่วงเดือนเดียวกับส่วนงานซ่อมอื่นในแท็บ
          month_from: data.filters.month_from,
          month_to: data.filters.month_to,
        }
      : null,
  );
  // คำเรียกรถ = ชื่อแผนกที่เลือก (backend ส่งมา แท็บอื่นๆ = รถ/เครื่องจักร)
  const noun = data?.filters.unit_noun ?? "รถ";
  // อัตราการใช้น้ำมันของแผนกนี้ (รถบรรทุก = ลิตร/กม.)
  const fuel: Fuel = data
    ? { field: data.filters.fuel_field, unit: data.filters.fuel_unit }
    : { field: "fuel_rate", unit: "ลิตร/ชม." };

  const exportFilters: [string, string][] = [
    ["บริษัท", company?.name ?? params.company ?? ""],
    ["แผนก", department?.name ?? ""],
    [`ประเภท${noun}`, carType?.name ?? `ทุกประเภท${noun}`],
    ["ยี่ห้อ", brand?.label ?? "ทุกยี่ห้อ"],
    ["รุ่น", model?.label ?? "ทุกรุ่น"],
    [noun, selectedCar ? selectedCar.code || selectedCar.name || "" : "ทุกคัน"],
  ];

  const runSync = () =>
    toast.promise(sync.mutateAsync(), {
      loading: "กำลังดึงข้อมูลจาก webstock…",
      success: (res) => {
        // ขั้นที่ได้ false = ดึงไม่ได้หรือไม่มีข้อมูล ขั้นอื่นยังอัปเดตตามปกติ
        const summary =
          (res.result as { summary?: Record<string, boolean> }).summary ?? {};
        const missing = Object.entries(summary)
          .filter(([, ok]) => !ok)
          .map(([step]) => SYNC_STEP_NAMES[step] ?? step);
        return missing.length
          ? `อัปเดตข้อมูลแล้ว ยกเว้น${missing.join(", ")} (webstock ไม่ส่งข้อมูลมา)`
          : "อัปเดตข้อมูลแล้ว";
      },
      error: (err: Error) => `อัปเดตข้อมูลไม่สำเร็จ: ${err.message}`,
    });
  // webweight ดึงทีละช่วง 180 วัน: ช่วงที่ได้ false = ดึงไม่ได้ ช่วงอื่นอัปเดตตามปกติ
  const runSyncWeight = () =>
    toast.promise(syncWeight.mutateAsync(), {
      loading: "กำลังดึงข้อมูลผลิตจาก webweight ตั้งแต่ 1 ม.ค. 2026…",
      success: (res) => {
        const chunks = Object.entries(
          res.result as Record<string, number | false>,
        );
        const failed = chunks
          .filter(([, rows]) => rows === false)
          .map(([range]) => range);
        const rows = chunks.reduce((sum, [, n]) => sum + (n || 0), 0);
        return failed.length
          ? `อัปเดตข้อมูลผลิตแล้ว ${num(rows, 0)} วัน-line ยกเว้นช่วง ${failed.join(", ")} (webweight ไม่ส่งข้อมูลมา)`
          : `อัปเดตข้อมูลผลิตแล้ว ${num(rows, 0)} วัน-line`;
      },
      error: (err: Error) => `อัปเดต webweight ไม่สำเร็จ: ${err.message}`,
    });

  // ส่งรายงานเดือนนี้ (วันที่ 1 ถึงวันนี้) ให้ผู้รับรายเดือนใน Admin > ผู้รับรายงานทางอีเมล
  const runSendReport = () => {
    if (
      !window.confirm(
        "ส่งรายงานสรุปของเดือนนี้ (ตั้งแต่วันที่ 1 ถึงวันนี้) เป็น PDF ทางอีเมล ให้ผู้รับรายเดือนใน Admin ที่ยังไม่ได้รับจากปุ่มนี้ในเดือนนี้ ตอนนี้เลยหรือไม่?\n\n(คนที่ได้รับแล้วในเดือนนี้จะไม่ได้ซ้ำ)",
      )
    )
      return;
    // server ส่งเบื้องหลังแล้วตอบทันที (ผู้รับหลายสิบคนใช้เวลาหลายนาที) ผลการส่งไปทางอีเมลของผู้กด
    toast.promise(sendReport.mutateAsync(), {
      loading: "กำลังเริ่มส่งรายงาน…",
      success: (res) => {
        if (!res.recipients)
          return {
            message: res.period,
            description: res.already_sent
              ? `ผู้รับรายเดือนทั้ง ${res.already_sent} คนได้รับรายงานเดือนนี้แล้ว ไม่ได้ส่งซ้ำ · เพิ่มผู้รับใหม่ได้ที่ Admin > ผู้รับรายงานทางอีเมล`
              : "ยังไม่มีผู้รับรายเดือน เพิ่มได้ที่ Admin > ผู้รับรายงานทางอีเมล",
          };
        const result = res.notify_email
          ? `สรุปผลการส่งจะส่งไปที่ ${res.notify_email}`
          : "บัญชีนี้ไม่มีอีเมล ดูผลการส่งใน log ของ server";
        const skipped = res.already_sent
          ? ` (ข้าม ${res.already_sent} คนที่ได้รับแล้วในเดือนนี้)`
          : "";
        return {
          message: res.period,
          description: `กำลังส่งให้ ${res.recipients} คนเบื้องหลัง${skipped} อาจใช้เวลาหลายนาที · ${result}`,
        };
      },
      error: (err: Error) => `ส่งรายงานไม่สำเร็จ: ${err.message}`,
    });
  };

  if (!params.query) {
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

  const totals = data?.car_table.totals;
  // ไม่มีชั่วโมงทำงานใน webstock (เช่น เครื่องจักรโรงโม่ไม่ได้ลงบันทึกการใช้รถ)
  // ค่าที่หารด้วยชั่วโมงจึงเป็น 0 -> แสดง 0 ตามเดิมแต่บอกเหตุผลไว้ใต้ตัวเลข
  const noHoursNote =
    totals && totals.work_total === 0
      ? `ไม่มีชั่วโมงทำงานในบันทึกการใช้${noun}`
      : undefined;
  const fuelNote =
    fuel.field === "liter_per_km"
      ? totals && totals.km_total === 0
        ? "ไม่มีเลขไมล์ในบันทึกการเติมน้ำมัน"
        : undefined
      : noHoursNote;
  // เทียบกับช่วงเดียวกันของปีก่อน (ไม่มีข้อมูลปีก่อน -> แสดงว่าไม่มีให้เทียบ)
  // ไม่มีข้อมูลปีก่อน: ไม่แสดงการเทียบในแต่ละช่อง บอกครั้งเดียวใต้แถบตัวเลข
  type CompareKey =
    | "repair_cost_per_hr"
    | "percent_ma"
    | "work_total"
    | "oil_total"
    | "fuel_rate"
    | "liter_per_km";
  const compareTotals = data?.compare.has_data
    ? (data.compare.totals ?? null)
    : null;
  // ปีก่อนมีแถวแต่ค่าเป็น 0 ทุกช่อง (เทียบไม่ได้สักช่อง) -> ถือว่าไม่มีให้เทียบ
  const prev =
    totals &&
    compareTotals &&
    (
      [
        "repair_cost_per_hr",
        "percent_ma",
        "work_total",
        "oil_total",
        fuel.field,
      ] as CompareKey[]
    ).some((k) => pctChange(totals[k], compareTotals[k]) !== null)
      ? compareTotals
      : null;
  // เส้นเฉลี่ยปีก่อนบนกราฟรายเดือน
  const prevAvg = (key: "repair" | "oil" | "work") =>
    data
      ? { year: data.compare.year, value: data.compare.monthly_avg[key] }
      : undefined;
  const change = (
    key: CompareKey,
    better: Change["better"],
  ): Change | undefined => {
    if (!data || !totals || !prev) return undefined;
    const pct = pctChange(totals[key], prev[key]);
    // เทียบไม่ได้เฉพาะช่องนี้: ไม่ต้องแสดงอะไร ไม่ให้ข้อความซ้ำทุกช่อง
    return pct === null
      ? undefined
      : { pct, better, against: compareLabel(data.compare) };
  };

  // น้ำมันรวม: แท็บ "อื่นๆ" รวมน้ำมันที่จับคู่กับรถไม่ได้ด้วย (ให้ตรงกับกราฟน้ำมันรายเดือน)
  // เทียบกับ compare.oil_total ที่รวมส่วนนี้ของปีก่อนไว้แล้ว (แท็บอื่น = น้ำมันของรถเท่านั้น)
  const oilTotal = data && totals ? totals.oil_total + data.unmatched.oil_total : 0;
  const oilChange: Change | undefined = (() => {
    if (!data || !prev) return undefined;
    const pct = pctChange(oilTotal, data.compare.oil_total);
    return pct === null
      ? undefined
      : { pct, better: null, against: compareLabel(data.compare) };
  })();

  return (
    <ChartWarningsContext.Provider value={data?.chart_warnings ?? {}}>
    <NounContext.Provider value={noun}>
      <FuelContext.Provider value={fuel}>
        <ExportFiltersContext.Provider value={exportFilters}>
          <main className="mx-auto grid w-full max-w-[1600px] grid-cols-1 gap-8 p-4 md:p-6">
            <div className="grid grid-cols-1 gap-3">
              <HeroPanel
                companyName={
                  company?.affiliated_name_sh ??
                  company?.name ??
                  params.company ??
                  ""
                }
                data={data}
                departments={departments.data}
                params={params}
                canSync={Boolean(me.user.is_superuser)}
                syncing={sync.isPending}
                onSync={runSync}
                syncingWeight={syncWeight.isPending}
                onSyncWeight={runSyncWeight}
                sendingReport={sendReport.isPending}
                onSendReport={runSendReport}
              />

              {/* ตัวเลขสรุปของทุกคันในตัวกรอง: ตัวหลัก 1 + ตัวรอง 4 (งานซ่อม — โรงโม่มีตัวเลขการผลิตแยกในส่วนการผลิต) */}
              {totals ? (
                <section className="grid gap-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                    <h2 className="font-heading text-lg font-semibold">
                      ภาพรวม{selectedCar ? `${noun}คันนี้` : `${noun}ทั้งหมด`}
                      {!selectedCar && (
                        <span className="ml-2 text-sm font-normal text-muted-foreground">
                          {num(data.car_table.rows.length, 0)} คันในตัวกรองนี้
                        </span>
                      )}
                    </h2>
                    {data && !prev && (
                      <span className="text-xs text-muted-foreground">
                        ไม่มีข้อมูล {compareLabel(data.compare)} ให้เทียบ
                      </span>
                    )}
                  </div>
                  {millFocus && data ? (
                    <MillStats
                      data={data}
                      mills={mills.data}
                      maChange={change("percent_ma", "up")}
                    />
                  ) : (
                    <div className="grid grid-cols-2 gap-3 xl:grid-cols-[minmax(0,1.6fr)_repeat(4,minmax(0,1fr))] [&>:first-child]:col-span-2 xl:[&>:first-child]:col-span-1">
                      <StatCard
                        headline
                        icon={Wrench}
                        tone="var(--signal)"
                        label="ต้นทุนซ่อมต่อชั่วโมง"
                        change={change("repair_cost_per_hr", "down")}
                        value={num(totals.repair_cost_per_hr, 2)}
                        unit="บาท/ชม."
                        note={
                          noHoursNote ?? (
                            <>
                              ค่าซ่อม{" "}
                              <b className="font-medium text-foreground tabular-nums">
                                {num(
                                  totals.hours_only
                                    ? totals.rated_repair_total
                                    : totals.repair_total,
                                  0,
                                )}
                              </b>{" "}
                              บาท ÷ ทำงาน{" "}
                              <b className="font-medium text-foreground tabular-nums">
                                {num(totals.work_total, 0)}
                              </b>{" "}
                              ชม.
                              {totals.hours_only &&
                                totals.rated_cars <
                                  data.car_table.rows.length && (
                                  <>
                                    {" "}
                                    · เฉพาะ {num(totals.rated_cars, 0)} จาก{" "}
                                    {num(data.car_table.rows.length, 0)}{" "}
                                    {millFocus
                                      ? "คันที่มีชั่วโมงเดินเครื่องจาก webweight (คันอื่นยังไม่ได้จับคู่โรงโม่)"
                                      : "คันที่มีชั่วโมงทำงาน"}
                                  </>
                                )}
                            </>
                          )
                        }
                      />
                      <div className="contents">
                        <StatCard
                          icon={Gauge}
                          tone="var(--chart-1)"
                          label="%MA เฉลี่ย"
                          change={change("percent_ma", "up")}
                          value={num(totals.percent_ma, 1)}
                          unit="%"
                          meter={totals.percent_ma}
                          note={noHoursNote}
                        />
                        <StatCard
                          icon={Clock}
                          tone="var(--chart-3)"
                          label="การทำงานรวม"
                          change={change("work_total", "up")}
                          value={num(totals.work_total, 0)}
                          unit="ชม."
                          note={noHoursNote}
                        />
                        <StatCard
                          icon={FuelIcon}
                          tone="var(--chart-4)"
                          label="น้ำมันดีเซลรวม"
                          change={oilChange}
                          value={num(oilTotal, 0)}
                          unit="ลิตร"
                          note={
                            data.unmatched.oil_total > 0
                              ? `รวมที่จับคู่รถไม่ได้ ${num(data.unmatched.oil_total, 0)} ลิตร`
                              : undefined
                          }
                        />
                        <StatCard
                          icon={Droplets}
                          tone="var(--chart-5)"
                          label="อัตราการใช้เชื้อเพลิง"
                          change={change(fuel.field, "down")}
                          value={num(totals[fuel.field], 2)}
                          unit={fuel.unit}
                          note={fuelNote}
                        />
                      </div>
                    </div>
                  )}
                </section>
              ) : (
                <Skeleton className="h-56 rounded-xl" />
              )}
            </div>

            {dashboard.isError && (
              <Alert variant="destructive">
                <AlertDescription>
                  โหลดข้อมูลไม่สำเร็จ: {dashboard.error.message}
                </AlertDescription>
              </Alert>
            )}

            {!data ? (
              <DashboardSkeleton />
            ) : (
              <div
                className="grid grid-cols-1 gap-10 transition-opacity data-[stale=true]:opacity-60"
                data-stale={dashboard.isPlaceholderData}
                aria-busy={dashboard.isFetching}
              >
                {millFocus ? (
                  <MillFocus data={data} mills={mills.data} params={params} />
                ) : (
                  <>
                    {/* 0) ตารางรถทั้งหมด: ไว้ค้นหา/เลือกคัน (แสดง 7 แถว เลื่อนดูที่เหลือ) */}
                    <Section
                      title={`รายการ${noun}`}
                      description={
                        isOther
                          ? "รถ/เครื่องจักรที่ยังไม่ได้ตั้งแผนกใน webstock เลือกแถวเพื่อดูกราฟเฉพาะคันนั้น"
                          : "เลือกแถวเพื่อดูกราฟทั้งหมดเฉพาะคันนั้น"
                      }
                    >
                      <CarTable
                        table={data.car_table}
                        selected={selectedCar}
                        onSelect={(row) =>
                          params.selectCar(row.car_id, row.branch_company_id)
                        }
                        carTypes={data.car_types}
                        carType={params.carType}
                        onSelectCarType={params.selectCarType}
                        brands={data.brands}
                        brand={data.filters.brand}
                        onSelectBrand={params.selectBrand}
                        models={data.models}
                        model={data.filters.model}
                        onSelectModel={params.selectModel}
                      />
                    </Section>

                    {/* 1) ภาพรวมสั้น ๆ: ตัวเลขสรุป เดือนที่พุ่ง แนวโน้ม คุณภาพข้อมูล */}
                    <Section
                      title="สรุปและข้อสังเกต"
                      description={
                        selectedCar
                          ? `เทียบ${noun}คันนี้กับ${noun}คันอื่นในตัวกรองเดียวกัน`
                          : `คำนวณอัตโนมัติจากข้อมูลในตัวกรองนี้ · รายชื่อ${noun}ที่ผิดปกติอยู่ใน "${noun}ที่ต้องจับตา" ด้านล่าง`
                      }
                    >
                      <DecisionSummary
                        data={data.insights}
                        onSelectCar={params.selectCar}
                      />
                    </Section>

                    {data.unmatched.rows.length > 0 && (
                      <UnmatchedTable data={data.unmatched} />
                    )}

                    {/* 2) ต้องจัดการ: คันไหนก่อน และงานที่ค้าง */}
                    {!selectedCar && (
                      <Section
                        title={`${noun}ที่ต้องจับตา`}
                        description={`${noun}ที่ติดเกณฑ์อย่างน้อย 1 เรื่อง เทียบกับ${noun}ส่วนใหญ่ในตัวกรองเดียวกัน (น้ำมันพุ่งเทียบกับเดือนปกติของคันนั้นเอง) · กดเพื่อดูคันนั้น`}
                      >
                        <Watchlist
                          data={data.watchlist}
                          onSelectCar={params.selectCar}
                        />
                      </Section>
                    )}

                    {/* 3) เงินไปไหน */}
                    <Section
                      title="ค่าใช้จ่ายซ่อมบำรุง"
                      description={`ค่าซ่อมราย${noun}เรียงได้ในตาราง "รายการ${noun}" ด้านบน`}
                    >
                      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                        <div
                          id={chartAnchorId("repair_by_month")}
                          className="grid scroll-mt-20 rounded-xl"
                        >
                          <RepairTrendChart
                            chart={data.charts.repair_by_month}
                            repairVsWork={data.charts.repair_vs_work}
                            forecast={data.forecast}
                            prev={prevAvg("repair")}
                          />
                        </div>
                        <RepairBreakdownChart
                          byType={data.charts.repair_by_type}
                          byCarType={data.charts.repair_by_car_type}
                        />
                      </div>
                    </Section>

                    <Section
                      title="อะไหล่ที่ใช้ในการซ่อม"
                      description={
                        selectedCar
                          ? `อะไหล่ที่จ่ายให้ใบแจ้งซ่อมของ${noun}คันนี้ในช่วงที่เลือก`
                          : "จากใบจ่ายสินค้าภายใน-อะไหล่ ที่อ้างอิงเลขที่ใบแจ้งซ่อม"
                      }
                    >
                      <PartsSummary
                        data={data.parts}
                        prices={data.part_prices}
                      />
                    </Section>

                    {/* 4) การเสียและเวลาซ่อม */}
                    <Section
                      title="การเสียและเวลาซ่อม"
                      description="นับจากใบแจ้งซ่อมประเภทซ่อม · PM = ใบแจ้งซ่อมประเภททำ PM · Downtime = เวลาตั้งแต่แจ้งซ่อมจนปิดงาน"
                    >
                      <div
                        id={chartAnchorId("reliability")}
                        className="grid scroll-mt-20 rounded-xl"
                      >
                        <Reliability data={data.reliability} />
                      </div>
                      <Fold
                        title={`ดูไทม์ไลน์${noun}หยุดซ่อม`}
                        hint={`ช่วงวันที่แต่ละ${noun}จอดซ่อม · ${noun}ที่จอดอยู่ตอนนี้ดูได้ใน "ใบแจ้งซ่อมที่ยังไม่ปิดงาน" ด้านล่าง`}
                      >
                        <DowntimeTimeline
                          data={data.downtime}
                          onSelectCar={params.selectCar}
                        />
                      </Fold>
                      <Fold
                        title="ใบแจ้งซ่อมที่ยังไม่ปิดงาน"
                        hint="สถานะ ณ ตอนนี้ ไม่ขึ้นกับปีที่เลือก · นับใบที่หัวหน้าช่างยังไม่ปิดงานใน webstock"
                      >
                        <OpenJobs
                          data={data.open_jobs}
                          onSelectCar={params.selectCar}
                        />
                      </Fold>
                    </Section>

                    <Section
                      title="น้ำมันและชั่วโมงทำงาน"
                      description="ยอดรวมอยู่ในตัวเลขสรุปด้านบน · กราฟนี้ดูแนวโน้มรายเดือน"
                    >
                      <UsageByMonthChart
                        oil={data.charts.oil_by_month}
                        work={data.charts.work_by_month}
                        forecast={data.forecast}
                        prevOil={prevAvg("oil")}
                        prevWork={prevAvg("work")}
                      />
                    </Section>

                    {selectedCar && (
                      <Section
                        title="เทียบกับรุ่นเดียวกัน"
                        description={`${noun}คันนี้เทียบกับคันอื่นยี่ห้อ/รุ่นเดียวกัน และคันอื่นในชนิดเดียวกัน (ไม่รวมคันนี้) ในตัวกรองนี้`}
                      >
                        <ModelBenchmark data={data.model_benchmark} />
                      </Section>
                    )}

                    {!selectedCar && (
                      <Section
                        title={
                          data.branch_compare.length > 1
                            ? "เทียบยี่ห้อ/รุ่น และบริษัท/สาขา"
                            : "เทียบยี่ห้อ/รุ่น และอายุ"
                        }
                        description={
                          data.branch_compare.length > 1
                            ? "กดปุ่มด้านล่างเพื่อสลับระหว่างเทียบยี่ห้อ/รุ่น กับเทียบบริษัท"
                            : `ภายในชนิด${noun}เดียวกัน · ต้นทุนซ่อม/ชม. = ค่าซ่อมรวม ÷ ชั่วโมงรวมของรุ่น นับเฉพาะคันที่มีชั่วโมงทำงาน · อายุ ณ ปีที่เลือก`
                        }
                      >
                        <CompareTabs
                          models={data.model_comparison}
                          branches={data.branch_compare}
                          onSelectBranch={(id) => {
                            const c = me.companies.find((x) => x.id === id);
                            if (c) params.selectCompany(c.code);
                          }}
                        />
                      </Section>
                    )}

                    {/* ส่วนรอง: พับไว้ กดเปิดเมื่ออยากดู */}
                    <Section title="รายละเอียดเพิ่มเติม">
                      <Fold
                        title="ชั่วโมงทำงานเทียบต้นทุนซ่อมต่อชั่วโมง"
                        hint={`แต่ละจุด = ${noun} 1 คัน · ต้นทุนซ่อม/ชม. = ค่าซ่อม ÷ ชั่วโมงทำงาน · กดที่จุดเพื่อเลือก${noun}`}
                      >
                        <CarCostScatterChart
                          rows={data.car_table.rows}
                          selected={selectedCar}
                          onSelect={(row) =>
                            params.selectCar(row.car_id, row.branch_company_id)
                          }
                        />
                      </Fold>
                      <Fold
                        title="งานที่ทำ แยกตามแผนกค่าใช้จ่าย"
                        hint={`จากบันทึกการใช้${noun}ใน webstock · ชั่วโมง = เวลาเริ่ม-จบของแต่ละงาน${
                          selectedCar ? ` · เฉพาะ${noun}คันนี้` : ""
                        }`}
                      >
                        <JobsSummary data={data.jobs} />
                      </Fold>
                    </Section>
                  </>
                )}
              </div>
            )}
          </main>
        </ExportFiltersContext.Provider>
      </FuelContext.Provider>
    </NounContext.Provider>
    </ChartWarningsContext.Provider>
  );
}

const SYNC_STEP_NAMES: Record<string, string> = {
  car_dep: "ข้อมูลแผนก",
  repair: "ค่าซ่อม",
  oil: "น้ำมัน",
  work: "ชั่วโมงทำงาน",
  maintenance: "ใบแจ้งซ่อม",
  unmatched: "รายการที่ยังจับคู่ทะเบียนรถ/เครื่องจักร/หน่วยงานไม่ได้",
  po_spend: "ยอด PO (Mine PO Spend)",
};

function DashboardSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-4" aria-label="กำลังโหลด">
      <Skeleton className="h-80 rounded-xl" />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Skeleton className="h-72 rounded-xl" />
        <Skeleton className="h-72 rounded-xl" />
      </div>
    </div>
  );
}
