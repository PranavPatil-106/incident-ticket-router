# ServiceNow Ticket Router

A small React and Python app that predicts the ServiceNow assignment group from an
incident description using local sentence embeddings and logistic regression.

## Data format

Place one or more `.csv` or `.xlsx` files in `data/`. Each file must contain
description and final group columns; incident number is optional, and without it
every row is treated as a separate ticket. The loader accepts
`incident_number`, `description`, and `final_group` as well as common display
headers such as `Incident Number`, `Short description`, and `Final Group`.
Files are combined automatically. Client data in `data/` and trained artifacts
in `models/` are excluded from git.

Cleaning drops blank rows and duplicate incident numbers, normalizes group
names to uppercase, removes identifying details from descriptions, and merges
groups smaller than the selected minimum into `OTHER`.

## Run

From the project directory:

```powershell
uv sync
cd web
npm.cmd install
npm.cmd run build
cd ..
uv run python server.py
```

Then open http://localhost:8000. The server only accepts connections from this
computer. The `npm` steps are needed once, and again after changing files in
`web/`.

In the **Models** tab, choose the smallest team size and click **Train models**.
The app saves the trained pipeline to `models/model.joblib`, a timestamped
model version, and each model's metrics and out-of-fold predictions.
Training compares sentence embeddings with TF-IDF versions of Logistic
Regression, calibrated LinearSVC, and Complement Naive Bayes, and activates the
one with the best 5-fold accuracy. Near-duplicate tickets are kept in the same
fold so repeated job alerts do not inflate the scores.

Embeddings come from [Ollama](https://ollama.com) running on this computer, so
ticket text is not sent anywhere. Install Ollama, then download the embedding
model once (about 270 MB):

```powershell
ollama pull nomic-embed-text
```

Ollama must be running while you use the app. After changing the embedding
model in `src/embed.py`, train the models again.

## Use

- **Method**: pick embeddings, TF-IDF (with a choice of classifier), or compare
  both side by side. The choice applies to every tab.
- **Route a ticket** suggests a team and shows similar past tickets.
- **Route a file** handles a `.csv` or `.xlsx` file with a `Description` or
  `Short description` column and exports the results as CSV.
- **Performance** shows cross-validated accuracy, the confidence trade-off,
  results by team, and misrouted tickets, with an Excel export.
- **Models** retrains the models and sets the default one.

The **Analysis** side of the app covers the monthly data:

- **Overview** shows how often tickets reach the right team first, where wrong
  assignments go, time to close, monthly volumes, and how the default model
  compares with the current process.
- **Common issues** groups similar tickets.
- **Import a month** combines the incident list with the reassigned list by
  incident number. `Reassign Group` is the correct team when a ticket has one;
  otherwise `Assignment Group` is. Automated alerts and staff names are dropped.
  Importing a ticket again updates it. Tickets that are still open and not
  reassigned are left out of training.

Predictions below the confidence threshold need human review, as does anything
predicted as `OTHER`, because that is a mix of small teams.
