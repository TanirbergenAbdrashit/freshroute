"""From the project root run .venv/Scripts/python.exe defense/measure.py."""
from pathlib import Path
import sys, json, platform, hashlib, random
from importlib.metadata import version
from dataclasses import asdict
from math import isclose
import pandas as pd

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
sys.path.insert(0, str(ROOT))
from dispatch.business import Settings
from dispatch.scenario import generate, network
from dispatch.loading import products, optimize

def archive():
    old = ROOT/'outputs'
    df = pd.read_csv(old/'experiments.csv')
    r = pd.read_csv(old/'searches.csv',keep_default_na=False)
    print(df.shape, df.groupby(['method','status']).size())
    scale = df[df.study=='Scale']
    print(scale[['case','seed','options','method','status','gap','profit','fulfillment','seconds','routing_s']].to_string(index=False))
    stats = scale.groupby(['case','method']).agg(profit=('profit','mean'),sd=('profit','std'),
            service=('fulfillment','mean'),time=('seconds','median'),routes=('routing_s','median'),
            pair=('total_pair_s','median'),gap=('gap','median'))
    print(stats.to_string())
    stats.to_csv(OUT/'prior_scale.csv')
    print(df[df.study=='Service target'].groupby(['case','method']).feasible.sum())
    print(df[df.study=='Policy'].groupby(['case','method'])[['profit','fulfillment','spoiled']].mean())
    assert r.reachable.all()
    for w,b in r.groupby('weight'):
        p = b.pivot(index=['size','seed','start','end'],columns='algorithm',values=w)
        assert all(isclose(a,b,abs_tol=1e-9) for a,b in p.values)
    r['us'] = r.seconds*1e6
    t = r.groupby(['size','weight','algorithm']).agg(n=('us','size'),nodes=('expanded','mean'),us=('us','mean'))
    print(t.to_string())
    t.to_csv(OUT/'prior_routes.csv')

def instances():
    for seed in [42,43,44]:
        for name,profile,idx,factor,dest in [
            ('A','Balanced',0,2,None),('B','Balanced',0,1,None),
            ('C','Limited inventory',0,2,None),('D','Balanced',2,2,None),
            ('E','High deterioration',0,1,'D1'),('F','Limited capacity',0,3,None)]:
            s = generate(seed,profile=profile)
            v = s['vehicles'][idx]
            yield name,seed,v,factor,dest,products(s,network(s),Settings(),v,dest)
        for n in [8,32,128,512]:
            s = generate(seed,counts=(1,1,n,1,1))
            v = s['vehicles'][0]
            yield 'N'+str(n),seed,v,2,None,products(s,network(s),Settings(),v)

def run():
    inputs, jobs, rows = [], [], []
    for case,seed,v,factor,dest,items in instances():
        w = v['capacity']
        vol = w*factor/1000
        info = dict(case=case,seed=seed,vehicle=v['id'],cooled=v['cooled'],kg_limit=w,
                    volume_limit=vol,store=dest,n=len(items))
        inputs.extend(dict(**info,**asdict(i)) for i in items)
        for obj,key in [('Weight','kg'),('Volume','volume'),('Contribution','contribution')]:
            args = items,w,vol,v['cooled'],obj
            optimize(*args)
            jobs.append((info,args,key))
    rng = random.Random(42)
    for trial in range(1,22):
        rng.shuffle(jobs)
        for info,args,key in jobs:
            lp,gr = optimize(*args)
            assert lp[key]+1e-7 >= gr[key]
            for method,res in [('LP',lp),('Greedy',gr)]:
                rows.append(dict(**info,trial=trial,objective=args[-1],method=method,
                            value=res[key],**{**res,'loads':json.dumps(res['loads'])}))
    df = pd.DataFrame(rows)
    df.to_csv(OUT/'runs.csv',index=False)
    pd.DataFrame(inputs).to_csv(OUT/'inputs.csv',index=False)
    idx = ['case','seed','objective','method']
    assert df.groupby(idx).value.nunique().max()==1
    t = df.groupby(idx).agg(value=('value','first'),ms=('ms','median'),kg=('kg','first'),
             volume=('volume','first'),contribution=('contribution','first'),loads=('loads','first'))
    t.to_csv(OUT/'summary.csv')
    main = df[~df.case.str.startswith('N')]
    pairs = main[main.trial==1].pivot(index=['case','seed','objective'],columns='method',values='value')
    pairs['gain']=pairs.LP-pairs.Greedy
    pairs['win']=pairs.gain>1e-7
    pairs.to_csv(OUT/'paired.csv')
    print(pairs.groupby(['case','objective']).mean().round(6).to_string())
    print(pairs.groupby('objective').agg({'Greedy':'mean','LP':'mean','win':'sum','gain':['mean','std']}))
    print(main.groupby(['objective','method']).ms.quantile([.25,.5,.75]).unstack().to_string())
    print(df[df.case.str.startswith('N')].groupby(['n','method']).ms.quantile([.25,.5,.75]).unstack().to_string())
    print(t.loc[('A',42)].to_string())
    print(inputs[:3])
    print(pd.DataFrame(inputs).query('n==3').groupby(['case','seed']).agg({'kg_limit':'first','volume_limit':'first','stock':'sum','saleable':'min'}))
    files = [*sorted((ROOT/'dispatch').glob('*.py')),ROOT/'app.py',ROOT/'outputs'/'experiments.csv',ROOT/'outputs'/'searches.csv',Path(__file__).resolve()]
    metadata = dict(platform=platform.platform(),cpu=platform.processor(),python=platform.python_version(),
        packages={k:version(k) for k in ['pulp','highspy','numpy','networkx','pandas','streamlit','pytest']},
        sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    (OUT/'environment.json').write_text(json.dumps(metadata,indent=2))

if __name__=='__main__':
    archive()
    run()
