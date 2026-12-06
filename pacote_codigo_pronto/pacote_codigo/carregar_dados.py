"""Le o Excel (.xlsm) e grava cada aba em um arquivo .pkl na pasta atual.
Uso: python carregar_dados.py caminho/para/dados_limpos.xlsm"""
import sys, pandas as pd
F = sys.argv[1]
def rd(s, n):
    return pd.read_excel(F, sheet_name=s, usecols=range(n), engine='openpyxl')
abas = dict(
    cli=rd('MDClientes', 2),                 # COD_CLIENTE, ATIVO
    rot=rd('MDArmadorRotas - LIMPO', 8),     # rotas dos armadores
    loc=rd('MDLocais - LIMPO', 6).dropna(subset=['COD_LOCAL']),  # remove linhas vazias
    inl=rd('RDCustoInland - LIMPO', 3),
    dem=rd('RDDemanda', 6),
    est=rd('RDEstoqueInicial', 4),
    prod=rd('MDProdutos', 3),
    cap=rd('RDCapFabricas', 3),
    lp=rd('RDLocalProduto', 3),
)
for nome, df in abas.items():
    df.to_pickle(nome + '.pkl'); print(nome, df.shape)
