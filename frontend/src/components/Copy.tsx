import { copyText } from "../lib/clipboard";
import { Dialog } from "./Dialog";
import { Icon } from "./Icon";

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  return (
    <button
      type="button"
      className="icon-only"
      aria-label={label}
      title={label}
      onClick={() => void copyText(text)}
    >
      <Icon name="copy" />
    </button>
  );
}

export function Snippet({ text }: { text: string }) {
  return (
    <div className="snippet">
      <pre>{text}</pre>
      <CopyButton text={text} />
    </div>
  );
}

interface SecretProps {
  title: string;
  text: string;
  value: string;
  onClose: () => void;
}

/** For something that is shown only once, such as a temporary password. */
export function SecretDialog({ title, text, value, onClose }: SecretProps) {
  return (
    <Dialog onClose={onClose} label={title}>
      <h2>{title}</h2>
      <p>{text}</p>
      <pre>{value}</pre>
      <div className="choices">
        <button onClick={() => void copyText(value)}>Copy</button>
        <button className="main-action" onClick={onClose}>
          Done
        </button>
      </div>
    </Dialog>
  );
}
