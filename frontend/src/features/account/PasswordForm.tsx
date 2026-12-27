import { useState } from "react";
import { api } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionForm } from "../../components/ActionForm";
import { Field } from "../../components/Field";
import { toast } from "../../lib/toast";

export function PasswordForm({ hasPassword }: { hasPassword: boolean }) {
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const change = async () => {
    await api.POST("/api/passwd", { body: { old, new: next } });
    setOld("");
    setNext("");
    toast(hasPassword ? "Password changed" : "Password set");
    await refresh("security");
  };
  const title = hasPassword ? "Change Password" : "Set a Password";
  return (
    <section className="block">
      <header>
        <h2>{title}</h2>
        <p className="soft">
          {hasPassword
            ? "This signs you out everywhere else and deletes your API tokens."
            : "You sign in with a connected account. A password is a second way in."}
        </p>
      </header>
      <ActionForm className="cell" action={change} submit={title} busy="Saving…">
        {hasPassword && (
          <Field label="Current Password">
            <input
              type="password"
              autoComplete="current-password"
              required
              value={old}
              onChange={(e) => setOld(e.target.value)}
            />
          </Field>
        )}
        <Field label="New Password" hint="At least 10 characters.">
          <input
            type="password"
            autoComplete="new-password"
            minLength={10}
            required
            value={next}
            onChange={(e) => setNext(e.target.value)}
          />
        </Field>
      </ActionForm>
    </section>
  );
}
