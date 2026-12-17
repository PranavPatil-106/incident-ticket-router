# ServiceNow Ticket Router

A small Streamlit app that predicts the ServiceNow assignment group from an
incident description using TF-IDF features and logistic regression.

## Data format

Place one or more `.csv` or `.xlsx` files in `data/`. Each file must contain
incident number, description, and final group columns. The loader accepts
`incident_number`, `description`, and `final_group` as well as common display
headers such as `Incident Number`, `Short description`, and `Final Group`.
Files are combined automatically. Client data in `data/` and trained artifacts
in `models/` are excluded from git.

A separate, fully synthetic example dataset is available at
`data/demo/sample_synthetic.csv`. It is kept outside the loader's top-level
scan and is the only data file included in git. To train using the example,
copy it into `data/` (or use it as a template for a CSV with the same columns).

Cleaning drops blank rows and duplicate incident numbers, normalizes group
names to uppercase, removes identifying details from descriptions, and merges
groups smaller than the selected minimum into `OTHER`.

## Run

From the project directory:

```powershell
uv sync
uv run streamlit run app.py
```

In the **Train** tab, choose a minimum group size and click **Train model**.
The app saves the trained pipeline to `models/model.joblib`, a timestamped
model version, metrics and holdout/out-of-fold predictions in `models/`.
Training also compares Logistic Regression, calibrated LinearSVC, and
Complement Naive Bayes. The **Model Report** tab shows performance, confusion
and confidence analysis, misclassified tickets, top Logistic Regression
keywords, data overview, and retraining history. It also lets you promote one
of the compared models and download the report as Excel.

After training, use **Predict one** or **Predict batch**. Predictions below
the confidence threshold are flagged for human review.

The batch CSV must include a `description` column.