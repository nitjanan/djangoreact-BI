import { Factory } from "lucide-react";
import { useState } from "react";
import { useLocation } from "react-router";

import type { Dashboard, Schemas } from "@/api/client";
import type { useDashboardParams } from "@/lib/dashboard-params";
import { cn } from "@/lib/utils";
import { CrossLink } from "@/pages/mills/CrossLink";
import { MillRoster } from "@/pages/mills/MillRoster";
import { Quality } from "@/pages/mills/MillsDetail";
import { PmLag, WearCycles } from "@/pages/mills/MillsMaintenance";
import {
  RepeatRepairs,
  TicketTypes,
  WearParts,
} from "@/pages/mills/MillsInsights";

import { CarTable } from "./CarTable";
import { RepairBreakdownChart, RepairByMonthChart } from "./Charts";
import { DowntimeTimeline } from "./FleetOps";
import { chartAnchorId } from "./chart-anchor";
import { DecisionSummary } from "./DecisionSummary";
import { OpenJobs } from "./OpenJobs";
import { PartsSummary } from "./Parts";
import { Reliability } from "./Reliability";
import { BareSections, FoldedSections, Section } from "./Section";
import { UnmatchedTable } from "./UnmatchedTable";
import { Fold } from "./ViewToggle";
import { Watchlist } from "./Watchlist";

type Params = ReturnType<typeof useDashboardParams>;
type Mills = Schemas["Mills"];

/**
 * แท็บเครื่องจักรโรงโม่ (ยังไม่เลือกรายคัน) = เรื่องงานซ่อม (webstock) ตั้งต้นจากรายชื่อโรงโม่ของ webweight —
 * โรงโม่กับรถที่จับคู่, รายการเครื่อง, สรุปและข้อสังเกต, ต้องจัดการอะไร, เงินไปไหน, อะไหล่ (รวมอะไหล่สึกหรอ),
 * การเสียและเวลาหยุดซ่อม, PM เทียบซ่อมเพราะเสีย, ซ่อมซ้ำเรื่องเดิม, การจับคู่โรงโม่ (พับไว้ท้ายหน้า)
 * เรื่องการผลิต (ตัน OEE เป้า เวลาเสีย คอขวด) อยู่ที่หน้าโรงโม่ (/mills) หน้านี้มีแค่ลิงก์ไป
 *
 * ไม่แสดงส่วนที่ไม่เหมาะกับโรงโม่: น้ำมัน/ชั่วโมง (โรงโม่ใช้ไฟฟ้า),
 * เทียบยี่ห้อ/รุ่น (ประกอบเอง ไม่มีรุ่น), งานแยกแผนกค่าใช้จ่าย (ไม่มีบันทึกการใช้รถ),
 * เทียบบริษัท
 */
