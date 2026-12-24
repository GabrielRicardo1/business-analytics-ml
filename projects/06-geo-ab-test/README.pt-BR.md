# Teste A/B em campanha geoespacial

[English](README.md) · **Português**

Projeto 6 do curso. Uma empresa fez uma campanha de marketing digital em várias áreas geográficas e quer saber se a taxa de conversão dependeu da localização de quem recebeu o anúncio. O enunciado pede para escolher, e justificar, entre teste paramétrico e não paramétrico.

Os dados têm 1.000 usuários com grupo (A ou B), latitude, longitude e conversão 0/1. O notebook do curso compara A com B, roda Shapiro-Wilk e Levene para checar as suposições do teste t, passa para o Mann-Whitney porque a normalidade falha, chega a p = 0,59 e conclui que a localização não influencia a conversão.

[Notebook](geo_ab_test.ipynb)

## O que saiu

- A e B não são regiões. Os dois grupos estão espalhados pelo mapa inteiro, com as mesmas distribuições de latitude e longitude (Kolmogorov-Smirnov, p = 0,47 e 0,35): são uma divisão aleatória, como num teste A/B comum de duas versões de anúncio. B converteu 31,6% e A 30,0%, diferença de 1,6 ponto com intervalo de 95% de -4,2 a +7,3 pontos.
- Para responder à pergunta da localização, cruzei cada ponto com os contornos de países do Natural Earth. 670 dos 1.000 usuários estão no mar e 94 na Antártida; latitude e longitude são uniformes no retângulo do mapa, o que põe 34,6% dos pontos acima de 60°, onde fica só 13,4% da superfície da Terra. As coordenadas são sorteadas, então o exercício vale pelo método.
- Por continente (com o oceano como mais uma região), por faixa de 30° de latitude ou numa regressão logística com splines de latitude e longitude, não há evidência de diferença: p de permutação de 0,19 e 0,97 e p do teste da razão de verossimilhança de 0,56. Oceania (60%, 10 usuários) e Europa (20%, 64 usuários) chamam atenção no gráfico, mas um desvio desse tamanho aparece em 32% dos embaralhamentos quando se procura o mais extremo entre oito grupos.
- Sobre a escolha do teste: conversão é uma variável de Bernoulli, a comparação é entre duas proporções, e o teste é o z para duas proporções (o qui-quadrado 2x2), com o exato de Fisher como conferência (p = 0,63). O Shapiro-Wilk rejeita qualquer amostra 0/1. O Levene do scipy centra no mediano, que aqui é 0, e por isso devolve exatamente o p do teste t (0,591619). O Mann-Whitney em 0/1 dá o p do qui-quadrado. Paramétrico ou não, a resposta é a mesma.
- Com 490 e 510 usuários, a comparação A/B só tem 80% de poder para diferenças de 8,4 pontos ou mais; um continente de tamanho mediano (48 usuários) contra o resto precisa de 19 pontos. Detectar 5 pontos pediria 1.377 usuários por grupo.

![Conversão por continente](figures/continents.png)

Para o negócio: nenhum sinal de que a conversão variou com a localização, mas a amostra só enxerga diferenças grandes, e os dados de localização não parecem de clientes reais. Antes de decidir qualquer segmentação geográfica, vale rever como a localização é registrada e definir as regiões e o tamanho de amostra antes da próxima campanha.

## Arquivos

| arquivo | conteúdo |
|---|---|
| [geo_ab.py](geo_ab.py) | leitura, país de cada ponto, teste de duas proporções, poder, testes de permutação, os testes do curso |
| [test_geo_ab.py](test_geo_ab.py) | 14 testes |
| [geo_ab_test.ipynb](geo_ab_test.ipynb) | a análise |
| [data/campaign.csv](data/campaign.csv) | o dataset do curso, sem alteração |
| [data/countries_110m.geojson](data/countries_110m.geojson) | países do Natural Earth 1:110m, só nome e continente, coordenadas com 3 casas |

```
python -m pytest projects/06-geo-ab-test
```

Contornos de países: [Natural Earth](https://www.naturalearthdata.com/), domínio público.
