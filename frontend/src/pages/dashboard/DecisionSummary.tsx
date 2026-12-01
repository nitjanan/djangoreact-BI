import { ArrowRight, ChevronDown } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { Schemas } from "@/api/client";
import { cn } from "@/lib/utils";

import { scrollToChart } from "./chart-anchor";

type Insights = Schemas["Insights"];
type Item = Schemas["InsightItem"];
type SelectCar = (carId: number, branchCompanyId: string) => void;

/** ป้ายตัวเลข/คำสั้นตามระดับ: พื้นอ่อน + ตัวอักษรเข้มสีเดียวกัน */
const CHIP: Record<Item["severity"], string> = {
  high: "bg-signal/15 text-[#a33a1c] dark:text-signal",
  medium: "bg-[#eda100]/15 text-[#7a5300] dark:text-[#eda100]",
  info: "bg-muted text-muted-foreground",
  good: "bg-primary/10 text-primary",
};
const LABEL: Record<Item["severity"], string> = {
  high: "ต้องดูด่วน",
  medium: "ควรตรวจสอบ",
  info: "คุณภาพข้อมูล",
  good: "ดีขึ้น",
};
/** ไม่มีตัวเลขหัวใจ ใช้คำสั้นแทน */
const SHORT: Record<Item["severity"], string> = {
  high: "ด่วน",
  medium: "ตรวจ",
  info: "ข้อมูล",
  good: "ดีขึ้น",
};
/** เรื่องที่แสดงตั้งแต่แรก ที่เหลือพับไว้ */
const TOP = 3;

const linkClass =
  "inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring";

/** บรรทัด พบ / วัดผล / รายชื่อ: ป้ายหัวข้อ + เนื้อหา */
function Line({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[4rem_minmax(0,1fr)] items-baseline gap-x-3 text-sm">
      <span className="w-fit rounded-md bg-hero/10 px-2 py-0.5 text-xs font-semibold text-hero dark:bg-white/10 dark:text-white/80">
        {k}
      </span>
      <div className="min-w-0 leading-relaxed">{children}</div>
    </div>
  );
}

/** ตัวเลขตัวแรกในข้อความ เช่น "113,115 บาท" -> 113115 (ไว้วาดแถบเทียบ) */
const firstNumber = (s: string) => {
  const m = s.match(/-?[\d,]+(?:\.\d+)?/);
  return m ? Number(m[0].replace(/,/g, "")) : NaN;
};

