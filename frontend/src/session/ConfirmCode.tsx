import { useState } from "react";
import { api } from "../api/client";
import { CodeInput } from "../components/CodeInput";
import { Dialog } from "../components/Dialog";
import { useStore } from "../lib/store";
import { codeRequest, type CodeRequest } from "./confirm";

/** Opens when askForCode() is called. */
export function ConfirmCode() {
  const request = useStore(codeRequest);
  return request && <Question request={request} />;
}

function Question({ request }: { request: CodeRequest }) {
  const [error, setError] = useState("");
  const [isBusy, setBusy] = useState(false);
  const submit = async (code: string) => {
    setBusy(true);
    try {
      await api.POST("/api/session/confirm", { body: { code } });
      request.done();
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  };
  return (
    <Dialog onClose={request.cancel} label="Confirm that it is you">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!isBusy) void submit(String(new FormData(event.currentTarget).get("code")));
        }}
      >
        <h2>Confirm That It Is You</h2>
        <p className="soft">
          This change needs a code from your authenticator app. You are not asked again for ten
          minutes.
        </p>
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        <CodeInput />
        <div className="choices">
          <button type="button" onClick={request.cancel}>
            Cancel
          </button>
          <button type="submit" className="main-action" disabled={isBusy}>
            Confirm
          </button>
        </div>
      </form>
    </Dialog>
  );
}
