import { useEffect, useId, useRef, useState } from "react";
import { ArrowDown, ArrowUp, ChevronDown, GripVertical, X } from "lucide-react";
import type { Answer, Question } from "./types";
import {
  isStructured,
  shuffled,
  type RichOption,
  type StructuredAnswer,
} from "./question-system";
import { OptionContent } from "./RichOption";
import { StudentCanvas } from "./StudentCanvas";
import { CodeQuestion } from "./CodeQuestion";
import { MediaAnswer } from "./StudentMedia";

export function RichDropdown({
  options,
  selected,
  change,
  multiple = false,
  maximum,
  disabled = false,
  label = "Choose an answer",
}: {
  options: RichOption[];
  selected: string[];
  change: (ids: string[]) => void;
  multiple?: boolean;
  maximum?: number;
  disabled?: boolean;
  label?: string;
}) {
  const [open, setOpen] = useState(false),
    [focus, setFocus] = useState(0);
  const id = useId(),
    host = useRef<HTMLDivElement>(null),
    trigger = useRef<HTMLButtonElement>(null),
    list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const outside = (e: PointerEvent) => {
      if (!host.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, []);
  useEffect(() => {
    if (open) list.current?.focus();
  }, [open]);
  useEffect(() => {
    if (open)
      document
        .getElementById(`${id}-${focus}`)
        ?.scrollIntoView?.({ block: "nearest" });
  }, [open, focus, id]);
  const choose = (index: number) => {
    const option = options[index];
    if (!option || disabled) return;
    const exists = selected.includes(option.id);
    if (multiple && !exists && selected.length >= (maximum ?? options.length))
      return;
    change(
      multiple
        ? exists
          ? selected.filter((id) => id !== option.id)
          : [...selected, option.id]
        : [option.id],
    );
    if (!multiple) {
      setOpen(false);
      trigger.current?.focus();
    }
  };
  return (
    <div ref={host} className="rich-dropdown">
      <button
        ref={trigger}
        type="button"
        className="dropdown-trigger"
        aria-label={label}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={id}
        disabled={disabled}
        onClick={() => setOpen(!open)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
          }
        }}
      >
        <span>
          {selected.length
            ? selected
                .map(
                  (id) =>
                    options.find((o) => o.id === id)?.text || "Image option",
                )
                .join(", ")
            : label}
        </span>
        <ChevronDown size={17} />
      </button>
      {open && !disabled && (
        <div
          ref={list}
          id={id}
          className="dropdown-options"
          role="listbox"
          aria-label={label}
          aria-multiselectable={multiple || undefined}
          tabIndex={0}
          aria-activedescendant={`${id}-${focus}`}
          onKeyDown={(e) => {
            if (
              [
                "ArrowDown",
                "ArrowUp",
                "Home",
                "End",
                " ",
                "Enter",
                "Escape",
              ].includes(e.key)
            )
              e.preventDefault();
            if (e.key === "ArrowDown")
              setFocus((i) => Math.min(options.length - 1, i + 1));
            if (e.key === "ArrowUp") setFocus((i) => Math.max(0, i - 1));
            if (e.key === "Home") setFocus(0);
            if (e.key === "End") setFocus(options.length - 1);
            if (e.key === " " || e.key === "Enter") choose(focus);
            if (e.key === "Escape" || e.key === "Tab") {
              setOpen(false);
              if (e.key === "Escape") trigger.current?.focus();
            }
          }}
        >
          {options.map((o, i) => (
            <div
              key={o.id}
              id={`${id}-${i}`}
              role="option"
              aria-selected={selected.includes(o.id)}
              aria-disabled={
                !selected.includes(o.id) &&
                multiple &&
                selected.length >= (maximum ?? options.length)
              }
              className={
                "rich-dropdown-option " +
                (selected.includes(o.id) ? "selected " : "") +
                (focus === i ? "focused" : "")
              }
              onMouseDown={(e) => e.preventDefault()}
              onMouseMove={() => setFocus(i)}
              onClick={() => choose(i)}
            >
              <OptionContent value={o} />
              {selected.includes(o.id) && <span aria-hidden="true">✓</span>}
            </div>
          ))}
        </div>
      )}
      {selected.length > 0 && (
        <div className="dropdown-selections">
          {selected.map((id) => {
            const option = options.find((o) => o.id === id);
            return (
              option && (
                <div className="selection-chip" key={id}>
                  <OptionContent value={option} />
                  {!disabled && (
                    <button
                      type="button"
                      className="icon"
                      aria-label={"Remove " + (option.text || "image option")}
                      onClick={() => change(selected.filter((v) => v !== id))}
                    >
                      <X size={14} />
                    </button>
                  )}
                </div>
              )
            );
          })}
        </div>
      )}
    </div>
  );
}

