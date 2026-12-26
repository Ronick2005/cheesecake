import type { AnchorHTMLAttributes } from "react";

/** A link to another site or to an app, in a new tab. */
export function OutLink({ children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a {...rest} target="_blank" rel="noopener">
      {children}
    </a>
  );
}
