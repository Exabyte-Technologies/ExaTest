import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

let blockers = 0;
let previousHidden: string | null = null;
export function BusyOverlay({ label = "Please wait…" }: { label?: string }) {
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = document.getElementById("root");
    const previousFocus = document.activeElement as HTMLElement | null;
    if (blockers++ === 0 && root) {
      previousHidden = root.getAttribute("aria-hidden");
      root.setAttribute("aria-hidden", "true");
      if ("inert" in root) root.inert = true;
    }
    panel.current?.focus();
    const keyboard = (event: KeyboardEvent) => {
      event.preventDefault();
      event.stopPropagation();
      panel.current?.focus();
    };
    document.addEventListener("keydown", keyboard, true);
    return () => {
      document.removeEventListener("keydown", keyboard, true);
      if (--blockers === 0 && root) {
        if (previousHidden === null) root.removeAttribute("aria-hidden");
        else root.setAttribute("aria-hidden", previousHidden);
        if ("inert" in root) root.inert = false;
        if (previousFocus?.isConnected) previousFocus.focus();
      }
    };
  }, []);
  if (typeof document === "undefined") return null;
  return createPortal(
    <div
      ref={panel}
      tabIndex={-1}
      className="busy-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={label}
      aria-busy="true"
    >
      <div role="status" aria-live="polite">
        <span className="loading-spinner" aria-hidden="true" />
        <p>{label}</p>
      </div>
    </div>,
    document.body,
  );
}