function Ordering({
  q,
  answer,
  change,
  disabled,
  seed,
}: {
  q: Question;
  answer?: StructuredAnswer;
  change: (a: StructuredAnswer) => void;
  disabled: boolean;
  seed: string;
}) {
  const items = q.config?.items || [],
    initial =
      q.config?.shuffle === false ? items : shuffled(items, seed + q.id);
  const order =
    answer?.kind === "ordering" ? answer.order : initial.map((o) => o.id);
  const [drag, setDrag] = useState<string | null>(null);
  const move = (id: string, position: number) => {
    const next = order.filter((v) => v !== id);
    next.splice(Math.max(0, Math.min(next.length, position)), 0, id);
    change({ kind: "ordering", order: next });
  };
  return (
    <section className="ordering-response">
      <p>Arrange the items in order. Drag a handle or use the arrow buttons.</p>
      <ol>
        {order.map((id, i) => {
          const item = items.find((o) => o.id === id);
          return (
            item && (
              <li
                key={id}
                data-order-id={id}
                onDragOver={(e) => {
                  if (!disabled) e.preventDefault();
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  if (!disabled && drag) move(drag, i);
                  setDrag(null);
                }}
              >
                {!disabled && (
                  <button
                    type="button"
                    className="icon drag-handle"
                    aria-label={"Drag " + item.text}
                    draggable
                    onDragStart={() => setDrag(id)}
                    onDragEnd={() => setDrag(null)}
                    onPointerDown={(e) => {
                      if (e.pointerType === "touch") {
                        e.currentTarget.setPointerCapture(e.pointerId);
                        setDrag(id);
                      }
                    }}
                    onPointerUp={(e) => {
                      if (e.pointerType !== "touch") return;
                      const target = document
                        .elementFromPoint(e.clientX, e.clientY)
                        ?.closest<HTMLElement>("[data-order-id]")
                        ?.dataset.orderId;
                      if (target) move(id, order.indexOf(target));
                      setDrag(null);
                    }}
                  >
                    <GripVertical size={18} />
                  </button>
                )}
                <span className="order-position">{i + 1}</span>
                <OptionContent value={item} />
                {!disabled && (
                  <div className="order-move-buttons">
                    <button
                      type="button"
                      className="icon"
                      aria-label={"Move " + item.text + " up"}
                      disabled={!i}
                      onClick={() => move(id, i - 1)}
                    >
                      <ArrowUp size={16} />
                    </button>
                    <button
                      type="button"
                      className="icon"
                      aria-label={"Move " + item.text + " down"}
                      disabled={i === order.length - 1}
                      onClick={() => move(id, i + 1)}
                    >
                      <ArrowDown size={16} />
                    </button>
                  </div>
                )}
              </li>
            )
          );
        })}
      </ol>
      {!disabled && (
        <div className="button-row">
          <button
            type="button"
            onClick={() => change({ kind: "ordering", order })}
          >
            Use this order
          </button>
          <button
            type="button"
            onClick={() =>
              change({ kind: "ordering", order: initial.map((o) => o.id) })
            }
          >
            Reset order
          </button>
        </div>
      )}
    </section>
  );
}

