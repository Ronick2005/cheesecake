import { Outlet } from "react-router";
import { ProjectProvider } from "../features/deploy/ProjectProvider";
import { AuthPage } from "../features/auth/AuthPage";
import { useStore } from "../lib/store";
import { SessionProvider } from "./SessionProvider";
import { sessionToken } from "./token";

export function Root() {
  const token = useStore(sessionToken);
  if (!token) return <AuthPage />;
  return (
    <SessionProvider key={token}>
      <ProjectProvider>
        <Outlet />
      </ProjectProvider>
    </SessionProvider>
  );
}
