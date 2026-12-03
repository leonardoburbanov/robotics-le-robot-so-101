import { X } from "lucide-react";
import { toast } from "sonner";

import { BotSprite, type BotMood } from "@/components/BotSprite";

type Tone = "success" | "error" | "info" | "warning";

const TONE_STYLE: Record<Tone, { mood: BotMood; tint: string; border: string; label: string }> = {
  success: { mood: "won", tint: "#58c08a", border: "border-ok/40", label: "LISTO" },
  error: { mood: "sad", tint: "#e39a74", border: "border-warn/50", label: "ALERTA" },
  warning: { mood: "sad", tint: "#e39a74", border: "border-warn/40", label: "AVISO" },
  info: { mood: "happy", tint: "#7ec3e6", border: "border-callline", label: "BOT" },
};

function show(tone: Tone, title: string, description?: string) {
  const style = TONE_STYLE[tone];
  toast.custom(
    (id) => (
      <div
        className={`flex w-[340px] max-w-[92vw] items-center gap-3 rounded-xl border bg-card px-3.5 py-3 text-card-foreground shadow-lg ${style.border}`}
      >
        <BotSprite mood={style.mood} tint={style.tint} size={46} />
        <div className="min-w-0 flex-1 space-y-0.5">
          <p className="font-mono text-[10px] tracking-widest text-muted-foreground">{style.label}</p>
          <p className="text-sm font-medium leading-snug text-foreground">{title}</p>
          {description && <p className="font-mono text-xs leading-snug text-muted-foreground">{description}</p>}
        </div>
        <button
          type="button"
          onClick={() => toast.dismiss(id)}
          aria-label="Cerrar alerta"
          className="self-start rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    ),
    { duration: tone === "error" ? 6000 : 4000 },
  );
}

/** Navbe Robots animated Bot alert notifications rendered via Sonner custom toasts. */
export const botToast = {
  success: (title: string, description?: string) => show("success", title, description),
  error: (title: string, description?: string) => show("error", title, description),
  warning: (title: string, description?: string) => show("warning", title, description),
  info: (title: string, description?: string) => show("info", title, description),
};
