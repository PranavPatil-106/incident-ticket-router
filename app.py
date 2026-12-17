import io

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src.config import CONFIDENCE_THRESHOLD, MIN_GROUP_SIZE
from src.predict import predict, top_predictions
from src.report import render_report
from src.train import train

st.set_page_config(page_title="Ticket Router", layout="wide")
st.title("ServiceNow Ticket Router")
st.caption("Predict the assignment group from an incident description.")

with st.sidebar:
    st.header("Settings")
    confidence_threshold = st.slider(
        "Confidence threshold",
        min_value=0.0,
        max_value=1.0,
        value=CONFIDENCE_THRESHOLD,
        step=0.05,
    )
    min_group_size = st.slider(
        "Minimum group size",
        min_value=5,
        max_value=50,
        value=MIN_GROUP_SIZE,
        step=1,
    )

train_tab, single_tab, batch_tab, report_tab = st.tabs(
    ["Train", "Predict one", "Predict batch", "Model Report"]
)

with train_tab:
    st.subheader("Train model")
    if st.button("Train model", type="primary"):
        try:
            with st.spinner("Training model and evaluating cross-validation..."):
                metrics = train(min_group_size=min_group_size)
            st.cache_data.clear()
            st.cache_resource.clear()
            st.success(f"Model trained on {metrics['row_count']} incidents.")
            counts = pd.Series(metrics["group_counts"], name="count").sort_values(
                ascending=False
            )
            st.subheader("Group counts")
            st.dataframe(counts.rename_axis("group").reset_index(), hide_index=True)
            st.bar_chart(counts)

            first, second, third = st.columns(3)
            first.metric("Accuracy", f"{metrics['accuracy']:.3f}")
            second.metric("Macro F1", f"{metrics['macro_f1']:.3f}")
            third.metric("5-fold mean macro F1", f"{metrics['cv_mean_macro_f1']:.3f}")

            st.subheader("Classification report")
            report = pd.DataFrame(metrics["classification_report"]).transpose()
            st.dataframe(report, width="stretch")

            st.subheader("Confusion matrix")
            matrix = pd.DataFrame(
                metrics["confusion_matrix"],
                index=metrics["confusion_matrix_labels"],
                columns=metrics["confusion_matrix_labels"],
            )
            figure, axis = plt.subplots(figsize=(max(8, len(matrix) * 0.65), 6))
            image = axis.imshow(matrix, cmap="Blues")
            figure.colorbar(image, ax=axis)
            axis.set_xticks(range(len(matrix.columns)), labels=matrix.columns)
            axis.set_yticks(range(len(matrix.index)), labels=matrix.index)
            axis.set_xlabel("Predicted group")
            axis.set_ylabel("Actual group")
            plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
            for row in range(len(matrix.index)):
                for column in range(len(matrix.columns)):
                    axis.text(
                        column,
                        row,
                        str(matrix.iloc[row, column]),
                        ha="center",
                        va="center",
                    )
            figure.tight_layout()
            st.pyplot(figure)
            plt.close(figure)
        except (FileNotFoundError, ValueError, OSError) as error:
            st.error(str(error))

with report_tab:
    render_report(confidence_threshold)

with single_tab:
    st.subheader("Predict one incident")
    description = st.text_area("Incident description", height=150)
    if st.button("Predict", key="predict_one"):
        if not description.strip():
            st.warning("Enter an incident description.")
        else:
            try:
                results = top_predictions(description)
                st.markdown("#### Top assignment groups")
                for item in results:
                    st.write(f"**{item['group']}** - {item['confidence']:.1%}")
                    st.progress(item["confidence"])
                if results and results[0]["confidence"] < confidence_threshold:
                    st.warning("Needs human review")
            except FileNotFoundError as error:
                st.error(str(error))

with batch_tab:
    st.subheader("Predict a CSV batch")
    uploaded_file = st.file_uploader("Upload a CSV with a description column", type="csv")
    if uploaded_file is not None:
        try:
            batch = pd.read_csv(uploaded_file)
            description_column = next(
                (
                    column
                    for column in batch.columns
                    if str(column).strip().lower() == "description"
                ),
                None,
            )
            if description_column is None:
                st.error("The uploaded CSV must contain a 'description' column.")
            elif batch.empty:
                st.warning("The uploaded CSV contains no rows.")
            else:
                result = pd.DataFrame(
                    predict(
                        batch[description_column].fillna("").astype(str).tolist(),
                        threshold=confidence_threshold,
                    )
                )
                st.dataframe(result, width="stretch")
                output = io.StringIO()
                result.to_csv(output, index=False)
                st.download_button(
                    "Download predictions",
                    data=output.getvalue(),
                    file_name="ticket_predictions.csv",
                    mime="text/csv",
                )
        except (FileNotFoundError, ValueError, OSError, pd.errors.ParserError) as error:
            st.error(str(error))
