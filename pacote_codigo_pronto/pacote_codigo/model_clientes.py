"""Modelo com PRIORIDADE DE CLIENTES: tenta atender integralmente a demanda dos clientes mais lucrativos.

Uso (igual ao model.py):  python model_clientes.py K SEGUNDOS ALPHA GAMMA NOME [sol_ANTERIOR.pkl]

Como funciona
1) RANKING: para cada cliente estima o lucro potencial se toda a demanda dele fosse atendida:
       lucro = soma(demanda x (preco - custo))   com   custo = menor (inland + frete) entre os PODs que o atendem
   (o frete usado e o menor frete por tonelada entre as rotas selecionadas que chegam ao POD, sem desconto escalonado).
   Clientes sao ordenados do maior para o menor lucro potencial.
2) ATENDIMENTO INTEGRAL: cada cliente alcancavel e lucrativo ganha uma variavel binaria yc[c] = 1 se TODA a demanda dele
   (em todos os meses, podendo usar rollback) for atendida. Se yc=1, nenhuma demanda do cliente pode ficar sem atender.
3) INCENTIVO: o objetivo ganha  BONUS_CLIENTE x lucro_potencial[c] x yc[c]  (padrao 10%). Clientes de maior lucro recebem
   bonus maior, entao o solver prefere completar primeiro os de maior ranking. O bonus e so um incentivo: o LUCRO_FINAL
   do relatorio NAO inclui o bonus (e receita - inland - frete - penalidade de rollback, como sempre).
4) OPCIONAL: FORCAR_TOP=N obriga os N primeiros do ranking a serem atendidos integralmente (pode tornar o problema inviavel
   se a frota nao der conta).

Variaveis de ambiente (alem das do model.py: RB_RATE, DESCONTO, COBERTURA):
   BONUS_CLIENTE  fracao do lucro potencial paga como bonus por cliente integral (padrao 0.10; 0 = sem incentivo)
   FORCAR_TOP     numero de clientes do topo do ranking que devem ser 100% atendidos (padrao 0)
"""
import os
os.environ.setdefault('CICLO','0')   # 0 = estoque inicial fixo (como sempre). Para meses 1-2 100% atendidos: $env:CICLO="1" (e CICLO_ATENDER=2)
if os.environ['CICLO']=='1': os.environ.setdefault('CICLO_ATENDER','2')
import numpy as np, pandas as pd
import model

BONUS = float(os.environ.get('BONUS_CLIENTE', '0.10'))
TOP = int(os.environ.get('FORCAR_TOP', '0'))


def ranking(R, meta):
    dem, inl_d = meta['dem'], meta['inl_d']
    fmin = {}                                              # menor frete/ton entre as rotas selecionadas que chegam a cada POD
    for r in R.itertuples():
        for d in r.D: fmin[d] = min(fmin.get(d, np.inf), r.FRETE_POR_TON)
    linhas = []
    for c, g in dem[dem.DEMANDA > 0].groupby('cid'):
        pods = {d: v for d, v in inl_d.get(c, {}).items() if d in fmin}
        D = float(g.DEMANDA.sum())
        if not pods:
            linhas.append(dict(COD_CLIENTE=c, DEMANDA_TON=D, ALCANCAVEL=False, MARGEM_ESTIMADA_USD_TON=np.nan, LUCRO_POTENCIAL=0.0))
            continue
        custo = min(v + fmin[d] for d, v in pods.items())
        lucro = float(((g.PRECO_VENDA - custo) * g.DEMANDA).sum())
        linhas.append(dict(COD_CLIENTE=c, DEMANDA_TON=D, ALCANCAVEL=True, MARGEM_ESTIMADA_USD_TON=lucro / D, LUCRO_POTENCIAL=lucro))
    rk = pd.DataFrame(linhas).sort_values('LUCRO_POTENCIAL', ascending=False).reset_index(drop=True)
    rk.insert(0, 'RANKING', range(1, len(rk) + 1))
    rk['BONUS_ATENDIMENTO_INTEGRAL'] = BONUS * rk.LUCRO_POTENCIAL.clip(lower=0)
    rk['FORCADO_PELO_TOPO'] = (rk.RANKING <= TOP) & rk.ALCANCAVEL & (rk.LUCRO_POTENCIAL > 0)
    return rk


def camada_clientes(m, R, meta):
    """acrescenta ao modelo ja montado: yc[c] binaria + 'se yc=1 nenhuma demanda do cliente fica sem atender'"""
    rk = ranking(R, meta); meta['ranking'] = rk; meta['bonus_cliente'] = BONUS; meta['forcar_top'] = TOP
    dem = meta['dem'].copy(); ix = m.idx
    dem['cum'] = dem.groupby(['cid', 'p']).DEMANDA.cumsum()   # demanda acumulada ate o mes (limite do que pode ficar sem atender)
    por_cli = {c: g for c, g in dem.groupby('cid')}
    n = 0
    for r in rk.itertuples():
        if not (r.ALCANCAVEL and r.LUCRO_POTENCIAL > 0): continue
        j = m.var(('yc', r.COD_CLIENTE), lb=1.0 if r.FORCADO_PELO_TOPO else 0.0, ub=1.0, c=r.BONUS_ATENDIMENTO_INTEGRAL, integer=True)
        for row in por_cli[r.COD_CLIENTE].itertuples():
            if row.cum > 0:
                m.row({ix[('u', row.cid, row.p, row.INSTANTE)]: 1.0, j: row.cum}, hi=row.cum)   # u <= cum*(1-yc)
        n += 1
    print(f'camada de clientes: {n} binarias (clientes alcancaveis e lucrativos), bonus {BONUS:.0%}, forcar top {TOP}', flush=True)


if __name__ == '__main__':
    model.main(extra=camada_clientes)
