import { useState } from "react";

/** For a code from an authenticator app, or a recovery code. A full code is sent by itself. */
export function CodeInput({ allowRecovery = true }: { allowRecovery?: boolean }) {
  const [isRecovery, setRecovery] = useState(false);
  return (
    <div>
      <label className="field">
        {isRecovery ? "Recovery Code" : "Code"}
        <input
          key={String(isRecovery)}
          name="code"
          className="code-input"
          inputMode={isRecovery ? "text" : "numeric"}
          autoComplete={isRecovery ? "off" : "one-time-code"}
          autoCapitalize="none"
          spellCheck={false}
          maxLength={isRecovery ? 14 : 7}
          placeholder={isRecovery ? "xxxxx-xxxxx" : "123456"}
          required
          autoFocus
          onChange={(event) => {
            const isFull = !isRecovery && /^\d{6}$/.test(event.target.value);
            if (isFull) event.target.form?.requestSubmit();
          }}
        />
      </label>
      {allowRecovery && (
        <button type="button" className="link small" onClick={() => setRecovery(!isRecovery)}>
          {isRecovery ? "Use a Code from the App" : "Use a Recovery Code"}
        </button>
      )}
    </div>
  );
}
