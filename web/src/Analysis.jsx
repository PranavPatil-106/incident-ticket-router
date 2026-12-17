import { useEffect, useState } from "react";
import { api, count, ErrorNote, percent, team } from "./shared.jsx";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const monthName = (month, style = "long") =>
  new Date(`${month}-01T00:00`).toLocaleDateString(undefined, { month: style, year: "numeric" });
const duration = (hours) =>
  hours == null ? "–" : hours < 48 ? `${hours.toFixed(hours < 10 ? 1 : 0)} hours` : `${(hours / 24).toFixed(1)} days`;

/** Loads a path and keeps showing the last result while a new one loads. */
function useData(path) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    setError("");
    api(path).then(
      (result) => current && setData(result),
      (problem) => current && setError(problem.message),
    );
    return () => { current = false; };
  }, [path]);
  return { data, error };
}

const Bar = ({ value, max, children }) => (
  <span className="bar"><i style={{ width: `${(value / max) * 100}px` }} />{children}</span>
);

function Months({ months }) {
  const charted = months.filter((row) => row.charted);
  const hidden = months.filter((row) => !row.charted);
  const max = Math.max(...charted.map((row) => row.tickets));
  if (!charted.length) return null;
  return (
    <section className="card">
      <h2>Tickets opened each month</h2>
      <div className="legend">
        <span><i className="box right" />Right team first</span><span><i className="box wrong" />Reassigned</span>
      </div>
      <div className="scroll">
        <ul className="months">
          {charted.map((row) => {
            const right = row.tickets - row.wrong;
            return (
              <li
                key={row.month} tabIndex="0"
                aria-label={`${monthName(row.month)}: ${row.tickets} tickets, ${row.wrong} reassigned, ${percent(right / row.tickets)} right first time`}
                data-tip={`${row.tickets} tickets, ${row.wrong} reassigned`}
              >
                <b>{percent(right / row.tickets)}</b>
                <span className="stack" style={{ height: `${(row.tickets / max) * 150}px` }}>
                  {row.wrong > 0 && <i className="wrong" style={{ flexGrow: row.wrong }} />}
                  {right > 0 && <i className="right" style={{ flexGrow: right }} />}
                </span>
                <span>{monthName(row.month, "short")}</span>
              </li>
            );
          })}
        </ul>
      </div>
      <p className="muted">
        Bar height is the number of tickets. The percentage is the share that went to the right team first.
        {hidden.length > 0 && ` Not shown, too few tickets: ${hidden.map((row) => `${monthName(row.month, "short")} (${row.tickets})`).join(", ")}.`}
      </p>
      <details>
        <summary>Show as table</summary>
        <table>
          <thead><tr><th>Month</th><th className="num">Tickets</th><th className="num">Reassigned</th><th className="num">Right first time</th></tr></thead>
          <tbody>
            {months.map((row) => (
              <tr key={row.month}><td>{monthName(row.month)}</td><td className="num">{row.tickets}</td><td className="num">{row.wrong}</td><td className="num">{percent(1 - row.wrong / row.tickets)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}

function Busy({ grid }) {
  const max = Math.max(...grid.flat(), 1);
  const hours = 24 / grid[0].length;
  const clock = (index) => `${String(index * hours).padStart(2, "0")}:00`;
  return (
    <section className="card">
      <h2>When tickets are opened</h2>
      <div className="scroll">
        <table className="confusion">
          <caption>Each column starts at the time shown and covers {hours} hours. The more a cell stands out, the more tickets.</caption>
          <thead><tr><td />{grid[0].map((_, index) => <th key={index} scope="col">{clock(index)}</th>)}</tr></thead>
          <tbody>
            {grid.map((row, day) => (
              <tr key={day}>
                <th scope="row">{DAYS[day]}</th>
                {row.map((value, index) => (
                  <td key={index} className={`heat h${Math.ceil((value / max) * 5)}`} title={`${DAYS[day]} from ${clock(index)}: ${count(value)}`}>{value || ""}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Comparison({ people, model, tickets, wrong, caught }) {
  return (
    <section className="card">
      <h2>Would the model have done better?</h2>
      <dl className="stats">
        <div><dt>Right first time today</dt><dd>{percent(people)}</dd></div>
        <div><dt>Default model, same tickets</dt><dd>{percent(model)}</dd></div>
        {wrong > 0 && <div><dt>Wrong assignments it would have fixed</dt><dd>{caught} of {wrong}</dd></div>}
      </dl>
      <p className="muted">
        Based on {count(tickets)} used in the last training, each scored by a model that had not seen it.
        {" "}{model > people
          ? "The model beats the current process on these tickets."
          : "The current process is at least as accurate overall, so use the model as a second check, not a replacement."}
      </p>
    </section>
  );
}

function Overview({ data }) {
  const { tracked, wrong, closing } = data;
  const topRoute = data.routes[0]?.tickets;
  const topTeam = data.teams[0]?.tickets;
  const topWrong = data.first_teams[0]?.wrong || 1;
  return (
    <>
      <section className="card">
        <dl className="stats">
          <div><dt>Tickets</dt><dd>{data.tickets.toLocaleString()}</dd></div>
          {tracked > 0 && (
            <>
              <div><dt>Right team first time</dt><dd>{percent(1 - wrong / tracked, 1)}</dd></div>
              <div><dt>Reassigned</dt><dd>{wrong.toLocaleString()}</dd></div>
              <div><dt>Typical time to close, right first time</dt><dd>{duration(closing.right.median_hours)}</dd></div>
              <div><dt>Typical time to close, reassigned</dt><dd>{duration(closing.wrong.median_hours)}</dd></div>
              <div><dt>Not closed at export</dt><dd>{data.open.toLocaleString()}</dd></div>
            </>
          )}
        </dl>
        {tracked > 0 ? (
          <p className="muted">
            Typical time is the median, from {count(closing.right.tickets)} and {count(closing.wrong.tickets)} with a closed date.
            {tracked < data.tickets && ` First-team figures cover the ${tracked.toLocaleString()} tickets imported from both monthly files.`}
          </p>
        ) : (
          <div className="row spread">
            <p>These tickets only have the final team. Import the two monthly files to see wrong assignments, time to close and trends.</p>
            <a className="button primary" href="#/import">Import a month</a>
          </div>
        )}
      </section>

      {data.months.length > 0 && <Months months={data.months} />}
      {data.comparison && <Comparison {...data.comparison} />}

      {data.routes.length > 0 && (
        <section className="card">
          <h2>Where wrong assignments go</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>First sent to</th><th>Should have been</th><th>Tickets</th></tr></thead>
              <tbody>
                {data.routes.slice(0, 15).map((row) => (
                  <tr key={row.from + row.to}><td>{team(row.from)}</td><td>{team(row.to)}</td><td><Bar value={row.tickets} max={topRoute}>{row.tickets}</Bar></td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.routes.length > 15 && <p className="muted">Showing the 15 most common of {data.routes.length} routes.</p>}
        </section>
      )}

      {data.first_teams.length > 0 && (
        <section className="card">
          <h2>Teams that receive tickets by mistake</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>First team</th><th className="num">Received</th><th>Not theirs</th><th className="num">Share</th></tr></thead>
              <tbody>
                {data.first_teams.map((row) => (
                  <tr key={row.group}>
                    <td>{team(row.group)}</td><td className="num">{row.received}</td>
                    <td><Bar value={row.wrong} max={topWrong}>{row.wrong}</Bar></td><td className="num">{percent(row.wrong / row.received)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="card">
        <h2>Tickets by correct team</h2>
        <div className="scroll">
          <table>
            <thead><tr><th>Team</th><th>Tickets</th><th className="num">Share</th></tr></thead>
            <tbody>
              {data.teams.map((row) => (
                <tr key={row.group}><td>{team(row.group)}</td><td><Bar value={row.tickets} max={topTeam}>{row.tickets}</Bar></td><td className="num">{percent(row.tickets / data.tickets, 1)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {data.busy && <Busy grid={data.busy} />}
    </>
  );
}

function Issues({ query }) {
  const { data, error } = useData(`analysis/issues${query}`);
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <p className="muted">Grouping similar tickets…</p>;
  if (!data.length) return <p className="muted">At least 20 tickets are needed to find common issues.</p>;
  return (
    <section className="card">
      <p className="muted">
        Tickets are grouped automatically by meaning, so treat the groups as a guide. Issues spread over many teams
        are where the routing rules are least clear.
      </p>
      <div className="scroll">
        <table>
          <thead><tr><th>Typical words</th><th>Tickets</th><th>Main team</th><th className="num">Teams</th><th className="num">Reassigned</th><th>Examples</th></tr></thead>
          <tbody>
            {data.map((row) => (
              <tr key={row.words.join()}>
                <td><b>{row.words.join(", ")}</b></td>
                <td><Bar value={row.tickets} max={data[0].tickets}>{row.tickets}</Bar></td>
                <td>{team(row.team)} <span className="muted">{percent(row.team_share)}</span></td>
                <td className="num">{row.teams}</td>
                <td className="num">{row.tracked ? percent(row.wrong / row.tracked) : "–"}</td>
                <td className="ticket">{row.examples.map((text) => <div key={text} className="example">{text}</div>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function Analysis({ page }) {
  const [month, setMonth] = useState("");
  const query = month ? `?${new URLSearchParams({ month })}` : "";
  const { data, error } = useData(`analysis${query}`);

  if (error) {
    return <div className="card start"><ErrorNote>{error}</ErrorNote><a className="button primary" href="#/import">Import a month</a></div>;
  }
  if (!data) return <p className="muted">Loading analysis…</p>;
  return (
    <div>
      {data.months.length > 0 && (
        <label>
          <span className="field">Month opened</span>
          <select value={month} onChange={(event) => setMonth(event.target.value)}>
            <option value="">All months</option>
            {[...data.months].reverse().map((row) => <option key={row.month} value={row.month}>{monthName(row.month)} ({row.tickets})</option>)}
          </select>
        </label>
      )}
      {page === "issues" ? <Issues query={query} /> : <Overview data={data} />}
    </div>
  );
}
