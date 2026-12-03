import { Toaster as Sonner, type ToasterProps } from "sonner";

/** Sonner host for Navbe Robots Bot alert toasts. */
export function Toaster({ theme = "dark", ...props }: ToasterProps) {
  return <Sonner theme={theme} position="bottom-right" {...props} />;
}
