import sys, time, pickle, numpy as np, pandas as pd, scipy.sparse as sp, highspy
from collections import defaultdict
from prep import load, select, FAB2POL, P
from select_cobertura import select_cov

def lin(*terms):
    """soma de expressoes lineares: lin((dict_a,k1),(dict_b,k2)) = k1*a + k2*b (dict = {coluna: coef})"""
    c={}
    for e,k in terms:
        for j,v in e.items(): c[j]=c.get(j,0.0)+k*v
    return c

class M:
    def __init__(s): s.nv=0; s.lb=[];s.ub=[];s.c=[];s.it=[];s.rows=[];s.rlo=[];s.rhi=[];s.idx={}
    def var(s,key,lb=0,ub=np.inf,c=0,integer=False):
        s.idx[key]=s.nv; s.lb.append(lb);s.ub.append(ub);s.c.append(c);s.it.append(integer); s.nv+=1; return s.nv-1
    def row(s,coefs,lo=-np.inf,hi=np.inf):
        if not coefs: return
        s.rows.append(coefs); s.rlo.append(lo); s.rhi.append(hi)
    def solve(s,tl,gap,log=True,start=None):
        data=[];ri=[];ci=[]
        for i,r in enumerate(s.rows):
            for j,v in r.items(): ri.append(i);ci.append(j);data.append(v)
        A=sp.csc_matrix((data,(ri,ci)),shape=(len(s.rows),s.nv))
        h=highspy.Highs(); lp=highspy.HighsLp(); lp.num_col_=s.nv; lp.num_row_=len(s.rows)
        lp.col_cost_=np.array(s.c,float); lp.col_lower_=np.array(s.lb,float); lp.col_upper_=np.array(s.ub,float)
        lp.row_lower_=np.array(s.rlo,float); lp.row_upper_=np.array(s.rhi,float)
        lp.a_matrix_.format_=highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_=A.indptr; lp.a_matrix_.index_=A.indices; lp.a_matrix_.value_=A.data
        lp.integrality_=[highspy.HighsVarType.kInteger if i else highspy.HighsVarType.kContinuous for i in s.it]
        lp.sense_=highspy.ObjSense.kMaximize
        h.passModel(lp); h.setOptionValue('time_limit',float(tl)); h.setOptionValue('mip_rel_gap',gap)
        h.setOptionValue('output_flag',log); h.setOptionValue('threads',2)
        import re,os; sd=re.findall(r'\d+',os.environ.get('SEED_TAG',''));
        h.setOptionValue('random_seed',int(sd[-1])*97 if sd else 0)
        if start is not None:
            sl=highspy.HighsSolution(); sl.col_value=list(start); h.setSolution(sl)
        h.run(); sol=np.array(h.getSolution().col_value)
        info=h.getInfo(); return sol,h.modelStatusToString(h.getModelStatus()),info.objective_function_value,info.mip_gap

