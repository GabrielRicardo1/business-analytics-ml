# Crypto news sentiment

**English** · [Português](README.pt-BR.md)

Project 12 of the course. The goal is to label a piece of news about blockchain or crypto as positive, neutral or negative, so an investor gets a read on market mood. The course fine-tunes a pretrained BERT on its own dataset and serves it in a Streamlit app.

The dataset has 138 short Portuguese sentences written for the course (50 positive, 48 negative, 40 neutral), all with the same date. The course notebook fine-tunes `bert-base-uncased`, keeps only the rows langid detects as Portuguese, splits 80/20 without a seed and reports 46.2% test accuracy.

[Notebook](crypto_sentiment.ipynb) (in Portuguese)

## What came out

- The course model is an English BERT whose tokenizer strips accents; it splits Portuguese words into 2.46 pieces on average ("adoção" becomes `ad ##oca ##o`), against 1.45 for BERTimbau. Its 46.2% comes from 26 test sentences, a 95% interval of 29% to 65% that includes always guessing the most common class (36.2%).
- With 5-fold cross-validation, every sentence is predicted by a model that did not see it. The course recipe gets 44% (33% to 54% across folds); its edge over the majority class is +8 points with a paired interval of -3 to +19, so it cannot be told apart from guessing.
- Same recipe, BERTimbau as the starting point: 70%, +26 points. Two off-the-shelf sentiment models used with no training at all tie with it: FinBERT-PT-BR (financial news, Portuguese) at 70% and a multilingual XLM-R at 73%.
- Fine-tuning FinBERT-PT-BR on the course sentences, keeping its classifier with the rows reordered to the course's classes, gives 78% (95% interval 71% to 84%), 8.7 points above the same model untrained (paired interval +1.4 to +16). It is the best of seven models scored on the same folds, so the figure is slightly optimistic; with 138 sentences any accuracy here carries an interval about 14 points wide.
- The language filter drops 9 sentences, all of them Portuguese (langid reads them as Galician). The course cleaning removes every digit, turning "100 mil dólares" into "mil dólares".
- Part of the ceiling is the labels: 11 of the 20 most similar sentence pairs have different labels, and the 9 sentences the three best models all miss are ones where the label is arguable ("O futuro das criptomoedas depende de regulamentações claras" is labelled negative).
- On 14 probe sentences I wrote outside the dataset's style (negation, moves with numbers, portal-style headlines), the fine-tuned BERTimbau calls "Bitcoin cai 20% em uma semana" positive: "Bitcoin" shows up in 11 positive sentences and 4 negative ones. Both FinBERT models get 12 of 14. These probes check behaviour; they do not estimate accuracy.

![Out-of-sample accuracy of each model](figures/models.png)

For the business: with Portuguese text the starting model matters more than the fine-tuning, and fine-tuning pays off when it starts from a model that already knows financial sentiment. These 138 synthetic sentences say nothing about whether sentiment moves prices; that needs dated real headlines, a hand-checked sample and a comparison of the daily index with returns.

## The app

The app scores each headline as P(positive) - P(negative), from -1 to +1, and averages a batch into one index. The course gauge showed the confidence of the predicted class painted red to green, so a confidently negative sentence came out green. Interface in PT-BR (default) or EN; the choice is kept in the URL (`?lang=en`).

![The app with five headlines](figures/app.png)

```
pip install -r projects/12-crypto-sentiment/requirements.txt
cd projects/12-crypto-sentiment
python train_final.py       # fine-tunes FinBERT-PT-BR on the 138 sentences, ~5 min on CPU, saves to model/
streamlit run app.py
```

## Files

| file | contents |
|---|---|
| [sentiment.py](sentiment.py) | loading, both cleanings, language detection, folds, metrics, paired bootstrap, fine-tuning loop, zero-shot models, sentiment index |
| [run_cv.py](run_cv.py) | out-of-fold predictions for every model and the probe predictions (caches each fold) |
| [train_final.py](train_final.py) | final model for the app |
| [app.py](app.py), [app_text.py](app_text.py) | Streamlit app and its PT-BR/EN strings |
| [test_crypto_sentiment.py](test_crypto_sentiment.py) | 17 tests; the ones that need langid, torch or transformers are skipped without them |
| [crypto_sentiment.ipynb](crypto_sentiment.ipynb) | the analysis, reading the saved predictions |
| [data/headlines.csv](data/headlines.csv) | the course dataset, unchanged |
| [data/probes.csv](data/probes.csv) | the 14 probe sentences |
| [data/predictions.csv](data/predictions.csv), [data/probe_predictions.csv](data/probe_predictions.csv) | saved predictions |

```
python -m pytest projects/12-crypto-sentiment
python projects/12-crypto-sentiment/run_cv.py --repeats 1    # about 1.5 h on CPU
```

Models: [BERTimbau](https://huggingface.co/neuralmind/bert-base-portuguese-cased) (MIT; the safetensors revision is pinned because the main branch only has a pre-1.6 pickle), [FinBERT-PT-BR](https://huggingface.co/lucas-leme/FinBERT-PT-BR) (Apache 2.0), [twitter-xlm-roberta-base-sentiment](https://huggingface.co/cardiffnlp/twitter-xlm-roberta-base-sentiment), [bert-base-uncased](https://huggingface.co/google-bert/bert-base-uncased) (Apache 2.0).
