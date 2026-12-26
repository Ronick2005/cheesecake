import { useEffect, useRef, type MouseEvent, type ReactNode } from "react";

interface Props {
  onClose: () => void;
  className?: string;
  label?: string;
  children: ReactNode;
}

/** A modal dialog. Render it to open it, stop rendering it to close it. */
export function Dialog({ onClose, className, label, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  const onClick = (event: MouseEvent) => {
    if (event.target === dialog.current) onClose(); // the backdrop
  };
  // Closing with Escape comes in as "cancel".
  return (
    <dialog
      ref={dialog}
      className={className}
      aria-label={label}
      onCancel={onClose}
      onClick={onClick}
    >
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}
