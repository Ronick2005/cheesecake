import { useQuery } from "@tanstack/react-query";
import { Outlet, useMatch } from "react-router";
import { Gate } from "../components/Gate";
import { ProjectProvider } from "../features/deploy/ProjectProvider";
import { AuthPage } from "../features/auth/AuthPage";
import { Returning } from "../features/auth/Returning";
import { useStore } from "../lib/store";
import { SessionProvider } from "./SessionProvider";
import { renewKeys, signedIn } from "./keys";

export function Root() {
  const isIn = useStore(signedIn);
  const isReturning = !!useMatch("/connected");
  if (isIn === null) return <Opening />;
  if (isReturning) return <Returning />;
  if (!isIn) return <AuthPage />;
  return (
    <SessionProvider>
      <ProjectProvider>
        <Outlet />
      </ProjectProvider>
    </SessionProvider>
  );
}

/** A page that was just opened does not know yet whether someone is signed in. */
function Opening() {
  const question = useQuery({
    queryKey: ["opening"],
    queryFn: () => renewKeys().then(() => true),
    gcTime: 0,
  });
  if (!question.error) return null;
  return (
    <Gate>
      <h1>Cannot Reach the Server</h1>
      <p className="soft">Check that it is on and that you are connected.</p>
      <button className="main-action" onClick={() => void question.refetch()}>
        Try Again
      </button>
    </Gate>
  );
}
