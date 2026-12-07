import { useEffect, useRef, useState } from "react";
import { newId } from "./compatibility";
import type { CanvasStroke, QuestionConfig } from "./question-system";

export const drawingColors = {
  black: "#211d19",
  red: "#b52c3b",
  yellow: "#e9b51c",
  green: "#27834a",
  blue: "#2460ac",
  pink: "#d9559a",
};
// Test distance to the rendered edge, including long straight lines and shapes.
export function strokeHit(
  s: CanvasStroke,
  p: [number, number],
  radius = 0.035,
): boolean {
  const first = s.points[0],
    last = s.points[s.points.length - 1];
  if (!first || !last) return false;
  let points = s.points;
  if (s.tool === "rectangle")
    points = [first, [last[0], first[1]], last, [first[0], last[1]], first];
  if (s.tool === "ellipse") {
    const cx = (first[0] + last[0]) / 2,
      cy = (first[1] + last[1]) / 2,
      rx = Math.abs(last[0] - first[0]) / 2,
      ry = Math.abs(last[1] - first[1]) / 2;
    points = Array.from({ length: 65 }, (_, i) => [
      cx + rx * Math.cos((i * Math.PI) / 32),
      cy + ry * Math.sin((i * Math.PI) / 32),
    ]);
  }
  if (s.tool === "line") points = [first, last];
  return points.some((a, i) => {
    const b = points[i + 1] || a,
      dx = b[0] - a[0],
      dy = b[1] - a[1],
      length = dx * dx + dy * dy;
    const t = length
      ? Math.max(
          0,
          Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length),
        )
      : 0;
    return (
      Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy) <=
      radius + s.width / 2000
    );
  });
}

export function StudentDrawingLayer({ strokes }: { strokes: CanvasStroke[] }) {
  return (
    <g>
      {strokes.map((s) => {
        const first = s.points[0],
          last = s.points[s.points.length - 1];
        if (!first || !last) return null;
        const common = {
          stroke: drawingColors[s.color],
          strokeWidth: s.width,
          fill: "none",
          opacity: s.tool === "highlighter" ? 0.35 : 1,
          strokeLinecap: "round" as const,
          strokeLinejoin: "round" as const,
        };
        if (s.tool === "rectangle")
          return (
            <rect
              key={s.id}
              x={Math.min(first[0], last[0]) * 1000}
              y={Math.min(first[1], last[1]) * 1000}
              width={Math.abs(last[0] - first[0]) * 1000}
              height={Math.abs(last[1] - first[1]) * 1000}
              {...common}
            />
          );
        if (s.tool === "ellipse")
          return (
            <ellipse
              key={s.id}
              cx={(first[0] + last[0]) * 500}
              cy={(first[1] + last[1]) * 500}
              rx={Math.abs(last[0] - first[0]) * 500}
              ry={Math.abs(last[1] - first[1]) * 500}
              {...common}
            />
          );
        const vertices = s.tool === "line" ? [first, last] : s.points;
        return (
          <path
            key={s.id}
            d={
              vertices
                .map((p, i) => `${i ? "L" : "M"}${p[0] * 1000},${p[1] * 1000}`)
                .join(" ") + (vertices.length === 1 ? ` l0.01,0.01` : "")
            }
            {...common}
          />
        );
      })}
    </g>
  );
}

