#!/bin/bash
/root/miniconda3/bin/python - <<'PY'
import roboflow
rf = roboflow.Roboflow(api_key='kCLFFWuHzDjOaGxI5imo')
for ws, proj, ver, dest in [
    ("ashwins-workspace-9gdyc","courtvision-court-keypoints",13,"/root/autodl-tmp/rf/courtkey"),
    ("ruben-devendra-basketball-tracking","nba-broadcast-camera-shot-type",3,"/root/autodl-tmp/rf/shottype"),
    ("belastungsanalyse-basketballschiedsrichter","basketball-referee-detection",5,"/root/autodl-tmp/rf/referee"),
    ("basketball-llmyu","nba-ball",1,"/root/autodl-tmp/rf/nbaball"),
]:
    try:
        rf.workspace(ws).project(proj).version(ver).download("yolov11", location=dest)
        print("OK", proj, "->", dest, flush=True)
    except Exception as e:
        print("FAIL", proj, str(e)[:120], flush=True)
PY
echo BULK-DONE > /tmp/rf_bulk.flag
