import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, type ReactNode } from "react";
import type { Schemas } from "../api/client";
import { configQuery, meQuery, refresh, tenantQuery } from "../api/queries";
import { Gate } from "../components/Gate";
import { useStore } from "../lib/store";
import { SessionContext, type CurrentTenant, type Session } from "./context";
import { tenantSlug } from "./tenant";

function pickTenant(
  me: Schemas["Me"],
  slug: string | null,
  visited: CurrentTenant | undefined,
): CurrentTenant | null {
  const own = me.tenants.find((t) => t.slug === slug) ?? visited ?? me.tenants[0];
  if (!own) return null;
  return me.admin ? { ...own, role: "owner" } : own;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const me = useQuery(meQuery);
  const config = useQuery(configQuery);
  const slug = useStore(tenantSlug);
  const isVisit = !!me.data?.admin && !!slug && !me.data.tenants.some((t) => t.slug === slug);
  const visited = useQuery({ ...tenantQuery(slug ?? ""), enabled: isVisit });

  const tenant = me.data ? pickTenant(me.data, slug, isVisit ? visited.data : undefined) : null;
  const isSettled = !!me.data && !(isVisit && visited.isPending);
  const current = tenant?.slug ?? null;
  useEffect(() => {
    if (isSettled && current !== slug) tenantSlug.set(current);
  }, [isSettled, current, slug]);

  // A tenant can be approved, or a role changed, while the page is open.
  const isWaiting = !!tenant && tenant.status !== "active";
  useEffect(() => {
    if (!isWaiting) return;
    const look = () => void refresh("me");
    addEventListener("focus", look);
    return () => removeEventListener("focus", look);
  }, [isWaiting]);

  const session = useMemo<Session | null>(() => {
    if (!me.data || !config.data) return null;
    const canEdit = !!tenant && tenant.role !== "reader" && tenant.status === "active";
    return { me: me.data, config: config.data, tenant, canEdit };
    // tenant is a new object each time, so compare what is in it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me.data, config.data, tenant?.slug, tenant?.name, tenant?.role, tenant?.status]);

  const error = me.error ?? config.error;
  if (error && !session) {
    const retry = () => Promise.all([me.refetch(), config.refetch()]);
    return (
      <Gate>
        <h1>Cannot Load the Dashboard</h1>
        <p className="error">{error.message}</p>
        <button onClick={() => void retry()}>Try Again</button>
      </Gate>
    );
  }
  // Requests name the tenant in a header, so wait until that agrees with what is on screen.
  if (!session || !isSettled || current !== slug) return null;
  return <SessionContext value={session}>{children}</SessionContext>;
}
