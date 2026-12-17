import { useState } from "react";
import { ErrorNote, label, percent, post, useAction } from "./shared.jsx";

export default function Models({ status, useModel }) {
  const [size, setSize] = useState(status.defaults.min_group_size);
  const training = useAction(async () => useModel(await post("train", { min_group_size: size })));
  const activation = useAction(async (model) => useModel(await post("activate", { model })));
  const busy = training.busy || activation.busy;

  return (
    <>
      {status.trained && (
        <section className="card">
          <h2>Trained models</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Model</th><th className="num">Correct team</th><th className="num">Average F1</th><th>Default</th></tr>
              </thead>
              <tbody>
                {[...status.models].sort((a, b) => b.accuracy - a.accuracy).map((model) => (
                  <tr key={model.name}>
                    <td>{label(model.name)}</td>
                    <td className="num">{percent(model.accuracy, 1)}</td>
                    <td className="num">{model.macro_f1.toFixed(2)}</td>
                    <td>
                      {model.name === status.active
                        ? <b>✓ Default</b>
                        : <button disabled={busy} onClick={() => activation.run(model.name)}>Make default</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ErrorNote>{activation.error}</ErrorNote>
        </section>
      )}

      <section className="card">
        <h2>{status.trained ? "Retrain" : "Train"}</h2>
        <p className="muted">
          Uses every .csv and .xlsx file in the <code>data</code> folder. Trains all four models and makes the
          most accurate one the default. To add tickets, <a href="#/import">import a month</a> first.
        </p>
        <form className="row" onSubmit={(event) => { event.preventDefault(); training.run(); }}>
          <label>
            <span className="field">Smallest team to keep (tickets)</span>
            <input type="number" min="5" max="50" required value={size} onChange={(event) => setSize(event.target.value)} />
          </label>
          <button className="primary" disabled={busy}>{training.busy ? "Training, about 30 seconds…" : "Train models"}</button>
        </form>
        <ErrorNote>{training.error}</ErrorNote>
      </section>

      {status.history.length > 0 && (
        <section className="card">
          <h2>Training history</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Date</th><th className="num">Tickets</th><th className="num">Holdout accuracy</th><th className="num">Holdout F1</th></tr>
              </thead>
              <tbody>
                {status.history.map((run, index) => (
                  <tr key={index}>
                    <td>{new Date(run.date).toLocaleString()}</td>
                    <td className="num">{run.rows}</td>
                    <td className="num">{percent(run.accuracy, 1)}</td>
                    <td className="num">{run.macro_f1.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">
            Holdout scores come from one small test split, so they move more than the cross-validated scores above.
          </p>
        </section>
      )}
    </>
  );
}
