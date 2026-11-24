"""Predeclared fresh scenarios and normal controls; no parameter search."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json
import hashlib
import joblib
from analysis.ac_simulation import fit_model,make_rows,detect,evaluate,digest

DEVELOPMENT_SEEDS=(6301,6407,7307,7403,7507)
FINAL_SEEDS=(9107,9209,9301)
OUTPUT=Path(__file__).resolve().parents[1]/"runtime"/"ac-candidate"

def validate():
    baseline=fit_model(algorithm="isolation_forest")
    candidate=fit_model(algorithm="elliptic")
    OUTPUT.mkdir(parents=True,exist_ok=True)
    joblib.dump(candidate,OUTPUT/"ac_simulation.joblib")
    (OUTPUT/"metadata.json").write_text(json.dumps(candidate["metadata"],indent=2),encoding="utf-8")
    report={"scope":"synthetic_ac_45_55w","candidate_metadata":candidate["metadata"],
            "evaluated_model_sha256":hashlib.sha256((OUTPUT/"ac_simulation.joblib").read_bytes()).hexdigest(),"development":[],"final":[],"normal_controls":[]}
    for split,seeds in (("development",DEVELOPMENT_SEEDS),("final",FINAL_SEEDS)):
        for seed in seeds:
            rows=make_rows(seed,1800,events=True)
            all_detectors={name:evaluate(rows,detect(model,rows)) for name,model in (("v1",baseline),("v2",candidate))}
            results={name:detectors["hybrid"] for name,detectors in all_detectors.items()}
            report[split].append(dict(seed=seed,sha256=digest(rows),results=results,detectors=all_detectors))
            print(split,seed,{name:{"events":sum(e["detected"] for e in r["events"]),"false_alarms":r["false_alarm_episodes"],"outside_samples":r["false_positive_samples"]} for name,r in results.items()},flush=True)
    for seed in (10103,10111,10133):
        for constant_pf in (False,True):
            rows=make_rows(seed,3600)
            if constant_pf:
                for row in rows:
                    if row["power"]>0:
                        row["power_factor"]=.8
                        row["current"]=row["power"]/(row["voltage"]*.8)
            controls={}
            for name,model in (("v1",baseline),("v2",candidate)):
                flags=detect(model,rows)["hybrid"]
                episodes=sum(v and (i==0 or not flags[i-1]) for i,v in enumerate(flags))
                controls[name]=dict(flagged_samples=sum(flags),false_alarm_episodes=episodes)
            report["normal_controls"].append(dict(seed=seed,constant_pf=constant_pf,rows=len(rows),sha256=digest(rows),results=controls))
            print("normal",seed,constant_pf,controls,flush=True)
    (OUTPUT/"validation.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

if __name__=="__main__":validate()
