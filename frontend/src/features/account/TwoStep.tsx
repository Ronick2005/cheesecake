import { useState } from "react";
import { api, unwrap, type Schemas } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { Ago } from "../../components/Ago";
import { AppSetup } from "../../components/AppSetup";
import { ConfirmButton } from "../../components/ConfirmButton";
import { Dialog } from "../../components/Dialog";
import { RecoveryCodes } from "../../components/RecoveryCodes";
import { plural } from "../../lib/format";
import { useAction } from "../../lib/hooks";

export function TwoStep({ since, left }: { since: number; left: number }) {
  const [step, setStep] = useState<Schemas["SignInStep"] | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const start = async () => setStep(await unwrap(api.POST("/api/two-step/start")));
  const renew = async () => {
    setCodes((await unwrap(api.POST("/api/recovery-codes"))).codes);
    await refresh("security");
  };
  const replaced = async (fresh: string[]) => {
    setStep(null);
    setCodes(fresh);
    await refresh("security");
  };
  return (
    <section className="block">
      <header>
        <h2>Two-Step Sign-In</h2>
      </header>
      <div className="cell">
        <div className="setting">
          <div>
            <strong>Authenticator App</strong>
            <p className="soft small">
              Set up <Ago at={since} />
            </p>
          </div>
          <ActionButton busy="Opening…" action={start}>
            Change App
          </ActionButton>
        </div>
        <div className="setting">
          <div>
            <strong>Recovery Codes</strong>
            <p className={left > 2 ? "soft small" : "small serious"}>
              {left ? `${plural(left, "code")} left` : "None left. Make new ones now."}
            </p>
          </div>
          <ConfirmButton
            label="New Codes"
            title="Make new recovery codes?"
            text="The codes you saved before stop working."
            confirm="Make New Codes"
            action={renew}
          />
        </div>
      </div>
      {step && <NewApp step={step} onClose={() => setStep(null)} onDone={replaced} />}
      {codes && (
        <Dialog onClose={() => undefined} label="Recovery codes">
          <h2>Save Your Recovery Codes</h2>
          <RecoveryCodes codes={codes} onDone={() => setCodes(null)} />
        </Dialog>
      )}
    </section>
  );
}

interface NewAppProps {
  step: Schemas["SignInStep"];
  onClose: () => void;
  onDone: (codes: string[]) => Promise<void>;
}

function NewApp({ step, onClose, onDone }: NewAppProps) {
  const { busy, run } = useAction();
  const send = async (code: string) => {
    const body = { ticket: step.ticket, code };
    await onDone((await unwrap(api.POST("/api/two-step", { body }))).codes);
  };
  return (
    <Dialog onClose={onClose} label="Change your authenticator app">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const code = String(new FormData(event.currentTarget).get("code"));
          void run(() => send(code));
        }}
      >
        <h2>Change Your Authenticator App</h2>
        <AppSetup step={step} />
        <div className="choices">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="main-action" disabled={busy}>
            Use This App
          </button>
        </div>
      </form>
    </Dialog>
  );
}
