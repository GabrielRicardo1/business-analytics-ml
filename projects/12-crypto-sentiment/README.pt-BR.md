# Sentimento de notícias sobre cripto

[English](README.md) · **Português**

Projeto 12 do curso. A ideia é classificar uma notícia sobre blockchain ou criptomoedas como positiva, neutra ou negativa, para dar ao investidor uma leitura do humor do mercado. O curso faz o ajuste fino de um BERT pré-treinado com um dataset próprio e põe o modelo num app Streamlit.

O dataset tem 138 frases curtas em português escritas para o curso (50 positivas, 48 negativas, 40 neutras), todas com a mesma data. O notebook do curso afina o `bert-base-uncased`, fica só com as linhas que o langid detecta como português, separa 80/20 sem semente e chega a 46,2% de acurácia no teste.

[Notebook](crypto_sentiment.ipynb)

## O que saiu

- O modelo do curso é um BERT em inglês cujo tokenizador tira os acentos; ele quebra cada palavra em português em 2,46 pedaços, em média ("adoção" vira `ad ##oca ##o`), contra 1,45 do BERTimbau. Os 46,2% vêm de 26 frases de teste, um intervalo de 95% de 29% a 65%, que inclui chutar sempre a classe mais comum (36,2%).
- Com validação cruzada de 5 folds, toda frase é prevista por um modelo que não a viu. A receita do curso fica em 44% (de 33% a 54% entre os folds); a vantagem sobre a classe majoritária é de 8 pontos, com intervalo pareado de -3 a +19, então não dá para separá-la do chute.
- A mesma receita partindo do BERTimbau dá 70%, 26 pontos a mais. Dois modelos de sentimento prontos, usados sem treino nenhum, empatam com ele: o FinBERT-PT-BR (notícias financeiras em português) com 70% e um XLM-R multilíngue com 73%.
- Afinar o FinBERT-PT-BR nas frases do curso, mantendo a camada de classificação dele com as linhas reordenadas para as classes do curso, dá 78% (intervalo de 95% de 71% a 84%), 8,7 pontos acima do mesmo modelo sem treino (intervalo pareado de +1,4 a +16). É o melhor de sete modelos avaliados nos mesmos folds, então o número é um pouco otimista; com 138 frases, qualquer acurácia aqui tem um intervalo de uns 14 pontos de largura.
- O filtro de idioma descarta 9 frases, todas em português (o langid lê como galego). A limpeza do curso apaga todos os dígitos e transforma "100 mil dólares" em "mil dólares".
- Parte do teto vem dos rótulos: 11 dos 20 pares de frases mais parecidas têm rótulos diferentes, e as 9 frases que os três melhores modelos erram juntos têm rótulo discutível ("O futuro das criptomoedas depende de regulamentações claras" está como negativa).
- Em 14 frases de sonda que escrevi fora do estilo do dataset (negação, altas e quedas com número, manchetes no formato de portal), o BERTimbau afinado chama "Bitcoin cai 20% em uma semana" de positiva: "Bitcoin" aparece em 11 frases positivas e 4 negativas. Os dois FinBERT acertam 12 de 14. As sondas servem para ver comportamento, não para estimar acurácia.

![Acurácia fora da amostra de cada modelo](figures/models.png)

Para o negócio: com texto em português, o modelo de partida importa mais que o ajuste fino, e o ajuste fino compensa quando parte de um modelo que já entende sentimento financeiro. Essas 138 frases sintéticas não dizem nada sobre o sentimento mexer no preço; para isso seriam necessárias manchetes reais com data, uma amostra conferida à mão e a comparação do índice diário com os retornos.

## O app

O app calcula para cada manchete P(positiva) - P(negativa), de -1 a +1, e resume um lote num índice médio. O gauge do curso mostrava a confiança da classe prevista pintada de vermelho a verde, então uma frase negativa com muita confiança aparecia verde. Interface em PT-BR (padrão) ou EN; a escolha fica na URL (`?lang=en`).

![O app com cinco manchetes](figures/app.png)

```
pip install -r projects/12-crypto-sentiment/requirements.txt
cd projects/12-crypto-sentiment
python train_final.py       # afina o FinBERT-PT-BR nas 138 frases, ~5 min na CPU, salva em model/
streamlit run app.py
```

## Arquivos

| arquivo | conteúdo |
|---|---|
| [sentiment.py](sentiment.py) | leitura, as duas limpezas, detecção de idioma, folds, métricas, bootstrap pareado, laço de fine-tuning, modelos sem treino, índice de sentimento |
| [run_cv.py](run_cv.py) | previsões fora da amostra de cada modelo e das sondas (guarda cada fold em cache) |
| [train_final.py](train_final.py) | modelo final do app |
| [app.py](app.py), [app_text.py](app_text.py) | app Streamlit e os textos em PT-BR e EN |
| [test_crypto_sentiment.py](test_crypto_sentiment.py) | 17 testes; os que dependem de langid, torch ou transformers são pulados sem eles |
| [crypto_sentiment.ipynb](crypto_sentiment.ipynb) | a análise, lendo as previsões salvas |
| [data/headlines.csv](data/headlines.csv) | o dataset do curso, sem alteração |
| [data/probes.csv](data/probes.csv) | as 14 frases de sonda |
| [data/predictions.csv](data/predictions.csv), [data/probe_predictions.csv](data/probe_predictions.csv) | previsões salvas |

```
python -m pytest projects/12-crypto-sentiment
python projects/12-crypto-sentiment/run_cv.py --repeats 1    # cerca de 1,5 h na CPU
```

Modelos: [BERTimbau](https://huggingface.co/neuralmind/bert-base-portuguese-cased) (MIT; a revisão em safetensors está fixada porque o branch principal só tem um pickle anterior ao torch 1.6), [FinBERT-PT-BR](https://huggingface.co/lucas-leme/FinBERT-PT-BR) (Apache 2.0), [twitter-xlm-roberta-base-sentiment](https://huggingface.co/cardiffnlp/twitter-xlm-roberta-base-sentiment), [bert-base-uncased](https://huggingface.co/google-bert/bert-base-uncased) (Apache 2.0).
