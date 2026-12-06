import sys, pickle, numpy as np, pandas as pd
from collections import defaultdict
K=int(sys.argv[1]); out=sys.argv[2]
idx,sol,R,meta,status,obj,gap=pickle.load(open(f'sol_{sys.argv[3] if len(sys.argv)>3 else "K"+str(K)}.pkl','rb'))
v=lambda k:sol[idx[k]]
if not np.isfinite(obj) or not any(sol[j]>0.5 for k,j in idx.items() if k[0]=='n'):
    sys.exit('Nao ha solucao viavel neste arquivo (nenhum navio programado). Rode o modelo por mais tempo ou com solucao inicial.')
dem=meta['dem']; T=meta['T']; inl_d=meta['inl_d']
# --- sales
S=defaultdict(float); rev=inl_c=0.0; margem_c=defaultdict(float)
for r in dem.itertuples():
    for d,ci in inl_d.get(r.cid,{}).items():
        q=v(('s',r.cid,d,r.p,r.INSTANTE))
        if q>1e-6: S[(r.cid,r.p,r.INSTANTE,d)]+=q; rev+=q*r.PRECO_VENDA; inl_c+=q*ci; margem_c[r.cid]+=q*(r.PRECO_VENDA-ci)
# --- routes
rows=[];fr=0.0;fr_bas=0.0
com_desc=any(k[0]=='A2' for k in idx)    # solucao gerada pelo modelo com desconto escalonado?
xs={}
for k,j in idx.items():
    if k[0]=='x' and sol[j]>1e-6: xs[k[1:]]=sol[j]
ny={k[1:]:round(sol[j]) for k,j in idx.items() if k[0]=='n' and sol[j]>0.5}
ykeys=defaultdict(dict)
for k,j in idx.items():
    if k[0]=='y' and sol[j]>1e-6: ykeys[(k[1],k[2],k[4],k[5])][k[3]]=sol[j]
for (ri,t),n in sorted(ny.items(), key=lambda z:(z[0][1],z[0][0])):
    r=R.loc[ri]; vol=sum(q for (a,b,c,d),q in xs.items() if a==ri and b==t)
    a2=sol[idx[('A2',ri,t)]] if ('A2',ri,t) in idx else 0.0     # ton na faixa 50-75% (10% de desconto)
    a3=sol[idx[('A3',ri,t)]] if ('A3',ri,t) in idx else 0.0     # ton na faixa 75-100% (25% de desconto)
    basico=vol*r.FRETE_POR_TON; desc_=r.FRETE_POR_TON*(0.10*a2+0.25*a3)
    cost=basico-desc_; fr+=cost; fr_bas+=basico
    rows.append(dict(ARMADOR=r.COD_ARMADOR,ROTA_ORIGENS=r.COD_LOCAL_ORIGENS,ROTA_DESTINOS=r.COD_LOCAL_DESTINOS,
      INSTANTE_SAIDA=t,INSTANTE_CHEGADA=t+int(r.tau),INSTANTE_NAVIO_LIVRE=t+int(r.kappa),NAVIOS=n,
      TON_TOTAL=vol,TON_POR_NAVIO=vol/n,MIN_INTAKE=r.MIN_INTAKE,MAX_INTAKE=r.MAX_INTAKE,MAX_EFETIVO_CALADO=r.MAX_EFF,
      FRETE_POR_TON=r.FRETE_POR_TON,TON_FAIXA_50_75=a2,TON_FAIXA_75_100=a3,
      FRETE_BASICO=basico,DESCONTO_FRETE=desc_,CUSTO_FRETE=cost,FRETE_MEDIO_POR_TON=cost/vol if vol>0 else 0.0))
RT=pd.DataFrame(rows)
# product allocation pro-rata between routes sharing (o,d,t,tau)
prow=[]
for (ri,t),n in ny.items():
    r=R.loc[ri]
    for o in r.O:
        for d in r.D:
            xv=xs.get((ri,t,o,d),0)
            if xv<=1e-6: continue
            tot=sum(xs.get((rj,t,o,d),0) for rj in R.index[(R.tau==r.tau)&R.O.apply(lambda l:o in l)&R.D.apply(lambda l:d in l)])
            for p,q in ykeys.get((o,d,t,int(r.tau)),{}).items():
                prow.append(dict(ARMADOR=r.COD_ARMADOR,ROTA_ORIGENS=r.COD_LOCAL_ORIGENS,ROTA_DESTINOS=r.COD_LOCAL_DESTINOS,
                  INSTANTE_SAIDA=t,POL=o,POD=d,FAMILIA_PRODUTO=p[0],LINHA_PRODUTO=p[1],TON=q*xv/tot))
