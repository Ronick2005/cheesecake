/** Asking for a fresh code, when the server wants one before a risky change. */

import { createStore } from "../lib/store";

export interface CodeRequest {
  done: () => void;
  cancel: () => void;
}

export const codeRequest = createStore<CodeRequest | null>(null);
let open: Promise<void> | null = null;

/** Resolves once the code was right. Rejects if the person cancels. */
export function askForCode(): Promise<void> {
  open ??= new Promise<void>((resolve, reject) => {
    codeRequest.set({ done: resolve, cancel: () => reject(new Error("Nothing was changed.")) });
  }).finally(() => {
    open = null;
    codeRequest.set(null);
  });
  return open;
}
