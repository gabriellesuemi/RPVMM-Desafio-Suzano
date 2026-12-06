import pandas as pd, numpy as np
P=lambda k:pd.read_pickle(k+'.pkl')
FAB2POL={'Suzano':'Santos','TresLagoas':'Santos','Ribas':'Santos','Limeira':'Santos','Jacarei':'Santos',
         'Mucuri':'Portocel','Aracruz':'Portocel','Veracel':'Portocel','Imperatriz':'Itaqui'}
def load(alpha=0.5):
    loc=P('loc'); L=loc.set_index('COD_LOCAL')
    rot=P('rot')
    rot['O']=rot.COD_LOCAL_ORIGENS.str.split(';'); rot['D']=rot.COD_LOCAL_DESTINOS.str.split(';')
    rot=rot[~rot.D.apply(lambda l:any(x not in L.index for x in l))].copy()
    dwt=L.CALADO_DWT
    # calado: cumulative load leaving each POL <= DWT(POL); arrival load at first POD <= DWT
    rot['cap_o']=rot.O.apply(lambda l:min(dwt[x] for x in l[-1:]))  # last POL carries total
    rot['cap_d']=rot.D.apply(lambda l:dwt[l[0]])
    rot['MAX_EFF']=np.minimum.reduce([rot.MAX_INTAKE,rot.cap_o,rot.cap_d])
    rot=rot[rot.MAX_EFF>=rot.MIN_INTAKE].copy()
    rot['NLOC']=rot.O.str.len()+rot.D.str.len()
    rot['kappa']=rot.TEMPO_IDA_VOLTA; rot['tau']=rot.TEMPO_IDA
    rot=rot.reset_index(drop=True)
    return L,rot
def select(rot,K,alpha=0.5,gamma=0.0):
    r=rot.copy()
    fn=(r.FRETE_POR_TON.max()-r.FRETE_POR_TON)/(r.FRETE_POR_TON.max()-r.FRETE_POR_TON.min())
    r['score']=(1-gamma)*(alpha*r.MAX_EFF/r.MAX_EFF.max()+(1-alpha)*r.NLOC/r.NLOC.max())+gamma*fn
    # desempate: mais locais, depois frete menor
    r=r.sort_values(['COD_ARMADOR','score','NLOC','FRETE_POR_TON'],ascending=[True,False,False,True])
    return r.groupby('COD_ARMADOR').head(K).sort_index()
if __name__=='__main__':
    L,rot=load(); print(len(rot), rot.COD_ARMADOR.value_counts().to_dict())
    inl=P('inl'); dem=P('dem')
    for K in [5,10,20,40,80,200]:
        s=select(rot,K); pods=set(s.D.explode())
        cl=inl[inl.COD_LOCAL.isin(pods)].COD_CLIENTE.unique()
        dd=dem[dem.COD_CLIENTE.isin(cl)].DEMANDA.sum()/dem.DEMANDA.sum()
        print(K,len(s),'PODs',len(pods),'demanda alcançável %.1f%%'%(100*dd), 'origens',sorted(set(s.O.explode())))
