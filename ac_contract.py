import json
import hashlib
from pathlib import Path

MODEL_FILE=Path(__file__).resolve().parent/"analysis"/"ac_artifacts"/"ac_simulation.joblib"

def model_info():
    try:
        metadata=json.loads(MODEL_FILE.with_name("metadata.json").read_text(encoding="utf-8"))
        if metadata["scope"]!="synthetic_ac_45_55w" or metadata["model_version"] not in (1,2):return None
        if metadata.get("gap_tolerance_seconds")!=.5:return None
        return {"model_id":hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest(),"scope":metadata["scope"],"model_version":metadata["model_version"]}
    except (OSError,ValueError,KeyError,TypeError):return None
