import { useState } from "react";
import { api, unwrap } from "../../api/client";
import { refresh } from "../../api/queries";
import { Dialog } from "../../components/Dialog";
import { parseEnv } from "../../lib/env";
import { plural } from "../../lib/format";
import { useAction } from "../../lib/hooks";
import { toast } from "../../lib/toast";
import { useSession } from "../../session/context";
import { changesFrom, mergeRows, nextId, toRows, type Env, type EnvRow } from "./env-rows";

/** Give it a new key when env changes, to start over with the saved values. */
export function EnvEditor({ app, env }: { app: string; env: Env }) {
  const { canEdit } = useSession();
  const { busy, run } = useAction();
  const [rows, setRows] = useState(() => toRows(env));
  const [isShown, setShown] = useState(false);
  const [isPasting, setPasting] = useState(false);
  const isHidden = Object.values(env).some((value) => value === null);

  const change = (id: number, part: Partial<EnvRow>) =>
    setRows(rows.map((row) => (row.id === id ? { ...row, ...part } : row)));
  const add = () => setRows([...rows, { id: nextId(rows), name: "", value: "", isSaved: false }]);

  const save = async () => {
    const body = changesFrom(env, rows);
    if (!body) {
      toast("Nothing to save");
      return;
    }
    const params = { path: { name: app } };
    const { notes } = await unwrap(api.POST("/api/apps/{name}/env", { params, body }));
    toast(["Settings saved", ...notes].join("\n"));
    await refresh("env", app);
  };

  return (
    <>
      <form
        className="cell"
        onSubmit={(event) => {
          event.preventDefault();
          void run(save);
        }}
      >
        {rows.length > 0 && !isHidden && (
          <label className="setting">
            <span>Show Values</span>
            <input
              type="checkbox"
              role="switch"
              className="switch"
              checked={isShown}
              onChange={(e) => setShown(e.target.checked)}
            />
          </label>
        )}
        {rows.map((row) => (
          <div key={row.id} className="pair">
            <input
              className="key mono"
              aria-label="Name"
              placeholder="NAME"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus={!row.isSaved && !row.name}
              readOnly={!canEdit || row.isSaved}
              value={row.name}
              onChange={(e) => change(row.id, { name: e.target.value })}
            />
            <input
              className="value mono"
              type={isShown ? "text" : "password"}
              aria-label={`Value of ${row.name || "new setting"}`}
              placeholder={isHidden ? "Hidden for readers" : "value"}
              autoComplete="off"
              spellCheck={false}
              readOnly={!canEdit}
              value={row.value}
              onChange={(e) => change(row.id, { value: e.target.value })}
            />
            {canEdit && (
              <button
                type="button"
                aria-label={`Remove ${row.name || "new setting"}`}
                onClick={() => setRows(rows.filter((r) => r.id !== row.id))}
              >
                Remove
              </button>
            )}
          </div>
        ))}
        {!rows.length && !canEdit && <p className="soft">None set.</p>}
        <div className="row">
          {canEdit && (
            <>
              <button type="button" onClick={add}>
                Add Variable
              </button>
              <button type="button" onClick={() => setPasting(true)}>
                Paste .env
              </button>
              <button className="main-action" type="submit" disabled={busy}>
                {busy ? "Saving…" : "Save and Restart"}
              </button>
            </>
          )}
        </div>
      </form>
      {isPasting && (
        <PasteDialog
          onClose={() => setPasting(false)}
          onPaste={(pasted) => setRows(mergeRows(rows, pasted))}
        />
      )}
    </>
  );
}

interface PasteProps {
  onClose: () => void;
  onPaste: (env: Record<string, string>) => void;
}

function PasteDialog({ onClose, onPaste }: PasteProps) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const fillIn = () => {
    try {
      const env = parseEnv(text);
      onPaste(env);
      toast(`${plural(Object.keys(env).length, "variable")} filled in. Save to use them.`);
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Dialog label="Paste a .env file" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          fillIn();
        }}
      >
        <h2>Paste a .env File</h2>
        <p>Matching names are replaced, new ones are added.</p>
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        <textarea
          rows={10}
          className="mono"
          spellCheck={false}
          aria-label=".env contents"
          placeholder="NAME=value"
          autoFocus
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="choices">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="main-action" type="submit">
            Fill In
          </button>
        </div>
      </form>
    </Dialog>
  );
}
