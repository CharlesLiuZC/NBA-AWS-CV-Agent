# -*- coding: utf-8 -*-
"""全局对话记录扫描器(只读): 会话清单+增量识别+各会话最新指令摘要
输出: 本会话目录 scan_global_report.md(不写他会话目录)"""
import sqlite3, json, datetime, re

DB = r'file:C:/Users/Charles/.zcode/cli/db/db.sqlite?mode=ro'
OUT = r'D:/Desktop/NBA AWS/conversations/conv-20261004-0435-hermes-supervisor/scan_global_report.md'
CUTOFF = datetime.datetime(2026, 10, 4, 4, 20).timestamp() * 1000  # 上次审计时点

con = sqlite3.connect(DB, uri=True)
cur = con.cursor()

def ts(v):
    return datetime.datetime.fromtimestamp(v/1000).strftime('%m-%d %H:%M') if v else '-'

cur.execute("select id,title,time_created,time_updated,task_type,parent_id from session "
            "where directory like '%NBA%' order by time_updated desc")
sessions = cur.fetchall()

lines = [f'# 全局对话扫描 · {datetime.datetime.now().strftime("%m-%d %H:%M")}',
         f'共 {len(sessions)} 会话; 上次审计基线 04:20 后有活动: 标★', '']

now_map = []
for sid, title, t0, t1, ttype, parent in sessions:
    cur.execute('select count(*) from message where session_id=?', (sid,))
    n = cur.fetchone()[0]
    cur.execute('select data from message where session_id=? and json_extract(data,"$.role")="user" '
                'order by sequence desc limit 1', (sid,))
    last_user = ''
    row = cur.fetchone()
    if row:
        try:
            m = json.loads(row[0])
            cur.execute('select data from part where message_id=? order by sequence', (m.get('id', 0),))
            for pr in cur.fetchall():
                if pr[0]:
                    p = json.loads(pr[0])
                    if p.get('type') == 'text' and p.get('text', '').strip():
                        last_user = re.sub(r'\s+', ' ', p['text'])[:120]
                        break
        except Exception:
            pass
    now_map.append((t1, sid, title, t0, n, ttype, parent, last_user))

for t1, sid, title, t0, n, ttype, parent, last_user in now_map:
    star = '★' if (t1 or 0) > CUTOFF else ' '
    typ = {'subagent': '子', 'interactive': '主'}.get(ttype, (ttype or '?')[:4])
    lines.append(f'{star} [{ts(t1)}] {typ} {title[:44]}')
    lines.append(f'      {sid[:18]} 创建{ts(t0)} 消息{n} 父={(parent or "-")[:12]}')
    if last_user:
        lines.append(f'      末条指令: {last_user}')
    lines.append('')

with open(OUT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'OK -> {OUT}')
print(f'总数 {len(sessions)}; 基线后活跃 {sum(1 for x in now_map if x[0] and x[0] > CUTOFF)}')
