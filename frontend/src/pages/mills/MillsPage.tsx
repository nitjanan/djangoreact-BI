import { Factory, Wrench } from "lucide-react";
import { useLocation } from "react-router";

import type { Schemas } from "@/api/client";
import { useMills } from "@/api/hooks";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/layout/RequireAuth";
import { useDashboardParams } from "@/lib/dashboard-params";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  ExportFiltersContext,
  NounContext,
} from "@/pages/dashboard/export-context";
import { Kpi, KpiStrip } from "@/pages/dashboard/Kpi";
import { MonthRangeSelect } from "@/pages/dashboard/MonthRangeSelect";
import { lastMonthOf } from "@/pages/dashboard/period";

import { CrossLink } from "./CrossLink";
import { BE, monthRange, tons } from "./mills-format";
import { MillsContent } from "./MillsSections";

type Mills = Schemas["Mills"];

/** แผนกเครื่องจักรโรงโม่ (BaseCarDepartment.id) */
const MILL_CAR_DEP = 5;

export default function MillsPage() {
  const me = useCurrentUser();
  const params = useDashboardParams(me);
  const query = params.company
    ? {
        company: params.company,
        ...(params.year ? { year: params.year } : {}),
        month_from: params.monthFrom,
        month_to: params.monthTo,
      }
    : null;
  const mills = useMills(query);
  const data = mills.data;
  // แท็บเครื่องจักรโรงโม่ของหน้า Maintenance (บริษัท/ปีเดียวกัน)
  const { search } = useLocation();
  const repairSearch = new URLSearchParams(search);
  repairSearch.set("car_dep", String(MILL_CAR_DEP));

  return (
    <main className="mx-auto grid w-full max-w-[1400px] grid-cols-1 gap-8 p-4 md:p-6">
      {mills.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            โหลดข้อมูลไม่สำเร็จ: {mills.error.message}
          </AlertDescription>
        </Alert>
      )}
      {!data ? (
        !mills.isError && <Skeleton className="h-64 rounded-2xl" />
      ) : (
        <NounContext.Provider value="โรงโม่">
          <ExportFiltersContext.Provider
            value={[
              ["บริษัท", data.company],
              ["ปี", String(data.year + BE)],
              ["เดือน", monthRange(data.month_from, data.month_to) || "ทั้งปี"],
            ]}
          >
            <Header
              data={data}
              wholeYear={params.monthFrom === null && params.monthTo === null}
              onPeriod={params.selectPeriod}
            />
            <MillsContent
              data={data}
              repairLink={
                <CrossLink
                  to={{ pathname: "/", search: repairSearch.toString() }}
                  icon={<Wrench aria-hidden />}
                  title="ดูงานซ่อมของโรงโม่"
                  detail="ค่าซ่อมรายเครื่อง อะไหล่และอะไหล่สึกหรอ ซ่อมตามแผน (PM) ซ่อมซ้ำ และการจับคู่โรงโม่ (webstock)"
                  action="เปิดแท็บเครื่องจักรโรงโม่"
                />
              }
            />
          </ExportFiltersContext.Provider>
        </NounContext.Provider>
      )}
    </main>
  );
}

// ------------------------------------------------------------------ header

function Header({
  data,
  wholeYear,
  onPeriod,
}: {
  data: Mills;
  wholeYear: boolean;
  onPeriod: (year: number, from: number | null, to: number | null) => void;
}) {
  const t = data.totals;
  const range = { from: data.month_from, to: data.month_to };
  // เปลี่ยนปีแล้วคงช่วงเดือนเดิม (ปีใหม่ยังไม่ถึงช่วงนั้น -> ทั้งปี)
  const onYear = (y: number) =>
    wholeYear || range.from > lastMonthOf(y)
      ? onPeriod(y, null, null)
      : onPeriod(y, range.from, range.to);
  return (
    <section className="rounded-2xl bg-hero p-5 text-plate-foreground md:p-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="flex items-center gap-2 text-sm text-plate-muted">
            <Factory className="size-4" aria-hidden />
            ยอดผลิตจาก webweight เทียบค่าซ่อม
          </p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight text-white md:text-4xl">
            โรงโม่ ปี {data.year + BE}
            {monthRange(data.month_from, data.month_to) && (
              <span className="ml-2 text-xl text-plate-muted md:text-2xl">
                {monthRange(data.month_from, data.month_to)}
              </span>
            )}
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div
            className="flex flex-wrap gap-1.5"
            role="group"
            aria-label="เลือกปี"
          >
            {data.years.map((y) => (
              <button
                key={y}
                type="button"
                onClick={() => onYear(y)}
                aria-pressed={y === data.year}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm tabular-nums transition-colors focus-visible:outline-2 focus-visible:outline-signal",
                  y === data.year
                    ? "bg-signal font-medium text-signal-foreground"
                    : "bg-white/10 text-white hover:bg-white/20",
                )}
              >
                {y + BE}
              </button>
            ))}
          </div>
          <MonthRangeSelect
            year={data.year}
            range={range}
            wholeYear={wholeYear}
            onSelect={(from, to) => onPeriod(data.year, from, to)}
          />
        </div>
      </div>
      <KpiStrip onDark className="mt-6">
        <Kpi
          onDark
          headline
          label="บาท/ตัน"
          value={num(t.baht_per_ton, 2)}
          unit="บาท"
          note={`รวมเฉพาะ ${t.scale_ok_mills} โรงโม่ที่ตาชั่งครบ`}
        />
        <Kpi
          onDark
          label="ตันผลิต (ตาชั่ง)"
          value={tons(t.tons)}
          unit="ตัน"
          note={`${t.mills} โรงโม่`}
        />
        <Kpi
          onDark
          label="ค่าซ่อม"
          value={num(t.repair / 1e6, 2)}
          unit="ล้านบาท"
        />
        <Kpi onDark label="เวลาที่เสีย" value={num(t.loss_hours, 0)} unit="ชม." />
        <Kpi
          onDark
          label="ตันที่หายไป (ประมาณ)"
          value={tons(data.losses.total_lost_tons)}
          unit="ตัน"
          note="ชม.ที่เสีย × กำลังการผลิต"
        />
      </KpiStrip>
    </section>
  );
}
