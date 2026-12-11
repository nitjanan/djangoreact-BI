/** หน้า Preview รายงานผู้บริหาร (PDF สำหรับนำเสนอ): ดูทีละแผ่น A4 แล้วดาวน์โหลด .pdf หรือสั่งพิมพ์ */
import { useMemo, useRef, useState } from "react";
import { Download, Printer, XIcon } from "lucide-react";
import { Dialog } from "radix-ui";

import { Button } from "@/components/ui/button";

import {
  buildExecutiveHtml,
  downloadPdf,
  paginate,
  pdfFileName,
  type ExecArgs,
} from "./exec-pdf";

export function PdfPreview({
  args,
  onClose,
}: {
  args: ExecArgs;
  onClose: () => void;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [sheets, setSheets] = useState<HTMLElement[]>([]);
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // ข้อความทุกช่องในรายงานผ่าน esc() แล้ว
  const html = useMemo(() => buildExecutiveHtml(args), [args]);

  const onLoad = async () => {
    const doc = frame.current?.contentDocument;
    if (!doc) return;
    // รอฟอนต์ก่อนวัดความสูง ไม่งั้นแบ่งหน้าคลาด
    await doc.fonts.ready;
    setSheets(paginate(doc));
  };

  const download = async () => {
    setError(null);
    try {
      await downloadPdf(sheets, pdfFileName(), (done, total) =>
        setProgress(done < total ? `กำลังสร้าง PDF ${done + 1}/${total}…` : null),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setProgress(null);
    }
  };

  return (
    <Dialog.Root open onOpenChange={(v) => !v && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed inset-2 z-50 flex flex-col overflow-hidden rounded-xl border bg-card text-foreground shadow-lg md:inset-4">
          <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5">
            <div className="mr-auto min-w-0">
              <Dialog.Title className="font-heading text-lg font-semibold">
                ตัวอย่างรายงานผู้บริหาร (PDF)
              </Dialog.Title>
              <Dialog.Description className="text-xs text-muted-foreground">
                A4 แนวนอน · {sheets.length ? `${sheets.length} หน้า` : "กำลังจัดหน้า…"}{" "}
                · {args.filterText}
              </Dialog.Description>
            </div>
            {error && (
              <span className="text-sm text-destructive">
                สร้าง PDF ไม่สำเร็จ: {error}
              </span>
            )}
            <Button
              variant="outline"
              size="sm"
              disabled={!sheets.length || !!progress}
              onClick={() => frame.current?.contentWindow?.print()}
            >
              <Printer className="size-4" aria-hidden />
              พิมพ์
            </Button>
            <Button
              size="sm"
              disabled={!sheets.length || !!progress}
              onClick={() => void download()}
            >
              <Download className="size-4" aria-hidden />
              {progress ?? "ดาวน์โหลด PDF"}
            </Button>
            <Dialog.Close asChild>
              <Button variant="ghost" size="icon-sm" aria-label="ปิด">
                <XIcon className="size-4" />
              </Button>
            </Dialog.Close>
          </div>
          <iframe
            ref={frame}
            title="ตัวอย่างรายงานผู้บริหาร"
            srcDoc={html}
            onLoad={() => void onLoad()}
            className="min-h-0 w-full flex-1 bg-[#e9eef2]"
          />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
