import type { ReactNode } from "react";
import { useAction } from "../lib/hooks";

interface Props {
  action: () => Promise<unknown>;
  submit: string;
  busy: string;
  className?: string;
  /** More buttons, next to the main one. */
  extra?: ReactNode;
  children: ReactNode;
}

/** A form with one main button. */
export function ActionForm({ action, submit, busy, className, extra, children }: Props) {
  const { busy: isBusy, run } = useAction();
  return (
    <form
      className={className}
      onSubmit={(event) => {
        event.preventDefault();
        void run(action);
      }}
    >
      {children}
      <div className="row">
        {extra}
        <button className="main-action" type="submit" disabled={isBusy}>
          {isBusy ? busy : submit}
        </button>
      </div>
    </form>
  );
}
