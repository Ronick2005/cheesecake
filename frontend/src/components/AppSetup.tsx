import { QRCodeSVG } from "qrcode.react";
import type { Schemas } from "../api/client";
import { CodeInput } from "./CodeInput";
import { Snippet } from "./Copy";

/** A QR code for an authenticator app, and a field for its first code. */
export function AppSetup({ step }: { step: Schemas["SignInStep"] }) {
  return (
    <>
      <ol className="soft instructions">
        <li>
          Open an authenticator app, such as Apple Passwords, Google Authenticator or 1Password.
        </li>
        <li>Scan this code with it.</li>
        <li>Type the six digits that it shows.</li>
      </ol>
      <div className="qr">
        <QRCodeSVG value={step.address} size={184} title="Code for your authenticator app" />
      </div>
      {/* Nobody can scan their own screen. */}
      <a className="button on-phone" href={step.address}>
        Open My Authenticator App
      </a>
      <details>
        <summary>I cannot scan it</summary>
        <p className="soft small">Type this key into the app instead:</p>
        <Snippet text={step.secret.replace(/(.{4})(?=.)/g, "$1 ")} />
      </details>
      <CodeInput allowRecovery={false} />
    </>
  );
}
