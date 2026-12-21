/** สรุปค่าซ่อมบำรุงรายเครื่องจักร: ใช้แทนตารางรายแห่งเมื่อเลือกบริษัทเดียว */
import { useMemo, useState } from "react";
import {
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  ExternalLink,
} from "lucide-react";
import { Link } from "react-router";

import type {
  IssueKindCode,
  MachineMaintenance,
  MmMachineRow,
  MmMachines,
} from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { carHistoryPath } from "@/lib/car-path";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ChartCard } from "@/pages/dashboard/ChartCard";
import { Section } from "@/pages/dashboard/Section";

import type { CardId, DetailView } from "./details";
import { ALL_KINDS, COST_CENTRE, MAINTENANCE_KINDS, NO_GROUP } from "./shared";

type Row = {
  m: MmMachineRow;
  site: string;
  maintenance: number;
  perTon: number | null;
};

type Group = {
  key: string;
  name: string;
  color: string | null;
  rows: Row[];
  maintenance: number;
};

const amount = (m: MmMachineRow, k: IssueKindCode) => m.amounts[k] ?? 0;
const dash = <span className="text-muted-foreground/50">–</span>;

/** ตัวเลขที่กดเปิดรายละเอียดได้ (0 = ไม่มีอะไรให้ดู แสดงขีดจาง ๆ) */
function Cell({ value, onClick }: { value: number; onClick: () => void }) {
  if (!value) return dash;
  return (
    <button
      type="button"
      className="rounded px-1 tabular-nums hover:bg-primary/10 hover:text-primary hover:underline"
      onClick={onClick}
    >
      {num(value, 2)}
    </button>
  );
}

