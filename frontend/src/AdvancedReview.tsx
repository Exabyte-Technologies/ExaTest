import type { Answer, Question } from "./types";
import {
  isStructured,
  type RichOption,
  type NumberKey,
  type TextKey,
} from "./question-system";
import { OptionContent } from "./RichOption";
import { AdvancedResponse } from "./AdvancedResponse";
import { RegionLayer } from "./AdvancedQuestionEditor";

function ChoiceRows({
  options,
  selected,
  correct,
  showKey,
}: {
  options: RichOption[];
  selected: string[];
  correct: string[];
  showKey: boolean;
}) {
  return (
    <div className="readonly-options">
      {options.map((o, i) => (
        <div
          className={
            "readonly-option " +
            (selected.includes(o.id) ? "response-selected " : "") +
            (showKey && correct.includes(o.id) ? "response-correct" : "")
          }
          key={o.id}
        >
          <span className="readonly-letter">{String.fromCharCode(65 + i)}</span>
          <OptionContent value={o} />
          <span className="choice-markers">
            {selected.includes(o.id) && <small>Student selected</small>}
            {showKey && correct.includes(o.id) && <small>Correct answer</small>}
          </span>
        </div>
      ))}
    </div>
  );
}

export function AdvancedReview({
  q,
  value,
  correct,
  seed,
  keyOnly = false,
  studentLayout = false,
}: {
  q: Question;
  value: Answer | undefined;
  correct: boolean;
  seed: string;
  keyOnly?: boolean;
  studentLayout?: boolean;
}) {
  const cfg = q.config || {},
    key = q.key || {},
    answer = isStructured(value) ? value : undefined;
  const pool = [
    cfg.options,
    cfg.items,
    cfg.left,
    cfg.right,
    cfg.rows,
    cfg.columns,
    cfg.categories,
    cfg.bank,
    ...(cfg.blanks || []).map((b) => b.options),
    ...(cfg.cells || []).map((c) => c.options),
  ].flatMap((v) => v || []);
  const rich = (id: string) => {
    const item = pool.find((o) => o.id === id);
    return item ? <OptionContent value={item} /> : id === "na" ? "N/A" : id;
  };
  const expected = (value: string | TextKey | NumberKey | undefined) =>
    value === undefined
      ? "Not configured"
      : typeof value === "string"
        ? rich(value)
        : "accepted" in value
          ? value.accepted.join(" or ")
          : `${value.value} ± ${value.tolerance || 0}`;
  const values = answer && "values" in answer ? answer.values : {};
  return (
    <div className="advanced-readonly">
      {q.type === "dropdown" && !studentLayout && q.image && (
        <img
          className="question-image"
          src={q.image}
          alt="Question illustration"
        />
      )}
      {q.type === "dropdown" && (!studentLayout || keyOnly) ? (
        <ChoiceRows
          options={cfg.options || []}
          selected={answer?.kind === "dropdown" ? answer.selected : []}
          correct={key.selected || []}
          showKey={correct}
        />
      ) : !keyOnly ? (
        <AdvancedResponse
          q={q}
          value={value}
          onChange={() => undefined}
          disabled
          seed={seed}
        />
      ) : null}
      {q.type === "hotspot" && correct && !!key.regions?.length && q.image && (
        <section className="correct-answer-reference">
          <h4>Correct regions</h4>
          <div className="hotspot-board">
            <img src={q.image} alt={cfg.alt || "Correct hotspot regions"} />
            <RegionLayer regions={key.regions} />
          </div>
        </section>
      )}
      {q.type === "cloze" &&
        !studentLayout &&
        (cfg.blanks || []).map((blank) => (
          <section className="review-component" key={blank.id}>
            <h4>{blank.label}</h4>
            {cfg.mode === "text" || !cfg.mode ? (
              <>
                {!keyOnly && (
                  <p>Student response: {values[blank.id] || "No response"}</p>
                )}
                {correct && (
                  <div className="correct-answer-reference">
                    Accepted: {expected(key.values?.[blank.id])}
                  </div>
                )}
              </>
            ) : (
              <ChoiceRows
                options={
                  cfg.mode === "wordbank" ? cfg.bank || [] : blank.options || []
                }
                selected={values[blank.id] ? [values[blank.id]] : []}
                correct={
                  typeof key.values?.[blank.id] === "string"
                    ? [key.values[blank.id] as string]
                    : []
                }
                showKey={correct}
              />
            )}
          </section>
        ))}
      {q.type === "likert" && correct && (
        <section className="correct-answer-reference">
          <h4>Expected scale responses</h4>
          {cfg.rows?.map((row) => (
            <div key={row.id} className="review-component">
              <OptionContent value={row} />
              <ChoiceRows
                options={[
                  ...(cfg.columns || []),
                  ...(cfg.allow_na ? [{ id: "na", text: "N/A" }] : []),
                ]}
                selected={values[row.id] ? [values[row.id]] : []}
                correct={
                  typeof key.values?.[row.id] === "string"
                    ? [key.values[row.id] as string]
                    : []
                }
                showKey={correct}
              />
            </div>
          ))}
        </section>
      )}
      {q.type === "table" && correct && (
        <section className="correct-answer-reference">
          <h4>Expected editable cells</h4>
          {cfg.cells
            ?.filter((c) => c.editable !== false)
            .map((cell) => (
              <div key={cell.id} className="review-component">
                <strong>
                  {cfg.rows?.find((r) => r.id === cell.row_id)?.text} /{" "}
                  {cfg.columns?.find((c) => c.id === cell.column_id)?.text}
                </strong>
                {cell.kind === "dropdown" ? (
                  <ChoiceRows
                    options={cell.options || []}
                    selected={values[cell.id] ? [values[cell.id]] : []}
                    correct={
                      typeof key.values?.[cell.id] === "string"
                        ? [key.values[cell.id] as string]
                        : []
                    }
                    showKey
                  />
                ) : (
                  <>
                    <p>Student: {values[cell.id] || "No response"}</p>
                    <p>Accepted: {expected(key.values?.[cell.id])}</p>
                  </>
                )}
              </div>
            ))}
        </section>
      )}
      {q.type === "ordering" && correct && (
        <section className="correct-answer-reference">
          <h4>Correct order</h4>
          <ol>
            {key.order?.map((id) => (
              <li key={id}>{rich(id)}</li>
            ))}
          </ol>
        </section>
      )}
      {q.type === "matching" && correct && (
        <section className="correct-answer-reference">
          <h4>Correct matches</h4>
          {key.links?.map(([a, b]) => (
            <div key={a + b} className="review-match">
              <div>{rich(a)}</div>
              <span>→</span>
              <div>{rich(b)}</div>
            </div>
          ))}
        </section>
      )}
      {q.type === "classification" && correct && (
        <section className="correct-answer-reference">
          <h4>Correct categories</h4>
          {Object.entries(key.assignments || {}).map(([id, categories]) => (
            <div key={id} className="review-component">
              {rich(id)}
              <div>
                {categories.map((cat) => (
                  <div className="selection-chip" key={cat}>
                    {rich(cat)}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </section>
      )}
      {q.type === "hot_text" && correct && (
        <section className="correct-answer-reference">
          <h4>Correct words and phrases</h4>
          {cfg.spans
            ?.filter((s) => key.selected?.includes(s.id))
            .map((s) => (
              <mark key={s.id}>
                {Array.from(cfg.passage || "")
                  .slice(s.start, s.end)
                  .join("")}{" "}
              </mark>
            ))}
        </section>
      )}
      {q.type === "slider" && !studentLayout && (
        <div className="review-component">
          {!keyOnly && (
            <p>
              Student value:{" "}
              {answer?.kind === "slider" && answer.value !== null
                ? answer.value
                : "No response"}
            </p>
          )}
          {correct && (
            <p className="correct-answer-reference">
              Accepted:{" "}
              {key.value !== undefined
                ? `${key.value} ± ${key.tolerance || 0}`
                : key.min !== undefined
                  ? `${key.min} to ${key.max}`
                  : "Ungraded opinion"}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
