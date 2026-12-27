import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { deploymentQuery } from "../../api/queries";
import { Dialog } from "../../components/Dialog";
import { QueryState } from "../../components/QueryState";
import { plainText } from "../../lib/log";

interface Props {
  app: string;
  version: number;
}

export function OutputButton(props: Props) {
  const [isOpen, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Output
      </button>
      {isOpen && <OutputDialog {...props} onClose={() => setOpen(false)} />}
    </>
  );
}

function OutputDialog({ app, version, onClose }: Props & { onClose: () => void }) {
  const deployment = useQuery(deploymentQuery(app, version));
  const title = `${app}, version ${version}`;
  return (
    <Dialog className="log-box" label={title} onClose={onClose}>
      <h2>{title}</h2>
      <QueryState query={deployment}>
        {({ log, status }) => (
          <pre
            className="tall"
            tabIndex={0}
            ref={(element) => {
              if (element) element.scrollTop = element.scrollHeight;
            }}
          >
            {plainText(log) ||
              (status === "building" ? "Starting…" : "No output was saved for this deployment.")}
          </pre>
        )}
      </QueryState>
      <div className="choices">
        <button className="main-action" onClick={onClose}>
          Close
        </button>
      </div>
    </Dialog>
  );
}
