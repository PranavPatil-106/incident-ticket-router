import { label, percent, Segmented } from "./shared.jsx";

/** Method and confidence controls, shown on every page that uses predictions. */
export default function Settings({ status, method, tfidf, tfidfModels, threshold, models, change }) {
  return (
    <div className="settings">
      <div>
        <span className="field">Method</span>
        <Segmented
          name="Method" value={method} onChange={(value) => change({ method: value })}
          options={[["embeddings", "Embeddings"], ["tfidf", "TF-IDF"], ["both", "Compare both"]]}
        />
      </div>
      {method !== "embeddings" && (
        <label>
          <span className="field">TF-IDF classifier</span>
          <select value={tfidf} onChange={(event) => change({ tfidf: event.target.value })}>
            {tfidfModels.map((model) => (
              <option key={model.name} value={model.name}>
                {label(model.name).replace("TF-IDF, ", "")} ({percent(model.accuracy)} correct)
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="threshold">
        <span className="field">Confidence needed to route automatically: <b>{percent(threshold)}</b></span>
        <input
          type="range" min="0" max="0.95" step="0.05" value={threshold}
          onChange={(event) => change({ threshold: Number(event.target.value) })}
        />
      </label>
      <ul className="expect">
        {models.map((name) => {
          const row = status.models
            .find((model) => model.name === name)
            .thresholds.find((item) => Math.abs(item.threshold - threshold) < 0.001);
          return (
            <li key={name}>
              <b>{label(name).split(",")[0]}</b> in testing: {percent(row.coverage)} routed
              {row.accuracy != null && <>, {percent(row.accuracy)} of those correct</>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
