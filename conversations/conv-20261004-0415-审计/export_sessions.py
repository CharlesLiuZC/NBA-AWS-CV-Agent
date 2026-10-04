# -*- coding: utf-8 -*-
"""导出 NBA AWS workspace 的全部会话轨迹为 markdown dumps（只读审计）。"""
import sqlite3, json, os, re, datetime

DB = r'file:C:/Users/Charles/.zcode/cli/db/db.sqlite?mode=ro'
OUT = r'D:/Desktop/NBA AWS/conversations/conv-20261004-0415-审计/dumps'
SELF = 'sess_84a09acf'  # 本审计会话自身，不导出

con = sqlite3.connect(DB, uri=True)
cur = con.cursor()

def ts(v):
    return datetime.datetime.fromtimestamp(v/1000).strftime('%Y-%m-%d %H:%M') if v else '-'

def slugify(s, n=24):
    s = re.sub(r'[\\/:*?"<>|\s]+', '-', (s or 'untitled')).strip('-')
    return s[:n] if s else 'untitled'

def arg_brief(inp):
    """从工具输入里挑最有信息量的参数做摘要。"""
    if not isinstance(inp, dict):
        return str(inp)[:100]
    for k in ('command', 'file_path', 'pattern', 'query', 'url', 'path', 'skill', 'description', 'prompt', 'subagent_type', 'name'):
        if k in inp and inp[k]:
            s = str(inp[k]).replace('\n', ' ')
            return f'{k}={s[:110]}'
    return json.dumps(inp, ensure_ascii=False)[:100]

cur.execute("select id, title, time_created, time_updated, task_type, parent_id from session where directory like '%NBA%' and id not like ? order by time_created", (SELF+'%',))
sessions = cur.fetchall()
stats = []
for idx, (sid, title, t0, t1, ttype, parent) in enumerate(sessions, 1):
    short = sid[:15]
    fname = f'{idx:02d}_{short}_{slugify(title)}.md'
    cur.execute('select id, data, sequence from message where session_id=? order by sequence', (sid,))
    msgs = cur.fetchall()
    lines = []
    lines.append(f'# DUMP {idx:02d} · {title}')
    lines.append('')
    lines.append(f'- session: {sid}')
    lines.append(f'- 类型: {ttype}  父会话: {parent}')
    lines.append(f'- 时间: {ts(t0)} -> {ts(t1)}  消息数: {len(msgs)}')
    n_tool = n_reason = 0
    for mid, mdata, seq in msgs:
        try:
            m = json.loads(mdata)
        except Exception:
            continue
        role = m.get('role')
        cur.execute('select data from part where message_id=? order by sequence', (mid,))
        parts = [json.loads(r[0]) for r in cur.fetchall() if r[0]]
        texts, tools = [], []
        for p in parts:
            pt = p.get('type')
            if pt == 'text' and p.get('text', '').strip():
                texts.append(p['text'])
            elif pt == 'tool':
                n_tool += 1
                st = p.get('state') or {}
                out = st.get('output') or ''
                olen = len(out) if isinstance(out, str) else 0
                tools.append(f"  - ⚙ {p.get('tool')}({arg_brief(st.get('input'))}) [{st.get('status')}, out {olen} chars]")
            elif pt == 'reasoning':
                n_reason += 1
        body = '\n\n'.join(texts).strip()
        if role == 'user':
            if body or tools:
                lines.append(f'\n===== [USER @ {ts(m.get("time", {}).get("created"))}] =====\n')
                lines.append(body if body else '(非文本输入: ' + ', '.join(p.get("type","") for p in parts) + ')')
        elif role == 'assistant':
            if body or tools:
                lines.append(f'\n--- [ASSISTANT] ---\n')
                if body:
                    lines.append(body)
                if tools:
                    lines.append('\n**tools:**\n' + '\n'.join(tools))
    hdr = lines[:6]
    lines.append(f'\n\n---\n*统计: 工具调用 {n_tool} 次, reasoning 块 {n_reason} 个*')
    path = os.path.join(OUT, fname)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    size = os.path.getsize(path)
    stats.append((fname, len(msgs), n_tool, size))

print(f'exported {len(stats)} sessions')
for s in stats:
    print(f'{s[0]:60s} msgs={s[1]:5d} tools={s[2]:5d} size={s[3]/1024:8.1f} KB')
