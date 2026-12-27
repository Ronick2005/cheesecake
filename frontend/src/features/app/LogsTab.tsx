import { useEffect, useRef, useState } from "react";
import { authHeaders, errorFrom } from "../../api/client";
import { plainText } from "../../lib/log";
import { useApp } from "./app-context";

const KEEP_CHUNKS = 3000;

/** Reads the app's output until it stops or the signal aborts. */
async function follow(name: string, signal: AbortSignal, onText: (text: string) => void) {
  const path = `/api/apps/${encodeURIComponent(name)}/logs?ping=1&tail=300&follow=1`;
  const response = await fetch(path, { headers: await authHeaders(), signal });
  if (!response.ok || !response.body) throw await errorFrom(response);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    onText(plainText(decoder.decode(value, { stream: true })));
  }
}

export function LogsTab() {
  const { name } = useApp();
  const [attempt, setAttempt] = useState(1);
  return <Output key={attempt} name={name} onAgain={() => setAttempt(attempt + 1)} />;
}

function Output({ name, onAgain }: { name: string; onAgain: () => void }) {
  const box = useRef<HTMLPreElement>(null);
  const [state, setState] = useState<"open" | "ended" | Error>("open");

  useEffect(() => {
    const stop = new AbortController();
    // Lines go straight into the page: a chatty app would make React redo everything each time.
    const append = (text: string) => {
      const element = box.current;
      if (!element || !text) return;
      const isAtEnd = element.scrollHeight - element.scrollTop - element.clientHeight < 40;
      element.append(text);
      while (element.childNodes.length > KEEP_CHUNKS) element.firstChild?.remove();
      if (isAtEnd) element.scrollTop = element.scrollHeight;
    };
    follow(name, stop.signal, append)
      .then(() => setState("ended"))
      .catch((error: Error) => {
        if (!stop.signal.aborted) setState(error);
      });
    return () => stop.abort();
  }, [name]);

  return (
    <section className="cell">
      <p className="soft">
        {state === "open" && "Following the app's output."}
        {state === "ended" && "The app stopped or was replaced. "}
        {state instanceof Error && `${state.message} `}
        {state !== "open" && (
          <button className="link" onClick={onAgain}>
            Follow Again
          </button>
        )}
      </p>
      <pre ref={box} className="tall" tabIndex={0} aria-label="App output" />
    </section>
  );
}
