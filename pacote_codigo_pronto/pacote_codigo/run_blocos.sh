#!/bin/bash
# Roda o modelo em blocos de ate 2h, cada um partindo da melhor solucao do anterior.
# Para quando 3 blocos seguidos tiverem o mesmo lucro, ou quando o PRAZO (opcional) chegar.
# Uso: ./run_blocos.sh NOME K ALPHA GAMMA TAXA_ROLLBACK [SOLUCAO_INICIAL.pkl|-] [PRAZO "AAAA-MM-DD HH:MM"]
#  ALPHA/GAMMA = ranking de rotas:  score = (1-GAMMA)*(ALPHA*capacidade + (1-ALPHA)*n_locais) + GAMMA*frete_baixo
#   fase A (por carga):            ALPHA=1.0 GAMMA=0.0
#   fase B (mais destinos):        ALPHA=0.5 GAMMA=0.0
#  TAXA_ROLLBACK = penalidade por mes de atraso, como fracao do preco (0.005 = 0,5%)
NAME=$1; K=$2; AL=$3; GA=$4; export RB_RATE=$5; PREV=${6:--}; PRAZO=$7
OUT=resultados_$NAME; mkdir -p $OUT; L=(); i=0
[ -n "$PRAZO" ] && DEADLINE=$(date -d "$PRAZO" +%s)
while true; do
  TL=7200
  if [ -n "$DEADLINE" ]; then
    REM=$((DEADLINE-$(date +%s)-420))            # 7 min de folga para gerar o relatorio
    [ $REM -lt 900 ] && { echo "prazo atingido" | tee -a $OUT/progresso.txt; break; }
    [ $REM -lt $TL ] && TL=$REM
  fi
  i=$((i+1)); ARGS=($K $TL $AL $GA ${NAME}_b$i); [ "$PREV" != "-" ] && ARGS+=($PREV)
  python3 -u model.py "${ARGS[@]}" > $OUT/log_bloco$i.txt 2>&1
  cp sol_${NAME}_b$i.pkl $OUT/solucao_bloco$i.pkl
  python3 report_rb.py $K $OUT/resultado_bloco$i.xlsx ${NAME}_b$i > $OUT/resumo_bloco$i.txt 2>&1
  l=$(grep '^LUCRO_FINAL' $OUT/resumo_bloco$i.txt | awk '{printf "%.0f",$2}'); L+=("$l"); PREV=sol_${NAME}_b$i.pkl
  echo "bloco $i concluido $(date +%H:%M) lucro=$l" | tee -a $OUT/progresso.txt
  n=${#L[@]}
  if [ $n -ge 3 ] && [ "${L[$n-1]}" == "${L[$n-2]}" ] && [ "${L[$n-2]}" == "${L[$n-3]}" ]; then
    echo "PARADA: 3 blocos iguais (lucro=$l)" | tee -a $OUT/progresso.txt; break; fi
done
