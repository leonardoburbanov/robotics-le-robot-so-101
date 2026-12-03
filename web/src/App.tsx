import "katex/dist/katex.min.css";
import { useCallback, useEffect, useRef, useState } from "react";
import { Compass, Eye, Gamepad2, KeyRound, Menu, Moon, Sun, Wrench } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Toaster } from "@/components/ui/sonner";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiCall } from "@/lib/api";
import { botToast } from "@/lib/botToast";
import type { SetupStatus, View } from "@/types";
import { Calibrate } from "@/views/Calibrate";
import { Journey } from "@/views/Journey";
import { Monitor } from "@/views/Monitor";
import { Settings } from "@/views/Settings";
import { Vision } from "@/views/Vision";
import { useLive } from "./useLive";

type Theme = "light" | "dark";

const VIEWS: { id: View; label: string; icon: typeof Compass }[] = [
  { id: "journey", label: "Misiones", icon: Compass },
  { id: "calibrate", label: "Taller", icon: Wrench },
  { id: "vision", label: "Ojo IA", icon: Eye },
  { id: "monitor", label: "Arena", icon: Gamepad2 },
  { id: "settings", label: "Ajustes", icon: KeyRound },
];

/** Read the screen from the URL hash so refresh and bookmarks land on the same tab. */
function readView(): View {
  const hash = window.location.hash.replace("#", "");
  return VIEWS.some((view) => view.id === hash) ? (hash as View) : "journey";
}

export default function App() {
  const { state, connected } = useLive();
  const [view, setView] = useState<View>(readView);
  const [menuOpen, setMenuOpen] = useState(false);
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.classList.contains("dark") ? "dark" : "light",
  );

  const prevJobRef = useRef<string | null>(null);
  const prevConnectedRef = useRef<boolean | null>(null);

  const refreshStatus = useCallback(() => {
    apiCall<SetupStatus>("GET", "/status")
      .then(setStatus)
      .catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    const onHash = () => setView(readView());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    window.localStorage.setItem("theme", theme);
  }, [theme]);

  useEffect(() => {
    if (connected) refreshStatus();
  }, [connected, refreshStatus]);

  // Bot alerts when the live WebSocket connects or drops.
  useEffect(() => {
    if (prevConnectedRef.current === null) {
      prevConnectedRef.current = connected;
      return;
    }
    if (connected && !prevConnectedRef.current) {
      botToast.success("LeRobot SO-101 conectado", "Socket en vivo activo en 127.0.0.1:8765");
    } else if (!connected && prevConnectedRef.current) {
      botToast.warning("Conexión perdida con la consola", "Reintentando conectar con so101.serve…");
    }
    prevConnectedRef.current = connected;
  }, [connected]);

  // Bot alerts when a backend robot job finishes or errors, then refresh setup progress.
  useEffect(() => {
    const runningName = state.job?.status === "running" ? state.job.name : null;
    const prevName = prevJobRef.current;
    if (prevName && !runningName) {
      if (state.job?.error) {
        botToast.error(`Paso ${prevName} detenido`, state.job.error);
      } else {
        botToast.success(`Misión ${prevName} completada`);
      }
      refreshStatus();
    }
    prevJobRef.current = runningName;
  }, [state.job, refreshStatus]);

  const go = (next: View) => {
    window.location.hash = next;
    setMenuOpen(false);
  };

  const completedCount = status
    ? [status.openrouter, status.profile, status.calib, status.tips, status.grasp].filter(Boolean).length
    : 0;

  return (
    <div className="mx-auto flex min-h-screen max-w-[1180px] flex-col gap-5 px-4 py-5 md:px-6">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-muted-foreground">
            <span className="inline-block h-2 w-2 rounded-full bg-cyan" />
            <span className="text-foreground">LeRobot SO-101</span>
            <span aria-hidden="true">/</span>
            <span className="text-soft">LVL {completedCount}/5</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
            Navbe <span className="navbe-grad-text">Robots</span>
          </h1>
          <p className="text-sm text-muted-foreground">
            De la caja a la mesa: calibra tu LeRobot SO-101, prueba su visión y activa el modo autónomo.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Badge variant={connected ? "outline" : "secondary"} className={connected ? "border-ok/50 text-ok" : ""}>
            <span
              className={`mr-1.5 inline-block h-2 w-2 rounded-full ${connected ? "bg-ok" : "bg-muted-foreground"}`}
            />
            {connected ? "online" : "offline"}
            {state.demo ? " · demo" : ""}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            aria-label={`cambiar a modo ${theme === "light" ? "oscuro" : "claro"}`}
          >
            {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
          </Button>
        </div>
      </header>

      <nav className="hidden md:block" aria-label="secciones">
        <Tabs value={view} onValueChange={(value) => go(value as View)}>
          <TabsList className="border border-border bg-secondary">
            {VIEWS.map((item) => {
              const Icon = item.icon;
              return (
                <TabsTrigger key={item.id} value={item.id} className="gap-1.5">
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </TabsTrigger>
              );
            })}
          </TabsList>
        </Tabs>
      </nav>

      <div className="flex items-center justify-between md:hidden">
        <p className="font-mono text-xs uppercase tracking-wide text-soft">
          {VIEWS.find((item) => item.id === view)?.label}
        </p>
        <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
          <SheetTrigger asChild>
            <Button variant="outline" size="sm" className="border-callline">
              <Menu className="mr-1.5 h-4 w-4" />
              Menú
            </Button>
          </SheetTrigger>
          <SheetContent side="left">
            <SheetHeader>
              <SheetTitle>Navbe Robots · LeRobot SO-101</SheetTitle>
            </SheetHeader>
            <ul className="flex flex-col gap-1 px-4">
              {VIEWS.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.id}>
                    <Button
                      variant={item.id === view ? "secondary" : "ghost"}
                      className="w-full justify-start gap-2"
                      onClick={() => go(item.id)}
                    >
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </Button>
                  </li>
                );
              })}
            </ul>
          </SheetContent>
        </Sheet>
      </div>

      <main>
        {view === "journey" && <Journey status={status} connected={connected} joints={state.joints} onNavigate={go} />}
        {view === "calibrate" && <Calibrate state={state} connected={connected} status={status} />}
        {view === "vision" && <Vision state={state} connected={connected} />}
        {view === "monitor" && <Monitor state={state} connected={connected} status={status} onNavigate={go} />}
        {view === "settings" && <Settings onSaved={refreshStatus} />}
      </main>

      <Toaster theme={theme} />
    </div>
  );
}
