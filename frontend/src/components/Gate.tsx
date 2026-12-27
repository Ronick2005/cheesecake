import type { ReactNode } from "react";
import { ShelfPicture } from "../cake/Shelf";
import { Logo } from "./Logo";

/** The page around signing in and other single questions. */
export function Gate({ children }: { children: ReactNode }) {
  return (
    <div className="gate">
      <div className="gate-page">
        <a className="brand" href="#/" aria-label="Cheesecake, home">
          <Logo />
        </a>
        <main className="form">{children}</main>
        <p className="soft small">Cheesecake on {window.location.hostname}</p>
      </div>
      <ShelfPicture />
    </div>
  );
}
