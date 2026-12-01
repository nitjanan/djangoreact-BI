import { Factory, Gauge, TimerOff, Weight, Wrench } from "lucide-react";

import type { Dashboard, Schemas } from "@/api/client";
import { num } from "@/lib/format";
import { tons } from "@/pages/mills/mills-format";

import { StatCard, type Change } from "./Kpi";

/**
 * ตัวเลขสรุปของแท็บเครื่องจักรโรงโม่ (แทนต้นทุนซ่อม/ชม. และน้ำมันของแผนกรถ)
 * โรงโม่ใช้ไฟฟ้า และชั่วโมงเดินเครื่องมีเฉพาะเครื่องที่จับคู่ webweight แล้ว
 * จึงใช้บาท/ตัน ตันผลิต เวลาที่เสีย และเครื่องที่จอดซ่อมอยู่ตอนนี้แทน
 */
export function MillStats({
  data,
  mills,
  maChange,
}: {
  data: Dashboard;
  mills: Schemas["Mills"] | undefined;
  maChange?: Change;
}) {
  const totals = data.car_table.totals;
  const open = data.open_jobs;
  const t = mills?.totals;
  // ข้อมูลผลิต (webweight) โหลดแยก ยังไม่มาแสดง … ไว้ก่อน
  const loading = "…";

  return (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-[minmax(0,1.6fr)_repeat(4,minmax(0,1fr))] [&>:first-child]:col-span-2 xl:[&>:first-child]:col-span-1">
      <StatCard
        headline
        icon={Wrench}
        tone="var(--signal)"
        label="ค่าซ่อมต่อตันผลิต"
        value={t ? num(t.baht_per_ton, 2) : loading}
        unit="บาท/ตัน"
        note={
          t ? (
            <>
              ค่าซ่อม{" "}
              <b className="font-medium text-foreground tabular-nums">
                {num(t.repair, 0)}
              </b>{" "}
              บาท ÷ ตันผลิต (ตาชั่ง) · เฉพาะ {t.scale_ok_mills} โรงที่ตาชั่งครบ
              และจับคู่รถแล้ว
            </>
          ) : undefined
        }
      />
      <div className="contents">
        <StatCard
          icon={Factory}
          tone="var(--chart-3)"
          label="ตันผลิต (ตาชั่ง)"
          value={t ? tons(t.tons) : loading}
          unit="ตัน"
          note={t ? `${t.mills} โรงโม่ใน webweight` : undefined}
        />
        <StatCard
          icon={Gauge}
          tone="var(--chart-1)"
          label="%MA เฉลี่ย"
          change={maChange}
          value={num(totals.percent_ma, 1)}
          unit="%"
          meter={totals.percent_ma}
        />
        <StatCard
          icon={TimerOff}
          tone="var(--chart-4)"
          label="เวลาที่เครื่องเสีย"
          value={t ? num(t.loss_hours, 0) : loading}
          unit="ชม."
          note="ระหว่างผลิต จาก webweight"
        />
        <StatCard
          icon={Weight}
          tone="var(--chart-5)"
          label="จอดซ่อมอยู่ตอนนี้"
          value={num(open.car_count, 0)}
          unit="เครื่อง"
          note={
            open.immobile_car_count
              ? `เคลื่อนย้ายไม่ได้ ${num(open.immobile_car_count, 0)} เครื่อง · ใบค้าง ${num(open.total, 0)} ใบ`
              : `ใบค้าง ${num(open.total, 0)} ใบ`
          }
        />
      </div>
    </div>
  );
}
