# -*- coding: utf-8 -*-
"""打包项目成果为 zip（文档+脚本+轻量数据产物，排除大体积视频/权重）"""
import zipfile, os, glob, shutil

BASE = r'D:\Desktop\NBA AWS'
OUT = BASE + r'\NBA-AWS项目总包-20260930.zip'
P = BASE + r'\_pack'
CATS = ['01-作战文档', '02-会议纪要', '03-脚本', '04-数据产物']

def clean():
    if os.path.isdir(P):
        shutil.rmtree(P)
    for d in CATS:
        os.makedirs(os.path.join(P, d), exist_ok=True)

def cp(src_rel, cat, name=None):
    src = os.path.join(BASE, src_rel)
    if os.path.exists(src):
        dst = os.path.join(P, cat, name or os.path.basename(src))
        shutil.copy(src, dst)
        return True
    print('MISS:', src_rel)
    return False

def main():
    clean()
    docs = ['深度赛场黑客松-赛事分析与技术实现路径报告.md', '夺冠作战手册.md', '技术路线全景与决策文档.md',
            '风险-技术解法全景映射.md', 'annotation_spec.md', '赛事技术需求总目录.md',
            '人体骨骼与球路预判-全渠道技术检索.md']
    for f in docs:
        cp(f, '01-作战文档')
    for f in glob.glob(os.path.join(BASE, 'minutes', 'zip*', '*.md')):
        shutil.copy(f, os.path.join(P, '02-会议纪要', os.path.basename(f)))
    scripts = [r'_annot\batch_annotate.py', r'_annot\build_yolo_dataset.py', r'_annot\train_finetune.py',
               r'_annot\feature_pipeline.py', r'_annot\run_track.py',
               r'_annot\spatial\spatial_pipeline.py', r'_annot\spatial\court_kpt.pt',
               r'_crawl\game_collection_crawler.py', r'_crawl\videos_center_crawler.py',
               r'_crawl\marionette_client.py', r'_crawl\bili_download.py', r'_crawl\bili_pass2.py',
               r'_crawl\run_wasm2.cjs', r'_crawl\official_crawler.py',
               r'_crawl\games_2526_hou_dal.json']
    for s in scripts:
        cp(s, '03-脚本')
    light = [(r'videos\manifest_bilibili.json', None),
             (r'videos\official_nba_cn\manifest_official.json', None),
             (r'_annot\dataset\report.json', None),
             (r'_annot\batch_state.json', 'batch_state.json'),
             (r'_annot\work\identity.json', None),
             (r'_annot\dataset\pose\data.yaml', 'data_pose.yaml'),
             (r'_annot\runs\pose_finetune\results.csv', 'pose_v3_results.csv')]
    for src_rel, name in light:
        cp(src_rel, '04-数据产物', name)
    sj = os.path.join(BASE, r'_annot\spatial\spatial.jsonl')
    if os.path.exists(sj):
        lines = open(sj, encoding='utf-8').readlines()[:20]
        open(os.path.join(P, '04-数据产物', 'spatial_sample.jsonl'), 'w', encoding='utf-8').writelines(lines)
    fc = os.path.join(BASE, r'_annot\batch\features_all.csv')
    if os.path.exists(fc):
        lines = open(fc, encoding='utf-8').readlines()[:50]
        open(os.path.join(P, '04-数据产物', 'features_sample.csv'), 'w', encoding='utf-8').writelines(lines)
    readme = """# 本机资产路径速查
- 视频库: D:\\Desktop\\NBA AWS\\videos\\ (13 B站全场 + official_nba_cn\\37官方)
- 语料: _corpus\\ (10818帧 + 5条16k音轨)
- YOLO数据集: _annot\\dataset\\ (det+pose)
- 微调权重: _annot\\runs\\pose_finetune\\weights\\best.pt (mAP50 0.847)
- 空间层: _annot\\spatial\\ (spatial.jsonl + minimap)
- CUDA torch: D:\\Tools\\py_pkgs\\torch_cu128 (PYTHONPATH挂载)
- Firefox-Reverse: D:\\Tools\\firefox\\firefox.exe (profile frx-main, GLM-5.3-flashx已配)
- BilibiliApis: _crawl\\bilibili_apis\\
- 官方数据API: api.nba.cn/nba-web/api/web/inside/* (免签名)
- court_kpt模型: _annot\\spatial\\court_kpt.pt (48关键点)
"""
    open(os.path.join(P, '05-环境与路径速查.md'), 'w', encoding='utf-8').write(readme)
    if os.path.exists(OUT):
        os.remove(OUT)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(P):
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, P))
    print('ZIP:', OUT)
    print('size: %.2f MB' % (os.path.getsize(OUT) / 1048576))
    with zipfile.ZipFile(OUT) as z:
        print('files:', len(z.namelist()))

if __name__ == '__main__':
    main()
