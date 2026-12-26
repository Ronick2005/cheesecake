import type { ButtonHTMLAttributes } from "react";
import { useAction } from "../lib/hooks";

interface Props extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "onClick"> {
  /** Shown while the action runs. */
  busy: string;
  action: () => Promise<unknown>;
}

/** A button for something that takes a moment. Ignores double clicks and reports problems. */
export function ActionButton({ busy, action, children, disabled, ...rest }: Props) {
  const { busy: isBusy, run } = useAction();
  return (
    <button type="button" {...rest} disabled={disabled || isBusy} onClick={() => void run(action)}>
      {isBusy ? busy : children}
    </button>
  );
}
