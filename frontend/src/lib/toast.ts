import { createStore } from "./store";

export interface ToastMessage {
  id: number;
  text: string;
  isError: boolean;
}

const VISIBLE_MS = 5000;
let nextId = 1;
export const toasts = createStore<ToastMessage[]>([]);

export const dismissToast = (id: number) =>
  toasts.set(toasts.get().filter((message) => message.id !== id));

export function toast(text: string): void {
  const id = nextId++;
  toasts.set([...toasts.get(), { id, text, isError: false }]);
  setTimeout(() => dismissToast(id), VISIBLE_MS);
}

/** Errors stay until someone closes them. */
export function toastError(error: unknown): void {
  const text = error instanceof Error ? error.message : String(error);
  toasts.set([...toasts.get(), { id: nextId++, text, isError: true }]);
}
