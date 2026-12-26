import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router";
import { overviewQuery } from "../api/queries";
import { useTitle } from "../lib/hooks";
import { useSession } from "../session/context";
import { tenantSlug } from "../session/token";
import { Icon } from "./Icon";
import { Logo } from "./Logo";
import { Palette } from "./Palette";

const NEW_TENANT = "+";
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.userAgent);

interface Props {
  title: string;
  /** Extra content inside the colored top part. */
  band?: ReactNode;
  children: ReactNode;
}

/** The top bar and everything below it. */
export function Frame({ title, band, children }: Props) {
  const [isSearching, setSearching] = useState(false);
  useTitle(title);
  useSearchKeys(() => setSearching(true));
  return (
    <div className="frame">
      <header className="bar">
        <div className="bar-in">
          <Link className="brand" to="/apps" aria-label="Cheesecake, home">
            <Logo />
            <span>Cheesecake</span>
          </Link>
          <TenantPicker />
          <Navigation />
          <button className="find" aria-label="Search and jump" onClick={() => setSearching(true)}>
            <Icon name="search" />
            <span>Search</span>
            <kbd>{IS_MAC ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          <AccountLink />
        </div>
        {band && <div className="band">{band}</div>}
      </header>
      <main className="main">
        <TenantNotice />
        {children}
      </main>
      {isSearching && <Palette onClose={() => setSearching(false)} />}
    </div>
  );
}

function useSearchKeys(open: () => void) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const isTyping = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName ?? "");
      const isShortcut = event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey);
      if (!isShortcut && (event.key !== "/" || isTyping)) return;
      event.preventDefault();
      if (!document.querySelector("dialog[open]")) open();
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });
}

function TenantPicker() {
  const { me, tenant } = useSession();
  const navigate = useNavigate();
  const isMember = me.tenants.some((t) => t.slug === tenant?.slug);
  const pick = (slug: string) => {
    if (slug !== NEW_TENANT) tenantSlug.set(slug);
    void navigate(slug === NEW_TENANT ? "/new-tenant" : "/apps");
  };
  return (
    <select aria-label="Tenant" value={tenant?.slug ?? ""} onChange={(e) => pick(e.target.value)}>
      {!tenant && <option value="">No tenant</option>}
      {me.tenants.map((t) => (
        <option key={t.slug} value={t.slug}>
          {t.name}
        </option>
      ))}
      {tenant && !isMember && <option value={tenant.slug}>{tenant.name} (as admin)</option>}
      <option value={NEW_TENANT}>Create a tenant…</option>
    </select>
  );
}

function Navigation() {
  const { me, tenant } = useSession();
  return (
    <nav className="nav" aria-label="Main">
      {tenant && (
        <>
          <NavLink to="/apps">Apps</NavLink>
          <NavLink to="/deployments">Deployments</NavLink>
          <NavLink to="/activity">Activity</NavLink>
          <NavLink to="/members">Members</NavLink>
        </>
      )}
      {me.admin && <ServerLink />}
    </nav>
  );
}

function ServerLink() {
  const { data } = useQuery(overviewQuery);
  const waiting = data?.tenants.filter((t) => t.status === "pending").length ?? 0;
  return (
    <NavLink to="/server">
      Server
      {waiting > 0 && (
        <span className="count" title="Tenants waiting for approval">
          {waiting}
        </span>
      )}
    </NavLink>
  );
}

function AccountLink() {
  const { me } = useSession();
  return (
    <NavLink className="who" to="/account">
      {me.user}
    </NavLink>
  );
}

function TenantNotice() {
  const { tenant } = useSession();
  if (!tenant || tenant.status === "active") return null;
  return (
    <div className="notice">
      {tenant.status === "pending"
        ? `${tenant.name} is waiting for a server admin to approve it. You can invite people now and deploy once it is approved.`
        : `${tenant.name} is suspended and its apps are stopped. Contact the server admin.`}
    </div>
  );
}

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="head">
      <div>
        <h1>{title}</h1>
      </div>
      <div className="row">{children}</div>
    </div>
  );
}
