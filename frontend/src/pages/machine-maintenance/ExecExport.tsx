/** ปุ่ม "ส่งออกรายงานผู้บริหาร": เลือกแห่ง + รูปแบบ แล้วส่งออก Excel (ตามต้นแบบ) */
import { useState } from "react";
import { FileSpreadsheet, FileText, XIcon } from "lucide-react";
import { Dialog } from "radix-ui";

import { useMmRegistry, type MachineMaintenance } from "@/api/hooks";
import { Button } from "@/components/ui/button";

import type { ExecArgs } from "./exec-pdf";
import { exportExecutive } from "./exports";
import { PdfPreview } from "./PdfPreview";

export function ExecExport({
  company,
  data,
  period,
  groupId,
  filterText,
}: {
  company: string;
  data: MachineMaintenance;
  period: {
    year: number | null;
    monthFrom: number | null;
    monthTo: number | null;
    carType: number | null;
  };
  groupId: number | null;
  filterText: string;
}) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<Set<string> | null>(null);
  const [mode, setMode] = useState<"full" | "overview">("full");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<ExecArgs | null>(null);
  // โหลดเมื่อเปิดหน้าต่างเท่านั้น
  const reg = useMmRegistry(
    open ? company : null,
    period.year,
    period.monthFrom,
    period.monthTo,
    period.carType,
  );
  const selected = picked ?? new Set(data.sites.map((s) => s.id));
  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setPicked(next);
  };

  const args = (): ExecArgs => ({
    data,
    reg: reg.data!,
    siteIds: [...selected],
    mode,
    filterText,
    groupId,
  });
  const run = async () => {
    if (!reg.data || !selected.size) return;
    setBusy(true);
    try {
      await exportExecutive(args());
    } finally {
      setBusy(false);
    }
  };
  const pdf = () => {
    if (!reg.data || !selected.size) return;
    setPreview(args());
    setOpen(false);
  };

  return (
    <>
    {preview && (
      <PdfPreview args={preview} onClose={() => setPreview(null)} />
    )}
    <Dialog.Root
      open={open}
      onOpenChange={(v) => {
        setOpen(v);
        if (v) setPicked(null);
      }}
    >
      <Dialog.Trigger asChild>
        <Button
          size="sm"
          className="bg-blue-600 font-semibold text-white shadow-sm hover:bg-blue-700 focus-visible:ring-blue-500/50"
        >
          <FileSpreadsheet className="size-4" aria-hidden />
          {/* จอไม่กว้างมาก: ตัดคำว่า "ส่งออก" (ไอคอนบอกแล้ว) ให้หัวหน้าอยู่แถวเดียว */}
          <span>
            <span className="max-2xl:sr-only">ส่งออก</span>รายงานผู้บริหาร
          </span>
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/30" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 grid max-h-[90vh] w-[min(560px,94vw)] -translate-x-1/2 -translate-y-1/2 gap-4 overflow-y-auto rounded-xl border bg-card p-5 text-foreground shadow-lg">
          <div className="flex items-start justify-between gap-3">
            <div>
              <Dialog.Title className="font-heading text-xl font-semibold">
                ส่งออกรายงานผู้บริหาร
              </Dialog.Title>
              <Dialog.Description className="text-sm text-muted-foreground">
                ตัวกรองที่ใช้: {filterText}
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <Button variant="ghost" size="icon-sm" aria-label="ปิด">
                <XIcon className="size-4" />
              </Button>
            </Dialog.Close>
          </div>

          <div className="grid gap-2">
            <div className="flex items-center gap-2 text-sm">
              <b>สถานประกอบการ</b>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setPicked(new Set(data.sites.map((s) => s.id)))}
              >
                เลือกทั้งหมด
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setPicked(new Set())}
              >
                ล้าง
              </Button>
            </div>
            <div className="grid gap-1 rounded-lg border p-2 sm:grid-cols-2">
              {data.sites.map((s) => (
                <label
                  key={s.id}
                  className="flex items-center gap-2 rounded px-1.5 py-1 text-sm hover:bg-muted"
                >
                  <input
                    type="checkbox"
                    checked={selected.has(s.id)}
                    onChange={() => toggle(s.id)}
                  />
                  {s.name}
                </label>
              ))}
            </div>
          </div>

          <label className="grid gap-1 text-sm">
            <b>รูปแบบรายงาน</b>
            <select
              className="rounded-md border bg-background px-2 py-1.5"
              value={mode}
              onChange={(e) => setMode(e.target.value as "full" | "overview")}
            >
              <option value="full">
                ภาพรวมรวมทุกแห่ง + รายละเอียดรายแห่ง
              </option>
              <option value="overview">ภาพรวมรวมทุกแห่งอย่างเดียว</option>
            </select>
          </label>

          {reg.isError && (
            <p className="text-sm text-destructive">
              โหลดข้อมูลไม่สำเร็จ ลองเปิดใหม่อีกครั้ง
            </p>
          )}
          <div className="flex items-center justify-end gap-2">
            <span className="mr-auto text-xs text-muted-foreground">
              เลือก {selected.size} / {data.sites.length} แห่ง
            </span>
            <Button
              disabled={!reg.data || !selected.size || busy}
              onClick={pdf}
            >
              <FileText className="size-4" aria-hidden />
              PDF (สำหรับนำเสนอ)
            </Button>
            <Button
              disabled={!reg.data || !selected.size || busy}
              onClick={() => void run()}
            >
              <FileSpreadsheet className="size-4" aria-hidden />
              {!reg.data && !reg.isError
                ? "กำลังโหลดข้อมูล…"
                : busy
                  ? "กำลังสร้างไฟล์…"
                  : "Excel (วิเคราะห์ต่อ)"}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            PDF: เปิดหน้าตัวอย่าง แล้วกด “ดาวน์โหลด PDF” · ใช้ตัวกรองเดือน
            กลุ่มเครื่องจักร และประเภทยานพาหนะจากหน้าแรก
          </p>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
    </>
  );
}
