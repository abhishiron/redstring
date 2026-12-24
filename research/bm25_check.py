"""Retrieval-only check: BM25 and hybrid (BM25 + vector) against Redstring's retrieval. No LLM calls.

527 dev tuning questions (tuning_ids; never the test split), the question plans saved in
results/phase4_decomp_docs_v1.json, and the same 2,000-token packing for every method.
BM25: k1 = 1.2, b = 0.75, fixed before the run; hybrid: reciprocal rank fusion, k = 60. Nothing was tuned.
HYBS (v0.5.0 design change 5): hybrid on the whole question + sources parse_sources finds in it, no plan (Searcher.ranking, no subs).
Run from the repo root: python -m research.bm25_check   -> results/bm25_check.json
"""
import json,re,sys,time,math,random
from collections import Counter,defaultdict
import numpy as np
from research.data import load_multihop_corpus,load_multihop_questions,load_split
from research.vector_index import VectorIndex
from research.entity_retrieval import packed,score,tuning_ids
from redstring import vector
from redstring.answer import TOKENIZERS
from redstring.ask import Searcher
from redstring.retrieval import merged_ranking
count=TOKENIZERS['o200k_base']
qs=load_multihop_questions();corpus=load_multihop_corpus()
u={d['url']:i for i,d in enumerate(corpus)}
ids=tuning_ids(qs);assert not set(ids)&set(load_split()['test']);print(len(ids),flush=True)
t=time.time();ix=VectorIndex(corpus);ch=ix.chunks;print(len(ch),'embedded',round(time.time()-t),flush=True)
for c in ch: c['date']=c['published_at']
S=Searcher(ch,ix.vecs)
rows={r['id']:r['docs-v1']['subs'] for r in json.load(open('results/phase4_decomp_docs_v1.json'))['rows']}
tok=lambda s:re.findall(r'[a-z0-9]+',s.lower())
docs=[Counter(tok(f"{c['source']} {c['title']} {c['text']}")) for c in ch]
L=np.array([sum(d.values()) for d in docs]);av=L.mean();post=defaultdict(list)
for i,d in enumerate(docs):
    for w,n in d.items(): post[w].append((i,n))
N=len(ch)
def bm(q):
    s=np.zeros(N)
    for w in set(tok(q)):
        p=post.get(w)
        if p:
            i=np.array([x[0] for x in p]);f=np.array([x[1] for x in p]);idf=math.log(1+(N-len(p)+.5)/(len(p)+.5))
            s[i]+=idf*f*2.2/(f+1.2*(.25+.75*L[i]/av))
    return [int(i) for i in np.argsort(-s)[:200]]
def rrf(*rs):
    s=defaultdict(float)
    for r in rs:
        for k,i in enumerate(r[:200]): s[i]+=1/(60+k)
    o=sorted(s,key=lambda i:-s[i]);return o
def strip(subs,src,dates): return [{**x,'sources':x['sources'] if src else [],'dates':x['dates'] if dates else []} for x in subs]
class HS(Searcher):
    def by_vec(self,text):
        v=super().by_vec(text);r=rrf(v,bm(text));s=set(r);return r+[i for i in v if i not in s]
H=HS(ch,ix.vecs)
res=defaultdict(dict)
def rk(q,s,subs): return merged_ranking(s,subs.by_vec(q),subs.rank_sub,ch)
for n,i in enumerate(ids):
    q=qs[i]['query'];sb=rows[i]
    v=S.by_vec(q);b=bm(q);h=rrf(v,b)
    V={'vector (your baseline)':v,'BM25':b,'hybrid BM25+vector':h,
       'plan + source/date (Redstring)':rk(q,sb,S),'plan, dates only (no source field)':rk(q,strip(sb,0,1),S),
       'plan, no metadata':rk(q,strip(sb,0,0),S),'plan + source/date + hybrid':rk(q,sb,H),
       'HYBS: hybrid + question sources, no plan':H.ranking(q,None,0,None),'plan, no metadata + hybrid':rk(q,strip(sb,0,0),H)}
    for k,r in V.items(): res[k][i]=score(qs[i],packed(r,ch,count)[0],ch,u)
    if n%100==0: print(n,round(time.time()-t),flush=True)
random.seed(0)
print(f"{'':42}{'facts':>7}{'all docs':>9}{'any fact':>9} | comp / inf / temp facts")
for k,r in res.items():
    m=lambda f,x=ids:100*np.mean([float(r[i][f]) for i in x])
    ty=[m('fact_recall',[i for i in ids if qs[i]['question_type']==t+'_query']) for t in('comparison','inference','temporal')]
    print(f"{k:42}{m('fact_recall'):7.1f}{m('all_docs'):9.1f}{m('hit'):9.1f} | "+' / '.join(f'{x:.1f}' for x in ty))
rng=np.random.default_rng(0);base='plan + source/date (Redstring)'
for k in res:
    d=np.array([res[k][i]['fact_recall']-res[base][i]['fact_recall'] for i in ids]);bs=[d[rng.integers(0,len(d),len(d))].mean() for _ in range(5000)]
    print(f"{k:42} vs Redstring {100*d.mean():+.1f} [{100*np.percentile(bs,2.5):+.1f}, {100*np.percentile(bs,97.5):+.1f}]")
json.dump({k:{str(i):x for i,x in r.items()} for k,r in res.items()},open('results/bm25_check.json','w',encoding='utf-8'))