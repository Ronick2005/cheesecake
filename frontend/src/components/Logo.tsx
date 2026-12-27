import onLight from "../assets/ch-logo.svg";
import onDark from "../assets/ch-logo-on-dark.svg";

/** The name or a label next to it says what it is. */
export function Logo() {
  return (
    <picture>
      <source srcSet={onDark} media="(prefers-color-scheme: dark)" />
      <img className="logo" src={onLight} alt="" width={626} height={460} />
    </picture>
  );
}
