import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useMatch, useNavigate } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { configQuery, inviteQuery } from "../../api/queries";
import { Field } from "../../components/Field";
import { Gate } from "../../components/Gate";
import { aOrAn } from "../../lib/format";
import { useTitle } from "../../lib/hooks";
import { sessionToken, tenantSlug } from "../../session/token";

type Invite = Schemas["InviteInfo"] | undefined;

/** Signing in and signing up. Invite and terminal links also land here first. */
export function AuthPage() {
  const code = useMatch("/invite/:code")?.params.code;
  const isTerminal = !!useMatch("/device/:code");
  const config = useQuery(configQuery);
  const invite = useQuery({ ...inviteQuery(code ?? ""), enabled: !!code });
  if (config.isLoading || invite.isLoading) return null;
  return (
    <AuthForm
      code={invite.data ? code : undefined}
      invite={invite.data}
      problem={invite.error?.message}
      isTerminal={isTerminal}
      signup={config.data?.signup ?? "approval"}
    />
  );
}

interface FormProps {
  code: string | undefined;
  invite: Invite;
  problem: string | undefined;
  isTerminal: boolean;
  signup: Schemas["ServerConfig"]["signup"];
}

function AuthForm({ code, invite, problem, isTerminal, signup }: FormProps) {
  const [isNew, setNew] = useState(!!invite);
  const [error, setError] = useState(problem);
  const [isBusy, setBusy] = useState(false);
  const navigate = useNavigate();
  const isClosed = signup === "closed" && !invite;
  const action = isNew ? "Create Account" : "Sign In";
  useTitle(isNew ? "Create Your Account" : "Sign In");

  const submit = async (form: FormData) => {
    const text = (name: string) => String(form.get(name) ?? "");
    const user = text("username").trim();
    const password = text("password");
    setBusy(true);
    setError(undefined);
    try {
      const place = code
        ? { invite: code, tenant: "" }
        : { tenant: text("organization"), invite: "" };
      const answer = await (isNew
        ? unwrap(api.POST("/api/signup", { body: { user, password, ...place } }))
        : unwrap(api.POST("/api/login", { body: { user, password } })));
      if (isNew && code) void navigate("/apps"); // signing up has already used the invite
      if (isNew) tenantSlug.set(null);
      sessionToken.set(answer.token);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <Gate>
      <h1>{invite ? `Join ${invite.tenant}` : isNew ? "Create Your Account" : "Sign In"}</h1>
      <p className="soft">{explain(invite, isNew, isTerminal)}</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit(new FormData(event.currentTarget));
        }}
      >
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        <Field label="Username" hint={isNew && "Lowercase letters, digits and dashes."}>
          <input
            name="username"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            autoFocus
          />
        </Field>
        <Field label="Password" hint={isNew && "At least 10 characters."}>
          <input
            name="password"
            type="password"
            autoComplete={isNew ? "new-password" : "current-password"}
            minLength={isNew ? 10 : undefined}
            required
          />
        </Field>
        {isNew && !invite && (
          <Field
            label="Tenant Name"
            hint={`Your team, company or project.${
              signup === "approval"
                ? " The server admin approves new tenants before they can deploy."
                : ""
            }`}
          >
            <input
              name="organization"
              autoComplete="organization"
              minLength={2}
              maxLength={40}
              required
            />
          </Field>
        )}
        <button className="main-action" type="submit" disabled={isBusy}>
          {action}
        </button>
      </form>
      {isClosed ? (
        <p className="soft">New accounts need an invite link from a tenant owner.</p>
      ) : (
        <p>
          {isNew ? "Already have an account? " : "New here? "}
          <button className="link" type="button" onClick={() => setNew(!isNew)}>
            {isNew ? "Sign In" : "Create an Account"}
          </button>
        </p>
      )}
    </Gate>
  );
}

function explain(invite: Invite, isNew: boolean, isTerminal: boolean): string {
  if (invite) {
    const next = isNew ? "Create an account to join." : "Sign in to join.";
    return `${invite.by} invited you as ${aOrAn(invite.role)} ${invite.role}. ${next}`;
  }
  if (isTerminal) return "Then you can approve the login from your terminal.";
  return isNew
    ? "You get your own tenant: a private space for your apps, which you can invite others to."
    : "Manage your apps on this server.";
}