RP=pd.DataFrame(prow).groupby(['ARMADOR','ROTA_ORIGENS','ROTA_DESTINOS','INSTANTE_SAIDA','POL','POD','FAMILIA_PRODUTO','LINHA_PRODUTO'],as_index=False).TON.sum()
RP=RP[RP.TON>0.01].sort_values(['INSTANTE_SAIDA','ARMADOR','ROTA_ORIGENS','ROTA_DESTINOS'])
# --- demand with rollback (FIFO reporting)
rate=meta['rb_rate']
A=defaultdict(float); PODS=defaultdict(list)
for (c,p,t,d),q in S.items(): A[(c,p,t)]+=q; PODS[(c,p,t)].append(f'{d}:{q:,.0f}')
pen=0.0; Bm=defaultdict(float); Bcl=defaultdict(float)
prices={(r.cid,r.p,r.INSTANTE):r.PRECO_VENDA for r in dem.itertuples()}
bval={}
for k,j in idx.items():
    if k[0]=='b' and sol[j]>1e-6:
        bval[(k[1],k[2],k[3])]=sol[j]; pen+=sol[j]*rate*prices[(k[1],k[2],k[3])]; Bm[k[3]]+=sol[j]; Bcl[k[1]]+=sol[j]
orig=dem[dem.ORIG].copy()
ont=defaultdict(float); late=defaultdict(float); dly=defaultdict(float)
for (c,p),g in dem.groupby(['cid','p']):
    q=[]
    for r in g.sort_values('INSTANTE').itertuples():
        t=r.INSTANTE
        if r.DEMANDA>1e-9: q.append([t,r.DEMANDA])
        sv=A.get((c,p,t),0.0)
        while sv>1e-7 and q:
            take=min(sv,q[0][1]); o=q[0][0]
            if o==t: ont[(c,p,o)]+=take
            else: late[(c,p,o)]+=take; dly[(c,p,o)]+=take*(t-o)
            q[0][1]-=take; sv-=take
            if q[0][1]<=1e-7: q.pop(0)
        keep=bval.get((c,p,t),0.0); tot_q=sum(x[1] for x in q)
        ex=tot_q-keep
        while ex>1e-7 and q:
            d_=min(ex,q[-1][1]); q[-1][1]-=d_; ex-=d_
            if q[-1][1]<=1e-7: q.pop()
dd=orig.copy()
dd['ATENDIDA_NO_MES']=[ont.get((r.cid,r.p,r.INSTANTE),0.0) for r in dd.itertuples()]
dd['ATENDIDA_COM_ATRASO']=[late.get((r.cid,r.p,r.INSTANTE),0.0) for r in dd.itertuples()]
dd['ATENDIDA']=dd.ATENDIDA_NO_MES+dd.ATENDIDA_COM_ATRASO
dd['ATRASO_MEDIO_MESES']=[ (dly.get((r.cid,r.p,r.INSTANTE),0.0)/late[(r.cid,r.p,r.INSTANTE)]) if late.get((r.cid,r.p,r.INSTANTE),0)>0 else 0.0 for r in dd.itertuples()]
dd['NAO_ATENDIDA']=(dd.DEMANDA-dd.ATENDIDA).clip(lower=0)
dd['PCT_ATENDIDA']=dd.ATENDIDA/dd.DEMANDA
dd['STATUS']=np.where(dd.PCT_ATENDIDA>=0.9999,'Atendida total',np.where(dd.ATENDIDA>1e-6,'Atendida parcial','Não atendida'))
dd['PORTO(S)_DE_ATENDIMENTO_NO_MES']=[' | '.join(PODS.get((r.cid,r.p,r.INSTANTE),[])) for r in dd.itertuples()]
dd['RECEITA_POTENCIAL']=dd.DEMANDA*dd.PRECO_VENDA
DD=dd[['COD_CLIENTE','FAMILIA_PRODUTO','LINHA_PRODUTO','INSTANTE','PRECO_VENDA','DEMANDA','ATENDIDA_NO_MES','ATENDIDA_COM_ATRASO','ATENDIDA','NAO_ATENDIDA','PCT_ATENDIDA','ATRASO_MEDIO_MESES','STATUS','PORTO(S)_DE_ATENDIMENTO_NO_MES']]
CL=dd.groupby('COD_CLIENTE').agg(DEMANDA=('DEMANDA','sum'),ATENDIDA_NO_MES=('ATENDIDA_NO_MES','sum'),ATENDIDA_COM_ATRASO=('ATENDIDA_COM_ATRASO','sum'),ATENDIDA=('ATENDIDA','sum'),NAO_ATENDIDA=('NAO_ATENDIDA','sum')).reset_index()
CL['PCT_ATENDIDA']=CL.ATENDIDA/CL.DEMANDA
CL['STATUS']=np.where(CL.PCT_ATENDIDA>=0.9999,'Atendido total',np.where(CL.ATENDIDA>1e-6,'Atendido parcial','Não atendido'))
RKT=None
if 'ranking' in meta:     # execucao do model_clientes.py: ranking de clientes x resultado
    RKT=meta['ranking'].merge(CL[['COD_CLIENTE','ATENDIDA','NAO_ATENDIDA','PCT_ATENDIDA','STATUS']],on='COD_CLIENTE',how='left')
    RKT['MARGEM_REALIZADA_ANTES_DO_FRETE']=RKT.COD_CLIENTE.map(margem_c).fillna(0.0)
    RKT['ATENDIDO_INTEGRALMENTE']=RKT.PCT_ATENDIDA>=0.9999
