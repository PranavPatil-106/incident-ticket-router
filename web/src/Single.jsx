import { useState } from "react";
import { ErrorNote, label, needsReview, percent, post, team, useAction, Verdict } from "./shared.jsx";

// Invented tickets, not customer data.
const EXAMPLES = [
  ["Printer problem", "Printer at the branch is asking for a PIN and will not release my documents"],
  ["Missing account", "New current account was opened today but it does not appear on the client profile"],
  ["Double charge", "Client was debited two times for a replacement card, please reverse one charge"],
  ["Missing statement", "Client did not receive the monthly bank statement by email"],
];

const ROW = 60; // Must match the height of .branches li.

/** The ticket branching to its likely teams; thicker lines mean more confidence. */
function Result({ model, predictions, threshold }) {
  const height = ROW * predictions.length;
  return (
    <article className="card result">
      <div className="row spread">
        <h2>{label(model)}</h2>
        <Verdict review={needsReview(predictions[0], threshold)} />
      </div>
      <div className="branches">
        <svg width="72" height={height} viewBox={`0 0 72 ${height}`} aria-hidden="true">
          {predictions.map((item, index) => {
            const end = ROW * index + ROW / 2;
            return (
              <path
                key={item.group} className={index ? "branch" : "branch best"}
                d={`M8 ${height / 2} C40 ${height / 2} 32 ${end} 72 ${end}`}
                strokeWidth={1.5 + item.confidence * 12}
              />
            );
          }).reverse()}
          <circle cx="8" cy={height / 2} r="7" className="origin" />
        </svg>
        <ol>
          {predictions.map((item) => (
            <li key={item.group}><span>{team(item.group)}</span><b>{percent(item.confidence)}</b></li>
          ))}
        </ol>
      </div>
    </article>
  );
}

export default function Single({ models, threshold, controls }) {
  const [text, setText] = useState("");
  const [answer, setAnswer] = useState(null);
  const [similar, setSimilar] = useState([]);

  const { run, busy, error } = useAction(async (ticket) => {
    setAnswer(null);
    setSimilar([]);
    setAnswer({ text: ticket, results: await post("predict", { text: ticket, models }) });
    setSimilar(await post("similar", { text: ticket }));
  });

  const shown = answer?.results.filter((result) => models.includes(result.model)) ?? [];
  const stale = answer && (answer.text !== text || shown.length < models.length);
  const disagree = shown.length === 2 && shown[0].predictions[0].group !== shown[1].predictions[0].group;

  return (
    <>
      <form className="card ask" onSubmit={(event) => { event.preventDefault(); run(text); }}>
        {controls}
        <label htmlFor="ticket">Ticket description</label>
        <textarea
          id="ticket" rows="4" value={text}
          placeholder="For example: Printer on the second floor is offline"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && text.trim() && !busy) run(text);
          }}
        />
        <div className="row spread">
          <div className="examples">
            <span className="muted">Try an example:</span>
            {EXAMPLES.map(([name, ticket]) => (
              <button key={name} type="button" className="link" disabled={busy} onClick={() => { setText(ticket); run(ticket); }}>
                {name}
              </button>
            ))}
          </div>
          <button className="primary" disabled={busy || !text.trim()}>{busy ? "Finding team…" : "Find team"}</button>
        </div>
        <ErrorNote>{error}</ErrorNote>
      </form>

      {answer && (
        <div className="answer" aria-live="polite">
          {stale && !busy && <p className="notice">The ticket or method changed. Select Find team to update.</p>}
          {disagree && <p className="notice">The two methods disagree. Check the similar tickets before routing.</p>}
          <div className="results">
            {shown.map((result) => <Result key={result.model} {...result} threshold={threshold} />)}
          </div>
          {similar.length > 0 && (
            <section className="card">
              <h2>Similar past tickets</h2>
              <div className="scroll">
                <table>
                  <thead><tr><th>Ticket</th><th>Team that got it</th></tr></thead>
                  <tbody>
                    {similar.map((ticket, index) => (
                      <tr key={index}><td className="ticket">{ticket.description}</td><td>{team(ticket.group)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}
