import { useEffect, useRef, useState, type ReactNode } from "react";
import { newId } from "./compatibility";
import type { DrawingStroke, TeacherMarking } from "./types";
export const inkColors = {
  red: "#c62b3a",
  yellow: "#e9b51c",
  green: "#27834a",
  blue: "#2460ac",
  pink: "#d9559a",
  black: "#211d19",
};
export function strokeHit(
  stroke: DrawingStroke,
  point: [number, number],
): boolean {
  const a = stroke.points[0],
    b = stroke.points[stroke.points.length - 1];
  let segments = stroke.points;
  if (stroke.tool === "rectangle")
    segments = [a, [b[0], a[1]], b, [a[0], b[1]], a];
  if (stroke.tool === "ellipse") {
    const rx = Math.abs(b[0] - a[0]) / 2,
      ry = Math.abs(b[1] - a[1]) / 2;
    if (rx && ry)
      return (
        Math.abs(
          Math.hypot(
            (point[0] - (a[0] + b[0]) / 2) / rx,
            (point[1] - (a[1] + b[1]) / 2) / ry,
          ) - 1,
        ) < 0.15
      );
  }
  return segments.some((start, i) => {
    const end = segments[i + 1] || start,
      dx = end[0] - start[0],
      dy = end[1] - start[1];
    const t = Math.max(
      0,
      Math.min(
        1,
        ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) /
          (dx * dx + dy * dy || 1),
      ),
    );
    return (
      Math.hypot(point[0] - start[0] - t * dx, point[1] - start[1] - t * dy) <
      0.03
    );
  });
}
export function DrawingLayer({ strokes }: { strokes: DrawingStroke[] }) {
  return (
    <svg
      className="teacher-ink"
      viewBox="0 0 1000 1000"
      preserveAspectRatio="none"
      aria-label="Teacher drawings"
    >
      {strokes.map((s) => {
        const a = s.points[0],
          b = s.points[s.points.length - 1],
          color = inkColors[s.color];
        const attrs = {
          stroke: color,
          strokeWidth: s.width * 720,
          vectorEffect: "non-scaling-stroke",
          fill: "none",
          opacity: s.tool === "highlighter" ? 0.35 : 1,
          strokeLinecap: "round" as const,
          strokeLinejoin: "round" as const,
        };
        if (s.tool === "rectangle")
          return (
            <rect
              key={s.id}
              x={Math.min(a[0], b[0]) * 1000}
              y={Math.min(a[1], b[1]) * 1000}
              width={Math.abs(b[0] - a[0]) * 1000}
              height={Math.abs(b[1] - a[1]) * 1000}
              {...attrs}
            />
          );
        if (s.tool === "ellipse")
          return (
            <ellipse
              key={s.id}
              cx={(a[0] + b[0]) * 500}
              cy={(a[1] + b[1]) * 500}
              rx={Math.abs(b[0] - a[0]) * 500}
              ry={Math.abs(b[1] - a[1]) * 500}
              {...attrs}
            />
          );
        const path = s.points
          .map((p, i) => `${i ? "L" : "M"}${p[0] * 1000},${p[1] * 1000}`)
          .join(" ");
        if (s.tool === "arrow") {
          const angle = Math.atan2(b[1] - a[1], b[0] - a[0]),
            length = 0.025;
          return (
            <path
              key={s.id}
              d={`${path} M${(b[0] - length * Math.cos(angle - 0.5)) * 1000},${(b[1] - length * Math.sin(angle - 0.5)) * 1000} L${b[0] * 1000},${b[1] * 1000} L${(b[0] - length * Math.cos(angle + 0.5)) * 1000},${(b[1] - length * Math.sin(angle + 0.5)) * 1000}`}
              {...attrs}
            />
          );
        }
        return <path key={s.id} d={path} {...attrs} />;
      })}
    </svg>
  );
}
export function MarkingSurface({
  value,
  change,
  children,
  enabled,
}: {
  value: TeacherMarking;
  change: (value: TeacherMarking) => void;
  children: ReactNode;
  enabled: boolean;
}) {
  const [tool, setTool] = useState("select"),
    [color, setColor] = useState<DrawingStroke["color"]>("red"),
    [draft, setDraft] = useState<DrawingStroke | null>(null),
    [undo, setUndo] = useState<DrawingStroke[][]>([]),
    [redo, setRedo] = useState<DrawingStroke[][]>([]);
  const commit = (strokes: DrawingStroke[]) => {
    setUndo((old) => [...old.slice(-99), value.strokes]);
    setRedo([]);
    change({ ...value, strokes });
  };
  const container = useRef<HTMLDivElement>(null),
    paper = useRef<HTMLDivElement>(null),
    drawing = useRef<DrawingStroke | null>(null);
  const [size, setSize] = useState({ scale: 1, height: 240 });
  useEffect(() => {
    const update = () =>
      setSize({
        scale: Math.min(1, (container.current?.clientWidth || 720) / 720),
        height: paper.current?.offsetHeight || 240,
      });
    const observer = new ResizeObserver(update);
    if (container.current) observer.observe(container.current);
    if (paper.current) observer.observe(paper.current);
    update();
    return () => observer.disconnect();
  }, []);
  const point = (event: React.PointerEvent): [number, number] => {
    const r = paper.current!.getBoundingClientRect();
    return [
      Math.max(0, Math.min(1, (event.clientX - r.left) / r.width)),
      Math.max(0, Math.min(1, (event.clientY - r.top) / r.height)),
    ];
  };
  return (
    <div>
      {enabled && (
        <div
          className="ink-toolbar"
          role="toolbar"
          aria-label="Teacher drawing tools"
        >
          <label>
            Tool
            <select
              aria-label="Drawing tool"
              value={tool}
              onChange={(e) => setTool(e.target.value)}
            >
              {[
                "select",
                "pen",
                "highlighter",
                "rectangle",
                "ellipse",
                "arrow",
                "eraser",
              ].map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label>
            Color
            <select
              aria-label="Ink color"
              value={color}
              onChange={(e) =>
                setColor(e.target.value as DrawingStroke["color"])
              }
            >
              {Object.keys(inkColors).map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            disabled={!undo.length}
            onClick={() => {
              setRedo((old) => [...old, value.strokes]);
              change({ ...value, strokes: undo[undo.length - 1] });
              setUndo((old) => old.slice(0, -1));
            }}
          >
            Undo ink
          </button>
          <button
            type="button"
            disabled={!redo.length}
            onClick={() => {
              setUndo((old) => [...old, value.strokes]);
              change({ ...value, strokes: redo[redo.length - 1] });
              setRedo((old) => old.slice(0, -1));
            }}
          >
            Redo ink
          </button>
          <button
            type="button"
            disabled={!value.strokes.length}
            onClick={() => {
              if (window.confirm("Clear drawings on this response?")) {
                commit([]);
              }
            }}
          >
            Clear ink
          </button>
        </div>
      )}
      <div
        className="paper-scale-container"
        ref={container}
        style={{ height: size.height * size.scale }}
      >
        <div
          ref={paper}
          className="response-paper"
          style={{ transform: `scale(${size.scale})` }}
        >
          {children}
          <DrawingLayer
            strokes={[...value.strokes, ...(draft ? [draft] : [])]}
          />
          {enabled && tool !== "select" && (
            <svg
              className="ink-input"
              aria-label="Draw on response"
              onPointerDown={(e) => {
                e.preventDefault();
                e.currentTarget.setPointerCapture(e.pointerId);
                const p = point(e);
                if (tool === "eraser") {
                  const index = value.strokes.findIndex((s) => strokeHit(s, p));
                  if (index >= 0)
                    commit(value.strokes.filter((_, i) => i !== index));
                  return;
                }
                drawing.current = {
                  id: newId(),
                  tool: tool as DrawingStroke["tool"],
                  color,
                  width: tool === "highlighter" ? 0.025 : 0.003,
                  points: [p, p],
                };
                setDraft(drawing.current);
              }}
              onPointerMove={(e) => {
                const stroke = drawing.current;
                if (!stroke) return;
                const p = point(e);
                stroke.points = ["pen", "highlighter"].includes(stroke.tool)
                  ? [...stroke.points.slice(0, 2999), p]
                  : [stroke.points[0], p];
                setDraft({ ...stroke });
              }}
              onPointerUp={() => {
                if (drawing.current) {
                  commit([...value.strokes, drawing.current]);
                }
                drawing.current = null;
                setDraft(null);
              }}
              onPointerCancel={() => {
                drawing.current = null;
                setDraft(null);
              }}
            />
          )}
        </div>
      </div>
    </div>
  );
}