function Matching({
  q,
  answer,
  change,
  disabled,
  seed,
}: {
  q: Question;
  answer?: StructuredAnswer;
  change: (a: StructuredAnswer) => void;
  disabled: boolean;
  seed: string;
}) {
  const cfg = q.config || {},
    pairs = answer?.kind === "matching" ? answer.links : [];
  const [selected, setSelected] = useState<string | null>(null),
    [lines, setLines] = useState<
      { key: string; x1: number; y1: number; x2: number; y2: number }[]
    >([]);
  const host = useRef<HTMLDivElement>(null);
  const left =
      cfg.shuffle === false
        ? cfg.left || []
        : shuffled(cfg.left || [], seed + q.id + "left"),
    right =
      cfg.shuffle === false
        ? cfg.right || []
        : shuffled(cfg.right || [], seed + q.id + "right");
  useEffect(() => {
    const update = () => {
      const el = host.current;
      if (!el) return;
      const box = el.getBoundingClientRect();
      setLines(
        pairs.flatMap(([a, b]) => {
          const l = el
              .querySelector<HTMLElement>(`[data-match-left="${a}"]`)
              ?.getBoundingClientRect(),
            r = el
              .querySelector<HTMLElement>(`[data-match-right="${b}"]`)
              ?.getBoundingClientRect();
          return l && r
            ? [
                {
                  key: a + b,
                  x1: l.right - box.left,
                  y1: (l.top + l.bottom) / 2 - box.top,
                  x2: r.left - box.left,
                  y2: (r.top + r.bottom) / 2 - box.top,
                },
              ]
            : [];
        }),
      );
    };
    update();
    const observer =
      typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    if (host.current) observer?.observe(host.current);
    window.addEventListener("resize", update);
    host.current?.addEventListener("load", update, true);
    const el = host.current;
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", update);
      el?.removeEventListener("load", update, true);
    };
  }, [
    JSON.stringify(pairs),
    JSON.stringify(cfg.left),
    JSON.stringify(cfg.right),
  ]);
  const connect = (a: string, b: string) => {
    if (disabled) return;
    if (pairs.some((p) => p[0] === a && p[1] === b))
      change({
        kind: "matching",
        links: pairs.filter((p) => !(p[0] === a && p[1] === b)),
      });
    else
      change({
        kind: "matching",
        links: [
          ...pairs.filter(
            (p) =>
              (cfg.mode === "many_to_many" || p[0] !== a) &&
              ((cfg.mode !== "one_to_one" && cfg.mode !== undefined) ||
                p[1] !== b),
          ),
          [a, b],
        ],
      });
    setSelected(null);
  };
  return (
    <section className="matching-response">
      <p>
        {disabled
          ? "Submitted matches"
          : "Drag a line from a left option to a right option, or select one from each column. Select a connected pair again to remove it."}
      </p>
      <div
        className="matching-board"
        ref={host}
        onPointerUp={(e) => {
          if (!selected || disabled) return;
          const target = document
            .elementFromPoint(e.clientX, e.clientY)
            ?.closest<HTMLElement>("[data-match-right]")?.dataset.matchRight;
          if (target) connect(selected, target);
        }}
      >
        <svg className="matching-lines" aria-hidden="true">
          {lines.map(({ key, ...line }) => (
            <line key={key} {...line} />
          ))}
        </svg>
        <div>
          {left.map((o) => (
            <button
              type="button"
              data-match-left={o.id}
              key={o.id}
              aria-pressed={selected === o.id}
              disabled={disabled}
              className={
                "matching-option " + (selected === o.id ? "chosen" : "")
              }
              onClick={() => setSelected(o.id)}
              onPointerDown={(e) => {
                if (disabled) return;
                setSelected(o.id);
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
            >
              <OptionContent value={o} />
              <span className="connection-dot" />
            </button>
          ))}
        </div>
        <div>
          {right.map((o) => (
            <button
              type="button"
              data-match-right={o.id}
              key={o.id}
              disabled={disabled}
              className="matching-option"
              onClick={() => {
                if (selected) connect(selected, o.id);
              }}
            >
              <span className="connection-dot" />
              <OptionContent value={o} />
            </button>
          ))}
        </div>
      </div>
      <ul className="matching-pair-list">
        {pairs.map(([a, b]) => (
          <li key={a + b}>
            {left.find((o) => o.id === a)?.text || "Left image"} →{" "}
            {right.find((o) => o.id === b)?.text || "Right image"}
            {!disabled && (
              <button
                type="button"
                className="icon"
                aria-label="Remove this match"
                onClick={() =>
                  change({
                    kind: "matching",
                    links: pairs.filter((p) => !(p[0] === a && p[1] === b)),
                  })
                }
              >
                <X size={16} />
              </button>
            )}
          </li>
        ))}
      </ul>
      {!disabled && pairs.length > 0 && (
        <button
          type="button"
          onClick={() => change({ kind: "matching", links: [] })}
        >
          Clear matches
        </button>
      )}
    </section>
  );
}

function Hotspot({
  q,
  answer,
  change,
  disabled,
}: {
  q: Question;
  answer?: StructuredAnswer;
  change: (a: StructuredAnswer) => void;
  disabled: boolean;
}) {
  const markers = answer?.kind === "hotspot" ? answer.points : [],
    maximum = q.config?.max_selections || 1;
  const [cursor, setCursor] = useState<[number, number]>([0.5, 0.5]);
  const place = (point: [number, number]) => {
    if (!disabled)
      change({
        kind: "hotspot",
        points:
          maximum === 1
            ? [point]
            : markers.length < maximum
              ? [...markers, point]
              : markers,
      });
  };
  return (
    <section>
      <p>
        {disabled
          ? "Submitted positions"
          : `Place up to ${maximum} marker${maximum === 1 ? "" : "s"}. Click the image, or use arrow keys and Enter.`}
      </p>
      <div
        className="hotspot-board"
        tabIndex={disabled ? -1 : 0}
        role="group"
        aria-label={q.config?.alt || "Hotspot image"}
        onClick={(e) => {
          const b = e.currentTarget.getBoundingClientRect();
          place([
            (e.clientX - b.left) / b.width,
            (e.clientY - b.top) / b.height,
          ]);
        }}
        onKeyDown={(e) => {
          if (disabled) return;
          if (
            [
              "ArrowLeft",
              "ArrowRight",
              "ArrowUp",
              "ArrowDown",
              "Enter",
              " ",
            ].includes(e.key)
          )
            e.preventDefault();
          const step = e.shiftKey ? 0.1 : 0.01;
          if (e.key.startsWith("Arrow"))
            setCursor(([x, y]) => [
              Math.max(
                0,
                Math.min(
                  1,
                  x +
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
                  y +
                    (e.key === "ArrowUp"
                      ? -step
                      : e.key === "ArrowDown"
                        ? step
                        : 0),
                ),
              ),
            ]);
          if (e.key === "Enter" || e.key === " ") place(cursor);
        }}
      >
        {q.image ? (
          <img
            src={q.image}
            alt={q.config?.alt || "Hotspot question image"}
            draggable={false}
          />
        ) : (
          <p>Upload a question image to preview this interaction.</p>
        )}
        {markers.map(([x, y], i) => (
          <span
            key={i}
            className="hotspot-marker"
            style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
          >
            {i + 1}
          </span>
        ))}
        {!disabled && (
          <span
            className="hotspot-cursor"
            style={{ left: `${cursor[0] * 100}%`, top: `${cursor[1] * 100}%` }}
          >
            +
          </span>
        )}
      </div>
      {!disabled && markers.length > 0 && (
        <div className="button-row">
          <button
            type="button"
            onClick={() =>
              change({ kind: "hotspot", points: markers.slice(0, -1) })
            }
          >
            Undo marker
          </button>
          <button
            type="button"
            onClick={() => change({ kind: "hotspot", points: [] })}
          >
            Clear markers
          </button>
        </div>
      )}
    </section>
  );
}

function AdvancedControls({
  q,
  value,
  onChange,
  disabled = false,
  seed = "preview",
  attemptId,
  deliveryId,
  controlRevision,
  testId,
  onBusy,
}: {
  q: Question;
  value: Answer | undefined;
  onChange: (a: Answer) => void;
  disabled?: boolean;
  seed?: string;
  attemptId?: string;
  deliveryId?: string;
  controlRevision?: number;
  testId?: string | number;
  onBusy?: (busy: boolean) => void;
}) {
  const cfg = q.config || {},
    answer = isStructured(value) && value.kind === q.type ? value : undefined;
  const [bankChoice, setBankChoice] = useState<string | null>(null);
  const [classItem, setClassItem] = useState<string | null>(null);
  const change = (next: StructuredAnswer) => {
    if (!disabled) onChange(next);
  };
  const values = answer && "values" in answer ? answer.values : {};
  const setValue = (id: string, next: string) =>
    change({
      kind: q.type as "cloze" | "likert" | "table",
      values: { ...values, [id]: next },
    });
  if (q.type === "file_upload" || q.type === "audio" || q.type === "video")
    return (
      <MediaAnswer
        q={q}
        files={answer && "files" in answer ? answer.files : []}
        change={(files) =>
          change({ kind: q.type as "file_upload" | "audio" | "video", files })
        }
        disabled={disabled}
        attemptId={attemptId}
        deliveryId={deliveryId}
        controlRevision={controlRevision}
        onBusy={onBusy}
      />
    );
  if (q.type === "coding")
    return (
      <CodeQuestion
        q={q}
        source={answer?.kind === "coding" ? answer.source : undefined}
        change={(source) => change({ kind: "coding", source })}
        disabled={disabled}
        attemptId={attemptId}
        deliveryId={deliveryId}
        controlRevision={controlRevision}
        testId={testId}
      />
    );
  if (q.type === "dropdown")
    return (
      <RichDropdown
        options={cfg.options || []}
        selected={answer?.kind === "dropdown" ? answer.selected : []}
        change={(selected) => change({ kind: "dropdown", selected })}
        multiple={cfg.multiple}
        maximum={cfg.max_selections}
        disabled={disabled}
      />
    );
  if (q.type === "ordering")
    return (
      <Ordering
        q={q}
        answer={answer}
        change={change}
        disabled={disabled}
        seed={seed}
      />
    );
  if (q.type === "matching")
    return (
      <Matching
        q={q}
        answer={answer}
        change={change}
        disabled={disabled}
        seed={seed}
      />
    );
  if (q.type === "hotspot")
    return (
      <Hotspot q={q} answer={answer} change={change} disabled={disabled} />
    );
  if (q.type === "drawing")
    return (
      <StudentCanvas
        config={cfg}
        strokes={answer?.kind === "drawing" ? answer.strokes : []}
        change={(strokes) => change({ kind: "drawing", strokes })}
        disabled={disabled}
      />
    );
  if (q.type === "cloze") {
    const used = Object.values(values),
      bank = shuffled(cfg.bank || [], seed + q.id + "bank");
    const fill = (id: string, item: string) => {
      if (cfg.reuse || !used.includes(item) || values[id] === item)
        setValue(id, item);
      setBankChoice(null);
    };
    return (
      <section className="cloze-response">
        {cfg.mode === "wordbank" && (
          <div className="word-bank" role="group" aria-label="Word bank">
            {bank.map((o) => (
              <button
                type="button"
                key={o.id}
                draggable={!disabled}
                disabled={disabled || (!cfg.reuse && used.includes(o.id))}
                aria-pressed={bankChoice === o.id}
                onClick={() => setBankChoice(o.id)}
                onDragStart={(e) =>
                  e.dataTransfer.setData("text/exatest-option", o.id)
                }
              >
                <OptionContent value={o} />
              </button>
            ))}
          </div>
        )}
        <div className="cloze-passage">
          {(cfg.passage || "")
            .split(/(\{\{[A-Za-z][A-Za-z0-9_]*\}\})/g)
            .map((part, i) => {
              const blank = cfg.blanks?.find((b) => part === `{{${b.label}}}`);
              if (!blank) return <span key={i}>{part}</span>;
              if (cfg.mode === "dropdown")
                return (
                  <span key={blank.id} className="inline-blank">
                    <RichDropdown
                      options={blank.options || []}
                      selected={values[blank.id] ? [values[blank.id]] : []}
                      change={(ids) => setValue(blank.id, ids[0] || "")}
                      label={"Blank " + blank.label}
                      disabled={disabled}
                    />
                  </span>
                );
              if (cfg.mode === "wordbank")
                return (
                  <span
                    key={blank.id}
                    className="inline-blank word-bank-slot"
                    onDragOver={(e) => {
                      if (!disabled) e.preventDefault();
                    }}
                    onDrop={(e) => {
                      e.preventDefault();
                      if (!disabled) {
                        const id = e.dataTransfer.getData(
                          "text/exatest-option",
                        );
                        if (bank.some((o) => o.id === id)) fill(blank.id, id);
                      }
                    }}
                  >
                    <button
                      type="button"
                      disabled={disabled}
                      aria-label={"Fill blank " + blank.label}
                      onClick={() => {
                        if (bankChoice) fill(blank.id, bankChoice);
                      }}
                    >
                      {values[blank.id] ? (
                        <OptionContent
                          value={bank.find((o) => o.id === values[blank.id])!}
                        />
                      ) : (
                        "Drop or choose a word"
                      )}
                    </button>
                    {values[blank.id] && !disabled && (
                      <button
                        type="button"
                        className="icon"
                        aria-label={"Clear blank " + blank.label}
                        onClick={() => setValue(blank.id, "")}
                      >
                        <X size={14} />
                      </button>
                    )}
                  </span>
                );
              return (
                <input
                  key={blank.id}
                  className="inline-blank"
                  aria-label={"Blank " + blank.label}
                  disabled={disabled}
                  maxLength={10000}
                  value={values[blank.id] || ""}
                  onChange={(e) => setValue(blank.id, e.target.value)}
                />
              );
            })}
        </div>
      </section>
    );
  }
  if (q.type === "likert" || q.type === "table")
    return (
      <div className="question-table-scroll">
        <table className={"question-table " + q.type}>
          <thead>
            <tr>
              <th scope="col">{q.type === "likert" ? "Statement" : ""}</th>
              {cfg.columns?.map((col) => (
                <th scope="col" key={col.id}>
                  <OptionContent value={col} />
                </th>
              ))}
              {q.type === "likert" && cfg.allow_na && <th scope="col">N/A</th>}
            </tr>
          </thead>
          <tbody>
            {cfg.rows?.map((row) => (
              <tr key={row.id}>
                <th scope="row">
                  <OptionContent value={row} />
                </th>
                {q.type === "likert"
                  ? [
                      ...(cfg.columns || []),
                      ...(cfg.allow_na ? [{ id: "na", text: "N/A" }] : []),
                    ].map((col) => (
                      <td key={col.id}>
                        <input
                          type="radio"
                          name={q.id + row.id}
                          aria-label={row.text + ": " + col.text}
                          disabled={disabled}
                          checked={values[row.id] === col.id}
                          onChange={() => setValue(row.id, col.id)}
                        />
                      </td>
                    ))
                  : cfg.columns?.map((col) => {
                      const cell = cfg.cells?.find(
                        (c) => c.row_id === row.id && c.column_id === col.id,
                      );
                      if (!cell) return <td key={col.id} />;
                      const label = row.text + " / " + col.text;
                      return (
                        <td key={col.id}>
                          {cell.editable === false ? (
                            cell.content && (
                              <OptionContent value={cell.content} />
                            )
                          ) : cell.kind === "dropdown" ? (
                            <RichDropdown
                              options={cell.options || []}
                              selected={
                                values[cell.id] ? [values[cell.id]] : []
                              }
                              change={(ids) => setValue(cell.id, ids[0] || "")}
                              label={label}
                              disabled={disabled}
                            />
                          ) : (
                            <input
                              type="text"
                              inputMode={
                                cell.kind === "number" ? "decimal" : undefined
                              }
                              aria-label={label}
                              disabled={disabled}
                              maxLength={10000}
                              value={values[cell.id] || ""}
                              onChange={(e) =>
                                setValue(cell.id, e.target.value)
                              }
                            />
                          )}
                        </td>
                      );
                    })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  if (q.type === "classification") {
    const assignments =
        answer?.kind === "classification" ? answer.assignments : {},
      items = cfg.items || [],
      categories = cfg.categories || [];
    const assign = (item: string, category: string) => {
      const previous = assignments[item] || [];
      change({
        kind: "classification",
        assignments: {
          ...assignments,
          [item]: !category
            ? []
            : cfg.multiple
              ? previous.includes(category)
                ? previous.filter((v) => v !== category)
                : [...previous, category]
              : [category],
        },
      });
      setClassItem(null);
    };
    const tile = (o: RichOption) => (
      <button
        type="button"
        key={o.id}
        disabled={disabled}
        draggable={!disabled}
        aria-pressed={classItem === o.id}
        onClick={() => setClassItem(classItem === o.id ? null : o.id)}
        onDragStart={(e) => e.dataTransfer.setData("text/exatest-item", o.id)}
      >
        <OptionContent value={o} />
      </button>
    );
    return (
      <section className="classification-response">
        <p>
          Drag an item into a category, or select an item and then choose a
          category.{" "}
          {cfg.multiple && "Items can belong to more than one category."}
        </p>
        <div className="classification-bank">
          <h4>
            Unassigned ({items.filter((o) => !assignments[o.id]?.length).length}
            )
          </h4>
          {items.filter((o) => !assignments[o.id]?.length).map(tile)}
        </div>
        <div className="classification-categories">
          {categories.map((c) => (
            <section
              key={c.id}
              className="classification-category"
              onDragOver={(e) => {
                if (!disabled) e.preventDefault();
              }}
              onDrop={(e) => {
                e.preventDefault();
                if (!disabled) {
                  const id = e.dataTransfer.getData("text/exatest-item");
                  if (items.some((o) => o.id === id)) assign(id, c.id);
                }
              }}
            >
              <h4>
                <OptionContent value={c} />
              </h4>
              {!disabled && (
                <button
                  type="button"
                  disabled={!classItem}
                  onClick={() => {
                    if (classItem) assign(classItem, c.id);
                  }}
                >
                  Place selected item here
                </button>
              )}
              {items
                .filter((o) => assignments[o.id]?.includes(c.id))
                .map((o) => (
                  <div className="classified-item" key={o.id}>
                    {tile(o)}
                    {!disabled && (
                      <button
                        type="button"
                        className="icon"
                        aria-label={"Remove " + o.text + " from " + c.text}
                        onClick={() =>
                          change({
                            kind: "classification",
                            assignments: {
                              ...assignments,
                              [o.id]: assignments[o.id].filter(
                                (id) => id !== c.id,
                              ),
                            },
                          })
                        }
                      >
                        <X size={14} />
                      </button>
                    )}
                  </div>
                ))}
            </section>
          ))}
        </div>
        {!disabled && Object.values(assignments).some((v) => v.length) && (
          <button
            type="button"
            onClick={() => change({ kind: "classification", assignments: {} })}
          >
            Reset classification
          </button>
        )}
      </section>
    );
  }
  if (q.type === "hot_text") {
    const selected = answer?.kind === "hot_text" ? answer.selected : [],
      chars = Array.from(cfg.passage || ""),
      spans = [...(cfg.spans || [])].sort((a, b) => a.start - b.start);
    let offset = 0;
    return (
      <section>
        <p>
          {disabled
            ? "Selected words and phrases"
            : "Select the words or phrases that answer the question. Select again to remove."}
        </p>
        <div className="hot-text-passage">
          {spans.map((s) => {
            const before = chars.slice(offset, s.start).join("");
            offset = s.end;
            return (
              <span key={s.id}>
                {before}
                <button
                  type="button"
                  disabled={
                    disabled ||
                    (!selected.includes(s.id) &&
                      selected.length >= (cfg.max_selections || spans.length))
                  }
                  aria-pressed={selected.includes(s.id)}
                  className={selected.includes(s.id) ? "selected" : ""}
                  onClick={() =>
                    change({
                      kind: "hot_text",
                      selected: selected.includes(s.id)
                        ? selected.filter((id) => id !== s.id)
                        : [...selected, s.id],
                    })
                  }
                >
                  {chars.slice(s.start, s.end).join("")}
                </button>
              </span>
            );
          })}
          {chars.slice(offset).join("")}
        </div>
      </section>
    );
  }
  if (q.type === "slider") {
    const selected = answer?.kind === "slider" ? answer.value : null,
      min = cfg.min ?? 0,
      max = cfg.max ?? 100;
    return (
      <section
        className={"slider-response " + (selected === null ? "unanswered" : "")}
      >
        <label htmlFor={q.id + "-range"}>
          Your response
          {cfg.display_value !== false && selected !== null
            ? ": " + selected
            : ""}
        </label>
        <input
          id={q.id + "-range"}
          type="range"
          min={min}
          max={max}
          step={cfg.step || "any"}
          value={selected ?? (min + max) / 2}
          disabled={disabled}
          aria-valuetext={
            selected === null ? "No response selected" : String(selected)
          }
          onChange={(e) =>
            change({
              kind: "slider",
              value: Number(e.target.value),
            })
          }
        />
        <div className="slider-endpoints">
          <span>{min}</span>
          <span>{max}</span>
        </div>
        <div className="slider-labels">
          {cfg.labels?.map((label) => (
            <div key={label.value}>
              <small>{label.value}</small>
              <OptionContent value={label.content} />
            </div>
          ))}
        </div>
        {selected === null ? (
          <small>Move the slider to record an answer.</small>
        ) : (
          !disabled && (
            <button
              type="button"
              onClick={() => change({ kind: "slider", value: null })}
            >
              Clear response
            </button>
          )
        )}
      </section>
    );
  }
  return <p role="status">This question needs its attachment controls.</p>;
}

export function AdvancedResponse(
  props: Parameters<typeof AdvancedControls>[0],
) {
  const q = props.q;
  return (
    <div className="response advanced-response">
      {q.image &&
        q.type !== "hotspot" &&
        !(q.type === "drawing" && q.config?.background === q.image) && (
          <img
            className="question-image"
            src={q.image}
            alt="Question illustration"
          />
        )}
      <AdvancedControls {...props} />
    </div>
  );
}
