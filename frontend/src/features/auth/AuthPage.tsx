import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { useMatch, useNavigate } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { configQuery, inviteQuery } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { AppSetup } from "../../components/AppSetup";
import { CodeInput } from "../../components/CodeInput";
import { Field } from "../../components/Field";
import { Gate } from "../../components/Gate";
import { RecoveryCodes } from "../../components/RecoveryCodes";
import { aOrAn } from "../../lib/format";
import { useTitle } from "../../lib/hooks";
import { useStore } from "../../lib/store";
import { firstStep } from "../../session/first-step";
import { takeKeys } from "../../session/keys";
import { tenantSlug } from "../../session/tenant";
import { goTo, PROVIDERS, type Provider } from "./providers";

type Invite = Schemas["InviteInfo"] | undefined;
type Step = Schemas["SignInStep"];
type Send = (form: FormData) => Promise<void>;

/** Signing in and signing up. Invite and terminal links also land here first. */
export function AuthPage() {
  const code = useMatch("/invite/:code")?.params.code;
  const isTerminal = !!useMatch("/device/:code");
  const step = useStore(firstStep);
  const config = useQuery(configQuery);
  const invite = useQuery({ ...inviteQuery(code ?? ""), enabled: !!code });
  if (config.isLoading || invite.isLoading) return null;
  const entry = {
    code: invite.data ? code : undefined,
    invite: invite.data,
    signup: config.data?.signup ?? "approval",
  };
  if (step?.step === "code") return <CodeForm step={step} />;
  if (step?.step === "setup") return <SetupForm step={step} />;
  if (step?.step === "signup") return <NameForm step={step} {...entry} />;
  return (
    <PasswordForm
      {...entry}
      problem={invite.error?.message}
      isTerminal={isTerminal}
      providers={config.data?.providers ?? []}
    />
  );
}

/** The frame of every step: a title, what it is for, a form and its problems. */
function StepForm(props: {
  title: string;
  about: string;
  submit: string;
  send: Send;
  problem?: string;
  children: ReactNode;
  below?: ReactNode;
}) {
  const [error, setError] = useState(props.problem);
  const [isBusy, setBusy] = useState(false);
  useTitle(props.title);
  const run = async (form: FormData) => {
    setBusy(true);
    setError(undefined);
    try {
      await props.send(form);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };
  return (
    <Gate>
      <h1>{props.title}</h1>
      <p className="soft">{props.about}</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!isBusy) void run(new FormData(event.currentTarget));
        }}
      >
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        {props.children}
        <button className="main-action" type="submit" disabled={isBusy}>
          {props.submit}
        </button>
      </form>
      {props.below}
    </Gate>
  );
}

const textOf = (form: FormData, name: string) => String(form.get(name) ?? "");
const startOver = () => firstStep.set(null);
const StartOver = () => (
  <button className="link" type="button" onClick={startOver}>
    Start Over
  </button>
);

// ---- the first step

function useSignUp() {
  const navigate = useNavigate();
  return async (body: Schemas["SignupRequest"]) => {
    const step = await unwrap(api.POST("/api/signup", { body }));
    if (body.invite) void navigate("/apps", { replace: true }); // it has been used by now
    tenantSlug.set(null);
    firstStep.set(step);
  };
}

interface Entry {
  code: string | undefined;
  invite: Invite;
  signup: Schemas["ServerConfig"]["signup"];
}

interface PasswordFormProps extends Entry {
  problem: string | undefined;
  isTerminal: boolean;
  providers: Provider[];
}

function PasswordForm({ code, invite, signup, ...rest }: PasswordFormProps) {
  const { problem, isTerminal, providers } = rest;
  const [isNew, setNew] = useState(!!invite);
  const signUp = useSignUp();
  const isClosed = signup === "closed" && !invite;
  const send: Send = async (form) => {
    const user = textOf(form, "username").trim();
    const password = textOf(form, "password");
    if (isNew) {
      const place = { invite: code ?? "", tenant: textOf(form, "organization") };
      const body = { user, password, ticket: "", ...place };
      await signUp(body);
    } else {
      const body = { user, password, terminal: "" };
      firstStep.set(await unwrap(api.POST("/api/login", { body })));
    }
  };
  const title = invite ? `Join ${invite.tenant}` : isNew ? "Create Your Account" : "Sign In";
  return (
    <StepForm
      title={title}
      about={explain(invite, isNew, isTerminal)}
      submit={isNew ? "Create Account" : "Sign In"}
      send={send}
      problem={problem}
      below={
        <>
          {providers.length > 0 && <Providers providers={providers} />}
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
        </>
      }
    >
      <NameField isNew={isNew} />
      <Field label="Password" hint={isNew && "At least 10 characters."}>
        <input
          name="password"
          type="password"
          autoComplete={isNew ? "new-password" : "current-password"}
          minLength={isNew ? 10 : undefined}
          required
        />
      </Field>
      {isNew && !invite && <TenantField signup={signup} />}
    </StepForm>
  );
}

