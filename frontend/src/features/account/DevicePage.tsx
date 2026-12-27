import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api } from "../../api/client";
import { deviceQuery } from "../../api/queries";
import { ActionButton } from "../../components/ActionButton";
import { Gate } from "../../components/Gate";
import { useTitle } from "../../lib/hooks";
import { useSession } from "../../session/context";

/** "ch login" opens this page to have a person approve the terminal. */
export function DevicePage() {
  const { code = "" } = useParams();
  const { me } = useSession();
  const request = useQuery(deviceQuery(code));
  const [isApproved, setApproved] = useState(false);
  useTitle("Terminal login");

  if (isApproved) {
    return (
      <Gate>
        <h1>Terminal Signed In</h1>
        <p>You can close this tab and go back to your terminal.</p>
        <Link to="/apps">Go to Your Apps</Link>
      </Gate>
    );
  }
  if (request.error) {
    return (
      <Gate>
        <h1>Terminal Login</h1>
        <p className="error">{request.error.message}</p>
        <Link to="/apps">Go to Your Apps</Link>
      </Gate>
    );
  }
  if (!request.data) return null;
  const approve = async () => {
    await api.POST("/api/device/{code}/approve", { params: { path: { code } } });
    setApproved(true);
  };
  return (
    <Gate>
      <h1>Is this your terminal?</h1>
      <p>A terminal wants to sign in as {me.user}. Check that it shows this code:</p>
      <div className="code">{code.toUpperCase()}</div>
      <p className="soft">
        The computer calls itself {request.data.host} and connects from {request.data.ip}. If you
        did not just run ch login, cancel: approving gives that computer access to your account.
      </p>
      <div className="choices">
        <ActionButton className="main-action" busy="Approving…" action={approve}>
          Approve Login
        </ActionButton>
        <Link className="button" to="/apps">
          Cancel
        </Link>
      </div>
    </Gate>
  );
}
