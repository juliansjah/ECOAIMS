from pathlib import Path
import shutil

artifact_folder = Path("supply_forecasting/artifacts")
endpoint_folder = Path("supply_forecasting/endpoint_candidates")
endpoint_folder.mkdir(parents=True, exist_ok=True)

shutil.copy(artifact_folder / "cnn_lstm_candidate_predictions.csv", endpoint_folder / "cnn_lstm_candidate_predictions.csv")
shutil.copy(artifact_folder / "cnn_lstm_candidate_metrics.json", endpoint_folder / "cnn_lstm_candidate_metrics.json")
shutil.copy(artifact_folder / "cnn_lstm_candidate_summary.json", endpoint_folder / "cnn_lstm_candidate_summary.json")

print(f"✅ CNN-LSTM candidate artifact copied to {endpoint_folder}")