export function MillFocus({
  data,
  mills,
  params,
}: {
  data: Dashboard;
  mills: Mills | undefined;
  params: Params;
}) {
  // คงบริษัท/ปีที่เลือกไว้เมื่อเปิดหน้าโรงโม่
  const { search } = useLocation();
  const roster = mills && mills.mills.length > 0 ? mills : null;
  const [listView, setList] = useState<"mills" | "cars">("mills");
  const list = roster ? listView : "cars";
  // อะไหล่: สึกหรอต่อตัน / ใช้ในการซ่อม / ใช้ได้กี่ตัน (แสดงเฉพาะแท็บที่มีข้อมูล)
  const partViews: PartTab[] = [
    ...(mills && mills.wear_parts.total > 0
      ? [
          {
            key: "perTon" as const,
            label: "สึกหรอต่อตัน",
            hint: "ค่าอะไหล่สึกหรอ บาท/ตัน แต่ละโรง",
          },
        ]
      : []),
    {
      key: "used",
      label: "อะไหล่ที่ใช้ในการซ่อม",
      hint: "ใช้มากที่สุด และราคาที่เปลี่ยนไป",
    },
    ...(mills && mills.wear_intervals.sites.some((x) => x.groups.length > 0)
      ? [
          {
            key: "cycles" as const,
            label: "ใช้ได้กี่ตัน",
            hint: "รอบเปลี่ยนอะไหล่ เตรียมของล่วงหน้า",
          },
        ]
      : []),
  ];
  const [partView, setPartView] = useState<PartTab["key"]>("perTon");
  const part = partViews.some((v) => v.key === partView)
    ? partView
    : partViews[0].key;
  return (
    <>
      {/* รายชื่อโรงโม่ (webweight) กับรายการเครื่อง (webstock) อยู่ส่วนเดียวกัน สลับดูได้ */}
      <Section
        title="โรงโม่และเครื่องจักร"
        description={
          list === "mills"
            ? "ทุกโรงที่มีข้อมูลผลิตในช่วงที่เลือก (webweight) · ค่าซ่อมมาจากรถที่จับคู่ไว้ · กดแถวเพื่อดูข้อมูลทั้งหน้าของโรงนั้น"
            : "เครื่องจักรในแผนกโรงโม่ของ webstock · เลือกแถวเพื่อดูกราฟทั้งหมดเฉพาะเครื่องนั้น"
        }
      >
        {roster && (
          <StrongTabs
            label="ดูรายการแบบ"
            tabs={[
              { key: "mills", label: `รายโรงโม่ (${roster.mills.length} โรง)` },
              {
                key: "cars",
                label: `รายเครื่อง (${data.car_table.rows.length} เครื่อง)`,
              },
            ]}
            value={list}
            onChange={setList}
          />
        )}
        {list === "mills" && roster ? (
          <MillRoster data={roster} onSelectCar={params.selectCar} />
        ) : (
          <CarTable
            table={data.car_table}
            selected={null}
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
        )}
      </Section>

      {/* การผลิต (webweight) อยู่ที่หน้าโรงโม่ ไม่ซ้ำในหน้านี้ */}
      <CrossLink
        to={{ pathname: "/mills", search }}
        icon={<Factory aria-hidden />}
        title="ดูการผลิตของโรงโม่"
        detail="ตันผลิต OEE และเป้า เวลาเสียและตันที่หายไป เครื่องคอขวด ความสดของข้อมูล (webweight)"
        action="เปิดหน้าโรงโม่"
      />

      <Section
        title="สรุปและข้อสังเกต"
        description="งานซ่อมของเครื่องจักรโรงโม่ คำนวณอัตโนมัติจากข้อมูลในตัวกรองนี้ · รายชื่อเครื่องที่ต้องจัดการอยู่ในหัวข้อถัดไป"
      >
        <DecisionSummary data={data.insights} onSelectCar={params.selectCar} />
      </Section>

      <Section
        title="ต้องจัดการตอนนี้"
        description="เครื่องที่ติดเกณฑ์ตั้งแต่ 2 เรื่องขึ้นไป · กดเพื่อดูเครื่องนั้น · ใบแจ้งซ่อมที่ยังไม่ปิดอยู่ใต้ไทม์ไลน์หยุดซ่อม"
      >
        <Watchlist
          data={data.watchlist}
          onSelectCar={params.selectCar}
          minReasons={2}
        />
      </Section>

      <Section title="ค่าซ่อมไปที่ไหน" description="ทุกเครื่องในแผนก ตามช่วงเดือนที่เลือก">
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <div
            id={chartAnchorId("repair_by_month")}
            className="grid scroll-mt-20 rounded-xl"
          >
            <RepairByMonthChart
              chart={data.charts.repair_by_month}
              forecast={data.forecast}
              prev={{
                year: data.compare.year,
                value: data.compare.monthly_avg.repair,
              }}
              plainTitle
            />
          </div>
          <RepairBreakdownChart
            byType={data.charts.repair_by_type}
            byCarType={data.charts.repair_by_car_type}
            plainTitle
          />
        </div>
      </Section>

      <Section
        title="อะไหล่"
        description={
          part === "used"
            ? "จากใบจ่ายสินค้าภายใน-อะไหล่ ที่อ้างอิงเลขที่ใบแจ้งซ่อม"
            : undefined
        }
      >
        {partViews.length > 1 && (
          <StrongTabs
            label="ประเภทข้อมูลอะไหล่"
            tabs={partViews}
            value={part}
            onChange={setPartView}
          />
        )}
        {part === "used" && (
          <PartsSummary data={data.parts} prices={data.part_prices} />
        )}
        {mills && (
          <BareSections>
            {part === "perTon" && <WearParts data={mills} />}
            {part === "cycles" && <WearCycles data={mills} />}
          </BareSections>
        )}
      </Section>

      <Section
        title="การเสียและเวลาหยุดซ่อม"
        description="จากใบแจ้งซ่อมของ webstock"
      >
        <div
          id={chartAnchorId("reliability")}
          className="grid scroll-mt-20 rounded-xl"
        >
          <Reliability data={data.reliability} />
        </div>
        <Fold
          title="ดูไทม์ไลน์เครื่องจักรโรงโม่หยุดซ่อม"
          hint='ช่วงวันที่แต่ละเครื่องจอดซ่อม · เครื่องที่จอดอยู่ตอนนี้ดูได้ใน "ใบแจ้งซ่อมที่ยังไม่ปิดงาน" ด้านล่าง'
        >
          <DowntimeTimeline
            data={data.downtime}
            onSelectCar={params.selectCar}
          />
        </Fold>
        <Fold
          title={`ใบแจ้งซ่อมที่ยังไม่ปิดงาน (${data.open_jobs.total} ใบ)`}
          hint="สถานะ ณ ตอนนี้ ไม่ขึ้นกับช่วงที่เลือก · อายุงานค้าง ค้างอยู่ขั้นไหน และใบที่ค้างนานที่สุด"
        >
          <OpenJobs data={data.open_jobs} onSelectCar={params.selectCar} />
        </Fold>
        {mills && (
          <FoldedSections>
            <RepeatRepairs data={mills} onSelectCar={params.selectCar} />
          </FoldedSections>
        )}
        {mills && <PmLag data={mills} />}
      </Section>

      {mills && (
        <Fold
          title={`ความถูกต้องของข้อมูล (${qualityIssues(mills, data)} เรื่องที่ควรแก้)`}
          hint="โรงโม่/เครื่องที่ยังไม่จับคู่ ค่าซ่อมที่ไม่มีการผลิต ค่าซ่อมที่จับคู่รถไม่ได้ · ข้อมูลผลิตที่กรอกผิดดูที่หน้าโรงโม่"
        >
          <Quality data={mills} topic="repair" />
          {/* ประเภทใบแจ้งซ่อม: กราฟรายเดือนซ้ำกับ "PM เทียบซ่อม" ด้านบน เก็บไว้ดูใบที่เลือกประเภทผิด */}
          <TicketTypes data={mills} />
          {data.unmatched.rows.length > 0 && (
            <UnmatchedTable data={data.unmatched} />
          )}
        </Fold>
      )}
    </>
  );
}

