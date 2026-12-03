import { Camera, ExternalLink } from "lucide-react";

import { Frame } from "@/components/Frame";
import { Step } from "@/components/Step";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiCall } from "@/lib/api";
import { useAction } from "@/lib/useAction";
import type { LiveState } from "@/types";

/** Target range for vision: one frame check against the sheet plus the LLM model verdict. */
export function Vision({ state, connected }: { state: LiveState; connected: boolean }) {
  const { run, pending } = useAction();
  const vision = state.vision;
  const running = state.job?.status === "running";

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Step
        number="01 · ESCÁNER"
        title="Foto de la mesa"
        action={
          <Button
            className="btn-navbe border-0 font-semibold"
            disabled={!connected || running || pending}
            onClick={() =>
              void run(() => apiCall("POST", "/jobs/vision"), {
                success: "Escaneando la mesa",
                description: "Evaluando posición del resaltador y consultando el modelo.",
              })
            }
          >
            <Camera className="mr-1.5 h-4 w-4" />
            Tomar foto y evaluar
          </Button>
        }
      >
        <Frame
          src={vision ? `data:image/jpeg;base64,${vision.photo_jpeg}` : null}
          alt="foto evaluada"
          fallback={<p className="p-6 text-muted-foreground">Coloca el resaltador sobre la mesa y pulsa evaluar.</p>}
        />
      </Step>

      <Step number="02 · VEREDICTO IA" title="Estado del resaltador">
        {vision ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant={vision.inside ? "outline" : "destructive"}
                className={vision.inside ? "border-ok/50 text-ok" : ""}
              >
                {vision.inside ? "Dentro de la hoja" : "Fuera de la hoja"}
              </Badge>
              <span className="font-mono text-xs text-muted-foreground">
                {vision.inside ? "Objetivo cumplido" : "Requiere recogida"}
              </span>
            </div>

            <div className="rounded-sm border border-border bg-background/70 p-3">
              <p className="mb-1 font-mono text-xs text-muted-foreground">Instrucción del modelo</p>
              {vision.choice?.task ? (
                <p className="font-mono text-sm text-foreground">{vision.choice.task}</p>
              ) : (
                <p className="text-sm text-muted-foreground">Sin acción: el resaltador ya descansa dentro de la hoja.</p>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-border bg-secondary/40 px-3 py-2 text-xs">
              <span className="text-muted-foreground">
                Modelo LLM: <strong className="font-mono text-foreground">{vision.model}</strong>
              </span>
              <a
                className="inline-flex items-center gap-1 font-mono text-accent underline underline-offset-4"
                href={`https://openrouter.ai/${vision.model}`}
                target="_blank"
                rel="noreferrer"
              >
                OpenRouter
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>
        ) : (
          <p className="text-muted-foreground">
            Esta prueba comprueba si tu cámara y homografía detectan el resaltador amarillo dentro o fuera de la hoja, y
            qué instrucción responde el modelo de visión antes de activar la Arena.
          </p>
        )}
      </Step>
    </div>
  );
}