MO=dd.groupby('INSTANTE').agg(DEMANDA=('DEMANDA','sum'),ATENDIDA_NO_MES=('ATENDIDA_NO_MES','sum'),ATENDIDA_COM_ATRASO=('ATENDIDA_COM_ATRASO','sum'),ATENDIDA=('ATENDIDA','sum')).reset_index(); MO['PCT']=MO.ATENDIDA/MO.DEMANDA
MO['ROLLBACK_SAIU_DO_MES_T']=MO.INSTANTE.map(Bm).fillna(0.0)
RB=pd.DataFrame([dict(COD_CLIENTE=c,TON_ROLLBACK_MES_A_MES=q) for c,q in Bcl.items()]).sort_values('TON_ROLLBACK_MES_A_MES',ascending=False) if Bcl else pd.DataFrame(columns=['COD_CLIENTE','TON_ROLLBACK_MES_A_MES'])
# --- production & idle
idle=sum(sol[j] for k,j in idx.items() if k[0]=='idle')
prod=[dict(FABRICA=k[1],FAMILIA_PRODUTO=k[2][0],LINHA_PRODUTO=k[2][1],INSTANTE=k[3],TON=sol[j]) for k,j in idx.items() if k[0]=='prod' and sol[j]>0.01]
PRD=pd.DataFrame(prod).sort_values(['FABRICA','INSTANTE'])
lucro_bruto=rev-inl_c-fr; lucro=lucro_bruto-pen
tot=dict(
 LUCRO_FINAL=lucro,LUCRO_BRUTO_ANTES_DA_PENALIDADE=lucro_bruto,PENALIDADE_ROLLBACK=pen,TAXA_PENALIDADE_ROLLBACK_POR_MES=rate,RECEITA=rev,CUSTO_INLAND=inl_c,CUSTO_FRETE_MARITIMO=fr,FRETE_BASICO_SEM_DESCONTO=fr_bas,DESCONTO_ESCALONADO_TOTAL=fr_bas-fr,MODELO_COM_DESCONTO_ESCALONADO=com_desc,
 DEMANDA_TOTAL_TON=dd.DEMANDA.sum(),ATENDIDA_TON=dd.ATENDIDA.sum(),ATENDIDA_NO_MES_TON=dd.ATENDIDA_NO_MES.sum(),ATENDIDA_COM_ATRASO_TON=dd.ATENDIDA_COM_ATRASO.sum(),PCT_DEMANDA_ATENDIDA=dd.ATENDIDA.sum()/dd.DEMANDA.sum(),PCT_ATENDIDA_NO_MES=dd.ATENDIDA_NO_MES.sum()/dd.DEMANDA.sum(),
 PCT_RECEITA_POTENCIAL_REALIZADA=rev/dd.RECEITA_POTENCIAL.sum(),
 LINHAS_DEMANDA=len(dd),LINHAS_ATENDIDA_TOTAL=(dd.STATUS=='Atendida total').sum(),LINHAS_ATENDIDA_PARCIAL=(dd.STATUS=='Atendida parcial').sum(),LINHAS_NAO_ATENDIDA=(dd.STATUS=='Não atendida').sum(),
 VIAGENS_NAVIOS=int(RT.NAVIOS.sum()),ROTAS_DISTINTAS=RT.groupby(['ARMADOR','ROTA_ORIGENS','ROTA_DESTINOS']).ngroups,
 PRODUCAO_OCIOSA_FORCADA_TON=idle,STATUS_SOLVER=status,GAP_MIP=gap,K=K)
