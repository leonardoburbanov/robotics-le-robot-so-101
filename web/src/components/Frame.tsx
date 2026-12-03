import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** Fixed 4:3 box for the camera and MuJoCo images, with a fallback until data arrives. */
export function Frame({
  src,
  alt,
  fallback,
  className,
}: {
  src?: string | null;
  alt: string;
  fallback: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "relative aspect-[4/3] w-full overflow-hidden rounded-md border border-border bg-muted",
        className,
      )}
    >
      {src ? <img src={src} alt={alt} className="h-full w-full object-contain" /> : fallback}
    </div>
  );
}
