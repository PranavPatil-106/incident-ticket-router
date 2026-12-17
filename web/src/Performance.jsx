import { useEffect, useState } from "react";
import { api, downloadCsv, ErrorNote, label, percent, Segmented, team } from "./shared.jsx";

const W = 560, H = 250, PAD = { left: 42, right: 92, top: 14, bottom: 40 }, MAX = 0.95;
const x = (value) => PAD.left + (value / MAX) * (W - PAD.left - PAD.right);
const y = (value) => H - PAD.bottom - value * (H - PAD.top - PAD.bottom);
const SERIES = [["coverage", "Routed", "var(--series-1)"], ["accuracy", "Correct", "var(--series-2)"]];

function ThresholdChart({ rows, threshold }) {
  const [hover, setHover] = useState(null);
  const row = hover ?? rows.find((item) => Math.abs(item.threshold - threshold) < 0.001);
  const follow = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const viewX = ((event.clientX - box.left) / box.width) * W;
    const index = Math.round(((viewX - PAD.left) / (W - PAD.left - PAD.right)) * (rows.length - 1));
    setHover(rows[Math.max(0, Math.min(rows.length - 1, index))]);
  };
  return (
    <figure>
      <figcaption>
        At <b>{percent(row.threshold)}</b>: {percent(row.coverage)} of tickets routed automatically,{" "}
        {percent(row.accuracy)} of those correct, {row.needs_review} sent for review
      </figcaption>
      <div className="legend">
        {SERIES.map(([key, name, color]) => <span key={key}><i style={{ background: color }} />{name}</span>)}
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`} role="img"
        aria-label="Share of tickets routed and share correct at each confidence threshold"
        onPointerMove={follow} onPointerLeave={() => setHover(null)}
      >
        {[0, 0.5, 1].map((tick) => (
          <g key={tick}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(tick)} y2={y(tick)} className="grid" />
            <text x={PAD.left - 8} y={y(tick) + 4} textAnchor="end">{percent(tick)}</text>
          </g>
        ))}
        {[0, 0.2, 0.4, 0.6, 0.8].map((tick) => (
          <text key={tick} x={x(tick)} y={H - 22} textAnchor="middle">{percent(tick)}</text>
        ))}
        <text x={(PAD.left + W - PAD.right) / 2} y={H - 4} textAnchor="middle">Confidence threshold</text>
        <line x1={x(row.threshold)} x2={x(row.threshold)} y1={PAD.top} y2={H - PAD.bottom} className="cursor" />
        {SERIES.map(([key, name, color]) => {
          const points = rows.filter((item) => item[key] != null);
          const last = points.at(-1);
          return (
            <g key={key}>
              <polyline
                points={points.map((item) => `${x(item.threshold)},${y(item[key])}`).join(" ")}
                fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round"
              />
              {row[key] != null && <circle cx={x(row.threshold)} cy={y(row[key])} r="5" fill={color} className="ring" />}
              <text x={x(last.threshold) + 10} y={y(last[key]) + 4}>{name} {percent(last[key])}</text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

function Confusion({ groups, matrix }) {
  return (
    <div className="scroll">
      <table className="confusion">
        <caption>
          Rows are the correct team, columns the predicted team, in the same order. The more a cell
          stands out from the background, the larger its share of the row.
        </caption>
        <thead>
          <tr><td />{groups.map((group, index) => <th key={group} scope="col" title={team(group)}>{index + 1}</th>)}</tr>
        </thead>
        <tbody>
          {matrix.map((row, at) => {
            const total = row.reduce((sum, value) => sum + value, 0) || 1;
            return (
              <tr key={groups[at]}>
                <th scope="row">{at + 1}. {team(groups[at])}</th>
                {row.map((value, index) => (
                  <td
                    key={index} className={`heat h${Math.ceil((value / total) * 5)}`}
                    title={`${team(groups[at])} → ${team(groups[index])}: ${value} (${percent(value / total)})`}
                  >
                    {value || ""}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function TeamFilter({ name, groups, value, onChange }) {
  return (
    <label>
      <span className="field">{name}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">Any</option>
        {groups.map((group) => <option key={group} value={group}>{team(group)}</option>)}
      </select>
    </label>
  );
}

function Errors({ errors, groups }) {
  const [actual, setActual] = useState("");
  const [predicted, setPredicted] = useState("");
  const [limit, setLimit] = useState(15);
  const rows = errors.filter(
    (row) => (!actual || row.true_group === actual) && (!predicted || row.predicted_group === predicted),
  );
  return (
    <section className="card">
      <h2>Misrouted tickets ({rows.length})</h2>
      <p className="muted">Most confident mistakes first. Start here when looking for wrong or inconsistent labels.</p>
      <div className="row">
        <TeamFilter name="Correct team" groups={groups} value={actual} onChange={setActual} />
        <TeamFilter name="Predicted team" groups={groups} value={predicted} onChange={setPredicted} />
        <button disabled={!rows.length} onClick={() => downloadCsv("misrouted_tickets.csv", rows)}>Download CSV</button>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr><th>Ticket</th><th>Correct team</th><th>Predicted team</th><th className="num">Confidence</th></tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((row) => (
              <tr key={row.incident_number}>
                <td className="ticket">{row.description}</td>
                <td>{team(row.true_group)}</td>
                <td>{team(row.predicted_group)}</td>
                <td className="num">{percent(row.confidence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && <div><button onClick={() => setLimit(limit + 30)}>Show more</button></div>}
    </section>
  );
}

const Stat = ({ name, children }) => <div><dt>{name}</dt><dd>{children}</dd></div>;

export default function Performance({ models, threshold, status, controls }) {
  const [picked, setPicked] = useState(models[0]);
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const model = models.includes(picked) ? picked : models[0];

  useEffect(() => {
    let current = true;
    setError("");
    api(`report?${new URLSearchParams({ model })}`).then(
      (result) => current && setReport(result),
      (problem) => current && setError(problem.message),
    );
    return () => { current = false; };
  }, [model, status]);

  if (error) return <div><div className="card">{controls}</div><ErrorNote>{error}</ErrorNote></div>;
  if (report?.model !== model) return <div><div className="card">{controls}</div><p className="muted">Loading report…</p></div>;
  const merged = Object.entries(report.merged_groups);

  return (
    <div>
      <div className="card">{controls}</div>
      <section className="card">
        <div className="row spread">
          {models.length > 1 ? (
            <Segmented
              name="Report for" value={model} onChange={setPicked}
              options={models.map((name) => [name, label(name)])}
            />
          ) : <h2>{label(model)}</h2>}
          <a className="button" href={`/api/report.xlsx?${new URLSearchParams({ model })}`}>Download Excel report</a>
        </div>
        <dl className="stats">
          <Stat name="Correct team">{percent(report.accuracy, 1)}</Stat>
          <Stat name="Always guessing the largest team">{percent(report.baseline_accuracy, 1)}</Stat>
          <Stat name="Average F1 across teams">{report.macro_f1.toFixed(2)}</Stat>
          <Stat name="Tickets tested">{report.rows.toLocaleString()}</Stat>
          {report.original_group_accuracy != null && (
            <Stat name="First assignment was right">{percent(report.original_group_accuracy, 1)}</Stat>
          )}
        </dl>
        <p className="muted">Measured with 5-fold cross-validation.</p>
      </section>

      <section className="card">
        <h2>Confidence threshold trade-off</h2>
        <ThresholdChart rows={report.thresholds} threshold={threshold} />
        <details>
          <summary>Show as table</summary>
          <table>
            <thead>
              <tr>{["Threshold", "Routed", "Correct", "For review"].map((name) => <th key={name} className="num">{name}</th>)}</tr>
            </thead>
            <tbody>
              {report.thresholds.map((row) => (
                <tr key={row.threshold}>
                  <td className="num">{percent(row.threshold)}</td>
                  <td className="num">{percent(row.coverage, 1)}</td>
                  <td className="num">{percent(row.accuracy, 1)}</td>
                  <td className="num">{row.needs_review}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </section>

      <section className="card">
        <h2>Results by team</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Team</th><th className="num">Tickets</th><th className="num">Precision</th>
                <th className="num">Recall</th><th>F1</th><th>Typical words</th>
              </tr>
            </thead>
            <tbody>
              {[...report.per_group].sort((a, b) => b.f1 - a.f1).map((row) => (
                <tr key={row.group}>
                  <td>{team(row.group)}</td>
                  <td className="num">{row.tickets}</td>
                  <td className="num">{percent(row.precision)}</td>
                  <td className="num">{percent(row.recall)}</td>
                  <td><span className="bar"><i style={{ width: `${row.f1 * 100}px` }} />{row.f1.toFixed(2)}</span></td>
                  <td className="words muted">{report.keywords[row.group]?.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {merged.length > 0 && (
          <p className="muted">
            Teams with fewer than {report.min_group_size} tickets are combined as Other:{" "}
            {merged.map(([group, count]) => `${team(group)} (${count})`).join(", ")}.
          </p>
        )}
      </section>

      <section className="card">
        <h2>Where tickets go wrong</h2>
        <Confusion groups={report.groups} matrix={report.confusion} />
      </section>
      <Errors key={model} errors={report.errors} groups={report.groups} />
    </div>
  );
}
