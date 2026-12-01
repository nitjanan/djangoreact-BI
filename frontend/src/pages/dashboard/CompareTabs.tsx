import { useState } from "react";

import type { Schemas } from "@/api/client";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";

import { BranchCompare } from "./BranchCompare";
import { useNoun } from "./export-context";
import { ModelComparison } from "./ModelComparison";

type View = "model" | "branch";

/** เทียบยี่ห้อ/รุ่น และเทียบบริษัท/สาขา ในส่วนเดียวกัน สลับด้วยปุ่ม (มีบริษัทเดียว = แสดงแค่ยี่ห้อ/รุ่น) */
export function CompareTabs({
  models,
  branches,
  onSelectBranch,
}: {
  models: Schemas["ModelComparison"];
  branches: Schemas["BranchCompare"][];
  onSelectBranch: (branchCompanyId: string) => void;
}) {
  const noun = useNoun();
  const [view, setView] = useState<View>("model");
  const hasBranches = branches.length > 1;
  const current = hasBranches ? view : "model";
  const tabs: [View, string, number][] = [
    ["model", "ยี่ห้อ/รุ่น และอายุ", models.rows.length],
    ["branch", "บริษัท/สาขา", branches.length],
  ];

  return (
    <div className="grid gap-3">
      {hasBranches && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div
            className="inline-flex rounded-lg border bg-muted p-0.5 text-sm"
            role="group"
            aria-label="มุมมองการเทียบ"
          >
            {tabs.map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                aria-pressed={current === key}
                onClick={() => setView(key)}
                className={cn(
                  "rounded-md px-3 py-1 whitespace-nowrap",
                  current === key
                    ? "bg-card font-semibold shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {label}
                <span className="ml-1 tabular-nums opacity-70">
                  {num(count, 0)}
                </span>
              </button>
            ))}
          </div>
          <span className="text-sm text-muted-foreground">
            {current === "model"
              ? `ภายในชนิด${noun}เดียวกัน · ต้นทุนซ่อม/ชม. = ค่าซ่อมรวม ÷ ชั่วโมงรวมของรุ่น · อายุ ณ ปีที่เลือก`
              : `${noun}ในตัวกรองนี้แยกตามบริษัท · ต้นทุนซ่อม/ชม. = ค่าซ่อมรวม ÷ ชั่วโมงทำงานรวมของบริษัท`}
          </span>
        </div>
      )}
      {current === "model" ? (
        <ModelComparison data={models} />
      ) : (
        <BranchCompare data={branches} onSelectBranch={onSelectBranch} />
      )}
    </div>
  );
}
