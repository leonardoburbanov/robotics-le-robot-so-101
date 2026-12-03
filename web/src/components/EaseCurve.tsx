import { BlockMath, InlineMath } from "react-katex";

import { fmt } from "@/lib/format";

/**
 * Cosine S curve used between poses: s(t) = 1/2 - 1/2 cos(pi t).
 * t is the fraction of time in the segment, s is the fraction of the move already applied.
 */
export function EaseCurve({ s }: { s: number }) {
  const clamped = Math.min(1, Math.max(0, s));
  // Invert s(t) to find where the current point sits on the time axis.
  const t = Math.acos(1 - 2 * clamped) / Math.PI;
  const points: string[] = [];
  for (let i = 0; i <= 40; i++) {
    const ti = i / 40;
    const yi = 0.5 - 0.5 * Math.cos(Math.PI * ti);
    points.push(`${8 + ti * 280},${70 - yi * 56}`);
  }
  const x = 8 + t * 280;
  const y = 70 - clamped * 56;

  return (
    <div className="space-y-3">
      <svg viewBox="0 0 300 80" className="w-full text-muted-foreground" aria-label="curva S coseno">
        <line x1="8" y1="70" x2="288" y2="70" stroke="currentColor" strokeOpacity="0.3" />
        <line x1="8" y1="14" x2="8" y2="70" stroke="currentColor" strokeOpacity="0.3" />
        <polyline points={points.join(" ")} fill="none" stroke="var(--accent)" strokeWidth="2" />
        <circle cx={x} cy={y} r="4.5" fill="var(--accent)" />
        <text x="12" y="12" className="fill-current text-[9px]">s(t)</text>
        <text x="250" y="78" className="fill-current text-[9px]">t</text>
      </svg>
      <div className="space-y-1 text-sm text-muted-foreground">
        <p>
          <InlineMath math={`s=\\tfrac12-\\tfrac12\\cos(\\pi t)`} /> ·{" "}
          <InlineMath math={`t=${fmt(t, 2)}`} /> · <InlineMath math={`s=${fmt(clamped, 2)}`} />
        </p>
        <p>
          <InlineMath math={`t`} /> es el avance dentro del tramo (0 al inicio, 1 al final). <InlineMath math={`s`} /> es
          la fracción del movimiento ya aplicada: 0 es la pose de partida y 1 la de llegada.
        </p>
        <BlockMath math={String.raw`\frac{ds}{dt}=\frac{\pi}{2}\sin(\pi t)=0\ \text{en}\ t=0\ \text{y}\ t=1`} />
        <p>
          La velocidad empieza y termina en cero: el brazo no da tirones al arrancar ni al frenar, y su punto máximo
          está a mitad del tramo.
        </p>
      </div>
    </div>
  );
}
