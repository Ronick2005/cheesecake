import { Snippet } from "../../components/Copy";
import { useSession } from "../../session/context";

const UV: [string, string][] = [
  ["Mac", "brew install uv"],
  ["Windows", "winget install astral-sh.uv"],
  ["Linux", "curl -LsSf https://astral.sh/uv/install.sh | sh"],
];

export function InstallSteps() {
  const { config } = useSession();
  const server = config.portal || window.location.origin;
  // The package knows one server by itself. Others have to be named.
  const login = config.package_server === server ? "ch login" : `ch login ${server}`;
  return (
    <>
      <p>
        Install uv, then the ch command, and sign in once. This works the same on Mac, Linux and
        Windows:
      </p>
      <dl className="facts">
        {UV.map(([system, command]) => (
          <div key={system}>
            <dt>{system}</dt>
            <dd className="mono">{command}</dd>
          </div>
        ))}
      </dl>
      <Snippet text={`uv tool install --force "${config.package}"\n${login}`} />
      <p className="soft">
        If your terminal cannot find ch, run uv tool update-shell and open a new one. To update
        later, run the install line again. pipx works too.
      </p>
    </>
  );
}
