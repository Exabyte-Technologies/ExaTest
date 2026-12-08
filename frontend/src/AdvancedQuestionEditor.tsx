import { useContext, useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2, FileText, X } from "lucide-react";
import { api } from "./api";
import { CodeExecution } from "./CodeExecution";
import { newId } from "./compatibility";
import type { Question } from "./types";
import {
  gradingMode,
  isAdvanced,
  richOption,
  type HotspotRegion,
  type Language,
  type NumberKey,
  type QuestionConfig,
  type QuestionKey,
  type RichOption,
  type TextKey,
} from "./question-system";
import { AuthoringDisabled, RichOptionEditor } from "./RichOption";
import { AdvancedResponse, RichDropdown } from "./AdvancedResponse";

export function EssayReferenceSettings({
  q,
  change,
  testId,
}: {
  q: Question;
  change: (v: Partial<Question>) => void;
  testId: string | number;
}) {
  const input = useRef<HTMLInputElement>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [name, setName] = useState("");
  return (
    <section className="question-setting-section">
      <h3>Split-view PDF reference</h3>
      <p>
        Attach instructions or reference material beside the student's essay.
        The PDF viewer has its own page and zoom controls.
      </p>
      {q.reference_pdf && (
        <div className="attached-reference">
          <FileText size={20} />
          <span>{name || "Reference PDF attached"}</span>
          <button
            type="button"
            className="icon"
            aria-label="Remove PDF reference"
            onClick={() => change({ reference_pdf: undefined })}
          >
            <X size={17} />
          </button>
        </div>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
      >
        {busy
          ? "Uploading PDF…"
          : q.reference_pdf
            ? "Replace reference PDF"
            : "Attach reference PDF"}
      </button>
      <input
        type="file"
        hidden
        ref={input}
        accept="application/pdf"
        onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (!file) return;
          const data = new FormData();
          data.append("file", file);
          setBusy(true);
          setError("");
          try {
            const result = await api<{ url: string; name: string }>(
              `/tests/${testId}/references`,
              data,
            );
            change({ reference_pdf: result.url });
            setName(result.name);
          } catch (error) {
            setError(
              error instanceof Error ? error.message : "PDF upload failed.",
            );
          } finally {
            setBusy(false);
          }
        }}
      />
      <small>Up to 25 MB and 100 pages; encrypted PDFs are not accepted.</small>
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export function GradingSettings({
  q,
  change,
}: {
  q: Question;
  change: (q: Partial<Question>) => void;
}) {
  const manualOnly = [
    "short",
    "essay",
    "file_upload",
    "drawing",
    "coding",
    "audio",
    "video",
  ].includes(q.type);
  const mode = gradingMode(q);
  return (
    <div className="question-setting-section">
      <h3>Marking</h3>
      <div className="form-row">
        <label>
          Marking mode
          <select
            value={mode}
            onChange={(e) =>
              change({
                grading_mode: e.target.value as Question["grading_mode"],
                points: e.target.value === "ungraded" ? 0 : q.points || 1,
              })
            }
          >
            {!manualOnly && <option value="auto">Automatic</option>}
            <option value="manual">Teacher marked</option>
            <option value="ungraded">Ungraded / survey</option>
          </select>
        </label>
        {mode === "auto" && isAdvanced(q) && !["slider"].includes(q.type) && (
          <label className="checkline">
            <input
              type="checkbox"
              checked={q.partial_credit || false}
              onChange={(e) => change({ partial_credit: e.target.checked })}
            />
            Award partial credit
          </label>
        )}
      </div>
      <small>
        {mode === "ungraded"
          ? "Collected for completion and reports; excluded from marks and percentages."
          : mode === "manual"
            ? "Teachers award marks and feedback in the grading workspace."
            : "Answer keys stay private. Extra incorrect selections reduce partial credit; scores cannot fall below zero."}
      </small>
    </div>
  );
}

function RichList({
  title,
  items,
  change,
  testId,
  maximum = 100,
}: {
  title: string;
  items: RichOption[];
  change: (v: RichOption[]) => void;
  testId: string | number;
  maximum?: number;
}) {
  return (
    <section className="question-setting-section">
      <header>
        <h3>{title}</h3>
        <small>
          {items.length} / {maximum}
        </small>
      </header>
      <div className="rich-item-list">
        {items.map((item, i) => (
          <div className="rich-item-row" key={item.id}>
            <span className="order-position">{i + 1}</span>
            <RichOptionEditor
              value={item}
              label={`${title} ${i + 1}`}
              testId={testId}
              change={(value) =>
                change(items.map((v) => (v.id === item.id ? value : v)))
              }
            />
            <div className="order-move-buttons">
              <button
                className="icon"
                type="button"
                disabled={i === 0}
                aria-label={`Move ${title} ${i + 1} up`}
                onClick={() => {
                  const next = [...items];
                  [next[i - 1], next[i]] = [next[i], next[i - 1]];
                  change(next);
                }}
              >
                <ArrowUp size={15} />
              </button>
              <button
                className="icon"
                type="button"
                disabled={i === items.length - 1}
                aria-label={`Move ${title} ${i + 1} down`}
                onClick={() => {
                  const next = [...items];
                  [next[i + 1], next[i]] = [next[i], next[i + 1]];
                  change(next);
                }}
              >
                <ArrowDown size={15} />
              </button>
              <button
                className="icon"
                type="button"
                aria-label={`Remove ${title} ${i + 1}`}
                onClick={() => change(items.filter((v) => v.id !== item.id))}
              >
                <Trash2 size={15} />
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="button-row">
        <button
          type="button"
          disabled={items.length >= maximum}
          onClick={() => change([...items, richOption()])}
        >
          <Plus size={16} />
          Add {title.toLowerCase().replace(/s$/, "")}
        </button>
      </div>
    </section>
  );
}

function AcceptedText({
  value,
  change,
}: {
  value?: string | TextKey | NumberKey;
  change: (v: TextKey) => void;
}) {
  const key: TextKey =
    typeof value === "object" && "accepted" in value ? value : { accepted: [] };
  return (
    <div>
      <label>
        Accepted answers (one per line)
        <textarea
          rows={3}
          value={key.accepted.join("\n")}
          onChange={(e) =>
            change({ ...key, accepted: e.target.value.split("\n") })
          }
        />
      </label>
      <label className="checkline">
        <input
          type="checkbox"
          checked={key.case_sensitive || false}
          onChange={(e) => change({ ...key, case_sensitive: e.target.checked })}
        />
        Match letter case
      </label>
    </div>
  );
}

export function RegionLayer({ regions }: { regions: HotspotRegion[] }) {
  return (
    <svg
      className="author-hotspot-regions"
      viewBox="0 0 1000 1000"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {regions.map((r, i) => {
        const [a, b] = r.points,
          props = {
            fill: "#27834a33",
            stroke: "#27834a",
            strokeWidth: 3,
            vectorEffect: "non-scaling-stroke" as const,
          };
        if (!a || !b) return null;
        return (
          <g key={r.id}>
            {r.shape === "rect" ? (
              <rect
                x={Math.min(a[0], b[0]) * 1000}
                y={Math.min(a[1], b[1]) * 1000}
                width={Math.abs(a[0] - b[0]) * 1000}
                height={Math.abs(a[1] - b[1]) * 1000}
                {...props}
              />
            ) : r.shape === "ellipse" ? (
              <ellipse
                cx={(a[0] + b[0]) * 500}
                cy={(a[1] + b[1]) * 500}
                rx={Math.abs(a[0] - b[0]) * 500}
                ry={Math.abs(a[1] - b[1]) * 500}
                {...props}
              />
            ) : (
              <polygon
                points={r.points
                  .map((p) => `${p[0] * 1000},${p[1] * 1000}`)
                  .join(" ")}
                {...props}
              />
            )}
            <text
              x={a[0] * 1000 + 8}
              y={a[1] * 1000 + 26}
              fill="#196334"
              fontSize={24}
            >
              {i + 1}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function HotspotEditor({
  q,
  update,
}: {
  q: Question;
  update: (k: QuestionKey) => void;
}) {
  const disabled = useContext(AuthoringDisabled);
  const [shape, setShape] = useState<HotspotRegion["shape"]>("rect"),
    [draft, setDraft] = useState<HotspotRegion | null>(null),
    [vertices, setVertices] = useState<[number, number][]>([]);
  const pending = useRef<HotspotRegion | null>(null),
    board = useRef<HTMLDivElement>(null);
  const regions = q.key?.regions || [];
  const [coordinates, setCoordinates] = useState("10,10; 40,40"),
    [coordinateError, setCoordinateError] = useState("");
  const point = (e: { clientX: number; clientY: number }): [number, number] => {
    const b = board.current!.getBoundingClientRect();
    return [
      Math.max(0, Math.min(1, (e.clientX - b.left) / b.width)),
      Math.max(0, Math.min(1, (e.clientY - b.top) / b.height)),
    ];
  };
  return (
    <section className="question-setting-section">
      <h3>Correct hotspot regions</h3>
      <p>
        These shapes are private. Draw over the image to define the accepted
        answer areas.
      </p>
      <div className="button-row">
        <label>
          Shape
          <select
            value={shape}
            onChange={(e) => {
              setShape(e.target.value as typeof shape);
              setVertices([]);
            }}
          >
            <option value="rect">Rectangle</option>
            <option value="ellipse">Ellipse</option>
            <option value="polygon">Polygon</option>
          </select>
        </label>
        {shape === "polygon" && (
          <>
            <button
              type="button"
              disabled={vertices.length < 3}
              onClick={() => {
                update({
                  ...q.key,
                  regions: [
                    ...regions,
                    { id: newId(), shape, points: vertices },
                  ],
                });
                setVertices([]);
              }}
            >
              Finish polygon
            </button>
            <button
              type="button"
              disabled={!vertices.length}
              onClick={() => setVertices((v) => v.slice(0, -1))}
            >
              Undo vertex
            </button>
          </>
        )}
      </div>
      {q.image ? (
        <div
          className="hotspot-board author-hotspot-board"
          style={disabled ? { pointerEvents: "none" } : undefined}
          ref={board}
          onClick={(e) => {
            if (shape === "polygon") setVertices((v) => [...v, point(e)]);
          }}
          onPointerDown={(e) => {
            if (shape === "polygon") return;
            e.currentTarget.setPointerCapture(e.pointerId);
            const p = point(e);
            pending.current = { id: newId(), shape, points: [p, p] };
            setDraft(pending.current);
          }}
          onPointerMove={(e) => {
            if (pending.current) {
              pending.current = {
                ...pending.current,
                points: [pending.current.points[0], point(e)],
              };
              setDraft(pending.current);
            }
          }}
          onPointerCancel={() => {
            pending.current = null;
            setDraft(null);
          }}
          onPointerUp={(e) => {
            if (e.currentTarget.hasPointerCapture(e.pointerId))
              e.currentTarget.releasePointerCapture(e.pointerId);
            const d = pending.current;
            if (
              d &&
              Math.abs(d.points[0][0] - d.points[1][0]) > 0.003 &&
              Math.abs(d.points[0][1] - d.points[1][1]) > 0.003
            )
              update({ ...q.key, regions: [...regions, d] });
            pending.current = null;
            setDraft(null);
          }}
        >
          <img
            src={q.image}
            alt={q.config?.alt || "Draw correct answer regions"}
            draggable={false}
          />
          <RegionLayer
            regions={[
              ...regions,
              ...(draft ? [draft] : []),
              ...(vertices.length >= 2
                ? [
                    {
                      id: "polygon-draft",
                      shape: "polygon" as const,
                      points: vertices,
                    },
                  ]
                : []),
            ]}
          />
        </div>
      ) : (
        <p>Add the question image above to draw answer regions.</p>
      )}
      <details className="coordinate-editor">
        <summary>Define a region with coordinates</summary>
        <p>
          Enter percentage coordinates as x,y pairs separated by semicolons.
          Rectangles and ellipses use two opposite corners; polygons need at
          least three vertices.
        </p>
        <label>
          Region coordinates
          <input
            value={coordinates}
            onChange={(e) => setCoordinates(e.target.value)}
            placeholder="10,10; 40,40"
          />
        </label>
        <button
          type="button"
          disabled={disabled}
          onClick={() => {
            const points = coordinates
              .split(";")
              .map((pair) => pair.trim().split(",").map(Number));
            if (
              points.some(
                (p) =>
                  p.length !== 2 ||
                  p.some((v) => !Number.isFinite(v) || v < 0 || v > 100),
              ) ||
              (shape === "polygon"
                ? points.length < 3 || points.length > 50
                : points.length !== 2) ||
              (shape !== "polygon" &&
                (points[0][0] === points[1][0] ||
                  points[0][1] === points[1][1]))
            ) {
              setCoordinateError(
                "Enter valid, non-empty coordinates between 0 and 100 for this shape.",
              );
              return;
            }
            update({
              ...q.key,
              regions: [
                ...regions,
                {
                  id: newId(),
                  shape,
                  points: points.map(
                    (p) => [p[0] / 100, p[1] / 100] as [number, number],
                  ),
                },
              ],
            });
            setCoordinateError("");
          }}
        >
          Add region
        </button>
        {coordinateError && <p role="alert">{coordinateError}</p>}
      </details>
      <div className="button-row">
        {regions.map((r, i) => (
          <button
            key={r.id}
            type="button"
            onClick={() =>
              update({
                ...q.key,
                regions: regions.filter((v) => v.id !== r.id),
              })
            }
          >
            Remove region {i + 1}
          </button>
        ))}
      </div>
      <small>
        Each region needs its own marker. Repeated markers in one region cannot
        earn extra credit.
      </small>
    </section>
  );
}

export function AdvancedQuestionEditor({
  q,
  change,
  testId,
  disabled = false,
}: {
  q: Question;
  change: (v: Partial<Question>) => void;
  testId: string | number;
  disabled?: boolean;
}) {
  const cfg = q.config || {},
    key = q.key || {},
    mode = gradingMode(q),
    keyed = mode === "auto";
  const executionEnabled = useContext(CodeExecution);
  const config = (patch: Partial<QuestionConfig>, nextKey = key) =>
    change({ config: { ...cfg, ...patch }, key: nextKey });
  const answerKey = (patch: QuestionKey) =>
    change({ key: { ...key, ...patch } });
  const [languages, setLanguages] = useState<Language[]>([]),
    [runnerMessage, setRunnerMessage] = useState("");
  const textArea = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (q.type !== "coding") return;
    const controller = new AbortController();
    api<{ languages: Language[]; detail?: string }>(
      "/coding/languages",
      undefined,
      undefined,
      controller.signal,
    )
      .then((r) => {
        setLanguages(r.languages);
        setRunnerMessage(r.detail || "");
      })
      .catch((e) => {
        if (!controller.signal.aborted)
          setRunnerMessage(
            e instanceof Error ? e.message : "Code runner unavailable.",
          );
      });
    return () => controller.abort();
  }, [q.type]);
  const list = (
    title: string,
    field:
      | "options"
      | "items"
      | "left"
      | "right"
      | "rows"
      | "columns"
      | "categories"
      | "bank",
    extra?: (items: RichOption[]) => QuestionKey,
  ) => (
    <RichList
      title={title}
      items={cfg[field] || []}
      testId={testId}
      change={(items) => {
        let next = extra ? extra(items) : { ...key };
        if (field === "options")
          next = {
            ...next,
            selected: (next.selected || []).filter((id) =>
              items.some((o) => o.id === id),
            ),
          };
        if (field === "items" && q.type === "classification")
          next = {
            ...next,
            assignments: Object.fromEntries(
              Object.entries(next.assignments || {}).filter(([id]) =>
                items.some((o) => o.id === id),
              ),
            ),
          };
        if (field === "categories")
          next = {
            ...next,
            assignments: Object.fromEntries(
              Object.entries(next.assignments || {}).map(([id, cats]) => [
                id,
                cats.filter((cat) => items.some((o) => o.id === cat)),
              ]),
            ),
          };
        if (field === "bank" && cfg.mode === "wordbank")
          next = {
            ...next,
            values: Object.fromEntries(
              Object.entries(next.values || {}).filter(
                ([, id]) =>
                  typeof id === "string" && items.some((o) => o.id === id),
              ),
            ),
          };
        if (field === "left" || field === "right")
          next = {
            ...next,
            links: (next.links || []).filter((pair) =>
              items.some((o) => o.id === pair[field === "left" ? 0 : 1]),
            ),
          };
        if ((field === "rows" || field === "columns") && q.type === "likert")
          next = {
            ...next,
            values: Object.fromEntries(
              Object.entries(next.values || {}).filter(([id, value]) =>
                field === "rows"
                  ? items.some((o) => o.id === id)
                  : value === "na" || items.some((o) => o.id === value),
              ),
            ),
          };
        config({ [field]: items }, next);
      }}
    />
  );
  const previewKey = (a: Parameters<typeof AdvancedResponse>[0]["value"]) => (
    <AdvancedResponse
      q={{ ...q, config: { ...cfg, shuffle: false } }}
      value={a}
      disabled={disabled}
      onChange={(a) => {
        if (typeof a !== "object" || Array.isArray(a)) return;
        if (a.kind === "matching") answerKey({ links: a.links });
        if (a.kind === "likert") answerKey({ values: a.values });
        if (a.kind === "classification")
          answerKey({ assignments: a.assignments });
        if (a.kind === "hot_text") answerKey({ selected: a.selected });
      }}
    />
  );

  return (
    <AuthoringDisabled.Provider value={disabled}>
      <div className="advanced-question-editor" aria-disabled={disabled}>
        {q.type === "dropdown" && (
          <>
            {list("Options", "options")}
            <div className="question-setting-section">
              <label className="checkline">
                <input
                  type="checkbox"
                  checked={cfg.multiple || false}
                  onChange={(e) =>
                    config(
                      {
                        multiple: e.target.checked,
                        min_selections: e.target.checked
                          ? (cfg.min_selections ?? 1)
                          : 1,
                        max_selections: e.target.checked
                          ? cfg.options?.length || 1
                          : 1,
                      },
                      {
                        ...key,
                        selected: e.target.checked
                          ? key.selected
                          : key.selected?.slice(0, 1),
                      },
                    )
                  }
                />
                Allow more than one selection
              </label>
              {cfg.multiple && (
                <div className="form-row">
                  <label>
                    Minimum selections
                    <input
                      type="number"
                      min={0}
                      max={cfg.options?.length || 100}
                      value={cfg.min_selections ?? 1}
                      onChange={(e) =>
                        config({ min_selections: Number(e.target.value) })
                      }
                    />
                  </label>
                  <label>
                    Maximum selections
                    <input
                      type="number"
                      min={1}
                      max={cfg.options?.length || 100}
                      value={cfg.max_selections ?? cfg.options?.length ?? 1}
                      onChange={(e) =>
                        config({ max_selections: Number(e.target.value) })
                      }
                    />
                  </label>
                </div>
              )}
              {keyed && (
                <>
                  <h4>Correct selection</h4>
                  <RichDropdown
                    options={cfg.options || []}
                    selected={key.selected || []}
                    change={(selected) => answerKey({ selected })}
                    multiple={cfg.multiple}
                    maximum={cfg.max_selections}
                  />
                </>
              )}
            </div>
          </>
        )}
        {q.type === "ordering" && (
          <>
            {list("Items in correct order", "items", (items) => ({
              ...key,
              order: items.map((o) => o.id),
            }))}
            <div className="question-setting-section">
              <label className="checkline">
                <input
                  type="checkbox"
                  checked={cfg.shuffle !== false}
                  onChange={(e) => config({ shuffle: e.target.checked })}
                />
                Shuffle the student's starting order
              </label>
              {keyed && (
                <button
                  type="button"
                  onClick={() =>
                    answerKey({ order: cfg.items?.map((o) => o.id) || [] })
                  }
                >
                  Use the displayed order as correct
                </button>
              )}
            </div>
          </>
        )}
        {q.type === "matching" && (
          <>
            {list("Left options", "left")}
            {list("Right options", "right")}
            <div className="question-setting-section">
              <label>
                Matching rules
                <select
                  value={cfg.mode || "one_to_one"}
                  onChange={(e) =>
                    config(
                      { mode: e.target.value as QuestionConfig["mode"] },
                      { links: [] },
                    )
                  }
                >
                  <option value="one_to_one">One to one</option>
                  <option value="many_to_one">Many to one</option>
                  <option value="many_to_many">Many to many</option>
                </select>
              </label>
              <label className="checkline">
                <input
                  type="checkbox"
                  checked={cfg.shuffle !== false}
                  onChange={(e) => config({ shuffle: e.target.checked })}
                />
                Shuffle both columns independently
              </label>
              {keyed && (
                <>
                  <h4>Connect the correct pairs</h4>
                  {previewKey({ kind: "matching", links: key.links || [] })}
                </>
              )}
            </div>
          </>
        )}
        {q.type === "hotspot" && (
          <>
            <div className="question-setting-section">
              <label>
                Image description
                <input
                  value={cfg.alt || ""}
                  maxLength={1000}
                  onChange={(e) => config({ alt: e.target.value })}
                />
              </label>
              <label>
                Maximum markers
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={cfg.max_selections || 1}
                  onChange={(e) =>
                    config({ max_selections: Number(e.target.value) })
                  }
                />
              </label>
            </div>
            {keyed && (
              <HotspotEditor q={q} update={(value) => change({ key: value })} />
            )}
          </>
        )}
        {q.type === "cloze" && (
          <>
            <section className="question-setting-section">
              <h3>Passage and blanks</h3>
              <label>
                Passage
                <textarea
                  ref={textArea}
                  rows={7}
                  value={cfg.passage || ""}
                  onChange={(e) => config({ passage: e.target.value })}
                />
              </label>
              <p className="question-settings-help">
                A placeholder such as {"{{blank1}}"} becomes a response field.
                Use each label exactly once.
              </p>
              <label>
                Response mode
                <select
                  value={cfg.mode || "text"}
                  onChange={(e) =>
                    config(
                      { mode: e.target.value as QuestionConfig["mode"] },
                      { values: {} },
                    )
                  }
                >
                  <option value="text">Type an answer</option>
                  <option value="dropdown">Choose from dropdowns</option>
                  <option value="wordbank">Drag from a word bank</option>
                </select>
              </label>
              <div className="button-row">
                <button
                  type="button"
                  onClick={() => {
                    const blanks = cfg.blanks || [];
                    let n = blanks.length + 1;
                    while (blanks.some((b) => b.label === "blank" + n)) n++;
                    const label = "blank" + n,
                      token = `{{${label}}}`,
                      start =
                        textArea.current?.selectionStart ??
                        cfg.passage?.length ??
                        0,
                      end = textArea.current?.selectionEnd ?? start;
                    config({
                      passage:
                        (cfg.passage || "").slice(0, start) +
                        token +
                        (cfg.passage || "").slice(end),
                      blanks: [
                        ...blanks,
                        {
                          id: newId(),
                          label,
                          options: [richOption(), richOption()],
                        },
                      ],
                    });
                  }}
                >
                  Insert blank
                </button>
              </div>
              {(cfg.blanks || []).map((blank) => (
                <div className="blank-editor-card" key={blank.id}>
                  <header>
                    <strong>{blank.label}</strong>
                    <button
                      type="button"
                      className="icon"
                      aria-label={"Remove " + blank.label}
                      onClick={() =>
                        config(
                          {
                            blanks: cfg.blanks?.filter(
                              (v) => v.id !== blank.id,
                            ),
                            passage: (cfg.passage || "").replace(
                              `{{${blank.label}}}`,
                              "",
                            ),
                          },
                          {
                            ...key,
                            values: Object.fromEntries(
                              Object.entries(key.values || {}).filter(
                                ([id]) => id !== blank.id,
                              ),
                            ),
                          },
                        )
                      }
                    >
                      <Trash2 size={16} />
                    </button>
                  </header>
                  {cfg.mode === "dropdown" && (
                    <RichList
                      title={"Options for " + blank.label}
                      items={blank.options || []}
                      testId={testId}
                      change={(options) =>
                        config(
                          {
                            blanks: cfg.blanks?.map((v) =>
                              v.id === blank.id ? { ...v, options } : v,
                            ),
                          },
                          {
                            ...key,
                            values: Object.fromEntries(
                              Object.entries(key.values || {}).filter(
                                ([id, value]) =>
                                  id !== blank.id ||
                                  options.some((o) => o.id === value),
                              ),
                            ),
                          },
                        )
                      }
                    />
                  )}
                  {keyed &&
                    (cfg.mode === "text" || !cfg.mode ? (
                      <AcceptedText
                        value={key.values?.[blank.id]}
                        change={(value) =>
                          answerKey({
                            values: { ...key.values, [blank.id]: value },
                          })
                        }
                      />
                    ) : (
                      <label>
                        Correct answer
                        <RichDropdown
                          options={
                            cfg.mode === "wordbank"
                              ? cfg.bank || []
                              : blank.options || []
                          }
                          selected={
                            typeof key.values?.[blank.id] === "string"
                              ? [key.values[blank.id] as string]
                              : []
                          }
                          change={(ids) =>
                            answerKey({
                              values: {
                                ...key.values,
                                [blank.id]: ids[0] || "",
                              },
                            })
                          }
                        />
                      </label>
                    ))}
                </div>
              ))}
            </section>
            {cfg.mode === "wordbank" && (
              <>
                {list("Word bank", "bank")}
                <label className="checkline">
                  <input
                    type="checkbox"
                    checked={cfg.reuse || false}
                    onChange={(e) => {
                      const used = new Set<string>();
                      const values = Object.fromEntries(
                        Object.entries(key.values || {}).filter(([, value]) => {
                          if (e.target.checked || typeof value !== "string")
                            return true;
                          if (used.has(value)) return false;
                          used.add(value);
                          return true;
                        }),
                      );
                      config({ reuse: e.target.checked }, { ...key, values });
                    }}
                  />
                  Allow bank entries to be reused
                </label>
              </>
            )}
          </>
        )}
        {(q.type === "likert" || q.type === "table") && (
          <>
            {q.type === "likert" ? (
              <>
                {list("Statements", "rows")}
                {list("Scale labels", "columns")}
                <label className="checkline">
                  <input
                    type="checkbox"
                    checked={cfg.allow_na || false}
                    onChange={(e) =>
                      config(
                        { allow_na: e.target.checked },
                        {
                          ...key,
                          values: Object.fromEntries(
                            Object.entries(key.values || {}).filter(
                              ([, value]) => e.target.checked || value !== "na",
                            ),
                          ),
                        },
                      )
                    }
                  />
                  Include N/A
                </label>
                {keyed && (
                  <section className="question-setting-section">
                    <h3>Correct response for each statement</h3>
                    {previewKey({
                      kind: "likert",
                      values: Object.fromEntries(
                        Object.entries(key.values || {}).filter(
                          ([, v]) => typeof v === "string",
                        ),
                      ) as Record<string, string>,
                    })}
                  </section>
                )}
              </>
            ) : (
              <>
                {(["rows", "columns"] as const).map((axis) => (
                  <RichList
                    key={axis}
                    title={axis === "rows" ? "Rows" : "Columns"}
                    maximum={axis === "rows" ? 50 : 20}
                    items={cfg[axis] || []}
                    testId={testId}
                    change={(items) => {
                      const rows = axis === "rows" ? items : cfg.rows || [],
                        cols = axis === "columns" ? items : cfg.columns || [];
                      const cells = rows.flatMap((r) =>
                        cols.map(
                          (c) =>
                            cfg.cells?.find(
                              (v) => v.row_id === r.id && v.column_id === c.id,
                            ) || {
                              id: newId(),
                              row_id: r.id,
                              column_id: c.id,
                              editable: true,
                              kind: "text" as const,
                            },
                        ),
                      );
                      config(
                        { [axis]: items, cells },
                        {
                          ...key,
                          values: Object.fromEntries(
                            Object.entries(key.values || {}).filter(([id]) =>
                              cells.some((c) => c.id === id),
                            ),
                          ),
                        },
                      );
                    }}
                  />
                ))}
                <section className="question-setting-section">
                  <h3>Cell settings</h3>
                  <div className="table-cell-editor-list">
                    {cfg.cells?.map((cell) => {
                      const set = (patch: Partial<typeof cell>) => {
                        const reset =
                          "kind" in patch ||
                          "editable" in patch ||
                          (patch.options &&
                            !patch.options.some(
                              (o) => o.id === key.values?.[cell.id],
                            ));
                        config(
                          {
                            cells: cfg.cells?.map((c) =>
                              c.id === cell.id ? { ...c, ...patch } : c,
                            ),
                          },
                          reset
                            ? {
                                ...key,
                                values: Object.fromEntries(
                                  Object.entries(key.values || {}).filter(
                                    ([id]) => id !== cell.id,
                                  ),
                                ),
                              }
                            : key,
                        );
                      };
                      const value = key.values?.[cell.id];
                      const number: NumberKey =
                        value && typeof value === "object" && "value" in value
                          ? value
                          : { value: "", tolerance: "0" };
                      return (
                        <div className="table-cell-settings" key={cell.id}>
                          <h4>
                            {cfg.rows?.find((r) => r.id === cell.row_id)?.text}{" "}
                            /{" "}
                            {
                              cfg.columns?.find((c) => c.id === cell.column_id)
                                ?.text
                            }
                          </h4>
                          <label>
                            Cell type
                            <select
                              value={
                                cell.editable === false
                                  ? "fixed"
                                  : cell.kind || "text"
                              }
                              onChange={(e) => {
                                set({
                                  editable: e.target.value !== "fixed",
                                  kind:
                                    e.target.value === "fixed"
                                      ? "text"
                                      : (e.target.value as typeof cell.kind),
                                  ...(e.target.value === "dropdown" &&
                                  !cell.options
                                    ? { options: [richOption(), richOption()] }
                                    : {}),
                                });
                              }}
                            >
                              <option value="text">Typed text</option>
                              <option value="number">Numerical</option>
                              <option value="dropdown">Dropdown</option>
                              <option value="fixed">Fixed content</option>
                            </select>
                          </label>
                          {cell.editable === false ? (
                            <RichOptionEditor
                              value={cell.content || richOption()}
                              testId={testId}
                              label="Fixed cell content"
                              change={(content) => set({ content })}
                            />
                          ) : (
                            <>
                              {cell.kind === "dropdown" && (
                                <RichList
                                  title="Cell options"
                                  items={cell.options || []}
                                  testId={testId}
                                  change={(options) => set({ options })}
                                />
                              )}
                              {keyed &&
                                (cell.kind === "dropdown" ? (
                                  <label>
                                    Correct option
                                    <RichDropdown
                                      options={cell.options || []}
                                      selected={
                                        typeof value === "string" ? [value] : []
                                      }
                                      change={(ids) =>
                                        answerKey({
                                          values: {
                                            ...key.values,
                                            [cell.id]: ids[0] || "",
                                          },
                                        })
                                      }
                                    />
                                  </label>
                                ) : cell.kind === "number" ? (
                                  <div className="form-row">
                                    <label>
                                      Correct number
                                      <input
                                        value={number.value}
                                        inputMode="decimal"
                                        onChange={(e) =>
                                          answerKey({
                                            values: {
                                              ...key.values,
                                              [cell.id]: {
                                                ...number,
                                                value: e.target.value,
                                              },
                                            },
                                          })
                                        }
                                      />
                                    </label>
                                    <label>
                                      Tolerance
                                      <input
                                        value={number.tolerance || "0"}
                                        inputMode="decimal"
                                        onChange={(e) =>
                                          answerKey({
                                            values: {
                                              ...key.values,
                                              [cell.id]: {
                                                ...number,
                                                tolerance: e.target.value,
                                              },
                                            },
                                          })
                                        }
                                      />
                                    </label>
                                  </div>
                                ) : (
                                  <AcceptedText
                                    value={value}
                                    change={(v) =>
                                      answerKey({
                                        values: { ...key.values, [cell.id]: v },
                                      })
                                    }
                                  />
                                ))}
                            </>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </section>
              </>
            )}
          </>
        )}
        {q.type === "classification" && (
          <>
            {list("Items", "items")}
            {list("Categories", "categories")}
            <label className="checkline">
              <input
                type="checkbox"
                checked={cfg.multiple || false}
                onChange={(e) =>
                  config({ multiple: e.target.checked }, { assignments: {} })
                }
              />
              Items may belong to multiple categories
            </label>
            {keyed && (
              <section className="question-setting-section">
                <h3>Correct classification</h3>
                {previewKey({
                  kind: "classification",
                  assignments: key.assignments || {},
                })}
              </section>
            )}
          </>
        )}
        {q.type === "hot_text" && (
          <section className="question-setting-section">
            <h3>Selectable passage</h3>
            <label>
              Passage
              <textarea
                ref={textArea}
                rows={6}
                value={cfg.passage || ""}
                onChange={(e) =>
                  config(
                    { passage: e.target.value, spans: [] },
                    { selected: [] },
                  )
                }
              />
            </label>
            <p className="question-settings-help">
              Editing the passage resets its spans. Generate word choices, or
              select a phrase in the text box and group it into a choice.
            </p>
            <div className="button-row">
              <button
                type="button"
                onClick={() => {
                  const passage = cfg.passage || "";
                  const spans = [...passage.matchAll(/\S+/gu)].map((m) => ({
                    id: newId(),
                    start: Array.from(passage.slice(0, m.index)).length,
                    end: Array.from(passage.slice(0, m.index! + m[0].length))
                      .length,
                  }));
                  config(
                    { spans, max_selections: spans.length || 1 },
                    { selected: [] },
                  );
                }}
              >
                Make every word selectable
              </button>
              <button
                type="button"
                onClick={() => {
                  const area = textArea.current;
                  if (!area || area.selectionStart === area.selectionEnd)
                    return;
                  const start = Array.from(
                      area.value.slice(0, area.selectionStart),
                    ).length,
                    end = Array.from(
                      area.value.slice(0, area.selectionEnd),
                    ).length;
                  config(
                    {
                      spans: [
                        ...(cfg.spans || []).filter(
                          (s) => s.end <= start || s.start >= end,
                        ),
                        { id: newId(), start, end },
                      ].sort((a, b) => a.start - b.start),
                    },
                    { selected: [] },
                  );
                }}
              >
                Group selected phrase
              </button>
            </div>
            <label>
              Maximum selections
              <input
                type="number"
                min={1}
                max={1000}
                value={
                  cfg.max_selections || Math.max(1, cfg.spans?.length || 1)
                }
                onChange={(e) =>
                  config({ max_selections: Number(e.target.value) })
                }
              />
            </label>
            {keyed && (
              <>
                <h4>Select the correct words or phrases</h4>
                {previewKey({ kind: "hot_text", selected: key.selected || [] })}
              </>
            )}
          </section>
        )}
        {q.type === "drawing" && (
          <section className="question-setting-section">
            <h3>Drawing canvas</h3>
            <label>
              Background grid
              <select
                value={cfg.grid || "none"}
                onChange={(e) =>
                  config({ grid: e.target.value as QuestionConfig["grid"] })
                }
              >
                <option value="none">Blank</option>
                <option value="lined">Lined</option>
                <option value="square">Square grid</option>
              </select>
            </label>
            <p>Use the image uploader above for a fixed drawing background.</p>
            <button
              type="button"
              disabled={!q.image}
              onClick={() => config({ background: q.image })}
            >
              Use question image as canvas background
            </button>
            {cfg.background && (
              <>
                <label>
                  Background description
                  <input
                    value={cfg.background_alt || ""}
                    onChange={(e) => config({ background_alt: e.target.value })}
                  />
                </label>
                <button
                  type="button"
                  onClick={() => config({ background: undefined })}
                >
                  Remove canvas background
                </button>
              </>
            )}
            <div className="form-row">
              <label>
                Canvas width
                <input
                  type="number"
                  min={200}
                  max={3000}
                  value={cfg.width || 1000}
                  onChange={(e) => config({ width: Number(e.target.value) })}
                />
              </label>
              <label>
                Canvas height
                <input
                  type="number"
                  min={200}
                  max={3000}
                  value={cfg.height || 700}
                  onChange={(e) => config({ height: Number(e.target.value) })}
                />
              </label>
            </div>
          </section>
        )}
        {q.type === "coding" && (
          <section className="question-setting-section">
            <h3>Language and starter code</h3>
            {runnerMessage && <p role="status">{runnerMessage}</p>}
            <label>
              {executionEnabled
                ? "Language and runtime"
                : "Programming language"}
              <select
                value={cfg.language?.id || ""}
                onChange={(e) =>
                  config({
                    language: languages.find(
                      (l) => l.id === Number(e.target.value),
                    ),
                  })
                }
              >
                <option value="">
                  {executionEnabled ? "Choose a runtime" : "Choose a language"}
                </option>
                {languages.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name} {l.version}
                  </option>
                ))}
                {cfg.language &&
                  !languages.some((l) => l.id === cfg.language!.id) && (
                    <option value={cfg.language.id}>
                      {cfg.language.name} {cfg.language.version} (currently
                      unavailable)
                    </option>
                  )}
              </select>
            </label>
            <label>
              Starter code
              <textarea
                className="code-source"
                rows={10}
                spellCheck={false}
                value={cfg.starter_code || ""}
                onChange={(e) => config({ starter_code: e.target.value })}
              />
            </label>
            <label>
              Default standard input
              <textarea
                rows={3}
                value={cfg.stdin || ""}
                onChange={(e) => config({ stdin: e.target.value })}
              />
            </label>
            <small>
              The student can run their code in isolation. Teachers grade the
              submitted source.
            </small>
          </section>
        )}
        {["file_upload", "audio", "video"].includes(q.type) && (
          <section className="question-setting-section">
            <h3>Submission limits</h3>
            <div className="form-row">
              <label>
                Maximum size (MB)
                <input
                  type="number"
                  min={1}
                  max={q.type === "video" ? 100 : 25}
                  value={cfg.max_size_mb || (q.type === "video" ? 100 : 25)}
                  onChange={(e) =>
                    config({ max_size_mb: Number(e.target.value) })
                  }
                />
              </label>
              {q.type === "file_upload" ? (
                <label>
                  Maximum files
                  <input
                    type="number"
                    min={1}
                    max={5}
                    value={cfg.max_files || 1}
                    onChange={(e) =>
                      config({ max_files: Number(e.target.value) })
                    }
                  />
                </label>
              ) : (
                <label>
                  Maximum duration (seconds)
                  <input
                    type="number"
                    min={1}
                    max={300}
                    value={cfg.max_seconds || 300}
                    onChange={(e) =>
                      config({ max_seconds: Number(e.target.value) })
                    }
                  />
                </label>
              )}
            </div>
            {q.type === "file_upload" ? (
              <fieldset>
                <legend>Accepted file types</legend>
                <div className="file-type-options">
                  {[
                    "pdf",
                    "png",
                    "jpg",
                    "jpeg",
                    "webp",
                    "txt",
                    "csv",
                    "docx",
                    "xlsx",
                    "pptx",
                  ].map((t) => (
                    <label className="checkline" key={t}>
                      <input
                        type="checkbox"
                        checked={cfg.accepted_types?.includes(t) || false}
                        onChange={(e) =>
                          config({
                            accepted_types: e.target.checked
                              ? [...(cfg.accepted_types || []), t]
                              : cfg.accepted_types?.filter((v) => v !== t),
                          })
                        }
                      />
                      {t.toUpperCase()}
                    </label>
                  ))}
                </div>
              </fieldset>
            ) : (
              <label className="checkline">
                <input
                  type="checkbox"
                  checked={cfg.allow_upload || false}
                  onChange={(e) => config({ allow_upload: e.target.checked })}
                />
                Allow an existing recording to be uploaded if capture is
                unavailable
              </label>
            )}
            <small>
              Uploads are private to the attempt. Unsupported devices are
              detected before an exam begins.
            </small>
          </section>
        )}
        {q.type === "slider" && (
          <section className="question-setting-section">
            <h3>Slider range</h3>
            <div className="form-row">
              <label>
                Minimum
                <input
                  type="number"
                  value={cfg.min ?? 0}
                  onChange={(e) => config({ min: Number(e.target.value) })}
                />
              </label>
              <label>
                Maximum
                <input
                  type="number"
                  value={cfg.max ?? 100}
                  onChange={(e) => config({ max: Number(e.target.value) })}
                />
              </label>
              <label>
                Step
                <input
                  value={cfg.step ?? "any"}
                  onChange={(e) =>
                    config({
                      step:
                        e.target.value === "any"
                          ? "any"
                          : Number(e.target.value),
                    })
                  }
                  placeholder="any for continuous"
                />
              </label>
            </div>
            <label className="checkline">
              <input
                type="checkbox"
                checked={cfg.display_value !== false}
                onChange={(e) => config({ display_value: e.target.checked })}
              />
              Show the selected numerical value
            </label>
            <div className="rich-item-list">
              {cfg.labels?.map((label, i) => (
                <div className="rich-item-row" key={label.content.id}>
                  <label>
                    Position
                    <input
                      type="number"
                      value={label.value}
                      onChange={(e) =>
                        config({
                          labels: cfg.labels?.map((l, k) =>
                            i === k
                              ? { ...l, value: Number(e.target.value) }
                              : l,
                          ),
                        })
                      }
                    />
                  </label>
                  <RichOptionEditor
                    value={label.content}
                    testId={testId}
                    label="Range label"
                    change={(content) =>
                      config({
                        labels: cfg.labels?.map((l, k) =>
                          i === k ? { ...l, content } : l,
                        ),
                      })
                    }
                  />
                  <button
                    className="icon"
                    type="button"
                    aria-label="Remove range label"
                    onClick={() =>
                      config({ labels: cfg.labels?.filter((_, k) => k !== i) })
                    }
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              ))}
            </div>
            <button
              type="button"
              onClick={() =>
                config({
                  labels: [
                    ...(cfg.labels || []),
                    { value: cfg.min ?? 0, content: richOption() },
                  ],
                })
              }
            >
              Add range label
            </button>
            {keyed && (
              <div className="question-setting-section">
                <label>
                  Accepted answer
                  <select
                    value={"value" in key ? "value" : "interval"}
                    onChange={(e) =>
                      change({
                        key:
                          e.target.value === "value"
                            ? { value: cfg.min ?? 0, tolerance: 0 }
                            : { min: cfg.min ?? 0, max: cfg.max ?? 100 },
                      })
                    }
                  >
                    <option value="interval">Interval</option>
                    <option value="value">Value with tolerance</option>
                  </select>
                </label>
                <div className="form-row">
                  {"value" in key ? (
                    <>
                      <label>
                        Correct value
                        <input
                          type="number"
                          value={key.value ?? ""}
                          onChange={(e) =>
                            answerKey({ value: Number(e.target.value) })
                          }
                        />
                      </label>
                      <label>
                        Tolerance
                        <input
                          type="number"
                          min={0}
                          value={key.tolerance ?? 0}
                          onChange={(e) =>
                            answerKey({ tolerance: Number(e.target.value) })
                          }
                        />
                      </label>
                    </>
                  ) : (
                    <>
                      <label>
                        Accepted minimum
                        <input
                          type="number"
                          value={key.min ?? ""}
                          onChange={(e) =>
                            answerKey({ min: Number(e.target.value) })
                          }
                        />
                      </label>
                      <label>
                        Accepted maximum
                        <input
                          type="number"
                          value={key.max ?? ""}
                          onChange={(e) =>
                            answerKey({ max: Number(e.target.value) })
                          }
                        />
                      </label>
                    </>
                  )}
                </div>
              </div>
            )}
          </section>
        )}
        {["file_upload", "drawing", "coding", "audio", "video"].includes(
          q.type,
        ) && (
          <section className="question-setting-section">
            <label>
              Private marking rubric
              <textarea
                rows={4}
                value={q.rubric || ""}
                onChange={(e) => change({ rubric: e.target.value })}
              />
            </label>
          </section>
        )}
      </div>
    </AuthoringDisabled.Provider>
  );
}
