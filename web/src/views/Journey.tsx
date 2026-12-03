import {
  ArrowRight,
  CheckCircle2,
  Circle,
  Compass,
  Crosshair,
  Eye,
  Gamepad2,
  Hand,
  KeyRound,
  Play,
  Sliders,
  Terminal,
} from "lucide-react";

import { BotSprite, type BotMood } from "@/components/BotSprite";
import { So101Viewer } from "@/components/So101Viewer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { SetupStatus, View } from "@/types";

type Mission = {
  id: string;
  code: string;
  title: string;
  why: string;
  done: boolean;
  optional?: boolean;
  target: View;
  cta: string;
  icon: typeof KeyRound;
};

/** Compute pilot rank from completed core missions. */
function pilotRank(doneCount: number): string {
  if (doneCount === 0) return "Recluta · Recién salido de la caja";
  if (doneCount < 3) return "Ensamblador · Primeros pasos";
  if (doneCount < 5) return "Calibrador · Casi listo";
  return "Piloto Listo · Arena desbloqueada";
}

/** Game-like onboarding map with Navbe Bot copilot for a new LeRobot SO-101 owner. */
export function Journey({
  status,
  connected,
  joints,
  onNavigate,
}: {
  status: SetupStatus | null;
  connected: boolean;
  joints?: Record<string, number>;
  onNavigate: (view: View) => void;
}) {
  const missions: Mission[] = [
    {
      id: "openrouter",
      code: "M01",
      title: "Darle ojos al brazo",
      why: "Guarda tu clave de OpenRouter para que el modelo de visión decida qué hacer con el resaltador.",
      done: Boolean(status?.openrouter),
      target: "settings",
      cta: "Configurar clave",
      icon: KeyRound,
    },
    {
      id: "leader",
      code: "M02",
      title: "Calibrar el líder (LeRobot)",
      why: "Solo la primera vez: registra los topes mecánicos de los servos del brazo líder.",
      done: Boolean(status?.grasp),
      optional: true,
      target: "calibrate",
      cta: "Abrir en Taller",
      icon: Gamepad2,
    },
    {
      id: "zero-pose",
      code: "M03",
      title: "Alinear Pose Cero",
      why: "Empata los grados reales de cada servo con el gemelo 3D de MuJoCo.",
      done: Boolean(status?.profile),
      target: "calibrate",
      cta: "Ir a zero-pose",
      icon: Sliders,
    },
    {
      id: "hover",
      code: "M04",
      title: "Mapear la mesa (Hover)",
      why: "Marca las 4 esquinas de la hoja y 4 sondas del brazo para convertir píxeles en metros.",
      done: Boolean(status?.calib),
      target: "calibrate",
      cta: "Ir a hover",
      icon: Compass,
    },
    {
      id: "touch-z",
      code: "M05",
      title: "Medir altura del papel (Touch-Z)",
      why: "Baja la punta hasta rozar la hoja para que el brazo no choque ni se quede corto.",
      done: Boolean(status?.tips),
      target: "calibrate",
      cta: "Ir a touch-z",
      icon: Crosshair,
    },
    {
      id: "teach",
      code: "M06",
      title: "Enseñar el agarre (Teach)",
      why: "Guía la pinza con el líder para guardar cómo sujetar el resaltador amarillo.",
      done: Boolean(status?.grasp),
      target: "calibrate",
      cta: "Ir a teach",
      icon: Hand,
    },
  ];

  const coreMissions = missions.filter((m) => !m.optional);
  const completedCore = coreMissions.filter((m) => m.done).length;
  const nextMission = coreMissions.find((m) => !m.done) ?? null;

  const botMood: BotMood = !connected
    ? "sad"
    : completedCore === coreMissions.length
      ? "won"
      : completedCore >= 2
        ? "happy"
        : "neutral";

  const botSay = !connected
    ? "No veo el servidor local… enciende so101.serve"
    : nextMission
      ? `Vamos por ${nextMission.code}: ${nextMission.title}`
      : "¡Todo calibrado! Vámonos a la Arena";

  const pbarTone = !connected ? "pbar--warn" : completedCore === coreMissions.length ? "pbar--ok" : "pbar--blue";

  return (
    <div className="grid gap-5">
      {/* Navbe Robots Space HUD Hero with Bot Copilot + Live 3D LeRobot SO-101 */}
      <Card className="hud-frame overflow-hidden border-border bg-card">
        <CardContent className="grid gap-6 py-6 lg:grid-cols-[1.15fr_0.85fr] lg:items-center">
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <BotSprite
                mood={botMood}
                tint={botMood === "happy" ? "#7ec3e6" : "#9fb4ff"}
                size={68}
                label="Copiloto Bot de Navbe Robots"
              />
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" className="border-callline font-mono text-soft">
                    LeRobot SO-101 · LVL {completedCore}/{coreMissions.length}
                  </Badge>
                  <span className="font-mono text-xs text-muted-foreground">{pilotRank(completedCore)}</span>
                </div>
                <p className="inline-block rounded-lg border border-callline bg-secondary px-2.5 py-1 font-mono text-[11px] leading-snug text-foreground">
                  {botSay}
                </p>
              </div>
            </div>

            {!connected ? (
              <div className="space-y-2.5">
                <h2 className="text-xl font-semibold tracking-tight md:text-2xl">
                  Enciende la consola local para <span className="navbe-grad-text">despertar tu LeRobot SO-101</span>
                </h2>
                <p className="text-sm text-muted-foreground">
                  Conecta USB y energía del brazo, luego ejecuta este comando en la raíz del proyecto:
                </p>
                <div className="inline-flex items-center gap-2 rounded-lg border border-callline bg-secondary px-3 py-2 font-mono text-xs text-cyan">
                  <Terminal className="h-3.5 w-3.5" />
                  <span>uv run python -m so101.serve</span>
                </div>
              </div>
            ) : nextMission ? (
              <div className="space-y-2">
                <h2 className="text-xl font-semibold tracking-tight md:text-2xl">
                  Siguiente misión: <span className="navbe-grad-text">{nextMission.title}</span>
                </h2>
                <p className="text-sm text-muted-foreground">{nextMission.why}</p>
              </div>
            ) : (
              <div className="space-y-2">
                <h2 className="text-xl font-semibold tracking-tight md:text-2xl">
                  Tu LeRobot SO-101 está <span className="navbe-grad-text">listo para la Arena</span>
                </h2>
                <p className="text-sm text-muted-foreground">
                  Todas las misiones base están completas. Prueba el Ojo IA o inicia el ciclo autónomo.
                </p>
              </div>
            )}

            {/* Segmented readiness meter */}
            <div className="space-y-1.5 pt-1">
              <div className="flex items-center justify-between font-mono text-xs text-muted-foreground">
                <span>Preparación del robot</span>
                <span>{Math.round((completedCore / coreMissions.length) * 100)}%</span>
              </div>
              <div
                className={`pbar ${pbarTone}`}
                role="meter"
                aria-valuemin={0}
                aria-valuemax={coreMissions.length}
                aria-valuenow={completedCore}
              >
                {coreMissions.map((m) => (
                  <span key={m.id} className={m.done ? "on" : undefined} title={`${m.code} · ${m.title}`} />
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              {nextMission ? (
                <Button size="lg" className="btn-navbe border-0 font-semibold" onClick={() => onNavigate(nextMission.target)}>
                  {nextMission.cta}
                  <ArrowRight className="ml-1.5 h-4 w-4" />
                </Button>
              ) : (
                <Button size="lg" className="btn-navbe border-0 font-semibold" onClick={() => onNavigate("monitor")}>
                  <Play className="mr-1.5 h-4 w-4" />
                  Entrar a la Arena
                </Button>
              )}
              <Button variant="outline" size="lg" className="border-callline" onClick={() => onNavigate("vision")}>
                <Eye className="mr-1.5 h-4 w-4" />
                Probar Ojo IA
              </Button>
            </div>
          </div>

          <So101Viewer joints={joints} />
        </CardContent>
      </Card>

      {/* Campaign Mission Grid */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {missions.map((mission) => {
          const Icon = mission.icon;
          const isNext = nextMission?.id === mission.id;
          return (
            <Card
              key={mission.id}
              className={`flex flex-col justify-between gap-3 py-4 transition-colors ${
                isNext ? "border-callline ring-1 ring-soft/30" : ""
              }`}
            >
              <CardHeader className="flex flex-row items-start justify-between gap-2 pb-0">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-soft">{mission.code}</span>
                    {mission.done ? (
                      <Badge variant="outline" className="border-ok/40 text-ok">
                        <CheckCircle2 className="mr-1 h-3 w-3" />
                        Lista
                      </Badge>
                    ) : isNext ? (
                      <Badge className="btn-navbe border-0 font-mono text-[11px]">Siguiente</Badge>
                    ) : (
                      <Badge variant="outline" className="text-muted-foreground">
                        <Circle className="mr-1 h-3 w-3" />
                        {mission.optional ? "Primera vez" : "Pendiente"}
                      </Badge>
                    )}
                  </div>
                  <CardTitle className="text-base font-semibold tracking-tight">{mission.title}</CardTitle>
                </div>
                <div className="rounded-lg border border-border bg-secondary p-2 text-soft">
                  <Icon className="h-4 w-4" />
                </div>
              </CardHeader>
              <CardContent className="flex flex-1 flex-col justify-between gap-4 text-sm">
                <p className="text-muted-foreground">{mission.why}</p>
                <Button
                  variant={isNext ? "default" : "outline"}
                  size="sm"
                  className={`w-full justify-between ${isNext ? "btn-navbe border-0 font-semibold" : "border-callline"}`}
                  onClick={() => onNavigate(mission.target)}
                >
                  <span>{mission.done ? "Repetir paso" : mission.cta}</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Hardware & Ports Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3 font-mono text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
          <span>
            Robot activo: <strong className="text-foreground">LeRobot SO-101</strong>
          </span>
          <span>
            Líder: <strong className="text-foreground">{status?.leader_port ?? "COM3"}</strong>
          </span>
          <span>
            Follower: <strong className="text-foreground">{status?.follower_port ?? "COM4"}</strong>
          </span>
          <span>
            Modelo: <strong className="text-cyan">{status?.model ?? "anthropic/claude-sonnet-4.5"}</strong>
          </span>
        </div>
        <span>Consola API: 127.0.0.1:8765</span>
      </div>
    </div>
  );
}
