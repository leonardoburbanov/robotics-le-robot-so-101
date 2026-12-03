import { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, KeyRound } from "lucide-react";

import { Step } from "@/components/Step";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiCall } from "@/lib/api";
import { useAction } from "@/lib/useAction";

type SettingsInfo = { openrouter: boolean; model: string; signup_url: string };

/** OpenRouter secret vault stored in .env. The key is never returned to the browser. */
export function Settings({ onSaved }: { onSaved: () => void }) {
  const [info, setInfo] = useState<SettingsInfo | null>(null);
  const [key, setKey] = useState("");
  const { run, pending } = useAction();

  useEffect(() => {
    apiCall<SettingsInfo>("GET", "/settings")
      .then(setInfo)
      .catch(() => setInfo(null));
  }, []);

  const save = () =>
    run(
      async () => {
        await apiCall("PUT", "/settings/openrouter", { key });
        setKey("");
        setInfo(await apiCall<SettingsInfo>("GET", "/settings"));
        onSaved();
      },
      {
        success: "Clave de OpenRouter guardada",
        description: "Guardada en .env (nunca se reenvía al navegador).",
      },
    );

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Step
        number="01 · SECRETO"
        title="Clave de OpenRouter"
        action={
          info?.openrouter ? (
            <Badge variant="outline" className="border-ok/40 text-ok">
              <CheckCircle2 className="mr-1 h-3 w-3" />
              Guardada
            </Badge>
          ) : (
            <Badge variant="outline">Sin clave</Badge>
          )
        }
      >
        <div className="space-y-2">
          <Label htmlFor="openrouter-key">API Key (sk-or-…)</Label>
          <Input
            id="openrouter-key"
            type="password"
            autoComplete="off"
            placeholder={info?.openrouter ? "•••••••• (pega una nueva para reemplazar)" : "sk-or-v1-..."}
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <p className="text-xs text-muted-foreground">
            Se almacena localmente en <span className="font-mono">.env</span> en la raíz del proyecto, fuera de git.
          </p>
        </div>
        <div className="flex gap-2">
          <Button className="btn-navbe border-0 font-semibold" disabled={!key.trim() || pending} onClick={() => void save()}>
            <KeyRound className="mr-1.5 h-4 w-4" />
            Guardar clave
          </Button>
        </div>
      </Step>

      <Step number="02 · MODELO IA" title="Cuenta y proveedor">
        <p className="text-muted-foreground">
          El cerebro de visión usa <span className="font-mono text-foreground">{info?.model ?? "—"}</span> a través de
          OpenRouter. Si todavía no tienes cuenta, créala y genera una clave en menos de un minuto.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" asChild>
            <a href={info?.signup_url ?? "https://openrouter.ai/"} target="_blank" rel="noreferrer">
              Crear cuenta en OpenRouter
              <ExternalLink className="ml-1.5 h-3.5 w-3.5" />
            </a>
          </Button>
          <Button variant="ghost" asChild>
            <a href="https://openrouter.ai/keys" target="_blank" rel="noreferrer">
              Generar API Key
              <ExternalLink className="ml-1.5 h-3.5 w-3.5" />
            </a>
          </Button>
        </div>
      </Step>
    </div>
  );
}
