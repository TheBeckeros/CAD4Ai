import os,time,glob,shutil,sqlite3
T=time.perf_counter
txt=sorted(glob.glob('t.cad4ai/shapes/*.brep'))[:400]
binf=['binf/'+os.path.basename(p)[:-5]+'.bin' for p in txt]
A=[open(p,'rb').read() for p in txt]; B=[open(p,'rb').read() for p in binf]
for r in range(2):
    for name,data,ext in(('text .brep',A,'.brep'),('binary .bin',B,'.bin'),('binary .brep',B,'.brep')):
        d=f'fr_{r}_{ext[1:]}_{name[0]}'; os.makedirs(d)
        # unique content so that no scan result is remembered
        x=[b+b'\n#%d %d'%(r,time.time_ns()) for b in data]
        t=T()
        for i,b in enumerate(x): open(f'{d}/{i}{ext}','wb').write(b)
        w=T()-t; t=T()
        for i in range(len(x)): open(f'{d}/{i}{ext}','rb').read()
        a=T()-t; t=T()
        for i in range(len(x)): open(f'{d}/{i}{ext}','rb').read()
        print(f'{name:13} 400 files: write {w:.2f}  first read {a:.2f}  second read {T()-t:.2f}',flush=True)
    p=f'fr_{r}.db'; c=sqlite3.connect(p); c.execute('create table s(k integer primary key,d blob)')
    t=T(); c.executemany('insert into s values(?,?)',enumerate(b+b'%d'%time.time_ns() for b in B)); c.commit(); w=T()-t; c.close()
    c=sqlite3.connect(p); t=T(); c.execute('select k,d from s').fetchall(); print(f'sqlite        400 rows:  write {w:.2f}  first read {T()-t:.3f}',flush=True)
