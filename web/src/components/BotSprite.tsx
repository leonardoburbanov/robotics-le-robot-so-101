import { useId } from "react";

export type BotMood = "happy" | "neutral" | "sad" | "gone" | "won";

function FriendlyEye({
  cx,
  cy,
  mood,
  led,
  side,
}: {
  cx: number;
  cy: number;
  mood: BotMood;
  led: string;
  side: "left" | "right";
}) {
  if (mood === "happy" || mood === "won") {
    return (
      <g>
        <path
          d={`M${cx - 8} ${cy + 2} Q${cx} ${cy - 9} ${cx + 8} ${cy + 2}`}
          fill="none"
          stroke={led}
          strokeWidth="4"
          strokeLinecap="round"
        />
        <circle cx={cx + (side === "left" ? -5 : 5)} cy={cy + 9} r="3.8" fill="#f0a890" opacity=".45" />
      </g>
    );
  }

  if (mood === "sad") {
    const brow = side === "left" ? `M${cx - 8} ${cy - 7} L${cx + 5} ${cy - 10}` : `M${cx - 5} ${cy - 10} L${cx + 8} ${cy - 7}`;
    return (
      <g>
        <circle cx={cx} cy={cy + 1} r="8.5" fill={led} opacity=".22" />
        <circle cx={cx} cy={cy + 1} r="6.8" fill={led} />
        <circle cx={cx} cy={cy + 1.5} r="3.4" fill="#090c14" />
        <circle cx={cx - 2.3} cy={cy - 1.5} r="2" fill="#ffffff" opacity=".9" />
        <path d={brow} stroke="#0f1420" strokeWidth="3" strokeLinecap="round" />
        {side === "right" && <path className="tear" d={`M${cx + 6} ${cy + 8}q2.5 4.5 0 7.5q-2.5-3 0-7.5z`} fill="#7ec3e6" />}
      </g>
    );
  }

  if (mood === "gone") {
    return (
      <line x1={cx - 6} y1={cy} x2={cx + 6} y2={cy} stroke={led} strokeWidth="3" strokeLinecap="round" opacity=".55" />
    );
  }

  // Warm, friendly default eye: glowing LED iris + big double catchlights
  return (
    <g>
      <circle cx={cx} cy={cy} r="9.5" fill={led} opacity=".18" />
      <circle cx={cx} cy={cy} r="7.5" fill={led} />
      <circle cx={cx} cy={cy} r="3.8" fill="#090c14" />
      <circle cx={cx - 2.6} cy={cy - 2.8} r="2.3" fill="#ffffff" opacity=".95" />
      <circle cx={cx + 2.4} cy={cy + 2.5} r="1.1" fill="#ffffff" opacity=".75" />
    </g>
  );
}

