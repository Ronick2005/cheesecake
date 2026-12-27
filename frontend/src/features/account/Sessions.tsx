import { api, type Schemas } from "../../api/client";
import { refresh } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { Ago } from "../../components/Ago";
import { ConfirmButton } from "../../components/ConfirmButton";
import { Table } from "../../components/Table";
import { toast } from "../../lib/toast";

type Session = Schemas["SessionInfo"];

export function Sessions({ sessions }: { sessions: Session[] }) {
  const endOthers = async () => {
    await api.POST("/api/sessions/end-others");
    toast("All other sessions have ended");
    await refresh("security");
  };
  return (
    <section className="block">
      <header>
        <h2>Where You Are Signed In</h2>
      </header>
      <Table columns={["Device", "Address", "Last Used", ""]} empty="Nowhere.">
        {sessions.map((session) => (
          <tr key={session.id}>
            <td>
              <strong>{session.device}</strong>
              {session.kind === "terminal" && <span className="soft"> terminal</span>}
            </td>
            <td className="soft">{session.address}</td>
            <td>
              {session.current ? (
                <span className="status good">This one</span>
              ) : (
                <Ago at={session.used} />
              )}
            </td>
            <td className="end">{!session.current && <End session={session} />}</td>
          </tr>
        ))}
      </Table>
      {sessions.length > 1 && (
        <div className="row after">
          <ConfirmButton
            label="End All Others"
            title="End all other sessions?"
            text="Your other browsers and terminals are signed out at once. API tokens keep working."
            confirm="End Sessions"
            action={endOthers}
          />
        </div>
      )}
    </section>
  );
}

function End({ session }: { session: Session }) {
  const end = async () => {
    await api.DELETE("/api/sessions/{session_id}", {
      params: { path: { session_id: session.id } },
    });
    await refresh("security");
  };
  return (
    <ActionButton busy="Ending…" action={end} aria-label={`End the session on ${session.device}`}>
      End
    </ActionButton>
  );
}
