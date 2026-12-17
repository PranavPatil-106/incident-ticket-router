from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "model.joblib"

MIN_GROUP_SIZE = 10
CONFIDENCE_THRESHOLD = 0.6
TEST_SIZE = 0.2
RANDOM_STATE = 42