tot.update(CLIENTES_TOTAL=len(CL),CLIENTES_ATENDIDOS_INTEGRALMENTE=int((CL.STATUS=='Atendido total').sum()),
  CLIENTES_ATENDIDOS_PARCIALMENTE=int((CL.STATUS=='Atendido parcial').sum()),CLIENTES_NAO_ATENDIDOS=int((CL.STATUS=='Não atendido').sum()),
  PCT_DEMANDA_EM_CLIENTES_INTEGRAIS=CL.loc[CL.STATUS=='Atendido total','DEMANDA'].sum()/CL.DEMANDA.sum())
if RKT is not None: tot.update(BONUS_CLIENTE_NO_OBJETIVO=meta.get('bonus_cliente'),FORCAR_TOP=meta.get('forcar_top'),
  CLIENTES_FORCADOS_ATENDIDOS=int((RKT.FORCADO_PELO_TOPO&RKT.ATENDIDO_INTEGRALMENTE).sum()))
EST0=None
if meta.get('ciclo'):     # execucao com estoque inicial ciclico: estoque atual x estoque criado pelo modelo x estoque final
    st0_=meta['st0']; T_=meta['T']; er=[]
    for k,j in idx.items():
        if k[0]=='I0':
            d,p=k[1],k[2]; at=float(st0_.get((d,p),0.0))
            er.append(dict(POD=d,FAMILIA_PRODUTO=p[0],LINHA_PRODUTO=p[1],ESTOQUE_ATUAL_TON=at,ESTOQUE_INICIAL_MODELO_TON=sol[j],
                           AUMENTO_TON=sol[j]-at,ESTOQUE_FINAL_MES_15_TON=v(('Id',d,p,T_)),FALTANTE_NA_REPOSICAO_TON=v(('fal',d,p))))
    EST0=pd.DataFrame(er).sort_values('AUMENTO_TON',ascending=False)
    tot.update(ESTOQUE_INICIAL_ATUAL_PODS_TON=EST0.ESTOQUE_ATUAL_TON.sum(),ESTOQUE_INICIAL_MODELO_PODS_TON=EST0.ESTOQUE_INICIAL_MODELO_TON.sum(),
               ESTOQUE_FINAL_MES_15_PODS_TON=EST0.ESTOQUE_FINAL_MES_15_TON.sum(),FALTANTE_NA_REPOSICAO_TON=EST0.FALTANTE_NA_REPOSICAO_TON.sum(),CICLO_MESES=meta.get('ciclo_meses'),CICLO_ATENDER_MESES_OBRIGATORIOS=meta.get('ciclo_atender'),CICLO_REPOR_ULTIMOS_MESES=meta.get('ciclo_repor'))
for m_ in (1,2,3):
    if (MO.INSTANTE==m_).any(): tot[f'PCT_ATENDIDA_MES_{m_}']=float(MO.loc[MO.INSTANTE==m_,'PCT'].iloc[0])
pickle.dump((tot,RT,RP,DD,CL,MO,PRD,RB),open(f'res_{sys.argv[3] if len(sys.argv)>3 else "K"+str(K)}.pkl','wb'))
for k,x in tot.items(): print(k,x)
if out!='-':
    with pd.ExcelWriter(out,engine='openpyxl') as w:
        pd.DataFrame(list(tot.items()),columns=['INDICADOR','VALOR']).to_excel(w,sheet_name='Resumo',index=False)
        RT.to_excel(w,sheet_name='Rotas_usadas',index=False); RP.to_excel(w,sheet_name='Rotas_produtos',index=False)
        CL.sort_values('PCT_ATENDIDA').to_excel(w,sheet_name='Clientes',index=False); MO.to_excel(w,sheet_name='Atendimento_por_mes',index=False)
        DD.to_excel(w,sheet_name='Demanda_atendimento',index=False); RB.to_excel(w,sheet_name='Rollback_por_cliente',index=False); PRD.to_excel(w,sheet_name='Producao',index=False)
        if RKT is not None: RKT.to_excel(w,sheet_name='Ranking_clientes',index=False)
        if EST0 is not None: EST0.to_excel(w,sheet_name='Estoque_inicial',index=False)
