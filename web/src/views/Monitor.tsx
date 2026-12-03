import { AlertTriangle, Play, Square } from "lucide-react";

import skeletonSim from "@/assets/skeleton-sim.jpg";
import { EaseCurve } from "@/components/EaseCurve";
import { Frame } from "@/components/Frame";
import { Joints } from "@/components/Joints";
import { Blueprint, MapSvg } from "@/components/Map";
import { STAGE_ORDER, StageMath } from "@/components/StageMath";
import { Step } from "@/components/Step";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiCall } from "@/lib/api";
import { useAction } from "@/lib/useAction";
import type { LiveState, SetupStatus, View } from "@/types";

const REST_SAMPLE: Record<string, number> = {
  "shoulder_pan.pos": 1.5,
  "shoulder_lift.pos": -104,
  "elbow_flex.pos": 96.8,
  "wrist_flex.pos": 73.1,
  "wrist_roll.pos": 0.4,
  "gripper.pos": 42.8,
};

/** Autonomous play arena: live camera, MuJoCo twin, table radar, stage math, joints and S-curve. */
export function Monitor({
  state,
  connected,
  status,
  onNavigate,
}: {
  state: LiveState;
  connected: boolean;
  status: SetupStatus | null;
  onNavigate: (view: View) => void;
}) {
  const { run, pending } = useAction();
  const active = state.stage ?? "idle";
  const running = state.job?.status === "running";
  const monitorOn = running && state.job?.name === "monitor";
  const busyWithOther = running && !monitorOn;
  const needsSetup = status !== null && (!status.openrouter || !status.calib || !status.profile);

  return (
    <div className="grid gap-4">
      {needsSetup && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-gold/40 bg-gold/10 px-4 py-3 text-sm">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-gold" />
            <span>Aún faltan pasos de calibración antes de correr el modo autónomo.</span>
          </div>
          <Button variant="outline" size="sm" onClick={() => onNavigate("journey")}>
            Ver Misiones
          </Button>
        </div>
      )}

      <Step
        number="ARENA · CICLO AUTÓNOMO"
        title="Control de misión"
        action={
          <div className="flex gap-2">
            <Button
              className="btn-navbe border-0 font-semibold"
              disabled={!connected || running || pending}
              onClick={() =>
                void run(() => apiCall("POST", "/monitor/start"), {
                  success: "Monitoreo iniciado",
                  description: "El brazo vigila la mesa y recoge el resaltador si sale de la hoja.",
                })
              }
            >
              <Play className="mr-1.5 h-4 w-4" />
              Iniciar
            </Button>
            <Button
              variant="outline"
              disabled={!monitorOn || pending}
              onClick={() =>
                void run(() => apiCall("POST", "/monitor/stop"), {
                  success: "Deteniendo monitoreo",
                  description: "El ciclo cerrará al terminar el paso en curso.",
                })
              }
            >
              <Square className="mr-1.5 h-3.5 w-3.5" />
              Detener
            </Button>
          </div>
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={monitorOn ? "default" : "outline"} className="font-mono">
            {monitorOn ? "VIGILANDO" : "EN ESPERA"}
          </Badge>
          {busyWithOther && <Badge variant="secondary">ocupado: {state.job?.name}</Badge>}
          <span className="text-muted-foreground">{state.message ?? "Listo para iniciar la ronda."}</span>
        </div>

        {/* 7-Stage Pipeline HUD */}
        <ol className="grid grid-cols-2 gap-1.5 pt-1 sm:grid-cols-4 lg:grid-cols-7">
          {(state.stages ?? STAGE_ORDER.map((s) => s.id)).map((id, i) => {
            const label = STAGE_ORDER.find((s) => s.id === id)?.label ?? id;
            const isActive = id === active;
            return (
              <li
                key={id}
                className={`rounded-sm border px-2.5 py-1.5 font-mono text-xs transition-colors ${
                  isActive
                    ? "border-accent bg-accent/10 font-medium text-accent"
                    : "border-border bg-background/60 text-muted-foreground"
                }`}
              >
                <span className="opacity-70">{String(i + 1).padStart(2, "0")}</span> {label}
              </li>
            );
          })}
        </ol>
      </Step>

      <div className="grid gap-4 md:grid-cols-2">
        <Step number="01 · CÁMARA" title="Vista real · 640×480">
          <Frame
            src={state.photo_jpeg ? `data:image/jpeg;base64,${state.photo_jpeg}` : null}
            alt="foto anotada"
            fallback={
              <div className="p-4">
                <Blueprint />
              </div>
            }
          />
        </Step>
        <Step number="02 · GEMELO" title="Simulación MuJoCo · 640×480">
          <Frame
            src={state.sim_jpeg ? `data:image/jpeg;base64,${state.sim_jpeg}` : null}
            alt="render del gemelo"
            fallback={<img src={skeletonSim} alt="muestra del gemelo MuJoCo" className="h-full w-full object-cover" />}
          />
        </Step>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Step number="03 · RADAR" title="Mapa de la mesa">
          <MapSvg state={state} />
        </Step>
        <Step number="04 · MATEMÁTICA" title="Fórmula de la etapa activa">
          <StageMath state={state} />
        </Step>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Step number="05 · TELEMETRÍA" title="Articulaciones y ángulos">
          <Joints joints={state.joints ?? REST_SAMPLE} sample={!state.joints} />
        </Step>
        <Step number="06 · PERFIL" title="Curva S de suavizado">
          <EaseCurve s={state.s ?? 0} />
        </Step>
      </div>
    </div>
  );
}