def build(K=5,alpha=0.5,gamma=0.0,rb_rate=0.03,rb_max=3,T=15,lam_e=1.0,idle_pen=0.01,cover_days=15,fleet=5,desconto=True,cobertura=True,ciclo=False,ciclo_meses=2,ciclo_pen=1500.0,ciclo_atender=0,ciclo_repor=3,ciclo_ant_pen=1500.0):
    L,rot=load()
    # cobertura=True: cada armador recebe rotas que cobrem todos os PODs que ele alcanca (select_cobertura.py); False: so por score (prep.select)
    R=(select_cov(rot,K,alpha,gamma,P('inl'),P('dem'),P('lp')) if cobertura else select(rot,K,alpha,gamma)).reset_index(drop=True)
    cli=P('cli'); dem=P('dem'); inl=P('inl'); est=P('est'); cap=P('cap'); lp_=P('lp')
    pods=sorted(set(R.D.explode())); podset=set(pods)
    line2f=dict(zip(lp_.LINHA_PRODUTO,lp_.COD_LOCAL))
    dem=dem[dem.INSTANTE<=T].copy(); dem['p']=list(zip(dem.FAMILIA_PRODUTO,dem.LINHA_PRODUTO))
    PR=sorted(set(dem.p)); 
    inl_d={}
    for c,l,v in inl.itertuples(index=False):
        if l in podset: inl_d.setdefault(c,{})[l]=v
    dem['cid']=dem.COD_CLIENTE
    dem['ORIG']=True
    aug=[]
    for (c_,p_),g_ in dem.groupby(['cid','p']):
        have={int(t_):(pr_,dm_) for t_,pr_,dm_ in zip(g_.INSTANTE,g_.PRECO_VENDA,g_.DEMANDA)}
        last=None
        for t_ in range(min(have),T+1):
            if t_ in have: last=(t_,have[t_][0]); continue
            if last is not None and t_-last[0]<=rb_max:
                aug.append(dict(COD_CLIENTE=c_,FAMILIA_PRODUTO=p_[0],LINHA_PRODUTO=p_[1],INSTANTE=t_,PRECO_VENDA=last[1],DEMANDA=0.0,p=p_,cid=c_,ORIG=False))
    import pandas as _pd
    dem=_pd.concat([dem,_pd.DataFrame(aug)],ignore_index=True).sort_values(['cid','p','INSTANTE']).reset_index(drop=True)
    rowset={(r_.cid,r_.p,r_.INSTANTE):r_.PRECO_VENDA for r_ in dem.itertuples()}
    # useful products per POD
    useful=defaultdict(set)
    for r in dem.itertuples():
        for d in inl_d.get(r.cid,{}): useful[d].add(r.p)
    est=est.dropna(subset=['COD_LOCAL']); est['p']=list(zip(est.FAMILIA_PRODUTO,est.LINHA_PRODUTO))
    st0={(a,p):q for a,p,q in zip(est.COD_LOCAL,est.p,est.QTD_DISPONIVEL) if a in L.index and p in set(PR)}
    FABS=list(FAB2POL); POLS=['Santos','Portocel','Itaqui']
    fprod={f:[p for p in PR if line2f[p[1]]==f] for f in FABS}
    polprod={l:sorted(set(p for f in FABS if FAB2POL[f]==l for p in fprod[f])|set(p for (a,p) in st0 if a==l)) for l in POLS}
    m=M(); ts=range(1,T+1); capd={(a,b):v for a,b,v in zip(cap.COD_LOCAL,cap.INSTANTE,cap.VOLUME_PRODUCAO)}
    V=m.var
    # production side
    for f in FABS:
        for t in ts:
            V(('idle',f,t),c=-idle_pen)
            for p in fprod[f]:
                V(('prod',f,p,t)); V(('g',f,p,t)); V(('If',f,p,t))
    for l in POLS:
        for t in ts:
            for p in polprod[l]: V(('Il',l,p,t))
    # routes
    xs=defaultdict(list); 
    for ri,r in R.iterrows():
        for t in ts:
            if t+r.tau>T: continue
            V(('n',ri,t),ub=fleet,integer=True)
            for o in r.O:
                for d in r.D: V(('x',ri,t,o,d),c=-r.FRETE_POR_TON)
    # y
    pairs=defaultdict(set)   # (o,d)->{tau}
    for ri,r in R.iterrows():
        for o in r.O:
            for d in r.D: pairs[(o,d)].add(r.tau)
    ykeys=[]
    for (o,d),taus in pairs.items():
        for p in polprod[o]:
            if p not in useful[d]: continue
            for tau in taus:
                for t in ts:
                    if t+tau<=T: V(('y',o,d,p,t,tau)); ykeys.append((o,d,p,t,tau))
    # POD side
    pdp={d:sorted(useful[d]) for d in pods}
    for d in pods:
        for p in pdp[d]:
            for t in ts: V(('Id',d,p,t)); V(('e',d,p,t),c=-lam_e)
    if ciclo:
        # ESTOQUE INICIAL CICLICO (periodo 16 = periodo 1): o estoque inicial de cada POD/produto vira decisao I0, entre o estoque atual
        # (piso) e o que cobre 'ciclo_meses' meses de demanda dos clientes ligados ao POD (teto). O estoque final do mes T tem que repor I0;
        # 'fal' e o faltante dessa reposicao, com penalidade grande (ciclo_pen USD/ton) para nao ser usado a toa.
        capdp=defaultdict(float); capp=defaultdict(float)
        for r_ in dem[(dem.INSTANTE<=ciclo_meses)&(dem.DEMANDA>0)].itertuples():
            ds_=[d for d in inl_d.get(r_.cid,{}) if d in podset]
            if ds_: capp[r_.p]+=r_.DEMANDA
            for d in ds_: capdp[(d,r_.p)]+=r_.DEMANDA
        for d in pods:
            for p in pdp[d]:
                lo_=float(st0.get((d,p),0.0)); V(('I0',d,p),lb=lo_,ub=lo_+capdp[(d,p)]); V(('fal',d,p),c=-ciclo_pen)
                for t in range(1,(T-ciclo_repor if ciclo_repor>0 else 0)+1): V(('ant',d,p,t),c=-ciclo_ant_pen)      # aumento de estoque ANTES dos ultimos 'ciclo_repor' meses (penalizado)
    # sales
    srows=defaultdict(list)
    for r in dem.itertuples():
        ds=inl_d.get(r.cid,{})
        V(('u',r.cid,r.p,r.INSTANTE))
        for d,ci in ds.items():
            V(('s',r.cid,d,r.p,r.INSTANTE),c=r.PRECO_VENDA-ci)
    for (c_,p_,t_),pr_ in rowset.items():
        if t_<T and (c_,p_,t_+1) in rowset: V(('b',c_,p_,t_),c=-rb_rate*pr_)
    ix=m.idx
    # --- constraints
    for f in FABS:
        pol=FAB2POL[f]
        for t in ts:
            m.row({**{ix[('prod',f,p,t)]:1 for p in fprod[f]},ix[('idle',f,t)]:1},capd[(f,t)],capd[(f,t)])
            m.row({ix[('g',f,p,t)]:1 for p in fprod[f]},hi=L.MAX_CARREGAMENTO[f])
            m.row({ix[('If',f,p,t)]:1 for p in fprod[f]},hi=L.MAX_ESTOQUE[f])
            for p in fprod[f]:
                c={ix[('If',f,p,t)]:1,ix[('prod',f,p,t)]:-1,ix[('g',f,p,t)]:1}
                i0=st0.get((f,p),0)
                if t>1: c[ix[('If',f,p,t-1)]]=-1; m.row(c,0,0)
                else: m.row(c,i0,i0)
    ybyo=defaultdict(list); ybyd=defaultdict(list)
    for k in ykeys: ybyo[(k[0],k[2],k[3])].append(k); ybyd[(k[1],k[2],k[3]+k[4])].append(k)
    for l in POLS:
        for t in ts:
            m.row({ix[('Il',l,p,t)]:1 for p in polprod[l]},hi=L.MAX_ESTOQUE[l])
            c={}
            for p in polprod[l]:
                for k in ybyo[(l,p,t)]: c[ix[('y',)+k]]=1
            m.row(c,hi=L.MAX_CARREGAMENTO[l])
            for p in polprod[l]:
                c={ix[('Il',l,p,t)]:1}
                for f in FABS:
                    if FAB2POL[f]==l and p in fprod[f]: c[ix[('g',f,p,t)]]=-1
                for k in ybyo[(l,p,t)]: c[ix[('y',)+k]]=1
                i0=st0.get((l,p),0)
                if t>1: c[ix[('Il',l,p,t-1)]]=-1; m.row(c,0,0)
                else: m.row(c,i0,i0)
    sbyd=defaultdict(list)
    for r in dem.itertuples():
        for d in inl_d.get(r.cid,{}): sbyd[(d,r.p,r.INSTANTE)].append(ix[('s',r.cid,d,r.p,r.INSTANTE)])
    for d in pods:
        for t in ts:
            m.row({ix[('Id',d,p,t)]:1 for p in pdp[d]},hi=L.MAX_ESTOQUE[d])
            c={}
            for p in pdp[d]:
                for k in ybyd[(d,p,t)]: c[ix[('y',)+k]]=1
            m.row(c,hi=L.MAX_DESCARREGAMENTO[d])
            for p in pdp[d]:
                c={ix[('Id',d,p,t)]:1}
                for j in sbyd[(d,p,t)]: c[j]=1
                for k in ybyd[(d,p,t)]: c[ix[('y',)+k]]=-1
                i0=st0.get((d,p),0)
                if t>1: c[ix[('Id',d,p,t-1)]]=-1; m.row(c,0,0)
                elif ciclo: c[ix[('I0',d,p)]]=-1; m.row(c,0,0)      # estoque inicial = variavel I0
                else: m.row(c,i0,i0)
                # cobertura de estoque (cover_days de demanda do mes)
                c2={ix[('Id',d,p,t)]:1,ix[('e',d,p,t)]:1}
                for j in sbyd[(d,p,t)]: c2[j]=-cover_days/30
                m.row(c2,lo=0)
    # demand balance
    for r in dem.itertuples():
        c={ix[('u',r.cid,r.p,r.INSTANTE)]:1}
        for d in inl_d.get(r.cid,{}): c[ix[('s',r.cid,d,r.p,r.INSTANTE)]]=1
        kb=('b',r.cid,r.p,r.INSTANTE); kp=('b',r.cid,r.p,r.INSTANTE-1)
        if kb in ix: c[ix[kb]]=1
        if kp in ix: c[ix[kp]]=-1
        m.row(c,r.DEMANDA,r.DEMANDA)
    # y <-> x link
    ysum=defaultdict(dict)
    for k in ykeys:
        o,d,p,t,tau=k; ysum[(o,d,t,tau)][ix[('y',)+k]]=1
    for (o,d),taus in pairs.items():
        for tau in taus:
            for t in ts:
                if t+tau>T: continue
                c=dict(ysum.get((o,d,t,tau),{}))
                for ri,r in R.iterrows():
                    if r.tau==tau and o in r.O and d in r.D: c[ix[('x',ri,t,o,d)]]=-1
                # y sum = x sum
                m.row(c,0,0)
    # route volume & draft
    for ri,r in R.iterrows():
        for t in ts:
            if t+r.tau>T: continue
            nn=ix[('n',ri,t)]; tot={ix[('x',ri,t,o,d)]:1 for o in r.O for d in r.D}
            m.row({**tot,nn:-r.MIN_INTAKE},lo=0); m.row({**tot,nn:-r.MAX_EFF},hi=0)
            cum={}
            for k,o in enumerate(r.O[:-1]):
                for d in r.D: cum[ix[('x',ri,t,o,d)]]=1
                if L.CALADO_DWT[o]<r.MAX_EFF: m.row({**cum,nn:-L.CALADO_DWT[o]},hi=0)
            for k in range(1,len(r.D)):
                rem={ix[('x',ri,t,o,dd)]:1 for o in r.O for dd in r.D[k:]}
                if L.CALADO_DWT[r.D[k]]<r.MAX_EFF: m.row({**rem,nn:-L.CALADO_DWT[r.D[k]]},hi=0)
            # ---- desconto escalonado de frete (enunciado 2.4.2), por navio, sobre MAX_INTAKE:
            #   0-50% da capacidade: frete cheio | 50-75%: -10% | 75-100%: -25%   (so se MIN_INTAKE < MAX_INTAKE)
            # A2 = ton transportadas na faixa 50-75% (somadas nos navios da rota/mes); A3 = ton na faixa 75-100%.
            # frete = FRETE*(tot - 0.10*A2 - 0.25*A3). m2/m3 = nº de navios que chegam a usar a faixa 2/3
            # (navio so entra numa faixa se completou a anterior). A distribuicao de carga entre navios e decisao do modelo.
            if desconto and r.MIN_INTAKE<r.MAX_INTAKE:
                Mx=r.MAX_INTAKE; f=r.FRETE_POR_TON; mi=r.MIN_INTAKE
                h2=min(.25*Mx,max(r.MAX_EFF-.5*Mx,0)); h3=min(.25*Mx,max(r.MAX_EFF-.75*Mx,0))   # largura utilizavel de cada faixa (calado)
                A2=V(('A2',ri,t),ub=h2*fleet,c=.10*f); A3=V(('A3',ri,t),ub=h3*fleet,c=.25*f)
                if mi>.5*Mx: m2e={nn:1.0}                       # todo navio ja passa dos 50% (MIN_INTAKE > 50% do max)
                else:
                    j2=V(('m2',ri,t),ub=fleet,integer=True); m2e={j2:1.0}; m.row({j2:1,nn:-1},hi=0)
                if h3<=1e-9: m3e={}                              # calado impede chegar aos 75%
                elif mi>.75*Mx: m3e={nn:1.0}                     # todo navio ja passa dos 75%
                else:
                    j3=V(('m3',ri,t),ub=fleet,integer=True); m3e={j3:1.0}; m.row(lin((m3e,1),(m2e,-1)),hi=0)
                m.row(lin(({A2:1},1),(m2e,-h2)),hi=0)                              # A2 <= h2*m2
                c2=max(0.0,min(mi-.5*Mx,.25*Mx))
                # navio na faixa 3 tem faixa 2 completa (.25*Mx); os demais precisam de pelo menos c2 na faixa 2 (carga minima)
                m.row(lin(({A2:1},1),(m3e,-(.25*Mx-c2)),({nn:1},-c2)),lo=0)
                if m3e: m.row(lin(({A3:1},1),(m3e,-h3)),hi=0)                      # A3 <= h3*m3
                c3=max(0.0,mi-.75*Mx)
                if c3>0: m.row({A3:1,nn:-c3},lo=0)
                m.row(lin((tot,1),({A2:1},-1),({A3:1},-1),(m2e,-.5*Mx)),lo=0)      # faixa 1 completa nos navios da faixa 2
                m.row(lin((tot,1),({A2:1},-1),({A3:1},-1),({nn:1},-min(.5*Mx,r.MAX_EFF))),hi=0)   # faixa 1 <= 50%*n
                if mi<.5*Mx: m.row(lin((tot,1),({A2:1},-1),({A3:1},-1),({nn:1},-mi)),lo=0)        # minimo por navio
    if ciclo and ciclo_atender>0:
        # MESES INICIAIS 100% ATENDIDOS: a demanda dos meses 1..ciclo_atender dos clientes alcancaveis tem que ser vendida no proprio mes
        # (sem demanda perdida u e sem rollback b). Como nesses meses quase nada chegou de navio, o estoque inicial I0 passa a ser
        # o necessario para isso (o solver escolhe o menor/mais barato que viabiliza), e depois tem que ser reposto ate o mes T.
        for r_ in dem.itertuples():
            if r_.INSTANTE<=ciclo_atender and inl_d.get(r_.cid):
                m.ub[ix[('u',r_.cid,r_.p,r_.INSTANTE)]]=0.0
                kb_=('b',r_.cid,r_.p,r_.INSTANTE)
                if kb_ in ix: m.ub[ix[kb_]]=0.0
    if ciclo:
        for d in pods:                                                                    # REPOSICAO SO NO FIM: antes dos ultimos 'ciclo_repor' meses o estoque nao pode subir (cada tonelada que sobe paga ciclo_ant_pen)
            for p in pdp[d]:
                for t in range(1,(T-ciclo_repor if ciclo_repor>0 else 0)+1):
                    c={ix[('Id',d,p,t)]:1,ix[('ant',d,p,t)]:-1}
                    c[ix[('Id',d,p,t-1)] if t>1 else ix[('I0',d,p)]]=-1
                    m.row(c,hi=0)
        for d in pods:
            m.row({ix[('I0',d,p)]:1 for p in pdp[d]},hi=L.MAX_ESTOQUE[d])                 # estoque inicial cabe no armazem
            for p in pdp[d]:                                                              # periodo 16: estoque final do mes T repoe o inicial
                m.row({ix[('Id',d,p,T)]:1,ix[('fal',d,p)]:1,ix[('I0',d,p)]:-1},lo=0)
        for p in PR:                                                                      # teto global por produto: estoque atual + 'ciclo_meses' meses de demanda (limita so o estoque CRIADO)
            ks=[(d,p) for d in pods if p in pdp[d]]
            if ks: m.row({ix[('I0',)+k]:1 for k in ks},hi=capp[p]+sum(st0.get(k,0.0) for k in ks))
    # fleet
    for a,g in R.groupby('COD_ARMADOR'):
        for t in ts:
            c={}
            for ri,r in g.iterrows():
                for s_ in range(max(1,t-int(r.kappa)+1),t+1):
                    if ('n',ri,s_) in ix: c[ix[('n',ri,s_)]]=1
            m.row(c,hi=fleet)
    return m,R,dict(rb_rate=rb_rate,rb_max=rb_max,L=L,dem=dem,PR=PR,T=T,inl_d=inl_d,pods=pods,K=K,alpha=alpha,lam_e=lam_e,idle_pen=idle_pen,cover=cover_days,desconto=desconto,cobertura=cobertura,ciclo=ciclo,ciclo_meses=ciclo_meses,ciclo_pen=ciclo_pen,ciclo_atender=ciclo_atender,ciclo_repor=ciclo_repor,ciclo_ant_pen=ciclo_ant_pen,st0=st0)

