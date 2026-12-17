import { useState } from "react";
import {
  api, downloadCsv, ErrorNote, label, needsReview, percent, Segmented, team, useAction, Verdict,
} from "./shared.jsx";

const PAGE = 100;

export default function Batch({ models, threshold, controls }) {
  const [file, setFile] = useState(null);
  const [rows, setRows] = useState([]);
  const [filter, setFilter] = useState("all");
  const [limit, setLimit] = useState(PAGE);

  const { run, busy, error } = useAction(async (chosen) => {
    setRows([]);
    setLimit(PAGE);
    const query = new URLSearchParams([["filename", chosen.name], ...models.map((name) => ["model", name])]);
    setRows(await api(`predict/batch?${query}`, { method: "POST", body: chosen }));
  });

  const ready = rows.length > 0 && models.every((name) => rows[0].results[name]);
  const decided = ready
    ? rows.map((row) => {
        const picks = models.map((name) => row.results[name]);
        const agree = picks.every((pick) => pick.group === picks[0].group);
        return { ...row, picks, agree, review: !agree || picks.some((pick) => needsReview(pick, threshold)) };
      })
    : [];
  const reviewCount = decided.filter((row) => row.review).length;
  const visible = decided.filter((row) => filter === "all" || row.review === (filter === "review"));

  const save = () =>
    downloadCsv("ticket_predictions.csv", visible.map((row) => ({
      description: row.description,
      ...Object.fromEntries(models.flatMap((name, index) => [
        [`${label(name)} team`, row.picks[index].group],
        [`${label(name)} confidence`, Number(row.picks[index].confidence.toFixed(3))],
      ])),
      needs_review: row.review,
    })));

  return (
    <>
      <section className="card">
        {controls}
        <label className="drop">
          <b>{file ? file.name : "Choose a file or drop it here"}</b>
          <span className="muted">
            {file ? "Choose or drop another file to replace it" : "CSV or Excel, with a Description or Short description column"}
          </span>
          <input
            type="file" accept=".csv,.xlsx" disabled={busy}
            onChange={(event) => {
              const chosen = event.target.files[0];
              event.target.value = ""; // Lets the same file be chosen again after edits.
              if (!chosen) return;
              setRows([]);
              setFile(chosen);
              run(chosen);
            }}
          />
        </label>
        {file && !ready && (
          <div>
            <button className="primary" disabled={busy} onClick={() => run(file)}>
              {busy ? "Routing tickets…" : "Run with selected method"}
            </button>
          </div>
        )}
        <ErrorNote>{error}</ErrorNote>
      </section>

      {ready && (
        <section className="card">
          <div className="row spread">
            <Segmented
              name="Show" value={filter}
              onChange={(value) => { setFilter(value); setLimit(PAGE); }}
              options={[
                ["all", `All (${decided.length})`],
                ["auto", `Automatic (${decided.length - reviewCount})`],
                ["review", `Needs review (${reviewCount})`],
              ]}
            />
            <button disabled={!visible.length} onClick={save}>Download CSV ({visible.length})</button>
          </div>
          {models.length > 1 && (
            <p className="muted">
              The methods agree on {percent(decided.filter((row) => row.agree).length / decided.length)} of
              tickets. Disagreements always need review.
            </p>
          )}
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Ticket</th>{models.map((name) => <th key={name}>{label(name)}</th>)}<th>Decision</th></tr>
              </thead>
              <tbody>
                {visible.slice(0, limit).map((row, index) => (
                  <tr key={index}>
                    <td className="ticket">{row.description}</td>
                    {row.picks.map((pick, at) => (
                      <td key={models[at]}>{team(pick.group)} <span className="muted">{percent(pick.confidence)}</span></td>
                    ))}
                    <td><Verdict review={row.review} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {visible.length > limit && (
            <div><button onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, visible.length - limit)} more</button></div>
          )}
          {!visible.length && <p className="muted">No tickets in this view.</p>}
        </section>
      )}
    </>
  );
}
