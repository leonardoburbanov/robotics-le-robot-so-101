import type { LiveState } from "@/types";

const SAMPLE_HALF: [number, number] = [0.105, 0.075];

/** Legend for the table map: what each colored dot means. */
export function MapKey() {
  const items: { cls: string; label: string }[] = [
    { cls: "bg-[var(--paper-fill)] ring-1 ring-border", label: "hoja" },
    { cls: "bg-[var(--marker)]", label: "resaltador" },
    { cls: "bg-[var(--pick)]", label: "dónde agarra" },
    { cls: "bg-[var(--drop)]", label: "dónde suelta" },
    { cls: "bg-[var(--tip)]", label: "punta de la pinza" },
  ];
  return (
    <ul aria-label="leyenda del mapa" className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <i className={`inline-block h-2.5 w-2.5 rounded-full ${item.cls}`} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

/** Schematic table shown before the first live frame arrives. */
function SampleMap() {
  return (
    <svg viewBox="0 0 320 200" className="w-full" role="img" aria-label="mapa de muestra de la mesa">
      <rect width="320" height="200" className="desk" rx="6" />
      <rect x="28" y="72" width="128" height="92" className="paper" />
      <text x="36" y="88" className="map-label">hoja</text>
      <g className="arm-trace">
        <circle cx="168" cy="16" r="5" className="arm-joint" />
        <line x1="168" y1="16" x2="196" y2="48" />
        <circle cx="196" cy="48" r="3.5" className="arm-joint" />
        <line x1="196" y1="48" x2="168" y2="78" />
      </g>
      <circle cx="168" cy="78" r="4.5" className="dot tip" />
      <text x="178" y="74" className="map-label">pinza</text>
      <g transform="rotate(16 250 108)">
        <rect x="240" y="74" width="16" height="68" rx="3" className="marker" />
        <rect x="240" y="74" width="16" height="12" className="pen-cap" />
      </g>
      <text x="214" y="162" className="map-label">resaltador</text>
      <circle cx="252" cy="96" r="5" className="dot pick" />
      <text x="262" y="100" className="map-label">agarra</text>
      <circle cx="92" cy="124" r="5" className="dot drop" />
      <text x="102" y="128" className="map-label">suelta</text>
    </svg>
  );
}

/** Top-down table map in meters: paper, marker, grasp and drop points, and the tip. */
export function MapSvg({ state }: { state: LiveState }) {
  const paper = state.paper_xy;
  const half = state.paper_half ?? SAMPLE_HALF;
  if (!paper) {
    return (
      <div className="space-y-3">
        <SampleMap />
        <MapKey />
      </div>
    );
  }

  const pad = 0.04;
  const minX = paper[0] - half[0] - pad;
  const maxX = paper[0] + half[0] + pad;
  const minY = paper[1] - half[1] - pad;
  const maxY = paper[1] + half[1] + pad;
  const w = maxX - minX;
  const h = maxY - minY;
  const sx = (x: number) => 8 + ((x - minX) / w) * 304;
  const sy = (y: number) => 8 + ((maxY - y) / h) * 184;

  const corners = state.marker_corners ?? [];
  const pick = state.plan?.pick_xy;
  const drop = state.plan?.drop_xy;
  const tip = state.tip_xy;
  const marker = state.marker_xy;

  return (
    <div className="space-y-3">
      <svg viewBox="0 0 320 200" className="w-full" role="img" aria-label="mapa de la mesa">
        <rect width="320" height="200" className="desk" rx="6" />
        <rect
          x={sx(paper[0] - half[0])}
          y={sy(paper[1] + half[1])}
          width={((2 * half[0]) / w) * 304}
          height={((2 * half[1]) / h) * 184}
          className="paper"
        />
        {corners.length === 4 && (
          <polygon points={corners.map((c) => `${sx(c[0])},${sy(c[1])}`).join(" ")} className="marker" />
        )}
        {marker && <circle cx={sx(marker[0])} cy={sy(marker[1])} r="4" className="dot marker-dot" />}
        {pick && <circle cx={sx(pick[0])} cy={sy(pick[1])} r="5" className="dot pick" />}
        {drop && <circle cx={sx(drop[0])} cy={sy(drop[1])} r="5" className="dot drop" />}
        {tip && (
          <>
            <line x1="160" y1="8" x2={sx(tip[0])} y2={sy(tip[1])} className="arm-trace" />
            <circle cx={sx(tip[0])} cy={sy(tip[1])} r="4" className="dot tip" />
          </>
        )}
      </svg>
      <MapKey />
    </div>
  );
}

/** Plan view of the workspace shown while no camera frame exists yet. */
export function Blueprint() {
  return (
    <svg viewBox="0 0 360 270" className="h-full w-full text-muted-foreground" role="img" aria-label="plano cenital">
      <rect width="360" height="270" fill="none" />
      <text x="16" y="22" className="map-label">cenital · cámara 0</text>
      <rect x="108" y="62" width="148" height="112" fill="none" stroke="currentColor" strokeWidth="1.2" />
      <text x="116" y="78" className="map-label">hoja</text>
      <g transform="rotate(24 286 108)" fill="none" stroke="currentColor" strokeWidth="1.2">
        <rect x="274" y="72" width="20" height="86" rx="3" />
      </g>
      <text x="248" y="196" className="map-label">resaltador</text>
      <line x1="108" y1="192" x2="256" y2="192" stroke="currentColor" strokeDasharray="3 3" />
      <text x="162" y="208" className="map-label">21 cm</text>
    </svg>
  );
}
