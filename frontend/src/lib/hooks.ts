import { useCallback, useEffect, useRef, useState } from "react";
import { toastError } from "./toast";

/** Runs one thing at a time and shows what went wrong. Resolves to whether it worked. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const run = useCallback(async (action: () => Promise<unknown>): Promise<boolean> => {
    if (running.current) return false;
    running.current = true;
    setBusy(true);
    try {
      await action();
      return true;
    } catch (error) {
      toastError(error);
      return false;
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, run };
}

export function useTitle(title: string): void {
  useEffect(() => {
    document.title = title ? `${title} - Cheesecake` : "Cheesecake";
  }, [title]);
}