function Providers({ providers }: { providers: Provider[] }) {
  return (
    <div className="providers">
      {providers.map((provider) => (
        <ActionButton key={provider} busy="Opening…" action={() => goTo(provider, false)}>
          Continue with {PROVIDERS[provider]}
        </ActionButton>
      ))}
    </div>
  );
}

function NameField({ isNew, suggestion }: { isNew: boolean; suggestion?: string }) {
  return (
    <Field label="Username" hint={isNew && "Lowercase letters, digits and dashes."}>
      <input
        name="username"
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        defaultValue={suggestion}
        required
        autoFocus
      />
    </Field>
  );
}

function TenantField({ signup }: Pick<Entry, "signup">) {
  const approval = " The server admin approves new tenants before they can deploy.";
  return (
    <Field
      label="Tenant Name"
      hint={`Your team, company or project.${signup === "approval" ? approval : ""}`}
    >
      <input
        name="organization"
        autoComplete="organization"
        minLength={2}
        maxLength={40}
        required
      />
    </Field>
  );
}

/** Someone from GitHub or Google whom this server does not know yet. */
function NameForm({ step, code, invite, signup }: Entry & { step: Step }) {
  const signUp = useSignUp();
  if (signup === "closed" && !invite) {
    return (
      <Gate>
        <h1>No Account Here Yet</h1>
        <p>
          Nobody here has connected {step.account}. If you have an account, sign in with your
          password and connect it on the Account page. New accounts need an invite link.
        </p>
        <StartOver />
      </Gate>
    );
  }
  const send: Send = async (form) => {
    const user = textOf(form, "username").trim();
    const place = { invite: code ?? "", tenant: textOf(form, "organization") };
    const body = { user, password: "", ticket: step.ticket, ...place };
    await signUp(body);
  };
  return (
    <StepForm
      title={invite ? `Join ${invite.tenant}` : "Create Your Account"}
      about={`You sign in with ${step.account}. If you already have an account here, sign in with your password first and connect it on the Account page.`}
      submit="Create Account"
      send={send}
      below={<StartOver />}
    >
      <NameField isNew suggestion={step.suggestion} />
      {!invite && <TenantField signup={signup} />}
    </StepForm>
  );
}

// ---- the second step

const sendCode = (ticket: string, form: FormData) =>
  unwrap(api.POST("/api/login/code", { body: { ticket, code: textOf(form, "code") } }));

function arrive(keys: Schemas["Keys"] | null | undefined) {
  startOver();
  if (keys) takeKeys(keys);
}

function CodeForm({ step }: { step: Step }) {
  return (
    <StepForm
      title="Enter Your Code"
      about="Open your authenticator app and type the code for Cheesecake."
      submit="Sign In"
      send={async (form) => arrive((await sendCode(step.ticket, form)).keys)}
      below={<StartOver />}
    >
      <CodeInput />
    </StepForm>
  );
}

function SetupForm({ step }: { step: Step }) {
  const [done, setDone] = useState<Schemas["SignedIn"] | null>(null);
  useTitle("Protect Your Account");
  if (done) {
    return (
      <Gate>
        <h1>Save Your Recovery Codes</h1>
        <RecoveryCodes codes={done.recovery_codes} onDone={() => arrive(done.keys)} />
      </Gate>
    );
  }
  return (
    <StepForm
      title="Protect Your Account"
      about="Signing in here takes two steps: your password, GitHub or Google first, then a code from an app on your phone."
      submit="Continue"
      send={async (form) => setDone(await sendCode(step.ticket, form))}
      below={<StartOver />}
    >
      <AppSetup step={step} />
    </StepForm>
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
