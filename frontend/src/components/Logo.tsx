import logo from "../assets/ch-logo-on-dark.svg";

/** The white logo, for the colored band. The name or a label next to it says what it is. */
export function Logo({ className = "logo" }: { className?: string }) {
  return <img className={className} src={logo} alt="" width={626} height={460} />;
}
