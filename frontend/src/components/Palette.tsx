import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router";
import type { App } from "../api/client";
import { appsQuery } from "../api/queries";
import { capitalize } from "../lib/format";
import { useSession, type Session } from "../session/context";
import { signOut } from "../session/keys";
import { tenantSlug } from "../session/tenant";
import { Dialog } from "./Dialog";

const MOST_SHOWN = 9;

interface Item {
  label: string;
  kind: string;
  run: () => void;
}

function buildItems({ me, tenant }: Session, apps: App[], go: (path: string) => void): Item[] {
  const page = (label: string, path: string): Item => ({
    label,
    kind: "Page",
    run: () => go(path),
  });
  const tabs: [string, string][] = [
    ["Logs", "logs"],
    ["Health", "health"],
    ["Settings", "settings"],
    ["Source", "source"],
  ];
  return [
    ...apps.map(({ name, status }) => ({
      label: name,
      kind: capitalize(status),
      run: () => go(`/apps/${name}`),
    })),
    ...(tenant
      ? [
          page("Apps", "/apps"),
          page("New App", "/new"),
          page("Deployments", "/deployments"),
          page("Activity", "/activity"),
          page("Members", "/members"),
        ]
      : []),
    ...(me.admin ? [page("Server", "/server")] : []),
    page("Account", "/account"),
    { label: "Sign Out", kind: "Page", run: () => void signOut() },
    ...apps.flatMap(({ name }) =>
      tabs.map(([label, tab]) => ({
        label: `${label} of ${name}`,
        kind: "App",
        run: () => go(`/apps/${name}/${tab}`),
      })),
    ),
    ...me.tenants
      .filter((t) => t.slug !== tenant?.slug)
      .map((t) => ({
        label: `Switch to ${t.name}`,
        kind: "Tenant",
        run: () => {
          tenantSlug.set(t.slug);
          go("/apps");
        },
      })),
  ];
}

/** Jump anywhere from the keyboard. */
export function Palette({ onClose }: { onClose: () => void }) {
  const session = useSession();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [selected, setSelected] = useState(0);
  const [chooseWhenLoaded, setChooseWhenLoaded] = useState(false);
  const apps = useQuery({ ...appsQuery(session.tenant?.slug ?? ""), enabled: !!session.tenant });

  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = buildItems(session, apps.data ?? [], (path) => void navigate(path))
    .filter((item) => words.every((word) => item.label.toLowerCase().includes(word)))
    .slice(0, MOST_SHOWN);

  const choose = (item: Item | undefined) => {
    if (!item) return;
    onClose();
    item.run();
  };

  // Someone who types fast can press Enter before the apps have arrived.
  const early = chooseWhenLoaded && !apps.isLoading ? shown[0] : undefined;
  useEffect(() => {
    if (!early) return;
    onClose();
    early.run();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when it becomes available
  }, [!!early]);

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : shown.length - 1;
      setSelected((selected + step) % Math.max(shown.length, 1));
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (shown.length || !apps.isLoading) choose(shown[selected]);
      else setChooseWhenLoaded(true);
    }
  };

  return (
    <Dialog className="palette" label="Search and jump" onClose={onClose}>
      <input
        autoFocus
        role="combobox"
        aria-expanded="true"
        aria-controls="found"
        aria-activedescendant={shown.length ? `found-${selected}` : undefined}
        aria-label="Search apps and pages"
        placeholder="Search apps and pages"
        autoComplete="off"
        spellCheck={false}
        value={text}
        onKeyDown={onKeyDown}
        onChange={(event) => {
          setText(event.target.value);
          setSelected(0);
          setChooseWhenLoaded(false);
        }}
      />
      <ul id="found" role="listbox" className="found" aria-label="Results">
        {shown.map((item, index) => (
          <li
            key={item.label}
            id={`found-${index}`}
            role="option"
            aria-selected={index === selected}
            onClick={() => choose(item)}
            onMouseMove={() => setSelected(index)}
          >
            <span>{item.label}</span>
            <span className="soft small">{item.kind}</span>
          </li>
        ))}
      </ul>
      {!shown.length && (
        <p className="soft nothing">{apps.isLoading ? "Looking…" : "Nothing matches."}</p>
      )}
    </Dialog>
  );
}
