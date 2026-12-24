# Prédios do Google e da Microsoft no DuckDB

[English](README.md) · **Português**

Projeto 4 do curso. O pedido: analisar um volume grande de dados geoespaciais, rápido, em SQL, com Python e DuckDB. Os dados são a fusão feita pela VIDA do Open Buildings V3 do Google com o Building Footprints da Microsoft, 2,5 bilhões de contornos de prédios em GeoParquet num bucket público do S3, uma pasta por país. O notebook do curso carrega o Brasil inteiro em memória (22 minutos, 141 milhões de linhas), conta os prédios por fonte e depois compara a fusão com o arquivo original do Google dentro de um retângulo de 3 km × 2,3 km em Maseru, no Lesoto.

Refiz as contas do curso e depois fui ver quanto do arquivo cada pergunta precisa ler, se a fusão está limpa e o que a coluna de confiança faz com as contagens.

[Notebook](open_buildings.ipynb)

## O que saiu

- A maior parte das perguntas não precisa dos 18,5 GB. O total de linhas está nos metadados do Parquet. A contagem por fonte só lê `bf_source`, 9,6 MB, e levou 190 s, quase tudo em requisições HTTP aos 146 arquivos. Os arquivos estão ordenados por geohash, então um filtro nas colunas do `bbox` deixa o DuckDB pular row groups: um retângulo em volta de Belo Horizonte toca 318 de 28.291 row groups (1,1%, 205 MB) e devolveu 1,4 milhão de prédios em 22 s, direto do S3.
- As contagens do curso saem iguais (13.561 na fusão, 13.213 no Google V3, 348 sem interseção), mas os 348 são exatamente as linhas com `bf_source = 'microsoft'`: a consulta espacial redescobre a coluna da fonte. A diferença de 35 prédios entre as duas cópias do Google no Lesoto são 74 que saem e 39 que entram, na fronteira, porque a fusão atribui o país pelo centróide, com outro limite.
- A fusão descarta um prédio da Microsoft só quando ele intersecta um do Google. Onde as imagens das duas fontes estão desalinhadas por mais do que a largura de uma casa, o mesmo telhado desenhado pelos dois modelos fica duas vezes. Os prédios da Microsoft a até 1 m de um prédio do Google têm quase a mesma forma que ele (55% com IoU de forma acima de 0,7, contra 21% entre vizinhos do Google), e dentro de cada célula de ~5 km o deslocamento aponta para o mesmo lado (comprimento mediano do vetor médio das direções de 0,80, contra 0,06 nos pares do Google). Movendo os prédios da Microsoft de cada célula pelo vetor dela, de 6 m na mediana, 18% caem sobre um prédio do Google; movendo para o lado oposto, 0,3%. Estimar os vetores com metade dos prédios e contar na outra metade dá a mesma taxa. No Lesoto são pelo menos 14 mil prédios contados duas vezes, 9,5% dos da Microsoft.
- Os prédios da Microsoft não têm confiança nenhuma, então `WHERE confidence >= x` apaga a fonte inteira sem aviso. O Google publica limiares de confiança por célula S2 para 80%, 85% e 90% de precisão estimada e recomenda começar pelo de 90%. Na célula que tem 91% dos prédios do Google no Lesoto, o limiar de 90% é 0,976 e nenhum prédio chega lá. No Brasil, de 35% a 39% dos 136 milhões de prédios do Google passam no limiar de 90% da sua célula, e de 75% a 78% no de 80%.

![Os contornos da Microsoft movidos pelo vetor da célula caem sobre os do Google](figures/shifted-copies.png)

Para um total nacional, as duas coisas são correções pequenas ou questão de definição. Em escala de bairro, que é onde contagem de prédios costuma ser usada (densidade, crescimento, exposição a enchente ou deslizamento), as duas mudam a resposta, e as duas correções são locais: uma deduplicação que leve em conta o deslocamento da célula e o limiar de confiança de cada célula no lugar de um corte fixo.

## Arquivos

| arquivo | conteúdo |
|---|---|
| [open_buildings.py](open_buildings.py) | conexão, filtro no bbox e poda de row groups, a comparação do curso na AOI, casamento das duas cópias do Google, duplicatas deslocadas, limiares de precisão, downloads |
| [test_open_buildings.py](test_open_buildings.py) | 27 testes, sem rede, no extrato e em contornos sintéticos |
| [open_buildings.ipynb](open_buildings.ipynb) | a análise |
| [data/maseru_merged.parquet](data/maseru_merged.parquet), [data/maseru_google_v3.parquet](data/maseru_google_v3.parquet) | os prédios que tocam o retângulo do curso, em cada arquivo (13.561 e 13.213) |
| [data/score_thresholds_s2_level_4.csv](data/score_thresholds_s2_level_4.csv) | limiares de precisão do Google por célula S2 |
| [data/brazil_row_groups.parquet](data/brazil_row_groups.parquet), [data/brazil_columns.csv](data/brazil_columns.csv) | estatísticas por row group e bytes por coluna do Brasil, tirados dos metadados |
| [data/brazil_geohash4.parquet](data/brazil_geohash4.parquet) | prédios do Brasil por geohash de quatro letras, fonte e centésimo de confiança |

O notebook precisa de rede: consulta o S3 e baixa o Lesoto (250 MB) para `~/.cache/open-buildings`, ou para onde `OPEN_BUILDINGS_CACHE` apontar. `python open_buildings.py` refaz o extrato e `python open_buildings.py brazil` as três tabelas do Brasil (a varredura por geohash lê uns 2 GB). Testado com o DuckDB 2.0.1; a extensão espacial se instala sozinha no primeiro uso.

```
python -m pytest projects/04-open-buildings-duckdb
```

Dados: [Google Open Buildings](https://sites.research.google/open-buildings/) (CC BY 4.0 e ODbL), [Microsoft Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints) (ODbL), fundidos pela [VIDA](https://source.coop/vida/google-microsoft-open-buildings); contorno do Lesoto do [geoBoundaries](https://www.geoboundaries.org/) (ODbL).
