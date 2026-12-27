import { useState } from "react";
import { api, unwrap, type Schemas } from "../../api/client";
import { Snippet } from "../../components/Copy";
import { Field } from "../../components/Field";
import { OutLink } from "../../components/OutLink";
import { useAction } from "../../lib/hooks";

export type Repo = Schemas["Repo"];

interface Props {
  initial?: string;
  onFound: (repo: Repo) => void;
}

/** Asks GitHub for the branches. Private repositories first need a key added on GitHub. */
export function RepoPicker({ initial = "", onFound }: Props) {
  const [text, setText] = useState(initial);
  const [locked, setLocked] = useState<Repo | null>(null);
  const { busy, run } = useAction();
  const look = async () => {
    const found = await unwrap(api.POST("/api/repos/check", { body: { repo: text } }));
    setLocked(found.needs_key ? found : null);
    if (!found.needs_key) onFound(found);
  };
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(look);
      }}
    >
      <div className="row grow">
        <Field label="Repository">
          <input
            required
            placeholder="owner/repository, or its GitHub address"
            spellCheck={false}
            autoCapitalize="none"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </Field>
        <button className="main-action" type="submit" disabled={busy}>
          {busy ? "Asking GitHub…" : "Find Branches"}
        </button>
      </div>
      {locked && <KeySteps repo={locked} />}
    </form>
  );
}

function KeySteps({ repo }: { repo: Repo }) {
  return (
    <div className="notice">
      <strong>Cheesecake cannot open {repo.repo} yet</strong>
      <p>
        Check the spelling. If the repository is private, add this key to it once. It can only read
        this one repository.
      </p>
      <ol>
        <li>
          Copy the key:
          <Snippet text={repo.public_key ?? ""} />
        </li>
        <li>
          <OutLink href={repo.add_url ?? ""}>Open the repository's deploy keys on GitHub</OutLink>,
          paste it, and leave write access off.
        </li>
        <li>Come back and choose Find Branches again.</li>
      </ol>
    </div>
  );
}
