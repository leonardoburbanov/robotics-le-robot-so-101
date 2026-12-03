import { CheckCircle2, Radio } from "lucide-react";

import { CalibPanel } from "@/components/CalibPanel";
import { Step } from "@/components/Step";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiCall } from "@/lib/api";
import { useAction } from "@/lib/useAction";
import type { LiveState, SetupStatus } from "@/types";

function StatusPill({ done }: { done: boolean }) {
  return done ? (
    <Badge variant="outline" className="border-ok/40 text-ok">
      <CheckCircle2 className="mr-1 h-3 w-3" />
      Guardado
    </Badge>
  ) : (
    <Badge variant="outline" className="text-muted-foreground">
      Pendiente
    </Badge>
  );
}

/** Calibration hangar: interactive prompt pinned on top, then ordered setup stations. */
export function Calibrate({
  state,
  connected,
  status,
}: {
  state: LiveState;
  connected: boolean;
  status: SetupStatus | null;
}) {
  const { run, pending } = useAction();
  const running = state.job?.status === "running";
  const jobName = state.job?.name;
  const idle = connected && !running && !pending;

  const launch = (path: string, title: string, description: string) => () =>
    void run(() => apiCall("POST", path), { success: title, description });

  return (
    <div className="grid gap-4">
      {/* Active Interactive Calibration Console pinned to top when waiting for clicks/keys */}
      {state.calib && (
        <Step
          number="EN CURSO"
          title={`Calibración interactiva · ${jobName ?? "paso"}`}
          className="border-accent/60 ring-1 ring-accent/20"
          action={
            <Badge className="bg-accent text-accent-foreground">
              <Radio className="mr-1 h-3 w-3" />
              Esperando entrada
            </Badge>
          }
        >
          <CalibPanel calib={state.calib} />
        </Step>
      )}

      {/* Follower Calibration Sequence: Zero-Pose -> Hover -> Touch-Z */}
      <Step
        number="01 · FOLLOWER"
        title="Calibración del brazo y la mesa"
        action={
          <Badge variant={running ? "default" : "outline"} className="font-mono">
            {running ? `corriendo: ${jobName}` : "robot libre"}
          </Badge>
        }
      >
        <p className="text-muted-foreground">
          Sigue este orden la primera vez. Cada paso guarda su archivo en <span className="font-mono">data/</span> y
          muestra aquí arriba la foto interactiva cuando necesite un clic o tecla.
        </p>

        <div className="grid gap-3 md:grid-cols-3">
          <div className="flex flex-col justify-between gap-3 rounded-sm border border-border bg-background/60 p-3.5">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs text-muted-foreground">Paso A</span>
                <StatusPill done={Boolean(status?.profile)} />
              </div>
              <h3 className="font-medium">Pose Cero (zero-pose)</h3>
              <p className="text-xs text-muted-foreground">
                Coloca el follower en la postura cero del CAD para guardar el offset de cada articulación.
              </p>
            </div>
            <Button
              variant="outline"
              disabled={!idle}
              onClick={launch("/jobs/zero-pose", "Zero-pose iniciado", "Sigue la indicación del panel.")}
            >
              Iniciar zero-pose
            </Button>
          </div>

          <div className="flex flex-col justify-between gap-3 rounded-sm border border-border bg-background/60 p-3.5">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs text-muted-foreground">Paso B</span>
                <StatusPill done={Boolean(status?.calib)} />
              </div>
              <h3 className="font-medium">Mapa de mesa (hover)</h3>
              <p className="text-xs text-muted-foreground">
                Haz clic en las 4 esquinas de la hoja y luego en 4 sondas del brazo para calcular la homografía.
              </p>
            </div>
            <Button
              variant="outline"
              disabled={!idle}
              onClick={launch("/jobs/hover", "Hover iniciado", "Aparecerá la foto para marcar las 4 esquinas.")}
            >
              Iniciar hover
            </Button>
          </div>

          <div className="flex flex-col justify-between gap-3 rounded-sm border border-border bg-background/60 p-3.5">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs text-muted-foreground">Paso C</span>
                <StatusPill done={Boolean(status?.tips)} />
              </div>
              <h3 className="font-medium">Altura del papel (touch-z)</h3>
              <p className="text-xs text-muted-foreground">
                Baja la punta con las teclas S y W hasta rozar el papel en cada esquina y guarda la altura Z.
              </p>
            </div>
            <Button
              variant="outline"
              disabled={!idle}
              onClick={launch("/jobs/touch-z", "Touch-Z iniciado", "Usa S/W para rozar el papel y Enter para confirmar.")}
            >
              Iniciar touch-z
            </Button>
          </div>
        </div>
      </Step>

      {/* Leader + Grasp Teaching */}
      <div className="grid gap-4 md:grid-cols-2">
        <Step
          number="02 · LÍDER"
          title="Calibración básica · LeRobot"
          action={
            <Button
              variant="outline"
              disabled={!idle}
              onClick={launch(
                "/jobs/leader",
                "Consola de LeRobot abierta",
                "Completa el asistente en la ventana nueva de Windows.",
              )}
            >
              Abrir lerobot-calibrate
            </Button>
          }
        >
          <p className="text-muted-foreground">
            Ejecuta el comando oficial <span className="font-mono">lerobot-calibrate</span> para el brazo líder (
            <span className="font-mono">{status?.leader_port ?? "COM3"}</span>). Centra las articulaciones y recorre
            sus topes una sola vez al estrenar el robot.
          </p>
        </Step>

        <Step
          number="03 · AGARRE"
          title="Enseñar agarre del resaltador"
          action={
            jobName === "teach" ? (
              <Button
                disabled={pending}
                onClick={() =>
                  void run(() => apiCall("POST", "/jobs/teach/save"), {
                    success: "Pose de agarre guardada",
                    description: "Se actualizó data/grasp_pose.json y el perfil de pinza.",
                  })
                }
              >
                Guardar pose
              </Button>
            ) : (
              <div className="flex items-center gap-2">
                <StatusPill done={Boolean(status?.grasp)} />
                <Button
                  variant="outline"
                  disabled={!idle}
                  onClick={launch(
                    "/jobs/teach",
                    "Modo teach activo",
                    "Mueve el líder hasta agarrar el resaltador y pulsa Guardar pose.",
                  )}
                >
                  Empezar teach
                </Button>
              </div>
            )
          }
        >
          <p className="text-muted-foreground">
            El follower imita al líder en tiempo real. Coloca la pinza sujetando el resaltador en vertical y pulsa{" "}
            <span className="font-mono">Guardar pose</span>.
          </p>
        </Step>
      </div>
    </div>
  );
}
