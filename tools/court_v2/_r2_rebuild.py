import sys
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')
from _remote import cli, run
c = cli()
cmd = ("cd /root/autodl-tmp/nba/tools/court_v2 && "
       "cp -n datasets/GOLD/images/* datasets/ours/images/ 2>/dev/null; "
       "rm -rf datasets/B && "
       "/root/miniconda3/bin/python 05_make_splits.py 2>&1 | tail -3")
code, o, e = run(c, cmd)
print(o, e[:200])
check = ("cd /root/autodl-tmp/nba/tools/court_v2 && /root/miniconda3/bin/python - <<'PY'\n"
         "import json,pathlib\n"
         "g=set(json.load(open('datasets/GOLD/gold.json',encoding='utf-8')))\n"
         "tr={p.stem for p in pathlib.Path('datasets/B/train/labels').glob('*.txt')}\n"
         "tr={t.replace('~0','').replace('~1','').replace('~2','') for t in tr}\n"
         "print('eval_leak:',len(g&tr))\n"
         "PY")
code, o, e = run(c, check)
print(o)
c.close()
