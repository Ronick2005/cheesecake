import { useState } from "react";
import { api, unwrap } from "../../api/client";
import { ActionForm } from "../../components/ActionForm";
import { Field } from "../../components/Field";
import { Frame, PageHead } from "../../components/Frame";
import { toast } from "../../lib/toast";
import { useSession } from "../../session/context";
import { sessionToken, signOut } from "../../session/token";
import { InstallSteps } from "./InstallSteps";

export function AccountPage() {
  const { me } = useSession();
  return (
    <Frame title="Account">
      <PageHead title={me.user}>
        <button onClick={signOut}>Sign Out</button>
      </PageHead>
      <section className="block">
        <h2>Change Password</h2>
        <p className="soft">This signs you out everywhere, including your terminals.</p>
        <PasswordForm />
      </section>
      <section className="block">
        <h2>Use It from Your Terminal</h2>
        <div className="cell">
          <InstallSteps />
        </div>
      </section>
    </Frame>
  );
}

function PasswordForm() {
  const { me } = useSession();
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const change = async () => {
    await api.POST("/api/passwd", { body: { old, new: next } });
    const body = { user: me.user, password: next };
    const { token } = await unwrap(api.POST("/api/login", { body }));
    toast("Password changed");
    sessionToken.set(token);
  };
  return (
    <ActionForm className="cell" action={change} submit="Change Password" busy="Changing…">
      <Field label="Current Password">
        <input
          type="password"
          autoComplete="current-password"
          required
          value={old}
          onChange={(e) => setOld(e.target.value)}
        />
      </Field>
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
  );
}