export function StudentCanvas({
  config,
  strokes,
  change,
  disabled = false,
}: {
  config: QuestionConfig;
  strokes: CanvasStroke[];
  change: (strokes: CanvasStroke[]) => void;
  disabled?: boolean;
}) {
  const [tool, setTool] = useState<CanvasStroke["tool"] | "eraser">("pen");
  const [color, setColor] = useState<CanvasStroke["color"]>("black");
  const [width, setWidth] = useState(3);
  const [zoom, setZoom] = useState(1);
  const [draft, setDraft] = useState<CanvasStroke | null>(null);
  const pending = useRef<CanvasStroke | null>(null);
  const [undo, setUndo] = useState<CanvasStroke[][]>([]),
    [redo, setRedo] = useState<CanvasStroke[][]>([]);
  const [confirmClear, setConfirmClear] = useState(false);
  const [message, setMessage] = useState("");
  const svg = useRef<SVGSVGElement>(null);
  const [cursor, setCursor] = useState<[number, number]>([0.5, 0.5]);
  const activePointer = useRef<number | null>(null);
  useEffect(() => {
    if (disabled) {
      pending.current = null;
      activePointer.current = null;
      setDraft(null);
    }
  }, [disabled]);
  const live = useRef(strokes);
  live.current = strokes;
  const save = (next: CanvasStroke[]) => {
    setUndo((v) => [...v.slice(-49), live.current]);
    setRedo([]);
    change(next);
  };
  const point = (event: {
    clientX: number;
    clientY: number;
  }): [number, number] => {
    const box = svg.current!.getBoundingClientRect();
    return [
      Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)),
      Math.max(0, Math.min(1, (event.clientY - box.top) / box.height)),
    ];
  };
  const erase = (p: [number, number]) => {
    const hit = live.current.filter((s) => !strokeHit(s, p));
    if (hit.length !== live.current.length) save(hit);
  };
  const end = () => {
    const stroke = pending.current;
    pending.current = null;
    setDraft(null);
    if (!stroke || disabled) return;
    if (
      live.current.length >= 1000 ||
      live.current.reduce((n, s) => n + s.points.length, 0) +
        stroke.points.length >
        50000
    ) {
      setMessage(
        "This drawing has reached its detail limit. Erase or undo some strokes before adding more.",
      );
      return;
    }
    save([...live.current, stroke]);
  };
  return (
    <section className="student-canvas">
      {!disabled && (
        <div
          className="canvas-toolbar"
          role="toolbar"
          aria-label="Drawing tools"
        >
          <label>
            Tool
            <select
              value={tool}
              onChange={(e) => setTool(e.target.value as typeof tool)}
            >
              <option value="pen">Pen</option>
              <option value="highlighter">Highlighter</option>
              <option value="line">Line</option>
              <option value="rectangle">Rectangle</option>
              <option value="ellipse">Ellipse</option>
              <option value="eraser">Eraser</option>
            </select>
          </label>
          <label>
            Color
            <select
              value={color}
              onChange={(e) => setColor(e.target.value as typeof color)}
            >
              {Object.keys(drawingColors).map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Width
            <input
              aria-label="Stroke width"
              type="range"
              min={1}
              max={30}
              value={width}
              onChange={(e) => setWidth(Number(e.target.value))}
            />
          </label>
          <button
            type="button"
            disabled={!undo.length}
            onClick={() => {
              setRedo((v) => [...v, strokes]);
              change(undo[undo.length - 1]);
              setUndo((v) => v.slice(0, -1));
            }}
          >
            Undo
          </button>
          <button
            type="button"
            disabled={!redo.length}
            onClick={() => {
              setUndo((v) => [...v, strokes]);
              change(redo[redo.length - 1]);
              setRedo((v) => v.slice(0, -1));
            }}
          >
            Redo
          </button>
          <button
            type="button"
            disabled={!strokes.length}
            onClick={() => setConfirmClear(true)}
          >
            Clear drawing
          </button>
        </div>
      )}
      <div className="canvas-view-controls">
        <label>
          Zoom
          <select
            value={zoom}
            onChange={(e) => setZoom(Number(e.target.value))}
          >
            {[1, 1.5, 2].map((z) => (
              <option key={z} value={z}>
                {z * 100}%
              </option>
            ))}
          </select>
        </label>
        <small>
          {disabled
            ? "Submitted drawing"
            : "Use a mouse, touch or stylus. Keyboard: focus the canvas, move with arrows (Shift for larger steps), press Enter to start/finish a stroke, or Escape to cancel."}
        </small>
      </div>
      {message && <p role="alert">{message}</p>}
      <div className="canvas-scroll">
        <svg
          ref={svg}
          viewBox="0 0 1000 1000"
          preserveAspectRatio="none"
          style={{
            width: `${zoom * 100}%`,
            aspectRatio: `${config.width || 1000} / ${config.height || 700}`,
            touchAction: disabled ? "auto" : "none",
          }}
          className={"drawing-board grid-" + (config.grid || "none")}
          role="group"
          tabIndex={disabled ? undefined : 0}
          aria-label={config.background_alt || "Student drawing canvas"}
          onKeyDown={(e) => {
            if (disabled || activePointer.current !== null) return;
            if (
              ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(
                e.key,
              )
            ) {
              e.preventDefault();
              const step = e.shiftKey ? 0.05 : 0.01;
              const point: [number, number] = [
                Math.max(
                  0,
                  Math.min(
                    1,
                    cursor[0] +
                      (e.key === "ArrowLeft"
                        ? -step
                        : e.key === "ArrowRight"
                          ? step
                          : 0),
                  ),
                ),
                Math.max(
                  0,
                  Math.min(
                    1,
                    cursor[1] +
                      (e.key === "ArrowUp"
                        ? -step
                        : e.key === "ArrowDown"
                          ? step
                          : 0),
                  ),
                ),
              ];
              setCursor(point);
              if (pending.current && pending.current.points.length < 10000) {
                pending.current = {
                  ...pending.current,
                  points: [...pending.current.points, point],
                };
                setDraft(pending.current);
              }
            }
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              if (tool === "eraser") erase(cursor);
              else if (pending.current) {
                end();
                setMessage("Keyboard stroke saved.");
              } else {
                pending.current = {
                  id: newId(),
                  tool,
                  color,
                  width,
                  points: [cursor],
                };
                setDraft(pending.current);
                setMessage(
                  "Move with the arrow keys, then press Enter to save this stroke.",
                );
              }
            }
            if (e.key === "Escape") {
              e.preventDefault();
              pending.current = null;
              setDraft(null);
              setMessage("Unfinished stroke cancelled.");
            }
          }}
          onPointerDown={(e) => {
            if (disabled || e.button !== 0 || activePointer.current !== null)
              return;
            activePointer.current = e.pointerId;
            e.currentTarget.setPointerCapture(e.pointerId);
            const p = point(e);
            if (tool === "eraser") {
              erase(p);
              return;
            }
            pending.current = { id: newId(), tool, color, width, points: [p] };
            setDraft(pending.current);
          }}
          onPointerMove={(e) => {
            if (
              disabled ||
              activePointer.current !== e.pointerId ||
              !e.currentTarget.hasPointerCapture(e.pointerId)
            )
              return;
            const p = point(e);
            if (tool === "eraser") return erase(p);
            if (!pending.current || pending.current.points.length >= 10000)
              return;
            pending.current = {
              ...pending.current,
              points: [...pending.current.points, p],
            };
            setDraft(pending.current);
          }}
          onPointerUp={(e) => {
            if (activePointer.current !== e.pointerId) return;
            activePointer.current = null;
            if (e.currentTarget.hasPointerCapture(e.pointerId))
              e.currentTarget.releasePointerCapture(e.pointerId);
            end();
          }}
          onPointerCancel={(e) => {
            if (activePointer.current !== e.pointerId) return;
            activePointer.current = null;
            pending.current = null;
            setDraft(null);
          }}
        >
          {config.background && (
            <image
              href={config.background}
              width="1000"
              height="1000"
              preserveAspectRatio="none"
            />
          )}
          {!disabled && (
            <g
              className="canvas-keyboard-cursor"
              aria-hidden="true"
              stroke="#211d19"
              strokeWidth="2"
            >
              <circle
                cx={cursor[0] * 1000}
                cy={cursor[1] * 1000}
                r="8"
                fill="white"
              />
              <path
                d={`M${cursor[0] * 1000 - 14} ${cursor[1] * 1000}h28 M${cursor[0] * 1000} ${cursor[1] * 1000 - 14}v28`}
              />
            </g>
          )}
          <StudentDrawingLayer
            strokes={draft ? [...strokes, draft] : strokes}
          />
        </svg>
      </div>
      {confirmClear && (
        <div className="dialog-backdrop">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="clear-drawing-title"
            className="dialog"
          >
            <h3 id="clear-drawing-title">Clear your drawing?</h3>
            <p>
              The background stays in place. You can undo this while this
              question remains open.
            </p>
            <div className="button-row">
              <button type="button" onClick={() => setConfirmClear(false)}>
                Keep drawing
              </button>
              <button
                type="button"
                className="danger"
                onClick={() => {
                  save([]);
                  setConfirmClear(false);
                }}
              >
                Clear drawing
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
