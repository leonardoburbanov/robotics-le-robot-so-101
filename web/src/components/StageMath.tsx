import { BlockMath, InlineMath } from "react-katex";

import { fmt } from "@/lib/format";
import type { LiveState } from "@/types";

/** Pipeline stages in order, with the number shown on the panel. */
export const STAGE_ORDER: { id: string; label: string }[] = [
  { id: "foto", label: "foto" },
  { id: "homografia", label: "homografía" },
  { id: "dentro", label: "dentro" },
  { id: "frase", label: "frase" },
  { id: "postura", label: "postura" },
  { id: "trayectoria", label: "trayectoria" },
  { id: "servos", label: "servos" },
];

const EXPLAIN: Record<string, string> = {
  foto: "La cámara cenital toma 640 × 480 píxeles. Cada píxel es un punto de la mesa visto desde arriba.",
  homografia:
    "Convierte un píxel (u, v) en metros (x, y) sobre la mesa. Se calcula una vez con las cuatro esquinas de la calibración.",
  dentro: "Comprueba que las cuatro esquinas del resaltador caen dentro del rectángulo de la hoja.",
  frase: "El modelo de visión elige una de dos frases fijas. No calcula posiciones: solo decide si el resaltador está fuera.",
  postura:
    "Cinemática inversa: busca cambios de ángulo Δq que muevan la punta al punto deseado, sin mover la muñeca de forma brusca.",
  trayectoria:
    "Une las poses clave por tramos. Cada tramo interpola los ángulos con la curva S, así arranca y frena suave.",
  servos:
    "Cada 1/30 s se envía a los servos el ángulo del instante. La curva S dice qué fracción del tramo ya se recorrió.",
};

/** Formula block for the active stage, filled with the live numbers when they exist. */
export function StageMath({ state }: { state: LiveState }) {
  const stage = state.stage ?? "idle";
  const label = STAGE_ORDER.find((item) => item.id === stage)?.label ?? stage;
  return (
    <div className="space-y-3 text-sm">
      <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">etapa · {label}</p>
      <p className="text-muted-foreground">{EXPLAIN[stage] ?? "Esperando la siguiente etapa del ciclo."}</p>
      <StageFormula state={state} />
    </div>
  );
}

function StageFormula({ state }: { state: LiveState }) {
  const stage = state.stage ?? "idle";

  if (stage === "homografia" && state.pixel_xy && state.marker_xy && state.H) {
    const [u, v] = state.pixel_xy;
    const [x, y] = state.marker_xy;
    return (
      <div className="space-y-2">
        <BlockMath math={String.raw`\begin{bmatrix}x\\y\\1\end{bmatrix}\propto H\begin{bmatrix}u\\v\\1\end{bmatrix}`} />
        <p>
          <InlineMath math="\propto" /> significa “igual salvo escala”: se divide entre la tercera componente para obtener
          x e y.
        </p>
        <p>
          píxel <InlineMath math={`(${fmt(u, 0)},\\,${fmt(v, 0)})`} /> →{" "}
          <InlineMath math={`(${fmt(x)},\\,${fmt(y)})\\,\\mathrm{m}`} />
        </p>
      </div>
    );
  }

  if (stage === "dentro" && state.paper_xy && state.paper_half) {
    const [cx, cy] = state.paper_xy;
    const [hx, hy] = state.paper_half;
    return (
      <div className="space-y-2">
        <BlockMath math={String.raw`|c_x-p_x|<h_x\;\land\;|c_y-p_y|<h_y\quad\text{para las 4 esquinas}`} />
        <p>
          centro de la hoja <InlineMath math={`(${fmt(cx)},\\,${fmt(cy)})`} />, semiejes{" "}
          <InlineMath math={`(${fmt(hx)},\\,${fmt(hy)})`} /> m
        </p>
        <p className={state.inside ? "text-ok" : "text-warn"}>
          {state.inside ? "todo el resaltador está dentro" : "alguna esquina queda fuera"}
        </p>
      </div>
    );
  }

  if (stage === "frase") {
    return (
      <div className="space-y-2">
        <p className="font-mono text-xs">{state.choice?.task ?? state.message ?? "…"}</p>
        {state.map && <p className="font-mono text-xs text-muted-foreground">{state.map}</p>}
      </div>
    );
  }

  if (stage === "postura" || stage === "trayectoria") {
    const lam = state.plan?.lam ?? 0.05;
    const off = state.plan?.drop_offset ?? [0.015, 0.012];
    return (
      <div className="space-y-2">
        <BlockMath math={String.raw`\Delta q = J^{\top}\left(JJ^{\top}+\lambda^{2} I\right)^{-1}\dot{x},\quad\lambda=${lam}`} />
        <p>
          <InlineMath math="J" /> relaciona cambios de ángulo con cambios de posición de la punta; <InlineMath math="\dot{x}" />{" "}
          es el movimiento deseado y <InlineMath math="\lambda" /> amortigua el cálculo cerca de posturas raras.
        </p>
        <BlockMath math={String.raw`\text{pitch}=\theta_{\text{lift}}+\theta_{\text{codo}}+\theta_{\text{muñeca}}=\text{cte}`} />
        <p>
          suelta con desplazamiento <InlineMath math={`(${fmt(off[0])},\\,${fmt(off[1])})\\,\\mathrm{m}`} />
        </p>
      </div>
    );
  }

  if (stage === "servos") {
    const s = state.s ?? 0;
    const g = state.joints?.["gripper.pos"];
    return (
      <div className="space-y-2">
        <BlockMath math={String.raw`s=\tfrac12-\tfrac12\cos(\pi t)`} />
        <p>
          ahora <InlineMath math={`s=${fmt(s, 3)}`} />
          {state.segment ? ` · ${state.segment}` : ""}
        </p>
        {g != null && (
          <BlockMath math={String.raw`\text{pinza}=\frac{q-q_{\min}}{q_{\max}-q_{\min}}\times 100=${fmt(g, 1)}`} />
        )}
        {state.frame_i != null && state.n_frames != null && (
          <p className="text-muted-foreground">
            frame {state.frame_i + 1} / {state.n_frames}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <BlockMath math={String.raw`\begin{bmatrix}x\\y\\1\end{bmatrix}\propto H\begin{bmatrix}u\\v\\1\end{bmatrix}`} />
      <p className="text-muted-foreground">muestra · la etapa se activa cuando empieza el monitoreo.</p>
    </div>
  );
}
