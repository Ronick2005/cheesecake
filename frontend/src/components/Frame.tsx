import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router";
import { overviewQuery } from "../api/queries";
import { useTitle } from "../lib/hooks";
import { useSession } from "../session/context";
import { tenantSlug } from "../session/tenant";
import { Icon, type IconName } from "./Icon";
import { Logo } from "./Logo";
import { Palette } from "./Palette";

const NEW_TENANT = "+";
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.userAgent);

interface Props {
  title: string;
  children: ReactNode;
}

/** Navigation, and the page next to it. */
export function Frame({ title, children }: Props) {
  const [isSearching, setSearching] = useState(false);
  const { bar, isOpen, toggle } = useMenu();
  useTitle(title);
  useSearchKeys(() => setSearching(true));
  return (
    <div className="frame">
      <header className="bar" ref={bar}>
        <div className="where">
          <Link className="brand" to="/apps" aria-label="Cheesecake, home">
            <Logo />
          </Link>
          <TenantPicker />
        </div>
        <Navigation isOpen={isOpen} />
        <div className="tools">
          <button
            className="round"
            aria-label="Search and jump"
            title={`Search, ${IS_MAC ? "⌘K" : "Ctrl K"}`}
            onClick={() => setSearching(true)}
          >
            <Icon name="search" />
          </button>
          <AccountLink />
          <button
            className="round menu"
            aria-label="Menu"
            aria-expanded={isOpen}
            aria-controls="nav"
            onClick={toggle}
          >
            <Icon name={isOpen ? "close" : "menu"} />
          </button>
        </div>
      </header>
      <main className="main">
        <TenantNotice />
        {children}
      </main>
      {isSearching && <Palette onClose={() => setSearching(false)} />}
    </div>
  );
}

/** The places on small screens. It closes when we get somewhere, press Escape or look elsewhere. */
function useMenu() {
  const bar = useRef<HTMLElement>(null);
  const { key } = useLocation();
  const [openAt, setOpenAt] = useState<string | null>(null);
  const isOpen = openAt === key;
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpenAt(null);
      bar.current?.querySelector<HTMLElement>(".menu")?.focus();
    };
    const onPointer = (event: Event) => {
      if (event.target instanceof Node && !bar.current?.contains(event.target)) setOpenAt(null);
    };
    addEventListener("keydown", onKey);
    addEventListener("pointerdown", onPointer);
    addEventListener("focusin", onPointer);
    return () => {
      removeEventListener("keydown", onKey);
      removeEventListener("pointerdown", onPointer);
      removeEventListener("focusin", onPointer);
    };
  }, [isOpen]);
  return { bar, isOpen, toggle: () => setOpenAt(isOpen ? null : key) };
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
      <option value={NEW_TENANT}>New Tenant…</option>
    </select>
  );
}

function Navigation({ isOpen }: { isOpen: boolean }) {
  const { me, tenant } = useSession();
  return (
    <nav id="nav" className={`nav ${isOpen ? "open" : ""}`} aria-label="Main">
      {tenant && (
        <>
          <Place to="/apps" icon="apps" name="Apps" />
          <Place to="/deployments" icon="deployments" name="Deployments" />
          <Place to="/activity" icon="activity" name="Activity" />
          <Place to="/members" icon="members" name="Members" />
        </>
      )}
      {me.admin && <ServerPlace />}
    </nav>
  );
}

interface PlaceProps {
  to: string;
  icon: IconName;
  name: string;
  children?: ReactNode;
}

function Place({ to, icon, name, children }: PlaceProps) {
  return (
    <NavLink to={to}>
      <Icon name={icon} />
      {name}
      {children}
    </NavLink>
  );
}

function ServerPlace() {
  const { data } = useQuery(overviewQuery);
  const waiting = data?.tenants.filter((t) => t.status === "pending").length ?? 0;
  return (
    <Place to="/server" icon="server" name="Server">
      {waiting > 0 && (
        <span className="count" title="Tenants waiting for approval">
          {waiting}
        </span>
      )}
    </Place>
  );
}

function AccountLink() {
  const { me } = useSession();
  return (
    <NavLink className="who" to="/account">
      <Icon name="account" />
      <span className="clip">{me.user}</span>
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
      <h1>{title}</h1>
      {children && <div className="row">{children}</div>}
    </div>
  );
}
