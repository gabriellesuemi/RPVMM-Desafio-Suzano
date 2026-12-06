# INÍCIO RÁPIDO (Windows, PowerShell, VS Code)

Este pacote já vem com os dados carregados (`*.pkl`), então **não precisa** rodar o `carregar_dados.py`.

```powershell
cd pacote_codigo
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# conferir que tudo funciona (20 s): mostra a cobertura de PODs por armador
python select_cobertura.py 40

# rodar (K=40, 2 h, partindo da solução inicial que vem no pacote):
$env:RB_RATE = "0.005"
python model.py 40 7200 1.0 0.0 teste1 solucao_inicial.pkl

# gerar o Excel (K igual ao da execução; o 3º argumento é o NOME, sem extensão):
python report_rb.py 40 resultado_teste1.xlsx teste1
```

- Argumentos do `model.py`: `K  SEGUNDOS  ALPHA  GAMMA  NOME  [solucao_inicial.pkl]`.
- Já vêm ligados: desconto escalonado de frete e seleção de rotas com cobertura de PODs.
  Para desligar: `$env:DESCONTO="0"` e/ou `$env:COBERTURA="0"`.
- Sem solução inicial (último argumento) o solver pode terminar com `inf nan` (não achou solução a tempo).
- O arquivo `sol_NOME.pkl` só é gravado quando a execução termina.
- Deixe o computador na tomada e sem suspensão durante a execução.

---

# Modelo de planejamento logístico (produção, estoque e navios) — celulose

Modelo de otimização (MILP) que decide produção por fábrica, envio por rota marítima e navio, estoques e
atendimento de clientes, maximizando o lucro (receita − frete − custo inland) em 15 meses, com
rollback opcional (demanda de um mês atendida nos meses seguintes, com penalidade).

## Arquivos
| Arquivo | Função |
|---|---|
| `carregar_dados.py` | Lê o Excel (.xlsm) e grava cada aba em `.pkl` na pasta atual |
| `prep.py` | Filtra rotas (calado) e escolhe as K melhores por armador (ranking) |
| `model.py` | Monta o MILP e resolve com HiGHS (`highspy`) |
| `report_rb.py` | Gera a planilha de resultado (resumo, rotas, produtos por rota, clientes, demanda, rollback) |
| `run_blocos.sh` | Roda o modelo em blocos de até 2 h, até 3 blocos seguidos darem o mesmo lucro (ou até um prazo) |

## Como rodar
```bash
pip install -r requirements.txt            # Python 3.10+
python carregar_dados.py dados_limpos.xlsm  # gera cli.pkl, rot.pkl, loc.pkl, ... na pasta atual

# Fase A — rotas pela carga efetiva do navio, K=40, rollback 0,5%/mês:
./run_blocos.sh A 40 1.0 0.0 0.005
# Fase B — rotas com mais destinos (0,5 capacidade + 0,5 nº de locais), K=40, rollback 0,5%/mês:
./run_blocos.sh B 40 0.5 0.0 0.005
# Opcional: partir de uma solução anterior e/ou impor um prazo:
./run_blocos.sh B 40 0.5 0.0 0.005 sol_antiga.pkl "2026-11-03 07:10"
```
Execução única (sem blocos): `RB_RATE=0.005 python model.py K LIMITE_SEG ALPHA GAMMA NOME [SOLUCAO_INICIAL.pkl]`
e depois `python report_rb.py K saida.xlsx NOME`. Sem rollback use `RB_RATE=0`.

Parâmetros do ranking de rotas: `score = (1-GAMMA)*(ALPHA*carga_efetiva + (1-ALPHA)*nº_de_locais) + GAMMA*frete_baixo`.
Outros parâmetros (frota = 5 navios por armador, política de estoque de 15 dias, penalidades, até 3 meses de rollback)
estão na função `build` de `model.py`.

