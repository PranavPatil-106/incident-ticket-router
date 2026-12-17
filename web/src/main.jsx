import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import Batch from "./Batch.jsx";
import Models from "./Models.jsx";
import Performance from "./Performance.jsx";
import Settings from "./Settings.jsx";
import Single from "./Single.jsx";
import { api, EMBEDDINGS, ErrorNote, label } from "./shared.jsx";
import "./styles.css";

const PAGES = {
  ticket: ["Route a ticket", "Which team should get this ticket?", "Paste the description from the incident. You'll get the most likely team and similar tickets from the past."],
  file: ["Route a file", "Route a whole file of tickets", "Upload an export and see which tickets can go straight to a team and which need a person."],
  performance: ["Performance", "How well does routing work?", "Results on your own past tickets, each scored by a model that had never seen it."],
  models: ["Models", "Models and training", "Retrain when you have new tickets, and choose which model is the default."],
};

const currentPage = () => {
  const page = location.hash.slice(2);
  return page in PAGES ? page : "ticket";
};

const stored = JSON.parse(localStorage.getItem("settings") ?? "{}");

const Logo = () => (
  <svg viewBox="0 0 28 28" width="28" height="28" aria-hidden="true">
    <rect width="28" height="28" rx="7" className="logo-back" />
    <path d="M6 14h5c4 0 4-6 8-6M11 14c4 0 4 6 8 6" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" />
    <circle cx="21" cy="8" r="2.2" fill="#fff" /><circle cx="21" cy="20" r="2.2" fill="#fff" />
  </svg>
);

function App() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [page, setPage] = useState(currentPage);
  const [settings, setSettings] = useState(stored);
  const dark = settings.dark ?? false;
  const [name, heading, intro] = PAGES[page];

  useEffect(() => {
    api("status").then(setStatus, (problem) => setError(problem.message));
    const follow = () => { setPage(currentPage()); scrollTo(0, 0); };
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);
  useEffect(() => {
    localStorage.setItem("settings", JSON.stringify(settings));
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [settings, dark]);
  useEffect(() => { document.title = `${name} | Ticket Router`; }, [name]);

  const change = (patch) => setSettings((old) => ({ ...old, ...patch }));

  let content;
  if (!status) {
    content = error ? <ErrorNote>{error}</ErrorNote> : <p className="muted">Loading models…</p>;
  } else {
    const tfidfModels = status.models.filter((model) => model.method === "tfidf");
    const bestTfidf = [...tfidfModels].sort((a, b) => b.accuracy - a.accuracy)[0]?.name;
    const activeIsTfidf = tfidfModels.some((model) => model.name === status.active);
    const method = settings.method ?? (activeIsTfidf ? "tfidf" : "embeddings");
    const tfidf = settings.tfidf ?? (activeIsTfidf ? status.active : bestTfidf);
    const threshold = settings.threshold ?? status.defaults.threshold;
    const models = { embeddings: [EMBEDDINGS], tfidf: [tfidf], both: [EMBEDDINGS, tfidf] }[method];
    // Choosing a default model also selects it, so the two never disagree.
    const useModel = (next) => {
      setStatus(next);
      change(next.active === EMBEDDINGS ? { method: "embeddings" } : { method: "tfidf", tfidf: next.active });
    };
    const controls = status.trained && (
      <Settings {...{ status, method, tfidf, tfidfModels, threshold, models, change }} />
    );
    const shared = { models, threshold, status, controls };

    content = !status.trained && page !== "models" ? (
      <div className="card start">
        <h2>No models yet</h2>
        <p>Put your ticket file in the <code>data</code> folder, then train the models.</p>
        <a className="button primary" href="#/models">Go to Models</a>
      </div>
    ) : (
      <>
        {/* Hidden, not unmounted, so results survive moving between pages. */}
        <div hidden={page !== "ticket"}><Single {...shared} /></div>
        <div hidden={page !== "file"}><Batch {...shared} /></div>
        {page === "performance" && <Performance {...shared} />}
        <div hidden={page !== "models"}><Models status={status} useModel={useModel} /></div>
      </>
    );
  }

  return (
    <>
      <header className="site">
        <div className="wrap">
          <a className="brand" href="#/ticket"><Logo />Ticket Router</a>
          <nav aria-label="Main">
            {Object.entries(PAGES).map(([key, [text]]) => (
              <a key={key} href={`#/${key}`} aria-current={page === key ? "page" : undefined}>{text}</a>
            ))}
          </nav>
          <button className="quiet" onClick={() => change({ dark: !dark })}>{dark ? "Light theme" : "Dark theme"}</button>
        </div>
      </header>
      <main className="wrap">
        <div className="intro">
          <h1>{heading}</h1>
          <p>{intro}</p>
        </div>
        {content}
      </main>
      <footer>
        <div className="wrap">
          <span>Runs on this computer. Ticket text is not sent anywhere.</span>
          {status?.trained && (
            <span>
              Default model: {label(status.active)}.
              {status.history[0] && ` Trained on ${status.history[0].rows.toLocaleString()} tickets, ${new Date(status.history[0].date).toLocaleDateString(undefined, { dateStyle: "medium" })}.`}
            </span>
          )}
        </div>
      </footer>
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
