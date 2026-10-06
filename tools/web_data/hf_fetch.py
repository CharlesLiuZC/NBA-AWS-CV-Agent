import sys, os, requests, concurrent.futures as cf
M='https://hf-mirror.com'
def tree(repo, path=''):
    r=requests.get(f'{M}/api/datasets/{repo}/tree/main/{path}',timeout=30)
    r.raise_for_status(); out=[]
    for e in r.json():
        if e['type']=='file': out.append(e['path'])
        else: out += tree(repo, e['path'])
    return out
def fetch(repo, dest, paths, workers=8):
    os.makedirs(dest,exist_ok=True)
    def one(p):
        fp=os.path.join(dest,p); os.makedirs(os.path.dirname(fp),exist_ok=True)
        if os.path.exists(fp) and os.path.getsize(fp)>0: return True
        url=f'{M}/datasets/{repo}/resolve/main/{p}'
        for _ in range(3):
            try:
                c=requests.get(url,timeout=120)
                if c.status_code==200: open(fp,'wb').write(c.content); return True
            except Exception: pass
        return False
    ok=0
    with cf.ThreadPoolExecutor(workers) as ex:
        for r in ex.map(one, paths): ok+=bool(r)
    print(f'{repo}: {ok}/{len(paths)}')
if __name__=='__main__':
    repo,dest=sys.argv[1],sys.argv[2]
    pats=sys.argv[3].split(',') if len(sys.argv)>3 else None
    fs=tree(repo,'')
    if pats: fs=[f for f in fs if any(f.endswith(p) or p in f for p in pats)]
    print('files:',len(fs))
    fetch(repo,dest,fs)
