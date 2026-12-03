import { angleBar, fmt } from "@/lib/format";

/** Joint order and what each servo does, in the same units the follower receives. */
export const JOINT_INFO: { key: string; name: string; unit: string; what: string }[] = [
  { key: "shoulder_pan.pos", name: "base (pan)", unit: "°", what: "gira todo el brazo sobre la base, a izquierda y derecha." },
  { key: "shoulder_lift.pos", name: "hombro (lift)", unit: "°", what: "sube y baja el brazo superior." },
  { key: "elbow_flex.pos", name: "codo", unit: "°", what: "dobla el antebrazo respecto al brazo superior." },
  { key: "wrist_flex.pos", name: "muñeca (cabeceo)", unit: "°", what: "inclina la pinza. Con hombro y codo, mantiene la pinza vertical." },
  { key: "wrist_roll.pos", name: "rolido", unit: "°", what: "gira la pinza sobre su eje para alinearla con el resaltador." },
  { key: "gripper.pos", name: "pinza", unit: "0–100", what: "0 es cerrada y 100 abierta, normalizada entre los topes del servo." },
];

/** Bars and readouts for the six servos, with a note on the pitch constraint. */
export function Joints({ joints, sample = false }: { joints?: Record<string, number>; sample?: boolean }) {
  return (
    <div className="space-y-3">
      <ul className="space-y-2.5">
        {JOINT_INFO.map((info) => {
          const value = joints?.[info.key] ?? 0;
          const isGrip = info.key.startsWith("gripper");
          const pct = isGrip ? Math.min(100, Math.max(0, value)) : angleBar(value);
          return (
            <li key={info.key} className="grid grid-cols-[7.5rem_1fr_4.5rem] items-center gap-3">
              <div>
                <p className="font-mono text-xs">{info.name}</p>
                <p className="text-xs text-muted-foreground">{info.what}</p>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-muted">
                <div className="h-full rounded-full bg-accent transition-[width] duration-150" style={{ width: `${pct}%` }} />
              </div>
              <span className="text-right font-mono text-xs tabular-nums">
                {fmt(value, 1)}
                <span className="text-muted-foreground"> {info.unit}</span>
              </span>
            </li>
          );
        })}
      </ul>
      <p className="text-xs text-muted-foreground">
        {sample ? "muestra · pose de reposo. " : ""}
        Barras de ángulo: −180° a 180°. Para que la pinza quede vertical se cumple{" "}
        <span className="font-mono">pitch = hombro + codo + muñeca = constante</span> (92.3° en el modelo).
      </p>
    </div>
  );
}
