# -*- coding: utf-8 -*-
"""NBA 官方规则书 -> processed/nba_rules/*.md
来源: official.nba.com/rulebook (14 条规则页) + 25-26 官方规则 PDF 全文(ak-static.cms.nba.com)
"""
import sys, time, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import RAW, log, http_get, save_md

PAGES = [
    ("rule-no-1-court-dimensions-equipment", "RULE NO. 1—Court Dimensions and Equipment"),
    ("rule-no-2-duties-of-the-officials", "RULE NO. 2—Duties of the Officials"),
    ("rule-no-3-players-substitutes-and-coaches", "RULE NO. 3—Players, Substitutes and Coaches"),
    ("rule-no-4-definitions", "RULE NO. 4—Definitions"),
    ("rule-no-5-scoring-and-timing", "RULE NO. 5—Scoring and Timing"),
    ("rule-no-6-putting-ball-in-play-live-dead-ball", "RULE NO. 6—Putting Ball in Play, Live/Dead Ball"),
    ("rule-no-7-24-second-clock", "RULE NO. 7—24-Second Clock"),
    ("rule-no-8-out-of-bounds-and-throw-in", "RULE NO. 8—Out of Bounds and Throw-In"),
    ("rule-no-9-free-throws-and-penalties", "RULE NO. 9—Free Throws and Penalties"),
    ("rule-no-10-violations-and-penalties", "RULE NO. 10—Violations and Penalties"),
    ("rule-no-11-basket-interference-goaltending", "RULE NO. 11—Basket Interference and Goaltending"),
    ("rule-no-12-fouls-and-penalties", "RULE NO. 12—Fouls and Penalties"),
    ("rule-no-13-instant-replay", "RULE NO. 13—Instant Replay"),
    ("rule-no-14-coachs-challenge", "RULE NO. 14—Coach's Challenge"),
]

def html_to_text(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    art = soup.find("article") or soup.find("main") or soup.body or soup
    text = art.get_text("\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def main():
    n = 0
    for slug, title in PAGES:
        url = f"https://official.nba.com/{slug}/"
        r = http_get(url, timeout=30)
        if r is None:
            log(f"[fail] {slug}")
            continue
        text = html_to_text(r.text)
        if len(text) < 300:
            log(f"[thin] {slug} {len(text)}")
            continue
        save_md("nba_rules", slug,
                {"domain": "rules", "source": "NBA Official Rulebook (official.nba.com)",
                 "url": url, "license": "官方规则文本(研究引用)", "title": title}, text)
        n += 1
        log(f"[ok] {slug} {len(text)}")
        time.sleep(0.8)

    # 25-26 官方规则 PDF 全文
    txt = RAW / "nba_rules" / "Official-2025-26-NBA-Playing-Rules.txt"
    if txt.exists():
        body = txt.read_text(encoding="utf-8", errors="replace")
        save_md("nba_rules", "nba_official_playing_rules_2025_26_fulltext",
                {"domain": "rules", "source": "Official 2025-26 NBA Playing Rules (官方PDF全文)",
                 "url": "https://ak-static.cms.nba.com/wp-content/uploads/sites/4/2025/10/Official-2025-26-NBA-Playing-Rules.pdf",
                 "license": "官方规则文本(研究引用)", "title": "NBA 2025-26 官方比赛规则(全文本)"}, body)
        n += 1
        log(f"[ok] pdf fulltext {len(body)}")
    log(f"[DONE] nba_rules docs={n}")

if __name__ == "__main__":
    main()