## Teste rápido (3 minutos) e o erro "inf nan"
Partindo do zero, o solver leva **mais de 10 minutos** (com K=40, mais de 30) para achar a primeira solução viável.
Se o limite de tempo acabar antes, aparece `Time limit reached inf nan` e o aviso "nenhuma solução viável": não é erro
do código, só falta tempo. Para testar rápido, use a solução inicial que acompanha o pacote (`solucao_inicial.pkl`):
```bash
# Windows PowerShell:  $env:RB_RATE="0.005"
RB_RATE=0.005 python model.py 40 180 1.0 0.0 teste solucao_inicial.pkl
python report_rb.py 40 teste.xlsx teste      # deve mostrar LUCRO_FINAL ~ 5.442.114.086
```
Sem solução inicial, use limite de pelo menos 3600 s (1 h). A solução inicial foi gerada com pandas 3.x; se der
erro ao carregá-la, atualize o pandas (`pip install -U pandas`) ou rode sem ela, com tempo maior.

## O que o modelo respeita
Produção de 100% da capacidade (com ociosidade só quando não há como escoar), estoques e limites de
carga/descarga por porto, calado porto a porto, mínimo e máximo por navio, no máximo 5 navios por armador ao
mesmo tempo (o navio só volta após `TEMPO_IDA_VOLTA`), política de cobertura de estoque como restrição flexível.
Não modela o desconto escalonado de frete.

## Onde rodar
- **Seu computador** (Windows, macOS ou Linux): basta Python 3.10+ e as bibliotecas. O modelo tem ~210 mil
  variáveis; na minha execução o solver usou entre 0,4 e 2,3 GB de memória (pico medido durante a execução; recomendo 8 GB livres) e 2 núcleos.
  Deixe o computador ligado e sem suspender, pois cada bloco leva até 2 h.
- **Servidor do laboratório ou da universidade**, se houver acesso: melhor para rodar por muitas horas.
- **Máquina virtual na nuvem** (AWS EC2, Google Cloud Compute Engine, Azure ou similar): 2 a 4 vCPUs e 8 GB de
  RAM bastam. Rode dentro de `tmux` ou `nohup` para não parar se a conexão cair.
- **Google Colab**: serve para testar, mas a sessão pode cair e não garante rodadas longas seguidas.
- **Solver mais rápido**: HiGHS é gratuito, mas lento neste problema (a folga ficou em ~3 a 10%).
  Gurobi e CPLEX costumam ter licenças acadêmicas gratuitas e tendem a fechar essa folga bem mais rápido. Só a
  função `M.solve` de `model.py` é específica do HiGHS e teria de ser adaptada.
- Se o processo for interrompido (como aconteceu comigo), relance `run_blocos.sh` apontando a última
  `solucao_blocoN.pkl` como solução inicial: nada do que já foi salvo se perde.

## Desconto escalonado de frete (enunciado 2.4.2)

O `model.py` agora aplica o desconto por navio, sobre o `MAX_INTAKE` da rota: 0-50% da capacidade sem desconto,
50-75% com 10% e 75-100% com 25%, cobrado só sobre o volume de cada faixa. Rotas com `MIN_INTAKE = MAX_INTAKE` não têm desconto.
A distribuição da carga entre os navios de uma rota/mês é decidida pelo modelo (respeitando mínimo, máximo e calado).

- Ligado por padrão. Para rodar **sem** desconto (comparação): PowerShell `$env:DESCONTO="0"`; bash `DESCONTO=0 python model.py ...`.
- O `report_rb.py` mostra, em `Rotas_usadas`, as colunas TON_FAIXA_50_75, TON_FAIXA_75_100, FRETE_BASICO, DESCONTO_FRETE, CUSTO_FRETE e FRETE_MEDIO_POR_TON;
  no `Resumo`, FRETE_BASICO_SEM_DESCONTO, DESCONTO_ESCALONADO_TOTAL e MODELO_COM_DESCONTO_ESCALONADO.
- Soluções antigas (`sol_*.pkl` geradas sem desconto) servem como solução inicial; o modelo recalcula as variáveis do desconto.
  Um `sol_*.pkl` antigo passado ao `report_rb.py` mostra desconto 0 (MODELO_COM_DESCONTO_ESCALONADO = False).

