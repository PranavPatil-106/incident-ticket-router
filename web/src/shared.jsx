import { useState } from "react";

export const EMBEDDINGS = "Sentence Embeddings";
const LABELS = {
  [EMBEDDINGS]: "Embeddings",
  "Logistic Regression": "TF-IDF, logistic regression",
  "Calibrated LinearSVC": "TF-IDF, linear SVC",
  "Complement Naive Bayes": "TF-IDF, naive Bayes",
};
export const label = (model) => LABELS[model] ?? model;
export const percent = (value, digits = 0) =>
  value == null ? "–" : `${(value * 100).toFixed(digits)}%`;

// Team names are stored in capitals; show them as names but keep real acronyms.
const ACRONYMS = new Set(["TI", "WAS", "ECM", "CMOD", "SMS", "ADM", "GT", "MDM", "NBH", "POMT", "EWOC"]);
export const count = (number, noun = "ticket") => `${number.toLocaleString()} ${noun}${number === 1 ? "" : "s"}`;
export const team = (group) =>
  group === "OTHER"
    ? "Other (small teams)"
    : group.replace(/[A-Z]+/g, (word) => (ACRONYMS.has(word) ? word : word[0] + word.slice(1).toLowerCase()));

// OTHER is a bucket of small teams, so a person always has to pick the real one.
export const needsReview = (result, threshold) =>
  result.confidence < threshold || result.group === "OTHER";

export async function api(path, options) {
  let response;
  try {
    response = await fetch(`/api/${path}`, options);
  } catch {
    throw new Error("Can't reach the server. Check that server.py is still running.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(body?.error ?? `Request failed (${response.status}).`);
  return body;
}

export const post = (path, body) =>
  api(path, { method: "POST", body: JSON.stringify(body) });

/** Runs an async action while tracking its busy and error state. */
export function useAction(action) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (...args) => {
    setBusy(true);
    setError("");
    try {
      await action(...args);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  };
  return { run, busy, error };
}

export const ErrorNote = ({ children }) =>
  children ? <p className="error" role="alert">{children}</p> : null;

export const Verdict = ({ review }) => (
  <span className={review ? "verdict review" : "verdict ok"}>
    <span aria-hidden="true">{review ? "!" : "✓"}</span>
    {review ? "Needs review" : "Route automatically"}
  </span>
);

export const FileDrop = ({ file, hint, disabled, onFile }) => (
  <label className="drop">
    <b>{file ? file.name : "Choose a file or drop it here"}</b>
    <span className="muted">{file ? "Choose or drop another file to replace it" : hint}</span>
    <input
      type="file" accept=".csv,.xlsx" disabled={disabled}
      onChange={(event) => {
        const chosen = event.target.files[0];
        event.target.value = ""; // Lets the same file be chosen again after edits.
        if (chosen) onFile(chosen);
      }}
    />
  </label>
);

export function Segmented({ name, options, value, onChange }) {
  return (
    <div className="segmented" role="radiogroup" aria-label={name}>
      {options.map(([key, text]) => (
        <label key={key} className={key === value ? "on" : ""}>
          <input type="radio" name={name} checked={key === value} onChange={() => onChange(key)} />
          {text}
        </label>
      ))}
    </div>
  );
}

export function downloadCsv(filename, rows) {
  // A leading apostrophe stops Excel from running ticket text as a formula.
  const cell = (value) => {
    const text = String(value ?? "");
    const safe = typeof value === "string" && /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  const lines = [Object.keys(rows[0]), ...rows.map(Object.values)];
  const csv = "\ufeff" + lines.map((line) => line.map(cell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
