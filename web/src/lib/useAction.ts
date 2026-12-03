import { useCallback, useState } from "react";

import { botToast } from "@/lib/botToast";

type ActionMessages = {
  success?: string;
  description?: string;
};

/** Track one panel action: pending flag and automatic Bot toast alerts on success or failure. */
export function useAction() {
  const [pending, setPending] = useState(false);

  const run = useCallback(async (action: () => Promise<unknown>, messages?: ActionMessages) => {
    setPending(true);
    try {
      await action();
      if (messages?.success) {
        botToast.success(messages.success, messages.description);
      }
      return true;
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : String(caught);
      botToast.error("No se pudo ejecutar la acción", detail);
      return false;
    } finally {
      setPending(false);
    }
  }, []);

  return { run, pending };
}
