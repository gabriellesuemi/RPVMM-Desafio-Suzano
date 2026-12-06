"""Selecao de rotas com garantia de cobertura de PODs.

select_cov(rot, K, alpha, gamma, inl, dem, lp)

Para cada armador escolhe ate K rotas de modo que TODO POD que o armador consegue atingir (em alguma rota
viavel dele) e que tem demanda seja destino de pelo menos uma rota escolhida. Depois completa as vagas que
sobrarem pelo mesmo score do prep.select (ALPHA = peso da carga efetiva, GAMMA = peso do frete barato).

- "POD com demanda": POD ligado, na tabela de custo inland (inl), a algum cliente que tem demanda (dem)
  de uma linha de produto que alguma fabrica produz (lp.PRODUZ).
- Cobertura gulosa: a cada passo entra a rota que cobre mais demanda ainda descoberta (cada cliente reparte
  seu peso igualmente entre os PODs que o atendem); empate -> maior score.
- Se K for pequeno demais para cobrir todos os PODs de um armador, ficam os de maior peso de demanda
  (o resumo impresso por `cobertura()` mostra o que ficou de fora).
"""
import numpy as np, pandas as pd

def _score(r, alpha, gamma):
    fn = (r.FRETE_POR_TON.max() - r.FRETE_POR_TON) / (r.FRETE_POR_TON.max() - r.FRETE_POR_TON.min())
    return (1 - gamma) * (alpha * r.MAX_EFF / r.MAX_EFF.max() + (1 - alpha) * r.NLOC / r.NLOC.max()) + gamma * fn

def peso_pods(inl, dem, lp):
    """peso de demanda (ton) de cada POD: demanda de cada cliente dividida entre os PODs que podem atende-lo"""
    produz = set(lp[lp.PRODUZ].LINHA_PRODUTO) if 'PRODUZ' in lp.columns else set(lp.LINHA_PRODUTO)
    d = dem[dem.LINHA_PRODUTO.isin(produz)].groupby('COD_CLIENTE').DEMANDA.sum()
    li = inl[inl.COD_CLIENTE.isin(d.index)]
    npods = li.groupby('COD_CLIENTE').COD_LOCAL.nunique()
    w = {}
    for c, l in zip(li.COD_CLIENTE, li.COD_LOCAL):
        w[l] = w.get(l, 0.0) + d[c] / npods[c]
    return w

def select_cov(rot, K, alpha=0.5, gamma=0.0, inl=None, dem=None, lp=None):
    r = rot.copy()
    r['score'] = _score(r, alpha, gamma)
    r = r.sort_values(['COD_ARMADOR', 'score', 'NLOC', 'FRETE_POR_TON'], ascending=[True, False, False, True])
    w = peso_pods(inl, dem, lp)
    escolhidas = []
    for a, g in r.groupby('COD_ARMADOR', sort=True):
        idx = list(g.index)                                   # ja em ordem de score
        pods_rota = {i: [p for p in set(g.D[i]) if w.get(p, 0) > 0] for i in idx}
        alcancaveis = set(p for ps in pods_rota.values() for p in ps)
        desc = set(alcancaveis); sel = []
        while desc and len(sel) < K:
            melhor, ganho_m = None, 0.0
            for i in idx:                                     # em caso de empate vence a de maior score (primeira)
                if i in sel: continue
                ganho = sum(w[p] for p in pods_rota[i] if p in desc)
                if ganho > ganho_m + 1e-9: melhor, ganho_m = i, ganho
            if melhor is None: break
            sel.append(melhor); desc -= set(pods_rota[melhor])
        for i in idx:                                         # completa as vagas pelo score
            if len(sel) >= K: break
            if i not in sel: sel.append(i)
        escolhidas += sel
    return r.loc[escolhidas].sort_index()

def cobertura(R, rot, inl, dem, lp):
    """tabela: por armador, PODs com demanda que ele alcanca x PODs cobertos pela selecao R"""
    w = peso_pods(inl, dem, lp); linhas = []
    for a, g in rot.groupby('COD_ARMADOR'):
        alc = set(p for ds in g.D for p in ds if w.get(p, 0) > 0)
        cob = set(p for ds in R[R.COD_ARMADOR == a].D for p in ds if w.get(p, 0) > 0)
        linhas.append(dict(ARMADOR=a, ROTAS_SELECIONADAS=int((R.COD_ARMADOR == a).sum()), PODS_ALCANCAVEIS=len(alc),
                           PODS_COBERTOS=len(cob), PODS_FORA=len(alc - cob),
                           PESO_DEMANDA_COBERTO=sum(w[p] for p in cob) / max(sum(w[p] for p in alc), 1e-9)))
    return pd.DataFrame(linhas)

if __name__ == '__main__':
    import sys
    from prep import load, select, P
    K = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    L, rot = load(); inl, dem, lp = P('inl'), P('dem'), P('lp')
    for nome, R in (('select (por score)', select(rot, K, 0.0, 0.0)), ('select_cov', select_cov(rot, K, 0.0, 0.0, inl, dem, lp))):
        print(f'\n== {nome}  K={K}  rotas={len(R)}'); print(cobertura(R, rot, inl, dem, lp).to_string(index=False))
