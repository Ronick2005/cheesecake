import { useState, type ReactNode } from "react";
import { useAction } from "../lib/hooks";

interface Props {
  label: string;
  /** What it means right now. */
  about?: ReactNode;
  isOn: boolean;
  /** Runs at once. The switch goes back by itself if this fails. */
  onChange: (isOn: boolean) => Promise<unknown>;
}

/** Something that is on or off, and changes as soon as it is touched. */
export function Switch({ label, about, isOn, onChange }: Props) {
  const { busy, run } = useAction();
  const [wanted, setWanted] = useState(isOn); // shown while the server saves it
  return (
    <div>
      <label className="setting">
        <span>{label}</span>
        <input
          type="checkbox"
          role="switch"
          className="switch"
          checked={busy ? wanted : isOn}
          disabled={busy}
          onChange={(event) => {
            const next = event.target.checked;
            setWanted(next);
            void run(() => onChange(next));
          }}
        />
      </label>
      {about && <p className="soft small">{about}</p>}
    </div>
  );
}