## Tamanho dos blocos

- Rodando o `model.py` direto: o tempo é o 2º argumento, em segundos (`python model.py 40 7200 ...` = 2 h).
- Rodando o `run_blocos.sh`: cada bloco usa `TL=7200` (linha 13 do script). Troque 7200 pelo valor desejado em segundos
  (3600 = 1 h, 14400 = 4 h). O critério de parada (3 blocos iguais) está na linha 26.

## Seleção de rotas com cobertura de PODs (select_cobertura.py)

O `model.py` agora escolhe as K rotas de cada armador com `select_cov` (arquivo `select_cobertura.py`), em vez de só pelo score:
primeiro garante que **todo POD com demanda que o armador consegue atingir** seja destino de pelo menos uma rota escolhida
(cobertura gulosa: entra a rota que cobre mais demanda ainda descoberta; empate -> maior score), e depois completa as vagas até K pelo score de sempre (ALPHA/GAMMA).

- Com K=40, todos os armadores passam a cobrir 100% dos PODs que alcançam. Com a seleção só por score (ALPHA=0, GAMMA=0), o COLOMBO cobria 8 de 40 e o ULISSES 15 de 47.
- Isso garante apenas que a rota **existe como opção**; o solver continua decidindo quais rotas usar.
- Para voltar à seleção antiga: PowerShell `$env:COBERTURA="0"`; bash `COBERTURA=0 python model.py ...`.
- Para ver a cobertura de uma seleção: `python select_cobertura.py 40`.
- Soluções antigas (`sol_*.pkl`) como solução inicial: só as rotas que continuam no novo conjunto são aproveitadas. Em teste com K=40 e ALPHA=1.0, 118 das ~175 viagens da solução inicial foram aproveitadas.

## Modelo com prioridade de clientes (model_clientes.py)

Tenta atender **integralmente** a demanda dos clientes mais lucrativos, em vez de deixar muitos clientes parciais.

```powershell
$env:RB_RATE = "0.005"
python model_clientes.py 40 7200 1.0 0.0 NOME sol_ANTERIOR.pkl
python report_rb.py 40 resultado_NOME.xlsx NOME          # o mesmo report_rb.py; ganha a aba Ranking_clientes
```

1. **Ranking:** lucro potencial de cada cliente = soma(demanda x (preço − menor custo inland+frete)), ordenado do maior para o menor.
2. **Atendimento integral:** cada cliente tem uma variável binária `yc`; se `yc = 1`, nenhuma demanda dele (em nenhum mês) fica sem atender.
3. **Incentivo:** o objetivo ganha `BONUS_CLIENTE x lucro_potencial x yc` (padrão 10%). O bônus é só incentivo: o `LUCRO_FINAL` do relatório não o inclui.
4. **Opcional:** `FORCAR_TOP=N` obriga os N primeiros do ranking a serem 100% atendidos (pode ficar inviável se a frota não der conta).

Variáveis de ambiente: `BONUS_CLIENTE` (0.10; 0 = sem incentivo), `FORCAR_TOP` (0), além de `RB_RATE`, `DESCONTO` e `COBERTURA`.
Saídas novas no relatório: aba `Ranking_clientes` e, no `Resumo`, CLIENTES_ATENDIDOS_INTEGRALMENTE / PARCIALMENTE / NAO_ATENDIDOS e PCT_DEMANDA_EM_CLIENTES_INTEGRAIS.

## Modelo com estoque inicial cíclico (model_ciclo.py)  —  período 16 = período 1

```powershell
$env:RB_RATE = "0.005"
python model_ciclo.py 40 39600 0.0 0.0 NOME sol_ANTERIOR.pkl      # 0.0 0.0 = rotas ranqueadas pelo número de locais
python report_rb.py 40 resultado_NOME.xlsx NOME                    # ganha a aba Estoque_inicial
```

