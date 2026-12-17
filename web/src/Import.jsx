import { useState } from "react";
import { api, count, ErrorNote, FileDrop, team, useAction } from "./shared.jsx";

const FILES = [
  ["incidents", "1. All incidents", "Number, Assignment Group, Opened, Short Description, Closed"],
  ["reassigned", "2. Reassigned incidents", "Incident Number, Description, Reassign Group, Assignment Group"],
];

export default function Import({ onSaved }) {
  const [files, setFiles] = useState({});
  const [preview, setPreview] = useState(null);
  const [saved, setSaved] = useState(null);

  const send = (path, chosen) => {
    const body = new FormData();
    for (const [key, file] of Object.entries(chosen)) body.append(key, file);
    return api(path, { method: "POST", body });
  };
  const check = useAction(async (chosen) => setPreview(await send("import/preview", chosen)));
  const save = useAction(async () => {
    setSaved(await send("import", files));
    setFiles({});
    setPreview(null);
    onSaved();
  });
  const busy = check.busy || save.busy;

  const choose = (key, file) => {
    const next = { ...files, [key]: file };
    setFiles(next);
    setPreview(null);
    setSaved(null);
    if (FILES.every(([name]) => next[name])) check.run(next);
  };

  return (
    <>
      <section className="card">
        <div className="pair">
          {FILES.map(([key, title, columns]) => (
            <div key={key}>
              <h2>{title}</h2>
              <p className="muted">Columns: {columns}</p>
              <FileDrop file={files[key]} disabled={busy} hint="CSV or Excel" onFile={(file) => choose(key, file)} />
            </div>
          ))}
        </div>
        {busy && <p className="muted">{save.busy ? "Adding tickets…" : "Combining the files…"}</p>}
        <ErrorNote>{check.error || save.error}</ErrorNote>
        {saved && (
          <div className="success" role="status">
            <p><b>{count(saved.kept)} saved</b> in <code>data/{saved.saved}</code>. To undo this import, delete that file.</p>
            <div className="row">
              <a className="button" href="#/overview">See the analysis</a>
              <a className="button primary" href="#/models">Retrain the models</a>
            </div>
          </div>
        )}
      </section>

      {preview && (
        <>
          <section className="card">
            <div className="row spread">
              <h2>{count(preview.kept)} ready, {preview.total - preview.kept} removed</h2>
              <button className="primary" disabled={busy || !preview.kept} onClick={() => save.run()}>Save {count(preview.kept)}</button>
            </div>
            {preview.same_text > 0 && (
              <p className="notice">
                {count(preview.same_text)} {preview.same_text === 1 ? "matches" : "match"} a ticket you cleaned by hand
                earlier. A few is normal. If it's most of them, this month is in both places: once all the hand-cleaned
                months are imported here, move that older file out of <code>data/</code>.
              </p>
            )}
            {preview.bad_dates > 0 && (
              <p className="notice">{count(preview.bad_dates, "date")} couldn't be read and will be left blank. Expected DD/MM/YYYY HH:MM.</p>
            )}
            <ul className="facts">
              <li><b>{preview.reassigned.toLocaleString()}</b> were first sent to the wrong team, and now have the correct one.</li>
              {preview.updated > 0 && <li><b>{preview.updated.toLocaleString()}</b> are already saved and will be updated, not added twice.</li>}
              {preview.unmatched > 0 && <li><b>{preview.unmatched.toLocaleString()}</b> are only in the reassigned file, usually because they were opened in an earlier month.</li>}
              {preview.open > 0 && <li><b>{preview.open.toLocaleString()}</b> are still open and not reassigned. They count in the analysis, but aren't used for training because their team could still change.</li>}
            </ul>
            {preview.removed.length > 0 && (
              <div className="scroll">
                <table>
                  <thead><tr><th>Removed because</th><th className="num">Tickets</th><th>Examples</th></tr></thead>
                  <tbody>
                    {preview.removed.map((item) => (
                      <tr key={item.reason}>
                        <td>{item.reason}</td><td className="num">{item.count.toLocaleString()}</td>
                        <td className="ticket">{item.examples.map((text, index) => <div key={index}>{text}</div>)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {preview.kept > 0 && (
            <>
              <section className="card">
                <h2>How tickets will be saved</h2>
                <p className="muted">
                  Staff names are not saved. Text in brackets, emails, dates and long numbers are removed from
                  descriptions, but a customer name written in a sentence can remain.
                </p>
                <div className="scroll">
                  <table>
                    <thead><tr><th>Number</th><th>Ticket</th><th>First team</th><th>Correct team</th></tr></thead>
                    <tbody>
                      {preview.sample.map((row) => (
                        <tr key={row.incident_number}>
                          <td>{row.incident_number}</td><td className="ticket">{row.description}</td>
                          <td>{team(row.original_group)}</td><td>{team(row.final_group)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
              <section className="card">
                <h2>Correct teams in these files</h2>
                <p className="muted">Check teams marked as new. A spelling difference would be treated as a separate team.</p>
                <div className="scroll">
                  <table>
                    <thead><tr><th>Team</th><th className="num">Tickets</th><th>Status</th></tr></thead>
                    <tbody>
                      {[...preview.teams].sort((a, b) => b.new - a.new).map((row) => (
                        <tr key={row.group}><td>{team(row.group)}</td><td className="num">{row.count}</td><td>{row.new ? <span className="verdict review">New team</span> : "Known"}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </>
  );
}
