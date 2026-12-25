import time,os,io,json,sqlite3,sys,statistics as st
T=time.perf_counter
def main():
    t=T(); import cadquery; print('import cadquery %.2f'%(T()-t),flush=True)
    from OCP.BRep import BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.BinTools import BinTools, BinTools_FormatVersion as FV
    from OCP.TopoDS import TopoDS_Shape
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    d='t.cad4ai'
    t=T(); m=json.load(open(d+'/manifest.json',encoding='utf8')); print('manifest parse %.3f'%(T()-t))
    hs=list(dict.fromkeys(i['shape'] for i in m['instances'])); print('instances',len(m['instances']),'unique',len(hs))
    def rt(b):
        s=TopoDS_Shape(); BRepTools.Read_s(s,io.BytesIO(b),BRep_Builder()); return s
    def rb(b):
        s=TopoDS_Shape(); BinTools.Read_s(s,io.BytesIO(b)); return s
    t=T(); txt={h:open(f'{d}/shapes/{h}.brep','rb').read() for h in hs}; print('read brep files (OS cache state unknown) %.3f MB %.1f'%(T()-t,sum(map(len,txt.values()))/1e6),flush=True)
    t=T(); sh={h:rt(b) for h,b in txt.items()}; print('parse text %.2f'%(T()-t),flush=True)
    def wb(s):
        b=io.BytesIO(); BinTools.Write_s(s,b); return b.getvalue()
    try: t=T(); bn={h:wb(s) for h,s in sh.items()}; print('serialise binary %.2f MB %.1f'%(T()-t,sum(map(len,bn.values()))/1e6),flush=True)
    except Exception as e: print('BIN FAIL',repr(e)[:600]); return
    os.makedirs('binf',exist_ok=True)
    t=T()
    for h,b in bn.items(): open(f'binf/{h}.bin','wb').write(b)
    print('write binary files %.2f'%(T()-t))
    t=T(); 
    with open('one.pack','wb') as f:
        for b in bn.values(): f.write(b)
    print('write one pack %.3f'%(T()-t))
    if os.path.exists('one.db'): os.remove('one.db')
    t=T(); c=sqlite3.connect('one.db'); c.execute('create table s(h text primary key,d blob)'); c.executemany('insert into s values(?,?)',bn.items()); c.commit(); print('write sqlite %.3f'%(T()-t))
    t=T(); c.execute('insert or replace into s values(?,?)',('new',bn[hs[0]])); c.commit(); print('sqlite one shape %.4f'%(T()-t))
    t=T(); open('binf/new.bin','wb').write(bn[hs[0]]); print('file one shape %.4f'%(T()-t),flush=True)
    R={}
    for _ in range(3):
        t=T(); [rt(open(f'{d}/shapes/{h}.brep','rb').read()) for h in hs]; R.setdefault('LOAD text files (today)',[]).append(T()-t)
        t=T(); [rb(open(f'binf/{h}.bin','rb').read()) for h in hs]; R.setdefault('LOAD binary files',[]).append(T()-t)
        t=T(); [rb(b) for _,b in c.execute('select h,d from s')]; R.setdefault('LOAD binary sqlite',[]).append(T()-t)
        t=T(); [open(f'{d}/shapes/{h}.brep','rb').read() for h in hs]; R.setdefault('only IO files',[]).append(T()-t)
        t=T(); open('one.pack','rb').read(); R.setdefault('only IO pack',[]).append(T()-t)
        t=T(); [rt(txt[h]) for h in hs[:10]]; R.setdefault('10 shapes text',[]).append(T()-t)
    for k,v in R.items(): print('%-26s %.3f  '%(k,st.median(v)),[round(x,3) for x in v])
    # fidelity
    def vol(s):
        g=GProp_GProps(); BRepGProp.VolumeProperties_s(s,g); return g.Mass()
    w=max(abs(vol(sh[h])-vol(rb(bn[h])))/max(abs(vol(sh[h])),1e-9) for h in hs[:300]); print('max rel volume diff 300 shapes',w)
if __name__=='__main__': main()