O estoque inicial de cada POD/produto deixa de ser dado fixo e vira **decisão do solver**:
- **piso:** o estoque inicial atual (nunca fica menor);
- **teto:** estoque atual + o que cobre `CICLO_MESES` meses (padrão 2 = maior tempo de trânsito) de demanda dos clientes ligados ao POD (só o estoque criado é limitado);
- **ciclo:** o estoque final do mês 15 tem que repor o inicial (como se o período 16 começasse igual ao período 1). O estoque não é "de graça":
  para vendê-lo nos primeiros meses, o modelo precisa reabastecê-lo até o fim. Se a reposição não fechar, o faltante paga
  `CICLO_PENALIDADE` (1500 USD/t) e aparece no relatório (`FALTANTE_NA_REPOSICAO_TON`, deve ser 0).

**Meses iniciais 100% atendidos (`CICLO_ATENDER=2`, padrão do `model_ciclo.py`):** a demanda dos meses 1 e 2 dos clientes alcançáveis passa a ser
obrigatória (sem demanda perdida e sem rollback nesses meses). Como quase nada chegou de navio, o estoque inicial passa a ser o **necessário para isso**
(o solver escolhe o estoque criado que viabiliza essas vendas) e depois o modelo tem que repô-lo até o mês 15. `CICLO_ATENDER=0` volta à versão em que o
estoque inicial era livre. Clientes sem nenhum POD nas rotas selecionadas (ex.: BCL PAPER) ficam fora da regra.
O estoque final do mês 15 deve repor o inicial: isso é imposto pela penalidade (1500 USD/t sobre o faltante, maior que a margem de venda), não por uma
restrição rígida. Confira `FALTANTE_NA_REPOSICAO_TON` no `Resumo`. Penalidades muito altas (ex. 50000) pioraram a busca em testes curtos.

**Reposição só nos últimos meses (opcional, `CICLO_REPOR_MESES=3`; o padrão agora é `0` = repor quando quiser):** antes dos últimos 3 meses (meses 1 a 12 de 15) o estoque de cada POD/produto não pode subir
(só pode cair, vendendo o estoque inicial); a reposição fica para os meses 13 a 15. Subir antes paga `CICLO_PEN_ANTECIPADA` (1500 USD/t) -- regra "mole" para a
solução inicial continuar aceita. Variáveis: `CICLO_REPOR_MESES` (0), `CICLO_PEN_ANTECIPADA` (1500); `CICLO_REPOR_MESES=0` desliga (reposição livre em qualquer mês).

Variáveis de ambiente: `CICLO_ATENDER` (2), `CICLO_MESES` (2), `CICLO_PENALIDADE` (1500), `CICLO=0` volta ao estoque fixo. Funciona também com `model_clientes.py` (`$env:CICLO="1"`).

Relatório: aba `Estoque_inicial` (estoque atual x criado pelo modelo x final do mês 15, por POD/produto) e, no `Resumo`,
ESTOQUE_INICIAL_ATUAL_PODS_TON, ESTOQUE_INICIAL_MODELO_PODS_TON, ESTOQUE_FINAL_MES_15_PODS_TON, FALTANTE_NA_REPOSICAO_TON, PCT_ATENDIDA_MES_1/2/3.

**Atenção ao tempo:** neste modelo o solver leva alguns minutos só para "completar" a solução inicial. Execuções de poucos minutos
terminam sem solução (`inf nan`). Use pelo menos 20-30 minutos (`1800`); para uma rodada de verdade, horas. Prefira partir de uma solução
anterior com o mesmo ranking (0.0 0.0), pois a `solucao_inicial.pkl` do pacote foi gerada com 1.0 0.0 e aproveita pouco.

**Atenção com `model_clientes.py`:** ele só aplica os meses 1-2 a 100% se você rodar com `$env:CICLO="1"` (aí `CICLO_ATENDER=2` entra sozinho). Sem isso o estoque inicial é o fixo e o relatório não tem a aba `Estoque_inicial`.
