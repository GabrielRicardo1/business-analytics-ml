# Template do processo de machine learning

[English](README.md) · **Português**

O curso apresenta um roteiro de 15 etapas para construir um classificador, aplicado a "prever se uma máquina industrial precisa de manutenção a partir de 178 leituras de sensores IoT", com dados que diz serem fictícios. O arquivo é a base Epileptic Seizure Recognition da UCI, na mesma ordem e com os mesmos valores, sem a coluna que identifica a gravação: 500 gravações de EEG de 23,6 s (Andrzejak et al., 2001), cada uma cortada em 23 janelas de um segundo. A "manutenção" é a classe de crise epiléptica.

Segui as 15 etapas do curso, usando a gravação de cada janela.

![Uma gravação de cada classe](figures/one-recording-per-class.png)

## Resultados

| | curso | aqui |
|---|---|---|
| divisão | janelas sorteadas, sem semente: 100% das janelas de teste têm irmãs da mesma gravação no treino | por gravação (350/75/75), estratificada pela classe |
| regressão logística | 178 leituras cruas, AUC 0,55 | AUC na validação de 0,51 com as leituras cruas; 0,994 com seis resumos de amplitude |
| balanceamento | undersampling 50/50 | nenhum: o undersampling descarta 60% do treino, dá a mesma AUC e só desloca o limiar |
| seleção | fica com o XGBoost otimizado mesmo com AUC menor que o padrão | bootstrap por gravação: XGBoost e regressão logística com seis atributos não se separam; a busca melhora 0,001 |
| avaliação | métricas por janela com limiar 0,5 | AUC no teste de 0,990 no XGBoost e 0,986 na regressão logística com seis atributos, alarmes falsos por hora e decisão por gravação |

- **Por que o modelo linear falha.** Cada coluna é uma posição na janela e a onda começa em qualquer ponto: a média de cada posição é perto de zero nas duas classes, e o que separa a crise é o espalhamento, cinco vezes maior. Com o desvio padrão, o comprimento da linha e mais quatro resumos, a regressão logística chega a AUC 0,994 na validação, perto do XGBoost (0,996). No teste, a regressão logística fica em 0,986 e o XGBoost em 0,990.
- **Separar por gravação muda pouco aqui.** A validação cruzada vai de 0,9956 (janelas embaralhadas) para 0,9947 (gravações separadas). A hipótese de vazamento grande não se confirmou: a amplitude da crise é parecida entre gravações.
- **Onde estão os erros.** Quase todos os alarmes falsos vêm de registros da zona epileptogênica fora da crise (6,4% das janelas dessa classe); nos voluntários saudáveis, zero.
- **Alarmes por hora.** Especificidade de 98,3% por janela vira 60 alarmes falsos por hora num monitor que avalia uma janela por segundo. Subir o limiar a 0,99 ainda deixa 23 por hora e derruba o recall para 0,60. Decidindo por gravação (alarme com duas janelas ou mais acima de 0,5), as 15 gravações de crise do teste são detectadas e uma das 60 sem crise dispara.

![Média e desvio padrão de cada posição da janela](figures/mean-vs-spread.png)

![Recall contra alarmes falsos por hora](figures/recall-vs-false-alarms.png)

## Dados

`data/epileptic_seizure_windows.csv.gz` é a base da UCI (Epileptic Seizure Recognition, ID 388, CC BY 4.0) com a coluna `window_id`, no formato `X<posição>.<gravação>`. A UCI tirou a base do ar; a cópia veio de um espelho no GitHub e foi conferida contra o `dataset.csv` do curso: mesmas 11.500 linhas na mesma ordem, mesmos valores, e o alvo do curso é `y == 1`. Fonte original: R. G. Andrzejak et al., *Physical Review E* 64, 061907 (2001).

## Arquivos

| arquivo | conteúdo |
|---|---|
| `eeg_windows.py` | carga, divisão por gravação, atributos de amplitude, métricas, alarmes por hora, bootstrap |
| `ml_process_template.ipynb` | as 15 etapas |
| `test_eeg_windows.py` | 6 testes |

O notebook leva de 15 a 40 minutos conforme a máquina (a busca de hiperparâmetros é a parte mais lenta) e grava o modelo em `models/`, fora do git.
