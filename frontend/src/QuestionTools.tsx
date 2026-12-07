import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  Highlighter,
  NotebookPen,
  Eraser,
  X,
  Strikethrough,
  ScanLine,
  GripHorizontal,
} from "lucide-react";
import { newId } from "./compatibility";
import type { Annotation, Highlight } from "./types";

type Selection = { target: string; start: number; end: number };
type Tools = {
  annotation: Annotation;
  change: (value: Annotation) => void;
  select: (value: Selection) => void;
  eliminating: boolean;
  toggleEliminating: () => void;
  restoreChoice: (index: number) => void;
};
const Context = createContext<Tools | null>(null);
export const useQuestionTools = () => useContext(Context);
export function ReadOnlyAnnotations({ annotation, children }: { annotation: Annotation; children: ReactNode }) {
  return <Context.Provider value={{ annotation, change: () => undefined, select: () => undefined, eliminating: false, toggleEliminating: () => undefined, restoreChoice: () => undefined }}>{children}</Context.Provider>;
}
export function QuestionAnnotations({
  annotation,
  change,
  children,
  disabled,
}: {
  annotation: Annotation;
  change: (value: Annotation) => void;
  children: ReactNode;
  disabled?: boolean;
}) {
  const [selection, setSelection] = useState<Selection | null>(null);
  const [notes, setNotes] = useState(false);
  const [eliminating, setEliminating] = useState(false);
  return (
    <Context.Provider
      value={{
        annotation,
        change,
        select: setSelection,
        eliminating: !disabled && eliminating,
        toggleEliminating: () => setEliminating((v) => !v),
        restoreChoice: (index) => {
          if (annotation.eliminated?.includes(index))
            change({
              ...annotation,
              eliminated: annotation.eliminated.filter((i) => i !== index),
            });
        },
      }}
    >
      {children}
      <div className="reading-tools" aria-label="Question working tools">
        <button
          type="button"
          disabled={disabled}
          onClick={() => setNotes((v) => !v)}
          aria-expanded={notes}
        >
          <NotebookPen size={16} /> Notes{annotation.note ? " •" : ""}
        </button>
        <small>
          Select question or option text to highlight it. Your teacher can
          review your working notes.
        </small>
      </div>
      {selection && !disabled && (
        <div
          className="highlight-palette"
          role="toolbar"
          aria-label="Highlight selected text"
        >
          <Highlighter size={16} />
          <span>Highlight</span>
          {(["yellow", "green", "blue", "pink"] as const).map((color) => (
            <button
              type="button"
              key={color}
              className={"highlight-color " + color}
              aria-label={"Highlight " + color}
              onClick={() => {
                change({
                  ...annotation,
                  highlights: [
                    ...(annotation.highlights || []),
                    { id: newId(), ...selection, color },
                  ],
                });
                setSelection(null);
                window.getSelection()?.removeAllRanges();
              }}
            />
          ))}
          <button
            type="button"
            aria-label="Cancel highlighting"
            onClick={() => setSelection(null)}
          >
            <X size={16} />
          </button>
        </div>
      )}
      {notes && (
        <aside className="question-notes" aria-label="Question notes">
          <label className="field">
            Your notes
            <textarea
              value={annotation.note || ""}
              disabled={disabled}
              rows={4}
              maxLength={10000}
              onChange={(e) => change({ ...annotation, note: e.target.value })}
            />
          </label>
          {(annotation.highlights || []).map((highlight) => (
            <div
              className={"highlight-note " + highlight.color}
              key={highlight.id}
            >
              <label className="field">
                Note for highlighted text
                <textarea
                  rows={2}
                  maxLength={10000}
                  disabled={disabled}
                  value={highlight.note || ""}
                  onChange={(e) =>
                    change({
                      ...annotation,
                      highlights: annotation.highlights?.map((item) =>
                        item.id === highlight.id
                          ? { ...item, note: e.target.value }
                          : item,
                      ),
                    })
                  }
                />
              </label>
              <button
                type="button"
                disabled={disabled}
                onClick={() =>
                  change({
                    ...annotation,
                    highlights: annotation.highlights?.filter(
                      (item) => item.id !== highlight.id,
                    ),
                  })
                }
              >
                <Eraser size={16} /> Remove highlight
              </button>
            </div>
          ))}
        </aside>
      )}
    </Context.Provider>
  );
}
export function AnnotatedText({
  text,
  target,
}: {
  text: string;
  target: string;
}) {
  const tools = useContext(Context);
  const host = useRef<HTMLSpanElement>(null);
  const capture = () => {
    const selection = window.getSelection();
    if (
      !tools ||
      !host.current ||
      !selection?.rangeCount ||
      selection.isCollapsed
    )
      return;
    const range = selection.getRangeAt(0);
    if (
      !host.current.contains(range.startContainer) ||
      !host.current.contains(range.endContainer)
    )
      return;
    const before = range.cloneRange();
    before.selectNodeContents(host.current);
    before.setEnd(range.startContainer, range.startOffset);
    const start = Array.from(before.toString()).length;
    const end = start + Array.from(range.toString()).length;
    if (start < end) tools.select({ target, start, end });
  };
  useEffect(() => {
    document.addEventListener("selectionchange", capture);
    return () => document.removeEventListener("selectionchange", capture);
  }, [tools]);
  const chars = Array.from(text);
  const highlights =
    tools?.annotation.highlights?.filter((h) => h.target === target) || [];
  const boundaries = Array.from(
    new Set([0, chars.length, ...highlights.flatMap((h) => [h.start, h.end])]),
  ).sort((a, b) => a - b);
  return (
    <span
      ref={host}
      className="annotation-target"
      onMouseUp={capture}
      onTouchEnd={capture}
      onKeyUp={capture}
    >
      {boundaries.slice(0, -1).map((start, i) => {
        const end = boundaries[i + 1];
        const highlight = highlights
          .filter((h) => h.start < end && h.end > start)
          .pop();
        const value = chars.slice(start, end).join("");
        return highlight ? (
          <mark
            key={start}
            className={"student-highlight " + highlight.color}
            title={highlight.note}
          >
            {value}
          </mark>
        ) : (
          <span key={start}>{value}</span>
        );
      })}
    </span>
  );
}
export function EliminationButton({ index }: { index: number }) {
  const tools = useContext(Context);
  if (!tools?.eliminating) return null;
  const marked = !!tools.annotation.eliminated?.includes(index);
  return (
    <button
      type="button"
      className="elimination-button"
      aria-label={(marked ? "Restore" : "Eliminate") + " option " + (index + 1)}
      aria-pressed={marked}
      onClick={() =>
        tools.change({
          ...tools.annotation,
          eliminated: marked
            ? tools.annotation.eliminated?.filter((i) => i !== index)
            : [...(tools.annotation.eliminated || []), index],
        })
      }
    >
      <Strikethrough size={18} />
    </button>
  );
}
export function EliminationToggle() {
  const tools = useContext(Context);
  return tools ? (
    <button
      type="button"
      className="title-eliminator"
      aria-label="Option eliminator"
      aria-pressed={tools.eliminating}
      onClick={tools.toggleEliminating}
    >
      <Strikethrough size={18} />
    </button>
  ) : null;
}