/** ตารางรายเครื่อง จัดกลุ่มตามกลุ่มเครื่องจักร เรียงค่าซ่อมบำรุงมากไปน้อย */
export function MachineSummary({
  data,
  machines,
  kind,
  onOpen,
  onRegistry,
}: {
  data: MachineMaintenance;
  machines: MmMachines | undefined;
  kind: string;
  onOpen: (view: DetailView) => void;
  onRegistry: () => void;
}) {
  const cols = data.kinds
    .filter((k) => MAINTENANCE_KINDS.includes(k.code))
    .map((k) => ({ key: k.code, name: k.name }));
  const multiSite = data.sites.length > 1;

  const groups = useMemo<Group[]>(() => {
    if (!machines) return [];
    const sites = new Map(data.sites.map((s) => [s.id, s]));
    const byKey = new Map<string, Row[]>();
    for (const m of machines.machines) {
      const maintenance = MAINTENANCE_KINDS.reduce(
        (t, k) => t + amount(m, k),
        0,
      );
      if (!maintenance && !amount(m, "explosive") && !amount(m, "fuel"))
        continue;
      const site = sites.get(m.site_id);
      const key = m.machine_group_id
        ? String(m.machine_group_id)
        : m.is_cost_centre
          ? "cc"
          : "none";
      const list = byKey.get(key) ?? [];
      list.push({
        m,
        site: site?.name ?? m.site_id,
        maintenance,
        perTon: site?.tons ? maintenance / site.tons : null,
      });
      byKey.set(key, list);
    }
    // ลำดับกลุ่มตามที่ตั้งไว้ แล้วตามด้วยไม่ระบุกลุ่ม และศูนย์ต้นทุน
    const order = [
      ...machines.machine_groups.map((g) => ({
        key: String(g.id),
        name: g.name,
        color: g.color as string | null,
      })),
      { key: "none", name: NO_GROUP, color: null },
      { key: "cc", name: COST_CENTRE, color: null },
    ];
    return order
      .filter((g) => byKey.has(g.key))
      .map((g) => {
        const rows = byKey
          .get(g.key)!
          .sort(
            (a, b) =>
              b.maintenance - a.maintenance ||
              amount(b.m, "fuel") - amount(a.m, "fuel"),
          );
        return {
          ...g,
          rows,
          maintenance: rows.reduce((t, r) => t + r.maintenance, 0),
        };
      });
  }, [data, machines]);

  const count = groups.reduce((n, g) => n + g.rows.length, 0);
  const highlight = (k: string) =>
    kind !== ALL_KINDS && kind === k && "bg-primary/10 font-semibold";
  const hhl = (k: string) =>
    kind !== ALL_KINDS && kind === k && "bg-white/25 font-semibold";
  const td = "px-3 py-2 text-right tabular-nums whitespace-nowrap";
  const sep = "border-l border-border";
  const totalCol = "bg-primary/[0.06] font-semibold text-foreground";
  const pin = "sticky left-0 z-10 bg-card";
  const hth = "px-3 py-2.5 text-right font-medium whitespace-nowrap";
  const hsep = "border-l border-white/20";
  // แถวเครื่องเตี้ยกว่าแถวกลุ่ม ให้ตารางที่กางแล้วไม่ยาวเกิน
  const tdRow = "px-3 py-1.5 text-right tabular-nums whitespace-nowrap";
  // ค่าเริ่มต้นพับทุกกลุ่ม (มีกลุ่มเดียว = กางเลย)
  const [opened, setOpened] = useState<Set<string>>(() => new Set());
  const isOpen = (key: string) => groups.length === 1 || opened.has(key);
  const allOpen = groups.every((g) => isOpen(g.key));
  const toggle = (key: string) =>
    setOpened((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  const openMachine = (m: MmMachineRow) =>
    onOpen({
      type: "machine",
      ref: { site: m.site_id, car: m.car_id, remark: m.remark },
      end: null,
    });
  // บริษัทเดียวส่วนใหญ่มีแห่งเดียว: เปิดรายกลุ่มเครื่องจักร/รายเครื่องของแห่งนั้นได้ตรง ๆ
  const onlySite = data.sites.length === 1 ? data.sites[0].id : undefined;
  const openCard = (card: CardId, dep?: string) =>
    onOpen(
      onlySite
        ? { type: "card", card, site: onlySite, dep }
        : { type: "card", card },
    );
  // บาท/ตัน: ตันรายเดือนของแห่ง (หลายแห่ง = เปิดค่าซ่อมแยกตามแห่ง)
  const openSite = () =>
    onlySite
      ? onOpen({ type: "site", site: onlySite })
      : openCard("maintenance");
  const sum = (rows: Row[], f: (r: Row) => number) =>
    rows.reduce((t, r) => t + f(r), 0);

  return (
    <Section
      id="mm-sites"
      title="สรุปค่าซ่อมบำรุงแยกตามเครื่องจักร"
      description="วัตถุระเบิดและน้ำมันเชื้อเพลิงแสดงแยก ไม่รวมในค่าซ่อมบำรุง บาท/ตันคือค่าซ่อมของเครื่องหารด้วยตันผลิตของแห่ง กดชื่อกลุ่มเพื่อกางรายเครื่อง กดชื่อเครื่องเพื่อเปิดรายงาน 12 เดือน"
    >
      <ChartCard
        title="ค่าซ่อมบำรุงรายเครื่องจักร"
        unit="บาท"
        description={
          machines
            ? `${num(count, 0)} เครื่อง · ตันผลิต ${num(data.totals.tons, 2)} ตัน`
            : undefined
        }
        empty={!!machines && count === 0}
        rows={[
          [
            "เครื่อง",
            "รหัส",
            "แห่ง",
            "กลุ่มเครื่องจักร",
            ...cols.map((c) => c.name),
            "ค่าซ่อมบำรุงรวม",
            "วัตถุระเบิด",
            "น้ำมันเชื้อเพลิง (บาท)",
            "น้ำมันเชื้อเพลิง (ลิตร)",
            "บาท/ตัน",
          ],
          ...groups.flatMap((g) =>
            g.rows.map((r) => [
              r.m.name,
              r.m.code,
              r.site,
              g.name,
              ...cols.map((c) => amount(r.m, c.key)),
              r.maintenance,
              amount(r.m, "explosive"),
              amount(r.m, "fuel"),
              r.m.fuel_litres,
              r.perTon,
            ]),
          ),
        ]}
        actions={
          <>
            {groups.length > 1 && (
              <Button
                size="sm"
                variant="outline"
                onClick={() =>
                  setOpened(
                    allOpen ? new Set() : new Set(groups.map((g) => g.key)),
                  )
                }
              >
                {allOpen ? <ChevronsDownUp /> : <ChevronsUpDown />}
                {allOpen ? "พับทั้งหมด" : "กางทั้งหมด"}
              </Button>
            )}
            <Button size="sm" onClick={onRegistry}>
              ดูทะเบียนข้อมูล
            </Button>
          </>
        }
      >
        {!machines ? (
          <Skeleton className="h-96 w-full" />
        ) : (
          <div className="overflow-x-auto pb-2">
            <table className="w-full min-w-[960px] border-collapse text-sm">
              <thead className="bg-plate text-white">
                <tr className="text-xs">
                  <th
                    rowSpan={2}
                    className="sticky left-0 z-10 rounded-tl-lg bg-plate px-3 py-2 text-left align-bottom text-sm font-semibold"
                  >
                    เครื่องจักร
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
                    rowSpan={2}
                    className={cn(hth, hsep, "rounded-tr-lg align-bottom")}
                  >
                    บาท/ตัน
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
                </tr>
              </thead>
              {groups.map((g) => {
                const expanded = isOpen(g.key);
                return (
                  <tbody key={g.key} className="border-b">
                    {/* แถวกลุ่ม = ยอดรวมของกลุ่ม กดเพื่อกาง/พับรายเครื่อง */}
                    <tr className="border-t bg-[#F4F7FA] font-semibold text-[#14695e] hover:bg-[#EAF0F5] dark:bg-muted/50 dark:text-foreground">
                      <td className={cn(pin, "bg-[#F4F7FA] p-0 dark:bg-muted")}>
                        <button
                          type="button"
                          aria-expanded={expanded}
                          className="flex w-full items-center gap-1.5 px-2 py-2 text-left whitespace-nowrap"
                          onClick={() => toggle(g.key)}
                        >
                          <ChevronRight
                            className={cn(
                              "size-4 shrink-0 transition-transform",
                              expanded && "rotate-90",
                            )}
                            aria-hidden
                          />
                          <span
                            className="inline-block size-2.5 shrink-0 rounded-full bg-muted-foreground/40"
                            style={
                              g.color ? { background: g.color } : undefined
                            }
                            aria-hidden
                          />
                          {g.name}
                          <span className="text-xs font-normal text-muted-foreground">
                            {g.rows.length} เครื่อง
                          </span>
                        </button>
                      </td>
                      {cols.map((c, i) => (
                        <td
                          key={c.key}
                          className={cn(td, i === 0 && sep, highlight(c.key))}
                        >
                          <Cell
                            value={sum(g.rows, (r) => amount(r.m, c.key))}
                            onClick={() => openCard(c.key, g.key)}
                          />
                        </td>
                      ))}
                      <td className={cn(td, totalCol)}>
                        <Cell
                          value={g.maintenance}
                          onClick={() => openCard("maintenance", g.key)}
                        />
                      </td>
                      <td className={cn(td, sep, highlight("explosive"))}>
                        <Cell
                          value={sum(g.rows, (r) => amount(r.m, "explosive"))}
                          onClick={() => openCard("explosive", g.key)}
                        />
                      </td>
                      <td className={cn(td, highlight("fuel"))}>
                        <Cell
                          value={sum(g.rows, (r) => amount(r.m, "fuel"))}
                          onClick={() => openCard("fuel", g.key)}
                        />
                      </td>
                      <td className={td}>
                        <Cell
                          value={sum(g.rows, (r) => r.m.fuel_litres)}
                          onClick={() => openCard("fuel", g.key)}
                        />
                      </td>
                      <td className={cn(td, sep)}>
                        {data.totals.tons ? (
                          <Cell
                            value={g.maintenance / data.totals.tons}
                            onClick={openSite}
                          />
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                    {expanded &&
                      g.rows.map((r) => (
                        <tr
                          key={`${r.m.site_id}-${r.m.car_id}-${r.m.remark}`}
                          className="border-t hover:bg-muted/40"
                        >
                          <td className={cn(pin, "max-w-96 py-1.5 pr-3 pl-8")}>
                            <span className="flex min-w-0 items-center gap-1.5 whitespace-nowrap">
                              <button
                                type="button"
                                className="truncate text-left font-medium text-primary hover:underline"
                                title={r.m.name}
                                onClick={() => openMachine(r.m)}
                              >
                                {r.m.name}
                              </button>
                              {(r.m.code || multiSite) && (
                                <span className="truncate text-xs text-muted-foreground">
                                  {[r.m.code, multiSite && r.site]
                                    .filter(Boolean)
                                    .join(" · ")}
                                </span>
                              )}
                              {r.m.car_id && (
                                <Link
                                  to={carHistoryPath(r.m.car_id, r.m.site_id)}
                                  title="ประวัติซ่อมรายคัน"
                                  aria-label={`ประวัติซ่อมรายคัน ${r.m.name}`}
                                  className="shrink-0 text-muted-foreground hover:text-foreground"
                                >
                                  <ExternalLink className="size-3.5" />
                                </Link>
                              )}
                            </span>
                          </td>
                          {cols.map((c, i) => (
                            <td
                              key={c.key}
                              className={cn(
                                tdRow,
                                i === 0 && sep,
                                highlight(c.key),
                              )}
                            >
                              <Cell
                                value={amount(r.m, c.key)}
                                onClick={() => openMachine(r.m)}
                              />
                            </td>
                          ))}
                          <td className={cn(tdRow, totalCol)}>
                            <Cell
                              value={r.maintenance}
                              onClick={() => openMachine(r.m)}
                            />
                          </td>
                          <td
                            className={cn(tdRow, sep, highlight("explosive"))}
                          >
                            <Cell
                              value={amount(r.m, "explosive")}
                              onClick={() => openMachine(r.m)}
                            />
                          </td>
                          <td className={cn(tdRow, highlight("fuel"))}>
                            <Cell
                              value={amount(r.m, "fuel")}
                              onClick={() => openMachine(r.m)}
                            />
                          </td>
                          <td className={tdRow}>
                            <Cell
                              value={r.m.fuel_litres}
                              onClick={() => openMachine(r.m)}
                            />
                          </td>
                          <td className={cn(tdRow, sep)}>
                            {r.perTon === null ? (
                              "—"
                            ) : (
                              <Cell
                                value={r.perTon}
                                onClick={() => openMachine(r.m)}
                              />
                            )}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                );
              })}
              <tfoot>
                <tr className="border-t-[3px] border-plate bg-primary/[0.08] text-[15px] font-bold text-plate [&>td]:border-b-[3px] [&>td]:border-double [&>td]:border-b-plate [&>td]:py-3">
                  <td className="sticky left-0 z-10 bg-[color-mix(in_oklab,var(--primary)_8%,var(--card))] px-3 py-3">
                    รวมทุกเครื่อง
                  </td>
                  {cols.map((c, i) => (
                    <td
                      key={c.key}
                      className={cn(td, i === 0 && sep, highlight(c.key))}
                    >
                      <Cell
                        value={data.totals.amounts[c.key]}
                        onClick={() => openCard(c.key)}
                      />
                    </td>
                  ))}
                  <td className={cn(td, "bg-primary/15 text-base")}>
                    <Cell
                      value={data.totals.maintenance}
                      onClick={() => openCard("maintenance")}
                    />
                  </td>
                  <td className={cn(td, sep, highlight("explosive"))}>
                    <Cell
                      value={data.totals.amounts.explosive}
                      onClick={() => openCard("explosive")}
                    />
                  </td>
                  <td className={cn(td, highlight("fuel"))}>
                    <Cell
                      value={data.totals.amounts.fuel}
                      onClick={() => openCard("fuel")}
                    />
                  </td>
                  <td className={td}>
                    <Cell
                      value={data.totals.fuel_litres}
                      onClick={() => openCard("fuel")}
                    />
                  </td>
                  <td className={cn(td, sep)}>
                    {data.totals.baht_per_ton === null ? (
                      "—"
                    ) : (
                      <Cell
                        value={data.totals.baht_per_ton}
                        onClick={openSite}
                      />
                    )}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
      </ChartCard>
    </Section>
  );
}
