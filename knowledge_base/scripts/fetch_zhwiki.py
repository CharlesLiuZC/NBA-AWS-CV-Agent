# -*- coding: utf-8 -*-
"""中文维基百科 basketball 语料：hf-mirror 全量 parquet -> 标题/主题过滤 -> processed/wikipedia_zh/*.md
数据集 wikimedia/wikipedia 20231101.zh（CC BY-SA 4.0）。分片可断点续传。
"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import RAW, PROC, log, http_get, save_md
import pyarrow.parquet as pq

SHARD_DIR = RAW / "wikipedia_zh"
OUT_DIR = "wikipedia_zh"
MIRROR = "https://hf-mirror.com/datasets/wikimedia/wikipedia/resolve/main/20231101.zh"
N_SHARDS = 6
CAP = 5000

# 标题包含即命中（宽口径）
TITLE_KW = ["篮球", "籃球", "NBA", "CBA", "FIBA", "WNBA"]
# 精确标题（简/繁/英混排，均为 zh wiki 实际条目名或其变体）
CURATED = """ 控球后卫 得分后卫 小前锋 大前锋 中锋 摇摆人 锋卫摇摆人 双能卫 控球前锋 第六人
控球後衛 得分後衛 小前鋒 大前鋒 中鋒 搖擺人 鋒衛搖擺人 第六人
三角进攻 三角戰術 挡拆 擋拆 掩护 掩護 无球掩护 手递手 空切 背身单打 三威胁
普林斯顿进攻 跑轰 小球战术 区域联防 盯人防守 人盯人防守 紧逼防守 全场紧逼
包夹 轮转防守 无限换防 换防 协防 补防 快攻 二次进攻 阵地进攻 高位 低位 双塔
一星四射 砍鲨战术 犯规战术 西班牙挡拆 普林斯顿体系 七秒进攻 Pick and roll
Triangle offense Zone defense Man-to-man defense Fast break Small ball
Princeton offense Hack-a-Shaq Jump shot Slam dunk Layup Three-point field goal
三分线 三分球 罚球 跳球 篮板球 助攻 抢断 盖帽 失误 犯规 技术犯规 恶意犯规
進攻籃板 防守籃板 火鍋 阻攻 抄截 阻攻 干扰球 走步 二次运球 加时赛 绝杀 压哨球
NBA选秀 NBA全明星赛 NBA总决赛 NBA季后赛 自由球员 工资帽 顶薪 中产特例 伯德条款
拉里·伯德条款 伤病名单 十日合同 双向合同 中国男子篮球职业联赛 国际篮联
篮球规则 篮球场地 篮球运动 篮球位置 战术犯规 防守三秒 三秒违例 进攻三秒
篮球教练 篮球战术 篮球比赛 主场优势 得分王 助攻王 篮板王 抢断王 盖帽王
迈克尔·乔丹 迈克尔·喬丹 米高·佐敦 科比·布莱恩特 高比·拜仁 沙奎尔·奥尼尔
蒂姆·邓肯 蒂姆·鄧肯 魔术师约翰逊 魔術師詹森 拉里·伯德 比尔·拉塞尔
卡里姆·阿布杜勒-贾巴尔 贾巴尔 贾霸 哈基姆·奥拉朱旺 奧拉祖雲 德克·诺维茨基
德克·诺维茨基 诺维茨基 德维恩·韦德 韋德 阿伦·艾弗森 艾佛遜 特雷西·麦格雷迪
姚明 易建联 斯蒂芬·马布里 马布里 勒布朗·詹姆斯 勒邦·占士 斯蒂芬·库里
史提芬·居里 凯文·杜兰特 凯文·杜蘭特 扬尼斯·阿德托昆博 字母哥 安戴托昆波
尼古拉·约基奇 尼古拉·約基治 约基奇 约柯奇 卢卡·东契奇 盧卡·東契奇 东契奇
当锡 乔尔·恩比德 恩比德 杰森·塔图姆 泰坦 谢伊·吉尔杰斯-亚历山大
安东尼·爱德华兹 安东尼·戴维斯 詹姆斯·哈登 科怀·伦纳德 达米安·利拉德
德文·布克 多诺万·米切尔 杰伦·布伦森 特雷·杨 吉米·巴特勒 凯里·欧文
基利·艾榮 克莱·汤普森 德雷蒙德·格林 拉塞尔·威斯布鲁克 韋斯布魯克 克里斯·保罗
德玛尔·德罗赞 扎克·拉文 锡安·威廉森 切特·霍姆格伦 维克托·文班亚马
文班亚马 温班亞馬 斯科蒂·巴恩斯 弗朗茨·瓦格纳 小贾伦·杰克逊 阿尔佩伦·申京
申京 阿门·汤普森 凯德·坎宁安 保罗·班切罗 泰瑞斯·哈利伯顿 德阿隆·福克斯
布拉德利·比尔 鲁迪·戈贝尔 卡尔-安东尼·唐斯 德安德烈·艾顿 布拉德利·比尔
格雷格·波波维奇 波波维奇 史蒂夫·科尔 史蒂夫·柯爾 埃里克·斯波尔斯特拉
迈克·布登霍尔泽 泰伦·卢 里克·卡莱尔 唐·尼尔森 菲尔·杰克逊 菲爾·積遜
帕特·莱利 里德·奥尔巴赫 红头奥尔巴赫 查克·戴利 埃尔文·金特里 尼克·纳斯
尼克·納斯 迈克·马龙 邁克·馬龍 克里斯·芬奇 威尔·哈迪 伊姆·乌多卡
迈克尔·马龙 斯波尔斯特拉 沃格尔 弗兰克·沃格尔 昆汀·杰克逊
洛杉矶湖人 湖人 湖人队 波士顿凯尔特人 波士頓塞爾提克 凯尔特人 塞爾提克
金州勇士 勇士 休斯敦火箭 火箭 圣安东尼奥马刺 聖安東尼奧馬刺 马刺
迈阿密热火 邁阿密熱火 热火 熱火 密尔沃基雄鹿 密爾瓦基公鹿 雄鹿 公鹿
丹佛掘金 丹佛金塊 掘金 金塊 费城76人 費城76人 76人 纽约尼克斯 紐約尼克
尼克斯 尼克 布鲁克林篮网 布魯克林籃網 篮网 籃網 洛杉矶快船 洛杉矶快艇 快船 快艇
菲尼克斯太阳 鳳凰城太陽 太阳 太陽 达拉斯独行侠 達拉斯獨行俠 独行侠 小牛
孟菲斯灰熊 灰熊 新奥尔良鹈鹕 紐奧良鵜鶘 鹈鹕 鵜鶘 萨克拉门托国王 沙加緬度國王 国王
波特兰开拓者 波特蘭拓荒者 开拓者 拓荒者 明尼苏达森林狼 明尼蘇達灰狼 森林狼 灰狼
俄克拉荷马城雷霆 雷霆 犹他爵士 猶他爵士 爵士 奥兰多魔术 奧蘭多魔術 魔术 魔術
亚特兰大老鹰 亞特蘭大老鷹 老鹰 老鷹 夏洛特黄蜂 夏洛特黃蜂 黄蜂 黃蜂
芝加哥公牛 公牛 克利夫兰骑士 克里夫蘭騎士 骑士 騎士 底特律活塞 活塞
华盛顿奇才 華盛頓巫師 奇才 巫師 多伦多猛龙 多倫多暴龍 猛龙 暴龍
印第安纳步行者 印第安那溜馬 步行者 溜馬
张卫平 張衛平 苏群 蘇群 杨毅 楊毅 于嘉 孫正平 孙正平 柯凡 马健 馬健
徐济成 徐靜雨 徐静雨 王猛 王猛 (体育评论员) 殳海 李克 孟超 孙保生
体育解说员 解说员 运动解说 賽事解說 評述員
迈克·布林 邁克·布林 迈克·比恩 凯文·哈兰 凱文·哈倫 马夫·艾伯特 馬夫·艾伯特
胡比·布朗 杰夫·范甘迪 傑夫·雲根迪 马克·杰克逊 馬克·積遜 多克·里弗斯 道格·里弗斯
道格·里弗斯 拉里·伯德 NBA电视转播 NBA转播 中央电视台体育频道 中国中央电视台体育频道
腾讯体育 咪咕 纬来体育台 緯來體育台 ESPN 淘汰赛 主教练 總教練 总教练 助理教练
Steph Curry LeBron James Giannis Antetokounmpo Nikola Jokic Luka Doncic
Kevin Durant Joel Embiid Jayson Tatum Shai Gilgeous-Alexander
""".split()

def download_shards():
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    for i in range(N_SHARDS):
        f = SHARD_DIR / f"train-0000{i}-of-00006.parquet"
        if f.exists() and f.stat().st_size > 10_000_000:
            log(f"[skip] {f.name}")
            continue
        url = f"{MIRROR}/train-0000{i}-of-00006.parquet"
        log(f"[dl] {url}")
        r = http_get(url, timeout=1800, retries=3)
        if r is None:
            raise SystemExit(f"download failed: {url}")
        f.write_bytes(r.content)
        log(f"[ok] {f.name} {f.stat().st_size}")

def abstract_filter(title, text):
    t = title.strip()
    if any(k in t for k in TITLE_KW):
        return True
    if t in CURATED:
        return True
    head = text[:800]
    if t in CURATED or any(k in head for k in ["篮球", "籃球", "NBA", "CBA", "籃球運動"]):
        # 仅当标题也在精选表(已处理)或主题强相关时才走到这里
        return False
    return False

def main():
    download_shards()
    out = PROC / OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    kept = 0
    seen = set()
    for i in range(N_SHARDS):
        f = SHARD_DIR / f"train-0000{i}-of-00006.parquet"
        log(f"[scan] {f.name}")
        pf = pq.ParquetFile(str(f))
        for batch in pf.iter_batches(batch_size=20000, columns=["title", "text"]):
            titles = batch.column("title").to_pylist()
            texts = batch.column("text").to_pylist()
            for title, text in zip(titles, texts):
                t = (title or "").strip()
                if not t or t in seen or "消歧義" in t or "消歧义" in t:
                    continue
                hit_kw = any(k in t for k in TITLE_KW)
                hit_cur = t in CURATED
                if not (hit_kw or hit_cur):
                    continue
                text = text or ""
                if not hit_cur:
                    head = text[:800]
                    if not any(k in head for k in ["篮球", "籃球", "NBA", "CBA", "FIBA", "WNBA"]):
                        continue
                if len(text) < 300:
                    continue
                seen.add(t)
                url = "https://zh.wikipedia.org/wiki/" + t.replace(" ", "_")
                save_md(OUT_DIR, t,
                        {"domain": "B_team_player" if any(k in t for k in TITLE_KW) and False else "wiki_zh",
                         "source": "zh.wikipedia (wikimedia/wikipedia 20231101.zh)",
                         "url": url, "license": "CC BY-SA 4.0", "title": t},
                        text)
                kept += 1
                if kept >= CAP:
                    log(f"[cap] reached {CAP}")
                    return
        log(f"[progress] kept={kept}")
    log(f"[DONE] wikipedia_zh docs={kept}")

if __name__ == "__main__":
    main()
