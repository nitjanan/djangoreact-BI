/** ส่วนเพิ่มของหน้า Machine Maintenance: เทียบกลุ่มเครื่องจักรข้ามแห่ง และภาพรวมกลุ่มสินค้า */
import { useState } from "react";

import {
  useMaterials,
  type MachineMaintenance,
  type MmMachines,
} from "@/api/hooks";
import { Skeleton } from "@/components/ui/skeleton";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ChartCard } from "@/pages/dashboard/ChartCard";
import { Section } from "@/pages/dashboard/Section";

import type { DetailView, Period } from "./details";
import { BUSINESS_COLOR, KIND_COLOR, MAINTENANCE_KINDS } from "./shared";

const th = "px-3 py-2 text-right font-medium whitespace-nowrap";
const td = "px-3 py-2 text-right tabular-nums whitespace-nowrap";

function Bar({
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
          width: `${max > 0 ? (value / max) * 100 : 0}%`,
          background: color,
        }}
      />
    </div>
  );
}

/** เทียบกลุ่มเครื่องจักรเดียวกันข้ามแห่ง: ค่าซ่อม (หรือลิตรน้ำมัน) เฉลี่ยต่อเครื่อง */
export function MachineGroupCompare({
  data,
  machines,
  fuel,
  onOpen,
}: {
  data: MachineMaintenance;
  machines: MmMachines | undefined;
  fuel: boolean;
  onOpen: (v: DetailView) => void;
}) {
  const [picked, setPicked] = useState<number | null>(null);
  if (!machines) return <Skeleton className="h-72 w-full rounded-xl" />;

  const fleetOf = (site: string, dep: number) =>
    machines.fleet.find((f) => f.site_id === site && f.machine_group_id === dep);
  const depSize = new Map<number, number>();
  for (const f of machines.fleet) {
    if (f.machine_group_id)
      depSize.set(
        f.machine_group_id,
        (depSize.get(f.machine_group_id) ?? 0) + f.count,
      );
  }
  const options = machines.machine_groups
    .filter((d) => depSize.get(d.id))
    .sort((a, b) => (depSize.get(b.id) ?? 0) - (depSize.get(a.id) ?? 0));
  const dep = options.find((d) => d.id === picked)?.id ?? options[0]?.id;
  if (dep === undefined) return null;

  const rows = data.sites.map((s) => {
    const ms = machines.machines.filter(
      (m) => m.site_id === s.id && m.machine_group_id === dep,
    );
    const amount = ms.reduce(
      (t, m) =>
        t +
        (fuel
          ? (m.amounts.fuel ?? 0)
          : MAINTENANCE_KINDS.reduce((a, k) => a + (m.amounts[k] ?? 0), 0)),
      0,
    );
    const litres = ms.reduce((t, m) => t + m.fuel_litres, 0);
    const used = ms.filter((m) =>
      fuel
        ? m.fuel_litres > 0
        : MAINTENANCE_KINDS.some((k) => (m.amounts[k] ?? 0) > 0),
    ).length;
    const fleet = fleetOf(s.id, dep);
    return {
      site: s,
      n: fleet?.count ?? 0,
      // เครื่องเช่าในจำนวนเครื่อง (ตาม Mockup แสดง "(เช่า n)")
      rented: fleet?.rented ?? 0,
      used,
      amount,
      litres,
    };
  });
  const value = (r: (typeof rows)[number]) => (fuel ? r.litres : r.amount);
  const per = (r: (typeof rows)[number]) => (r.n ? value(r) / r.n : 0);
  const max = Math.max(1, ...rows.map(per));
  const total = rows.reduce(
    (t, r) => ({
      n: t.n + r.n,
      rented: t.rented + r.rented,
      used: t.used + r.used,
      amount: t.amount + r.amount,
      litres: t.litres + r.litres,
    }),
    { n: 0, rented: 0, used: 0, amount: 0, litres: 0 },
  );
  const head = fuel
    ? ["จำนวนเครื่อง", "เติมน้ำมัน", "ลิตร", "บาท", "ลิตร/เครื่อง", "บาท/ลิตร"]
    : ["จำนวนเครื่อง", "มีค่าซ่อม", "ยอดรวม (บาท)", "เฉลี่ยต่อเครื่อง (บาท)"];
  const cells = (r: {
    n: number;
    rented: number;
    used: number;
    amount: number;
    litres: number;
  }) => {
    const count = `${num(r.n, 0)}${r.rented ? ` (เช่า ${num(r.rented, 0)})` : ""}`;
    return fuel
      ? [
          count,
          num(r.used, 0),
          num(r.litres, 2),
          num(r.amount, 2),
          r.n ? num(r.litres / r.n, 2) : "—",
          r.litres ? num(r.amount / r.litres, 2) : "—",
        ]
      : [
          count,
          num(r.used, 0),
          num(r.amount, 2),
          r.n ? num(r.amount / r.n, 2) : "—",
        ];
  };
  const depLabel = options.find((d) => d.id === dep)?.name ?? "";

  return (
    <Section
      id="mm-compare"
      title="เทียบกลุ่มเครื่องจักรข้ามแห่ง"
      description={`${fuel ? "ลิตรน้ำมันเชื้อเพลิง" : "ค่าซ่อมบำรุง (ไม่รวมน้ำมัน)"}ต่อเครื่อง เทียบกลุ่มเครื่องจักรเดียวกันระหว่างแห่ง จำนวนเครื่องนับเครื่องที่มีใบเบิกหรือค่าซ่อมที่แห่งนั้นใน 12 เดือนก่อนสิ้นช่วงที่ดู (เครื่องที่ย้ายแห่งหรือเลิกใช้ไม่ถูกนับ) กดแห่งเพื่อดูรายเครื่อง`}
    >
      <ChartCard
        title={`${depLabel} · ${fuel ? "ลิตร/เครื่อง" : "บาท/เครื่อง"}`}
        unit={fuel ? "ลิตร" : "บาท"}
        actions={
          <select
            aria-label="กลุ่มเครื่องจักร"
            className="max-w-64 rounded-md border bg-background px-2 py-1 text-sm"
            value={dep}
            onChange={(e) => setPicked(Number(e.target.value))}
          >
            {options.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({depSize.get(d.id)} เครื่อง)
              </option>
            ))}
          </select>
        }
        rows={[
          ["แห่ง", head[0], "เครื่องเช่า", ...head.slice(1)],
          ...rows.map((r) => [
            r.site.name,
            r.n,
            r.rented,
            r.used,
            ...(fuel
              ? [
                  r.litres,
                  r.amount,
                  r.n ? r.litres / r.n : null,
                  r.litres ? r.amount / r.litres : null,
                ]
              : [r.amount, r.n ? r.amount / r.n : null]),
          ]),
        ]}
      >
        <div className="overflow-x-auto px-1 pb-2">
          <table className="w-full min-w-[760px] border-collapse text-sm">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">
                  สถานประกอบการ
                </th>
                <th className="w-1/5 px-3 py-2 text-left font-medium">
                  {fuel ? "ลิตร/เครื่อง" : "บาท/เครื่อง"}
                </th>
                {head.map((h) => (
                  <th key={h} className={th}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            {data.businesses.map((b) => {
              const group = rows
                .filter((r) => r.site.business === b.code)
                .sort((x, y) => per(y) - per(x));
              return (
                <tbody key={b.code} className="border-b">
                  <tr
                    style={{
                      background: `color-mix(in srgb, ${BUSINESS_COLOR[b.code]} 12%, transparent)`,
                    }}
                  >
                    <th
                      colSpan={2 + head.length}
                      className="px-3 py-1.5 text-left text-xs font-semibold"
                      style={{
                        boxShadow: `inset 4px 0 0 ${BUSINESS_COLOR[b.code]}`,
                      }}
                    >
                      <span
                        className="mr-2 inline-block size-2.5 rounded-full align-middle"
                        style={{ background: BUSINESS_COLOR[b.code] }}
                        aria-hidden
                      />
                      {b.name}
                    </th>
                  </tr>
                  {group.map((r) =>
                    !r.n && !r.used ? (
                      <tr
                        key={r.site.id}
                        className="border-t text-muted-foreground"
                      >
                        <td className="px-3 py-2">{r.site.name}</td>
                        <td />
                        <td className={td} colSpan={head.length}>
                          ไม่มีเครื่องกลุ่มนี้
                        </td>
                      </tr>
                    ) : (
                      <tr
                        key={r.site.id}
                        className="cursor-pointer border-t hover:bg-muted/40"
                        onClick={() =>
                          onOpen({ type: "compare", site: r.site.id, dep })
                        }
                      >
                        <td className="px-3 py-2 font-medium text-primary">
                          {r.site.name}
                        </td>
                        <td className="px-3">
                          <Bar
                            value={per(r)}
                            max={max}
                            color={fuel ? KIND_COLOR.fuel : KIND_COLOR.parts}
                          />
                        </td>
                        {cells(r).map((c, i) => (
                          <td key={head[i]} className={td}>
                            {c}
                          </td>
                        ))}
                      </tr>
                    ),
                  )}
                </tbody>
              );
            })}
            <tfoot>
              <tr className="font-semibold">
                <td className="px-3 py-2" colSpan={2}>
                  รวม
                </td>
                {cells(total).map((c, i) => (
                  <td key={head[i]} className={td}>
                    {c}
                  </td>
                ))}
              </tr>
            </tfoot>
          </table>
        </div>
      </ChartCard>
    </Section>
  );
}

/** ภาพรวมอะไหล่และวัสดุตามกลุ่มสินค้า ทุกแห่งรวมกัน (มุมมองจัดซื้อ) */
export function MaterialGroups({
  period,
  onOpen,
}: {
  period: Period;
  onOpen: (v: DetailView) => void;
}) {
  const { data, isLoading } = useMaterials(
    period.year,
    period.monthFrom,
    period.monthTo,
    null,
    period.carType,
  );
  if (isLoading || !data)
    return <Skeleton className="h-72 w-full rounded-xl" />;
  const total = data.groups.reduce((t, g) => t + g.amount, 0);
  const max = Math.max(1, ...data.groups.map((g) => g.amount));
  return (
    <Section
      id="mm-materials"
      title="ภาพรวมตามกลุ่มสินค้า"
      description="อะไหล่และวัสดุของทุกแห่งที่คุณมีสิทธิ์ดูรวมกัน จัดกลุ่มตาม 2 ตัวอักษรแรกของรหัสสินค้า กดกลุ่มเพื่อดูรายการสินค้าและราคา"
    >
      <ChartCard
        title="อะไหล่และวัสดุแยกตามกลุ่มสินค้า"
        unit="บาท"
        empty={data.groups.length === 0}
        rows={[
          ["กลุ่มสินค้า", "รหัส", "มูลค่า (บาท)", "% ของยอด", "ใช้กี่แห่ง", "จำนวนรายการ"],
          ...data.groups.map((g) => [
            g.name,
            g.code,
            g.amount,
            total ? (g.amount / total) * 100 : null,
            g.sites,
            g.items,
          ]),
        ]}
      >
        <div className="overflow-x-auto px-1 pb-2">
          <table className="w-full min-w-[720px] border-collapse text-sm">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">กลุ่มสินค้า</th>
                <th className="w-1/5" />
                <th className={th}>มูลค่า (บาท)</th>
                <th className={th}>% ของยอด</th>
                <th className={th}>ใช้กี่แห่ง</th>
                <th className={th}>จำนวนรายการ</th>
              </tr>
            </thead>
            <tbody>
              {data.groups.map((g) => (
                <tr
                  key={g.code || "-"}
                  className="cursor-pointer border-t hover:bg-muted/40"
                  onClick={() => onOpen({ type: "material", group: g.code })}
                >
                  <td className="px-3 py-2">
                    <span className="font-medium text-primary">{g.name}</span>
                    {g.code && (
                      <span className="ml-2 rounded bg-muted px-1.5 text-xs">
                        {g.code}
                      </span>
                    )}
                  </td>
                  <td className="px-3">
                    <Bar value={g.amount} max={max} color={KIND_COLOR.parts} />
                  </td>
                  <td className={td}>{num(g.amount, 2)}</td>
                  <td className={td}>
                    {total ? `${num((g.amount / total) * 100, 2)}%` : "—"}
                  </td>
                  <td className={td}>
                    {g.sites} / {data.site_count}
                  </td>
                  <td className={cn(td)}>{num(g.items, 0)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t font-semibold">
                <td className="px-3 py-2" colSpan={2}>
                  รวม
                </td>
                <td className={td}>{num(total, 2)}</td>
                <td className={td}>100.00%</td>
                <td className={td} />
                <td className={td} />
              </tr>
            </tfoot>
          </table>
        </div>
      </ChartCard>
    </Section>
  );
}
