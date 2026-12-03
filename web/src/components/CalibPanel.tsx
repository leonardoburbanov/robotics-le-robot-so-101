import { useEffect, type MouseEvent } from "react";

import { Button } from "@/components/ui/button";
import { apiCall } from "@/lib/api";
import { botToast } from "@/lib/botToast";
import type { CalibPrompt } from "@/types";

const KEY_LABELS: Record<string, string> = {
  s: "S · baja 2 mm",
  w: "W · sube 2 mm",
  undo: "Z · deshacer",
  enter: "Enter · continuar",
};

/** Interactive calibration console: clickable frame, action buttons, and keyboard shortcuts. */
export function CalibPanel({ calib }: { calib: CalibPrompt }) {
  const keys = new Set(calib.keys);

  const send = async (kind: string, x = 0, y = 0) => {
    try {
      await apiCall("POST", "/calib/event", { kind, x, y });
      if (kind === "click") {
        botToast.info("Punto registrado", `(${Math.round(x)}, ${Math.round(y)}) px`);
      } else if (kind === "quit") {
        botToast.warning("Calibración cancelada");
      }
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : String(caught);
      botToast.error("Error enviando acción", detail);
    }
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return;
      const k = event.key.toLowerCase();
      if (k === "s" && keys.has("s")) {
        event.preventDefault();
        void send("s");
      } else if (k === "w" && keys.has("w")) {
        event.preventDefault();
        void send("w");
      } else if (k === "z" && keys.has("undo")) {
        event.preventDefault();
        void send("undo");
      } else if (event.key === "Enter" && keys.has("enter")) {
        event.preventDefault();
        void send("enter");
      } else if (event.key === "Escape") {
        event.preventDefault();
        void send("quit");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [calib.keys]);

  const onPhotoClick = (event: MouseEvent<HTMLImageElement>) => {
    const img = event.currentTarget;
    const rect = img.getBoundingClientRect();
    const x = ((event.clientX - rect.left) * img.naturalWidth) / rect.width;
    const y = ((event.clientY - rect.top) * img.naturalHeight) / rect.height;
    void send("click", x, y);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-callline bg-accent/10 px-3 py-2">
        <p className="font-mono text-sm font-medium text-foreground">{calib.prompt}</p>
        <span className="font-mono text-xs text-muted-foreground">
          {keys.has("click") ? "Haz clic sobre la foto" : "Usa los botones o el teclado"}
        </span>
      </div>
      {calib.photo_jpeg && (
        <img
          src={`data:image/jpeg;base64,${calib.photo_jpeg}`}
          alt="foto para calibrar: haz clic en el punto"
          onClick={keys.has("click") ? onPhotoClick : undefined}
          className={`aspect-[4/3] w-full rounded-lg border border-border bg-secondary object-contain ${
            keys.has("click") ? "cursor-crosshair ring-1 ring-soft/50" : ""
          }`}
        />
      )}
      <div className="flex flex-wrap gap-2">
        {calib.keys
          .filter((key) => key !== "click")
          .map((key) => (
            <Button
              key={key}
              variant={key === "enter" ? "default" : "outline"}
              className={key === "enter" ? "btn-navbe border-0" : ""}
              onClick={() => void send(key)}
            >
              {KEY_LABELS[key] ?? key}
            </Button>
          ))}
        <Button variant="ghost" onClick={() => void send("quit")}>
          Esc · Cancelar
        </Button>
      </div>
    </div>
  );
}