def main(extra=None):
    """extra(m,R,meta) (opcional): funcao que acrescenta variaveis/restricoes ao modelo ja montado (usada por model_clientes.py)"""
    K=int(sys.argv[1]); tl=float(sys.argv[2]); alpha=float(sys.argv[3]) if len(sys.argv)>3 else 0.5; gamma=float(sys.argv[4]) if len(sys.argv)>4 else 0.0; tag=sys.argv[5] if len(sys.argv)>5 else f'K{K}'
    import os; os.environ['SEED_TAG']=tag
    rb=float(os.environ.get('RB_RATE','0.03')); desc=os.environ.get('DESCONTO','1')!='0'; cob=os.environ.get('COBERTURA','1')!='0'   # DESCONTO=0 / COBERTURA=0 desligam o desconto escalonado / a selecao com cobertura de PODs
    cic=os.environ.get('CICLO','0')=='1'; cmes=int(os.environ.get('CICLO_MESES','2')); cpen=float(os.environ.get('CICLO_PENALIDADE','1500')); catd=int(os.environ.get('CICLO_ATENDER','0')); crep=int(os.environ.get('CICLO_REPOR_MESES','0')); cant=float(os.environ.get('CICLO_PEN_ANTECIPADA','1500'))   # CICLO=1: estoque inicial ciclico
    ini=None
    if len(sys.argv)>6:      # confere a solucao inicial ANTES de montar o modelo
        try: ini=pickle.load(open(sys.argv[6],'rb'))
        except FileNotFoundError: sys.exit(f'ERRO: arquivo de solucao inicial nao encontrado: {sys.argv[6]}\nUse o nome completo do sol_NOME.pkl (veja com: dir sol_*.pkl).')
        if not (isinstance(ini,tuple) and len(ini)>=7 and isinstance(ini[0],dict) and isinstance(ini[2],pd.DataFrame) and 'COD_ARMADOR' in ini[2].columns):
            sys.exit(f'ERRO: {sys.argv[6]} nao e uma solucao do modelo. O ultimo argumento deve ser um arquivo sol_NOME.pkl '
                     '(gerado pelo model.py), e nao um res_NOME.pkl (gerado pelo report_rb.py).')
    t0=time.time(); m,R,meta=build(K,alpha,gamma,rb_rate=rb,desconto=desc,cobertura=cob,ciclo=cic,ciclo_meses=cmes,ciclo_pen=cpen,ciclo_atender=catd,ciclo_repor=crep,ciclo_ant_pen=cant)
    if extra: extra(m,R,meta)
    print('built',m.nv,len(m.rows),'desconto' if desc else 'sem desconto','cobertura' if cob else 'sem cobertura','estoque-ciclico' if cic else 'estoque-fixo',time.time()-t0,flush=True)
    start=None
    if len(sys.argv)>6:
        oidx,osol,oR,*_=ini
        key=lambda r:(r.COD_ARMADOR,r.COD_LOCAL_ORIGENS,r.COD_LOCAL_DESTINOS,r.MIN_INTAKE,r.MAX_INTAKE,round(r.FRETE_POR_TON,6))
        nm={key(r):i for i,r in R.iterrows()}; om={i:nm.get(key(r)) for i,r in oR.iterrows()}
        start=np.zeros(m.nv)
        for k,j in oidx.items():
            if k[0] in('n','x'):
                ni=om.get(k[1]); 
                if ni is None: continue
                k=(k[0],ni)+k[2:]
            if k in m.idx: start[m.idx[k]]=osol[j]
        # variaveis do desconto (A2,A3,m2,m3): reconstruidas a partir de n e x, supondo carga igual em todos os navios da rota/mes
        for k,j in list(m.idx.items()):
            if k[0]=='n' and start[j]>0.5:
                ri_,t_=k[1],k[2]; n_=round(start[j]); Mx=R.MAX_INTAKE[ri_]
                tot_=sum(start[m.idx[('x',ri_,t_,o_,d_)]] for o_ in R.O[ri_] for d_ in R.D[ri_])
                Lp=tot_/n_
                for nm_,val in (('A2',n_*min(max(Lp-.5*Mx,0),.25*Mx)),('A3',n_*min(max(Lp-.75*Mx,0),.25*Mx)),
                                ('m2',n_ if Lp>.5*Mx else 0),('m3',n_ if Lp>.75*Mx else 0)):
                    if (nm_,ri_,t_) in m.idx: start[m.idx[(nm_,ri_,t_)]]=val
        for k_,j_ in m.idx.items():
            if k_[0]=='I0': start[j_]=m.lb[j_]      # estoque inicial de partida = estoque atual (so evita avisos; o LP de reparo reotimiza)
        print('start ok, n usados',sum(start[j]>0.5 for k,j in m.idx.items() if k[0]=='n'),flush=True)
    sol,status,obj,gap=m.solve(tl,0.001,start=start)
    print(status,obj,gap,time.time()-t0)
    if not np.isfinite(obj):
        print('AVISO: nenhuma solucao viavel foi encontrada dentro do limite de tempo. '
              'Aumente o limite (ex.: 3600 s ou mais) ou informe uma solucao inicial (ultimo argumento).')
        sys.exit(2)
    pickle.dump((m.idx,sol,R,meta,status,obj,gap),open(f'sol_{tag}.pkl','wb'))

if __name__=='__main__': main()