/** รายชื่อเรียงมากไปน้อย + แถบเทียบกับอันดับ 1 (กดไปดูคันนั้นได้ถ้ามี) */
function CarList({ it, onSelectCar }: { it: Item; onSelectCar?: SelectCar }) {
  const values = it.cars.map((c) => firstNumber(c.value));
  const max = Math.max(...values.filter((v) => v > 0));
  const bars = it.cars.length > 1 && Number.isFinite(max) && max > 0;
  return (
    <ol className="grid max-w-2xl gap-1.5">
      {it.cars.map((c, i) => {
        const target = c.target;
        const name = (
          <>
            <span className="font-medium">{c.name}</span>
            {c.company && (
              <span className="text-xs text-muted-foreground"> · {c.company}</span>
            )}
          </>
        );
        return (
          <li
            key={`${c.name}-${c.company}`}
            className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 sm:grid-cols-[minmax(0,1fr)_6rem_auto]"
          >
            <span className="min-w-0 truncate">
              {target && onSelectCar ? (
                <button
                  type="button"
                  onClick={() => onSelectCar(target.car_id, target.branch_company_id)}
                  className="rounded text-left text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring"
                  title="ดูคันนี้"
                >
                  {name}
                </button>
              ) : (
                name
              )}
            </span>
            {bars && (
              <span className="hidden h-1.5 overflow-hidden rounded-full bg-hero/10 sm:block" aria-hidden>
                <span
                  className="block h-full rounded-full bg-hero/60"
                  style={{ width: `${Math.max(((values[i] || 0) / max) * 100, 2)}%` }}
                />
              </span>
            )}
            <span className="text-right text-muted-foreground tabular-nums">{c.value}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** 1 เรื่อง: ลำดับ + ตัวเลข + ข้อสรุป + ควรทำ + ลิงก์ · กดเปิดดู พบ / วัดผล / รายชื่อ */
function Topic({
  it,
  n,
  isOpen,
  onToggle,
  onSelectCar,
}: {
  it: Item;
  n: number;
  isOpen: boolean;
  onToggle: () => void;
  onSelectCar?: SelectCar;
}) {
  const target = it.target;
  const showAction = Boolean(target && it.action && onSelectCar);
  return (
    <li className="py-3">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-x-4 gap-y-1 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
        <button
          type="button"
          aria-expanded={isOpen}
          onClick={onToggle}
          className="grid w-full grid-cols-[1rem_5.5rem_minmax(0,1fr)_16px] items-center gap-x-3 rounded text-left focus-visible:outline-2 focus-visible:outline-ring"
        >
          <span className="text-xs text-muted-foreground tabular-nums">
            {n}
          </span>
          {it.stat ? (
            <span
              className={cn(
                "rounded-lg px-2 py-1.5 text-center text-xl leading-none font-bold tabular-nums",
                CHIP[it.severity],
              )}
              title={LABEL[it.severity]}
            >
              {it.stat}
            </span>
          ) : (
            <span
              className={cn(
                "rounded-lg px-2 py-1.5 text-center text-sm font-semibold",
                CHIP[it.severity],
              )}
              title={LABEL[it.severity]}
            >
              {SHORT[it.severity]}
            </span>
          )}
          <span className="min-w-0">
            <span className="block text-base leading-snug font-semibold">
              {it.title}
            </span>
            {it.hint && (
              <span
                className={cn(
                  "block text-sm text-muted-foreground",
                  !isOpen && "line-clamp-1",
                )}
                title={it.hint}
              >
                ควรทำ: {it.hint}
              </span>
            )}
          </span>
          <ChevronDown
            className={cn(
              "size-4 self-center text-muted-foreground transition-transform",
              isOpen && "rotate-180",
            )}
            aria-hidden
          />
        </button>
        {(it.chart || showAction) && (
          <div className="flex flex-wrap gap-x-4 gap-y-1 pl-[8rem] sm:flex-col sm:items-end sm:pt-0.5 sm:pl-0">
            {it.chart && (
              <button
                type="button"
                onClick={() => scrollToChart(it.chart!)}
                className={linkClass}
              >
                ดูกราฟ <ArrowRight className="size-3" aria-hidden />
              </button>
            )}
            {showAction && (
              <button
                type="button"
                onClick={() =>
                  onSelectCar!(target!.car_id, target!.branch_company_id)
                }
                className={linkClass}
              >
                {it.action} <ArrowRight className="size-3" aria-hidden />
              </button>
            )}
          </div>
        )}
      </div>
      {isOpen && (
        <div className="mt-3 grid gap-2.5 rounded-lg border border-hero/10 bg-muted/30 px-4 py-3 sm:ml-[8rem]">
          {/* มีข้อย่อยแล้ว ไม่ต้องแสดง "พบ" ซ้ำ (detail คือข้อย่อยต่อกัน) */}
          {it.detail && it.points.length === 0 && <Line k="พบ">{it.detail}</Line>}
          {it.cars.length > 0 && (
            <Line k="ที่มา">
              <CarList it={it} onSelectCar={onSelectCar} />
            </Line>
          )}
          {it.points.length > 0 && (
            <Line k="พบ">
              <ul className="grid list-disc gap-0.5 pl-4 marker:text-hero/50">
                {it.points.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </Line>
          )}
          {it.measure && <Line k="วัดผล">{it.measure}</Line>}
        </div>
      )}
    </li>
  );
}

/**
 * สรุปแบบรายการลำดับ: ประโยคเดียว → ตัวเลขหลักแถวเดียว → เรื่องที่ต้องตัดสินใจเรียงเป็นแถว
 * แต่ละเรื่องขึ้นด้วยตัวเลข + ควรทำ รายละเอียดกดเปิด · ใช้ทั้งหน้า Maintenance และหน้าโรงโม่
 */
export function DecisionSummary({
  data,
  onSelectCar,
}: {
  data: Insights;
  onSelectCar?: SelectCar;
}) {
  const [open, setOpen] = useState<number | null>(null);
  const [more, setMore] = useState(false);
  const top = data.items.slice(0, TOP);
  const rest = data.items.slice(TOP);
  const toggle = (i: number) => setOpen((v) => (v === i ? null : i));
  const act = top.filter(
    (it) => it.severity === "high" || it.severity === "medium",
  ).length;

  return (
    <div className="grid gap-3 rounded-xl border-2 border-hero/40 bg-card p-4 shadow-md">
      {/* ประโยคหลัก: พื้นเข้ม ตัวอักษรทอง ให้เป็นจุดแรกที่สายตาเห็น */}
      {data.headline && (
        <div className="rounded-lg bg-[#12303a] px-5 py-4 text-amber-300 dark:bg-black/40">
          <p className="text-xl leading-snug font-bold">
            {data.headline.title}
          </p>
          {data.headline.why && (
            <p className="mt-1 text-sm text-[#d7e6e6]">
              {data.headline.why}
            </p>
          )}
        </div>
      )}
      {/* ตัวเลขหลัก: การ์ดสีอ่อน + แถบซ้าย ให้เด่นกว่ารายการด้านล่าง */}
      <dl
        className={cn(
          "grid grid-cols-2 gap-2",
          data.overview.length === 3 ? "lg:grid-cols-3" : "lg:grid-cols-4",
        )}
      >
        {data.overview.map((f) => (
          <div
            key={f.label}
            className="min-w-0 rounded-lg border border-hero/15 bg-hero/5 py-3 pr-3 pl-4 shadow-[inset_3px_0_0_var(--color-hero)] dark:bg-hero/20"
          >
            <dt className="text-xs font-medium text-hero/80 dark:text-white/70">{f.label}</dt>
            <dd
              className={cn(
                "mt-0.5 text-2xl leading-tight font-bold tabular-nums text-hero dark:text-white",
                f.tone === "bad" && "text-[#a33a1c] dark:text-signal",
                f.tone === "good" && "text-primary",
              )}
            >
              {f.value}
            </dd>
            {f.note && (
              <dd
                className="mt-0.5 line-clamp-1 text-xs text-muted-foreground"
                title={f.note}
              >
                {f.note}
              </dd>
            )}
          </div>
        ))}
      </dl>

      {data.items.length > 0 && (
        <div className="min-w-0 border-t pt-2">
          <p className="px-1 text-sm font-semibold text-hero dark:text-white">
            {act > 0 ? `ต้องตัดสินใจ ${act} เรื่อง` : "ข้อสังเกต"}
          </p>
          <ul className="divide-y">
            {top.map((it, i) => (
              <Topic
                key={it.title}
                n={i + 1}
                it={it}
                isOpen={open === i}
                onToggle={() => toggle(i)}
                onSelectCar={onSelectCar}
              />
            ))}
          </ul>
          {rest.length > 0 && (
            <>
              <button
                type="button"
                aria-expanded={more}
                onClick={() => setMore((v) => !v)}
                className="mt-1 flex w-fit items-center gap-1 rounded text-sm font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring"
              >
                {more ? "ย่อข้อสังเกต" : `ดูข้อสังเกตอีก ${rest.length} ข้อ`}
                <ChevronDown
                  className={cn(
                    "size-4 transition-transform",
                    more && "rotate-180",
                  )}
                  aria-hidden
                />
              </button>
              {more && (
                <ul className="mt-1 divide-y border-t">
                  {rest.map((it, j) => (
                    <Topic
                      key={it.title}
                      n={j + TOP + 1}
                      it={it}
                      isOpen={open === j + TOP}
                      onToggle={() => toggle(j + TOP)}
                      onSelectCar={onSelectCar}
                    />
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
