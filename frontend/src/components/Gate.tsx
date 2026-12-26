import type { ReactNode } from "react";
import { Logo } from "./Logo";

/** The page around signing in and other single questions. */
export function Gate({ children }: { children: ReactNode }) {
  return (
    <div className="gate">
      <div className="art">
        <a className="brand" href="#/">
          <Logo />
          <span>Cheesecake</span>
        </a>
        <Logo className="big" />
        <p>Deployments on {window.location.hostname}</p>
      </div>
      <main className="form">{children}</main>
    </div>
  );
}
