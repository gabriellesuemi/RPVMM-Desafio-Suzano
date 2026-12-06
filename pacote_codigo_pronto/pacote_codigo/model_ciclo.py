"""Modelo com ESTOQUE INICIAL CICLICO (periodo 16 = periodo 1).

Uso (igual ao model.py):  python model_ciclo.py K SEGUNDOS ALPHA GAMMA NOME [sol_ANTERIOR.pkl]
Para o ranking "so por numero de locais": ALPHA=0.0 GAMMA=0.0.

MESES INICIAIS 100% ATENDIDOS (CICLO_ATENDER=2, padrao): a demanda dos meses 1 e 2 dos clientes alcancaveis passa a ser OBRIGATORIA
(sem demanda perdida e sem rollback nesses meses). Como quase nada chegou de navio, o estoque inicial passa a ser o necessario para
isso, e o modelo tem que repo-lo ate o mes 15. CICLO_ATENDER=0 volta a versao anterior (estoque inicial livre).

O estoque inicial de cada POD/produto deixa de ser dado fixo e vira decisao do solver:
  - piso: o estoque inicial atual (nunca fica menor);
  - teto: estoque atual + o que cobre CICLO_MESES meses de demanda (padrao 2 = maior tempo de transito) dos clientes ligados
    ao POD (so o estoque CRIADO e limitado; o estoque atual nao ocupa o teto);
  - ciclo: o estoque final do mes 15 tem que repor o estoque inicial (como se o periodo 16 comecasse igual ao periodo 1),
    entao o estoque nao e "de graca": para vende-lo no inicio, o modelo precisa reabastece-lo ate o fim.
  - se a reposicao nao fechar, o faltante paga CICLO_PENALIDADE (padrao 1500 USD/ton) no objetivo e aparece no relatorio.

Variaveis de ambiente: CICLO_MESES (2), CICLO_PENALIDADE (1500), CICLO=0 desliga; alem de RB_RATE, DESCONTO, COBERTURA.
"""
import os
os.environ.setdefault('CICLO', '1')
os.environ.setdefault('CICLO_REPOR_MESES', '0')    # 0 = pode repor em qualquer mes (aos poucos ou no fim); N>0 = so nos ultimos N meses
os.environ.setdefault('CICLO_ATENDER', '2')      # meses iniciais com demanda 100% atendida (0 = estoque inicial livre, versao anterior)
import model

if __name__ == '__main__':
    model.main()
