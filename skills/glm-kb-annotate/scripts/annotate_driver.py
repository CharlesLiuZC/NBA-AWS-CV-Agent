# -*- coding: utf-8 -*-
"""标注总驱动: 循环执行三个可续跑 job 直到全部收敛。
Phase1: job_style_tags.py (47 英文转写逐段风格/条件标签)
Phase2: job_team_filter.py (全语料 HOU/DAL 纯度)
Phase3: annot_worker.py --side local (OSS 五件套队列: frames.zip→Teacher JSON→results)
收敛判定: 连续两轮各 phase 计数无增长 → 完成。
"""
import sys, subprocess, time, json, pathlib, os
sys.path.insert(0, r"D:/Desktop/NBA AWS/knowledge_base/scripts")
PY = r"C:/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe"
KB = r"D:/Desktop/NBA AWS/knowledge_base"
SCRIPTS = r"D:/Desktop/NBA AWS/skills/glm-kb-annotate/scripts"
ENV = dict(os.environ, PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs", PYTHONIOENCODING="utf-8")

def run(cmd, timeout=7200):
    return subprocess.run([PY] + cmd, capture_output=True, text=True, timeout=timeout, env=ENV, cwd=SCRIPTS)

def count_styles():
    d = pathlib.Path(KB) / "processed" / "style_tags"
    return sum(1 for f in d.glob("*.jsonl") for _ in f.open(encoding="utf-8")) if d.exists() else 0

def count_filter():
    f = pathlib.Path(KB) / "processed" / "team_filter" / "index.jsonl"
    return sum(1 for _ in f.open(encoding="utf-8")) if f.exists() else 0

def count_oss_results():
    sys.path.insert(0, str(pathlib.Path(SCRIPTS)))
    try:
        from oss_upload import get_bucket
        import oss2
        b = get_bucket()
        return sum(1 for o in oss2.ObjectIterator(b, prefix="kb/annotate/results/")
                   if o.key.endswith(".json") and not o.key.endswith(("_complete.json", "_error.json")))
    except Exception:
        return -1

def n_transcripts():
    return len(list((pathlib.Path(KB) / "processed" / "yt_commentary").glob("*.md")))

def n_corpus_docs():
    return sum(1 for _ in (pathlib.Path(KB) / "processed").rglob("*.md"))

log_f = pathlib.Path(KB) / "logs" / "annotate_driver.log"
def log(*a):
    line = f"[{time.strftime('%m-%d %H:%M:%S')}]" + " ".join(str(x) for x in a)
    print(line, flush=True)
    with log_f.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def main():
    rounds = 0
    stable = 0
    prev = (0, 0, 0)
    while rounds < 40:
        rounds += 1
        s0, f0, o0 = count_styles(), count_filter(), count_oss_results()
        nt, nd = n_transcripts(), n_corpus_docs()
        log(f"=== round {rounds} === styles={s0} filter={f0} oss_results={o0} transcripts={nt} corpus_docs={nd}")
        # Phase1: 风格标签(每次处理3个转写, 循环覆盖全部)
        try:
            r = run(["job_style_tags.py", "yt_commentary"], timeout=7200)
            log(f"phase1 exit={r.returncode} {r.stdout[-120:]} {r.stderr[-120:]}")
        except Exception as e:
            log(f"phase1 FAIL {repr(e)[:80]}")
        # Phase2: 队过滤(每轮200篇)
        try:
            r = run(["job_team_filter.py", "gameday_1010,espn_tactics,hou_dal,hou_dal_enwiki,seed,bili_search_harvest,sina_news,zhibo8,teams_profile,wikipedia_zh", "200"], timeout=7200)
            log(f"phase2 exit={r.returncode} {r.stdout[-120:]} {r.stderr[-120:]}")
        except Exception as e:
            log(f"phase2 FAIL {repr(e)[:80]}")
        # Phase3: OSS 五件套队列
        try:
            r = run(["annot_worker.py", "--side", "local", "--limit", "999"], timeout=10800)
            log(f"phase3 exit={r.returncode} {r.stdout[-120:]} {r.stderr[-120:]}")
        except Exception as e:
            log(f"phase3 FAIL {repr(e)[:80]}")
        s1, f1, o1 = count_styles(), count_filter(), count_oss_results()
        log(f"=== round {rounds} end === styles={s1}(+{s1-s0}) filter={f1}(+{f1-f0}) oss={o1}(+{o1-o0})")
        if (s1, f1, o1) == (s0, f0, o0) == prev:
            stable += 1
            if stable >= 2:
                log(f"[CONVERGED] 三线连续无增长, 标注完成。styles={s1} filter={f1} oss={o1}")
                break
        else:
            stable = 0
        prev = (s1, f1, o1)
        time.sleep(60)
    log("[DRIVER EXIT]")

if __name__ == "__main__":
    main()
