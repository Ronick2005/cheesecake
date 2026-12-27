import { useState, type ReactNode } from "react";
import { useAction } from "../lib/hooks";
import { Dialog } from "./Dialog";

interface Props {
  label: ReactNode;
  title: string;
  text: string;
  /** The button that goes ahead. */
  confirm: string;
  /** Has to be typed first. For what cannot be undone. */
  typed?: string;
  action: () => Promise<unknown>;
  className?: string;
  disabled?: boolean;
}

/** A button that asks before it acts. */
export function ConfirmButton({ label, className, disabled, ...question }: Props) {
  const [isOpen, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} disabled={disabled} onClick={() => setOpen(true)}>
        {label}
      </button>
      {isOpen && <Question {...question} onClose={() => setOpen(false)} />}
    </>
  );
}

type QuestionProps = Omit<Props, "label" | "className" | "disabled"> & { onClose: () => void };

function Question({ title, text, confirm, typed, action, onClose }: QuestionProps) {
  const { busy, run } = useAction();
  const [answer, setAnswer] = useState("");
  const submit = async () => {
    if (await run(action)) onClose();
  };
  return (
    <Dialog onClose={onClose} label={title}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <h2>{title}</h2>
        <p>{text}</p>
        {typed && (
          <label className="field">
            Type {typed} to confirm
            <input autoComplete="off" value={answer} onChange={(e) => setAnswer(e.target.value)} />
          </label>
        )}
        <div className="choices">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="danger" disabled={busy || (!!typed && answer !== typed)}>
            {busy ? "Working…" : confirm}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