/** จำนวนหมวดที่มีปัญหา (ตรงกับการ์ดใน Quality topic="repair" + รายการที่จับคู่รถไม่ได้) */
function qualityIssues(mills: Mills, data: Dashboard) {
  const q = mills.quality;
  return [
    q.unmapped_sites.length,
    q.unmapped_machines.length,
    mills.mills.filter((m) => m.days === 0 && m.repair > 0).length,
    data.unmatched.rows.length,
  ].filter((n) => n > 0).length;
}

type PartTab = {
  key: "used" | "perTon" | "cycles";
  label: string;
  hint: string;
};

/** แท็บหลักของส่วน: ปุ่มสลับแบบเดียวกับ ViewToggle แต่ใช้สีหลัก ให้เห็นชัดว่ามีหลายมุมมอง */
function StrongTabs<K extends string>({
  label,
  tabs,
  value,
  onChange,
}: {
  label: string;
  tabs: readonly { key: K; label: string; hint?: string }[];
  value: K;
  onChange: (key: K) => void;
}) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className="inline-flex max-w-full flex-wrap justify-self-start rounded-lg border-2 border-hero/40 bg-hero/10 p-1 text-sm"
    >
      {tabs.map((t) => {
        const active = t.key === value;
        return (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={active}
            title={t.hint}
            onClick={() => onChange(t.key)}
            className={cn(
              "rounded-md px-4 py-1.5 font-semibold whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring",
              active
                ? "bg-hero text-white shadow-sm"
                : "text-hero hover:bg-hero/15",
            )}
          >
            {t.label}
          </button>
        );
      })}
    </div>
  );
}