export function LineReader() {
  const [enabled, setEnabled] = useState(false);
  const [top, setTop] = useState(180);
  const [height, setHeight] = useState(88);
  const drag = useRef<{ y: number; value: number; resize: boolean } | null>(
    null,
  );
  useEffect(() => {
    const clamp = () => {
      setHeight((value) =>
        Math.max(24, Math.min(value, window.innerHeight - 24)),
      );
      setTop((value) =>
        Math.max(
          0,
          Math.min(
            value,
            window.innerHeight - Math.min(height, window.innerHeight - 24),
          ),
        ),
      );
    };
    window.addEventListener("resize", clamp);
    return () => window.removeEventListener("resize", clamp);
  }, [height]);
  const handle = (resize: boolean) => ({
    onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => {
      drag.current = { y: e.clientY, value: resize ? height : top, resize };
      e.currentTarget.setPointerCapture(e.pointerId);
    },
    onPointerMove: (e: React.PointerEvent<HTMLButtonElement>) => {
      if (!drag.current) return;
      const next = drag.current.value + e.clientY - drag.current.y;
      if (drag.current.resize)
        setHeight(Math.max(24, Math.min(400, window.innerHeight - top, next)));
      else setTop(Math.max(0, Math.min(window.innerHeight - height, next)));
    },
    onPointerUp: () => {
      drag.current = null;
    },
    onPointerCancel: () => {
      drag.current = null;
    },
    onKeyDown: (e: React.KeyboardEvent<HTMLButtonElement>) => {
      if (!["ArrowUp", "ArrowDown"].includes(e.key)) return;
      e.preventDefault();
      const delta = e.key === "ArrowUp" ? -8 : 8;
      if (resize)
        setHeight((value) =>
          Math.max(24, Math.min(400, window.innerHeight - top, value + delta)),
        );
      else
        setTop((value) =>
          Math.max(0, Math.min(window.innerHeight - height, value + delta)),
        );
    },
  });
  return (
    <>
      <button
        type="button"
        aria-pressed={enabled}
        onClick={() => setEnabled((v) => !v)}
      >
        <ScanLine size={18} /> Line reader
      </button>
      {enabled && (
        <div className="line-reader" aria-label="Line reader">
          <div className="line-shade" style={{ top: 0, height: top }} />
          <div
            className="line-shade"
            style={{ top: top + height, bottom: 0 }}
          />
          <div className="line-window" style={{ top, height }}>
            <button
              type="button"
              aria-label="Move line reader; use up and down arrows"
              {...handle(false)}
            >
              <GripHorizontal size={18} />
            </button>
            <button
              type="button"
              className="line-height-handle"
              aria-label="Adjust line reader height; use up and down arrows"
              {...handle(true)}
            >
              <GripHorizontal size={18} />
            </button>
          </div>
        </div>
      )}
    </>
  );
}