/** Friendly Reachy-Mini-inspired companion robot sprite for Navbe Robots alerts and onboarding. */
export function BotSprite({
  tint = "#7ec3e6",
  mood = "neutral",
  size = 64,
  label,
}: {
  tint?: string;
  mood?: BotMood;
  size?: number;
  label?: string;
}) {
  const uid = useId().replace(/:/g, "");
  const headId = `head-${uid}`;
  const bodyId = `body-${uid}`;
  const screenId = `screen-${uid}`;

  const led = mood === "won" ? "#58c08a" : mood === "sad" ? "#e39a74" : mood === "happy" ? "#7ec3e6" : tint;
  const earTilt = mood === "won" ? 12 : mood === "happy" ? 16 : mood === "sad" ? 42 : mood === "gone" ? 56 : 20;

  return (
    <svg
      className={`sprite sprite--${mood}`}
      viewBox="-8 -10 136 130"
      width={size}
      height={size}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <defs>
        {/* Warm matte pearl shell */}
        <radialGradient id={headId} cx="36%" cy="26%" r="74%">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="56%" stopColor="#eef2fa" />
          <stop offset="88%" stopColor="#c9d3e6" />
          <stop offset="100%" stopColor="#9aa7c2" />
        </radialGradient>

        {/* Smooth rounded torso gradient */}
        <linearGradient id={bodyId} x1="15%" y1="0%" x2="85%" y2="100%">
          <stop offset="0%" stopColor="#f5f7fc" />
          <stop offset="60%" stopColor="#d4dceb" />
          <stop offset="100%" stopColor="#95a2bd" />
        </linearGradient>

        {/* Glossy dark glass face screen */}
        <radialGradient id={screenId} cx="38%" cy="25%" r="75%">
          <stop offset="0%" stopColor="#1b2234" />
          <stop offset="65%" stopColor="#0e121c" />
          <stop offset="100%" stopColor="#07090f" />
        </radialGradient>
      </defs>

      {/* Soft ambient shadow */}
      <ellipse className="sprite__shadow" cx="60" cy="113" rx="30" ry="4.5" fill="#000000" opacity=".38" />
      <ellipse cx="60" cy="113" rx="18" ry="2.5" fill={led} opacity=".28" />

      <g className="sprite__body">
        {/* Cute rounded Reachy-style antennas */}
        <g transform={`rotate(${-earTilt} 40 24)`}>
          <rect x="36.5" y="2" width="7" height="24" rx="3.5" fill={`url(#${headId})`} stroke="#9aa7c2" strokeWidth="0.9" />
          <circle cx="40" cy="2" r="4.2" fill={led} />
          <circle cx="38.8" cy="0.8" r="1.3" fill="#ffffff" opacity=".8" />
        </g>

        <g transform={`rotate(${earTilt} 80 24)`}>
          <rect x="76.5" y="2" width="7" height="24" rx="3.5" fill={`url(#${headId})`} stroke="#9aa7c2" strokeWidth="0.9" />
          <circle cx="80" cy="2" r="4.2" fill={led} />
          <circle cx="78.8" cy="0.8" r="1.3" fill="#ffffff" opacity=".8" />
        </g>

        {/* Little friendly side flippers / arms */}
        <ellipse cx="26" cy="92" rx="7" ry="12" fill={`url(#${bodyId})`} stroke="#9aa7c2" strokeWidth="0.9" transform="rotate(16 26 92)" />
        <ellipse cx="94" cy="92" rx="7" ry="12" fill={`url(#${bodyId})`} stroke="#9aa7c2" strokeWidth="0.9" transform="rotate(-16 94 92)" />

        {/* Compact rounded body tucked smoothly under the head */}
        <path
          d="M32 82 C32 76 44 74 60 74 C76 74 88 76 88 82 L86 101 C85 108 74 111 60 111 C46 111 35 108 34 101 Z"
          fill={`url(#${bodyId})`}
          stroke="#9aa7c2"
          strokeWidth="1"
        />

        {/* Subtle glowing heart/status pill on chest */}
        <rect x="51" y="92" width="18" height="5" rx="2.5" fill="#101521" />
        <rect x="53.5" y="93.3" width="13" height="2.4" rx="1.2" fill={led} />

        {/* Plump, friendly rounded head */}
        <rect
          x="16"
          y="19"
          width="88"
          height="62"
          rx="30"
          fill={`url(#${headId})`}
          stroke="#9aa7c2"
          strokeWidth="1.1"
        />

        {/* Glossy dark visor screen */}
        <rect
          x="24"
          y="27"
          width="72"
          height="46"
          rx="22"
          fill={`url(#${screenId})`}
          stroke="#2d364d"
          strokeWidth="1.3"
        />

        {/* Expressive eyes */}
        <FriendlyEye cx={45} cy={49} mood={mood} led={led} side="left" />
        <FriendlyEye cx={75} cy={49} mood={mood} led={led} side="right" />

        {/* Cute friendly mouth */}
        {mood === "sad" ? (
          <path d="M54 63 Q60 59 66 63" fill="none" stroke={led} strokeWidth="2.4" strokeLinecap="round" opacity=".85" />
        ) : mood === "gone" ? (
          <line x1="56" y1="62" x2="64" y2="62" stroke={led} strokeWidth="2.2" strokeLinecap="round" opacity=".5" />
        ) : (
          <path d="M53 60 Q60 66 67 60" fill="none" stroke={led} strokeWidth="2.6" strokeLinecap="round" />
        )}

        {/* Soft glass shine on visor & top shell */}
        <path
          d="M34 31 Q50 28 66 30"
          stroke="#ffffff"
          strokeWidth="2"
          strokeLinecap="round"
          fill="none"
          opacity=".2"
        />
        <path
          d="M33 23 Q50 19 69 22"
          stroke="#ffffff"
          strokeWidth="2.5"
          strokeLinecap="round"
          fill="none"
          opacity=".85"
        />
      </g>
    </svg>
  );
}
