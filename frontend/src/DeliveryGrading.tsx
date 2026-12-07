import { useState } from "react";
import { OpenGrading } from "./GradingWorkspace";
import { gradingStatistics } from "./gradingStatistics";
import { Notice } from "./Notice";
import { questionNames, type Attempt } from "./types";

const number = (value: number) =>
  value.toLocaleString(undefined, { maximumFractionDigits: 1 });
const percent = (value: number | null) =>
  value === null ? "—" : number(value) + "%";

export function DeliveryGrading({
  delivery,
  attempts,
  updatedAt,
  refresh,
  loadError = "",
}: {
  delivery: string;
  attempts: Attempt[];
  updatedAt: string;
  refresh: () => Promise<void>;
  loadError?: string;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const stats = gradingStatistics(attempts);
  return (
    <section className="delivery-grading" aria-label="Delivery grading">
      <OpenGrading delivery={delivery} />
      <section
        className="grading-statistics"
        aria-labelledby="grading-statistics-title"
      >
        <header className="section-heading">
          <div>
            <h2 id="grading-statistics-title">Grading statistics</h2>
            <p>
              Current submitted attempts, including separate retakes. Archived
              and trashed work is excluded.
            </p>
            {updatedAt && (
              <small>
                Last updated{" "}
                <time dateTime={updatedAt}>
                  {new Date(updatedAt).toLocaleString()}
                </time>
              </small>
            )}
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                await refresh();
              } catch (err) {
                setError(
                  err instanceof Error
                    ? err.message
                    : "Could not refresh statistics.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Refreshing…" : "Refresh statistics"}
          </button>
        </header>
        {(error || loadError) && (
          <Notice>
            {error || loadError} Previously loaded statistics remain below.
          </Notice>
        )}
        <dl className="grading-stat-cards">
          {[
            ["Submitted attempts", stats.submitted],
            ["Fully graded", stats.complete],
            ["Needs grading", stats.needsGrading],
            ["Teacher review", stats.review],
          ].map(([label, count]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{count}</dd>
            </div>
          ))}
        </dl>
        <p className="grading-workload">
          <span>
            <strong>{stats.ungradedResponses}</strong> responses awaiting marks
          </span>
          <span>
            <strong>{stats.withheld}</strong> revised results withheld
          </span>
        </p>
        <section
          className="grading-score-panel"
          aria-labelledby="score-distribution-title"
        >
          <h3 id="score-distribution-title">Score distribution</h3>
          <p>
            Percentages include only fully graded submissions with available
            points. Question statistics below also include scored responses from
            partially graded submissions.
          </p>
          {stats.scoreCount ? (
            <>
              <dl className="score-summary">
                <div>
                  <dt>Average</dt>
                  <dd>{percent(stats.average)}</dd>
                </div>
                <div>
                  <dt>Median</dt>
                  <dd>{percent(stats.median)}</dd>
                </div>
                <div>
                  <dt>Range</dt>
                  <dd>
                    {percent(stats.minimum)} – {percent(stats.maximum)}
                  </dd>
                </div>
                <div>
                  <dt>Graded sample</dt>
                  <dd>
                    {stats.scoreCount}{" "}
                    {stats.scoreCount === 1 ? "attempt" : "attempts"}
                  </dd>
                </div>
              </dl>
              <ul
                className="score-distribution"
                aria-label="Score distribution by percentage band"
              >
                {stats.distribution.map((bin) => (
                  <li key={bin.label}>
                    <span>{bin.label}</span>
                    <meter
                      min={0}
                      max={Math.max(
                        1,
                        ...stats.distribution.map((row) => row.count),
                      )}
                      value={bin.count}
                      aria-label={`${bin.label}: ${bin.count} ${bin.count === 1 ? "attempt" : "attempts"}`}
                    />
                    <strong>{bin.count}</strong>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <Notice kind="info">
              {stats.complete
                ? "These submissions have no scored questions. Ungraded responses are excluded from score statistics."
                : "No fully graded submissions yet. Score summaries will appear after grading is complete."}
            </Notice>
          )}
        </section>
        <section aria-labelledby="question-performance-title">
          <h3 id="question-performance-title">Question performance</h3>
          <p className="muted">
            Full credit means the awarded score equals the available points,
            including manually graded work. Ungraded survey items are excluded.
          </p>
          {stats.performance.length ? (
            <div
              className="performance-table"
              tabIndex={0}
              role="region"
              aria-label="Question performance table, scroll horizontally on smaller screens"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Question</th>
                    <th scope="col">Points</th>
                    <th scope="col">Graded</th>
                    <th scope="col">Ungraded</th>
                    <th scope="col">Average points</th>
                    <th scope="col">Full credit</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.performance.map((row, index) => (
                    <tr key={row.question.id}>
                      <th scope="row">
                        <strong>
                          {index + 1}. {row.question.prompt}
                        </strong>
                        <small>{questionNames[row.question.type]}</small>
                      </th>
                      <td>{row.question.points}</td>
                      <td>{row.graded}</td>
                      <td>{row.ungraded}</td>
                      <td>
                        {row.average === null ? "—" : number(row.average)}
                      </td>
                      <td>
                        {row.fullCreditRate === null
                          ? "—"
                          : `${percent(row.fullCreditRate * 100)} (${row.fullCredit}/${row.graded})`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Notice kind="info">
              Question statistics will appear when attempts are available.
            </Notice>
          )}
        </section>
      </section>
    </section>
  );
}
