import { useStore } from "../lib/store";
import { dismissToast, toasts } from "../lib/toast";

export function Toasts() {
  const messages = useStore(toasts);
  return (
    <div className="toasts" aria-live="polite">
      {messages.map(({ id, text, isError }) => (
        <div
          key={id}
          className={isError ? "toast bad" : "toast"}
          role={isError ? "alert" : "status"}
        >
          {text}
          <button onClick={() => dismissToast(id)}>Close</button>
        </div>
      ))}
    </div>
  );
}
