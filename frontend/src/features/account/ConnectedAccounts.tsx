import { api, type Schemas } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { Ago } from "../../components/Ago";
import { ConfirmButton } from "../../components/ConfirmButton";
import { useSession } from "../../session/context";
import { goTo, PROVIDERS, type Provider } from "../auth/providers";

type Connected = Schemas["ConnectedAccount"];

export function ConnectedAccounts({ connected }: { connected: Connected[] }) {
  const { config } = useSession();
  const shown = (Object.keys(PROVIDERS) as Provider[]).filter(
    (p) => config.providers.includes(p) || connected.some((c) => c.provider === p),
  );
  if (!shown.length) return null;
  return (
    <section className="block">
      <header>
        <h2>Connected Accounts</h2>
        <p className="soft">
          Sign in with these instead of your password. The code is still needed.
        </p>
      </header>
      <div className="cell">
        {shown.map((provider) => (
          <Account
            key={provider}
            provider={provider}
            account={connected.find((c) => c.provider === provider)}
          />
        ))}
      </div>
    </section>
  );
}

function Account({ provider, account }: { provider: Provider; account: Connected | undefined }) {
  const label = PROVIDERS[provider];
  const disconnect = async () => {
    await api.DELETE("/api/connected/{provider}", { params: { path: { provider } } });
    await refresh("security");
  };
  return (
    <div className="setting">
      <div>
        <strong>{label}</strong>
        <p className="soft small">
          {account ? (
            <>
              {account.name}, connected <Ago at={account.created} />
            </>
          ) : (
            "Not connected"
          )}
        </p>
      </div>
      {account ? (
        <ConfirmButton
          label="Disconnect"
          title={`Disconnect ${label}?`}
          text={`${account.name} can no longer sign in as you.`}
          confirm="Disconnect"
          action={disconnect}
        />
      ) : (
        <ActionButton busy="Opening…" action={() => goTo(provider, true)}>
          Connect
        </ActionButton>
      )}
    </div>
  );
}
