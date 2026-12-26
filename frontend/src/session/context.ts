import { createContext, useContext } from "react";
import type { Schemas } from "../api/client";

/** The tenant on screen. Server admins can look at tenants they are not a member of. */
export type CurrentTenant = Schemas["Membership"];

export interface Session {
  me: Schemas["Me"];
  config: Schemas["ServerConfig"];
  tenant: CurrentTenant | null;
  canEdit: boolean;
}

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession needs someone who is signed in");
  return session;
}

/** For pages that NeedsTenant guards. */
export function useTenant(): CurrentTenant {
  const { tenant } = useSession();
  if (!tenant) throw new Error("useTenant needs a tenant");
  return tenant;
}
