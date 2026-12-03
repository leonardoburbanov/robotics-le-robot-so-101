import type { ReactNode } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** One numbered section of the panel, styled like the Navbe roster steps. */
export function Step({
  number,
  title,
  action,
  children,
  className,
}: {
  number: string;
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card className={cn("gap-4 py-5", className)}>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div className="space-y-1">
          <p className="font-mono text-xs tracking-wide text-muted-foreground">{number}</p>
          <CardTitle className="text-lg font-medium tracking-tight">{title}</CardTitle>
        </div>
        {action}
      </CardHeader>
      <CardContent className="space-y-3 text-sm leading-relaxed">{children}</CardContent>
    </Card>
  );
}
