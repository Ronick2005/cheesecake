import { useQuery } from "@tanstack/react-query";
import { securityQuery } from "../../api/queries";
import { Frame, PageHead } from "../../components/Frame";
import { QueryState } from "../../components/QueryState";
import { SecurityLog } from "../../components/SecurityLog";
import { useSession } from "../../session/context";
import { signOut } from "../../session/keys";
import { ApiTokens } from "./ApiTokens";
import { ConnectedAccounts } from "./ConnectedAccounts";
import { InstallSteps } from "./InstallSteps";
import { PasswordForm } from "./PasswordForm";
import { Sessions } from "./Sessions";
import { TwoStep } from "./TwoStep";

export function AccountPage() {
  const { me } = useSession();
  const security = useQuery(securityQuery);
  return (
    <Frame title="Account">
      <PageHead title={me.user}>
        <button onClick={() => void signOut()}>Sign Out</button>
      </PageHead>
      <QueryState query={security}>
        {(data) => (
          <>
            <TwoStep since={data.two_step_since} left={data.recovery_left} />
            <PasswordForm hasPassword={data.has_password} />
            <ConnectedAccounts connected={data.connected} />
            <Sessions sessions={data.sessions} />
            <ApiTokens tokens={data.tokens} />
            <section className="block">
              <header>
                <h2>Security Log</h2>
                <p className="soft">
                  If you see something that was not you, change your password. That signs out
                  everyone else.
                </p>
              </header>
              <SecurityLog events={data.events} empty="Nothing yet." />
            </section>
          </>
        )}
      </QueryState>
      <section className="block">
        <header>
          <h2>Use It from Your Terminal</h2>
        </header>
        <div className="cell">
          <InstallSteps />
        </div>
      </section>
    </Frame>
  );
}
