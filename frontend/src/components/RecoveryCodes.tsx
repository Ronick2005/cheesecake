import { copyText } from "../lib/clipboard";

function download(text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  link.download = "cheesecake-recovery-codes.txt";
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Shown once. Each code replaces the authenticator app one time. */
export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const text = codes.join("\n");
  return (
    <>
      <p className="soft">
        If you lose your phone, each of these signs you in once instead of the app. Keep them
        somewhere safe, but not on the phone. They are shown only now.
      </p>
      <pre className="codes" aria-label="Recovery codes">
        {text}
      </pre>
      <div className="choices">
        <button type="button" onClick={() => void copyText(text)}>
          Copy
        </button>
        <button type="button" onClick={() => download(`Cheesecake recovery codes\n\n${text}\n`)}>
          Download
        </button>
      </div>
      <button type="button" className="main-action" onClick={onDone}>
        I Have Saved Them
      </button>
    </>
  );
}
