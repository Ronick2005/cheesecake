import type { ReactNode } from "react";
import { Logo } from "./Logo";

/** The page around signing in and other single questions. */
export function Gate({ children }: { children: ReactNode }) {
  return (
    <div className="gate">
      <a className="brand" href="#/" aria-label="Cheesecake, home">
        <Logo />
      </a>
      <main className="form">{children}</main>
      <p className="where soft small">Cheesecake on {window.location.hostname}</p>
    </div>
  );
}
