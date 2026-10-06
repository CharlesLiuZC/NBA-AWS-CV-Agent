"""H800 无卡模式全量数据拉取（Roboflow 9 集 + 本地核心资产上传）。"""
import sys, os, time
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')

RF_JOBS = [
    # (workspace, project, version, format, dest)
    ("roboflow-jvuqo", "basketball-court-detection-2", 22, "coco", "/root/autodl-tmp/rf/court48_coco"),
    ("ashwins-workspace-9gdyc", "courtvision-court-keypoints", 13, "yolov11", "/root/autodl-tmp/rf/courtkey"),
    ("ruben-devendra-basketball-tracking", "nba-broadcast-camera-shot-type", 3, "folder", "/root/autodl-tmp/rf/shottype"),
    ("belastungsanalyse-basketballschiedsrichter", "basketball-referee-detection", 5, "yolov11", "/root/autodl-tmp/rf/referee"),
    ("basketball-llmyu", "nba-ball", 1, "yolov11", "/root/autodl-tmp/rf/nbaball"),
    ("yolotest-lafak", "opencv_abu", 33, "yolov11", "/root/autodl-tmp/ball"),  # 大球检测集
    ("statslane", "court-rvqsa", 1, "yolov8", "/root/autodl-tmp/rf/court_big"),  # 8640 keypoint
    ("yolo-training-vfwg6", "basketball-2wjn3", None, "yolov11", "/root/autodl-tmp/rf/ball_big"),  # 14881
    ("abdo-osman-9gxaa", "player-3abqd", None, "yolov11", "/root/autodl-tmp/rf/player_big"),  # 9900
]

UPLOAD_FILES = [
    (r'D:\Desktop\NBA AWS\_annot\spatial\court_v2.pt', '/root/autodl-tmp/nba/_annot/spatial/court_v2.pt'),
    (r'D:\Desktop\NBA AWS\_annot\spatial\court_v2_table.json', '/root/autodl-tmp/nba/_annot/spatial/court_v2_table.json'),
    (r'D:\Desktop\NBA AWS\_annot\spatial\court_kpt.pt', '/root/autodl-tmp/nba/_annot/spatial/court_kpt.pt'),
    (r'D:\Desktop\NBA AWS\tools\pred_court\kpt_world_map.json', '/root/autodl-tmp/nba/tools/pred_court/kpt_world_map.json'),
    (r'D:\Desktop\NBA AWS\tools\pred_court\court_h_observation.json', '/root/autodl-tmp/nba/tools/pred_court/court_h_obs.json'),
    (r'D:\Desktop\NBA AWS\tools\pred_court\court_h_observation_b2.json', '/root/autodl-tmp/nba/tools/pred_court/court_h_obs_b2.json'),
    (r'D:\Desktop\NBA AWS\tools\court_v2\kpt_spec.py', '/root/autodl-tmp/nba/tools/court_v2/kpt_spec.py'),
    (r'D:\Desktop\NBA AWS\tools\court_v2\02c_gt_sc_poses.py', '/root/autodl-tmp/nba/tools/court_v2/02c_gt_sc_poses.py'),
    (r'D:\Desktop\NBA AWS\tools\court_v2\synth_ck_labels.py', '/root/autodl-tmp/synth_ck_labels.py'),
    (r'D:\Desktop\NBA AWS\tools\court_v2\court_h_eval.py', '/root/autodl-tmp/nba/tools/court_v2/court_h_eval.py'),
]

def upload_local(c):
    s = c.open_sftp()
    for local, remote in UPLOAD_FILES:
        if os.path.exists(local):
            try:
                s.put(local, remote)
                print(f'  UP {os.path.basename(local)} ({os.path.getsize(local)//1024}KB)')
            except Exception as e:
                print(f'  SKIP {os.path.basename(local)}: {str(e)[:60]}')
        else:
            print(f'  MISS {os.path.basename(local)}')
    s.close()

def pull_roboflow(c):
    code, o, e = c.exec_command("/root/miniconda3/bin/python - <<'PYEOF'\n"
        "import roboflow, requests, time\n"
        "rf = roboflow.Roboflow(api_key='kCLFFWuHzDjOaGxI5imo')\n"
        "KEY = 'kCLFFWuHzDjOaGxI5imo'\n"
        "JOBS = [\n"
        "    ('roboflow-jvuqo','basketball-court-detection-2',22,'coco','/root/autodl-tmp/rf/court48_coco'),\n"
        "    ('ashwins-workspace-9gdyc','courtvision-court-keypoints',13,'yolov11','/root/autodl-tmp/rf/courtkey'),\n"
        "    ('ruben-devendra-basketball-tracking','nba-broadcast-camera-shot-type',3,'folder','/root/autodl-tmp/rf/shottype'),\n"
        "    ('belastungsanalyse-basketballschiedsrichter','basketball-referee-detection',5,'yolov11','/root/autodl-tmp/rf/referee'),\n"
        "    ('basketball-llmyu','nba-ball',1,'yolov11','/root/autodl-tmp/rf/nbaball'),\n"
        "    ('yolotest-lafak','opencv_abu',33,'yolov11','/root/autodl-tmp/ball'),\n"
        "    ('statslane','court-rvqsa',1,'yolov8','/root/autodl-tmp/rf/court_big'),\n"
        "]\n"
        "for ws, proj, ver, fmt, dest in JOBS:\n"
        "    try:\n"
        "        if ver is None:\n"
        "            info = requests.get(f'https://api.roboflow.com/{ws}/{proj}?api_key={KEY}', timeout=15).json()\n"
        "            ver = info.get('project',{}).get('versions',1)\n"
        "        rf.workspace(ws).project(proj).version(ver).download(fmt, location=dest)\n"
        "        print(f'OK {proj}', flush=True)\n"
        "    except Exception as e:\n"
        "        print(f'FAIL {proj} {str(e)[:80]}', flush=True)\n"
        "PYEOF", timeout=3600)
    print(o.read().decode()[-500:])

if __name__ == '__main__':
    from _remote import cli
    c = cli()
    print('=== 本地核心资产上传 ===')
    upload_local(c)
    print('=== Roboflow 7 集拉取（后台，大集耗时） ===')
    pull_roboflow(c)
    # 验证
    code, o, e = c.exec_command(
        "for d in /root/autodl-tmp/rf/*/ /root/autodl-tmp/ball/; do "
        "echo \\\"$(basename $d): $(du -sh $d 2>/dev/null | cut -f1) "
        "$(find $d -name '*.jpg' -o -name '*.png' 2>/dev/null | wc -l)img\\\"; done")
    print('=== 盘点 ===')
    print(o.read().decode())
    c.close()
