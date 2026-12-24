# Support chatbot with recommendations

**English** · [Português](README.pt-BR.md)

Course project 9. A customer support chatbot answers questions from a retail store's FAQ (20 questions and answers in two .docx files) and suggests related questions. The course app uses Streamlit, LlamaIndex, the `all-MiniLM-L6-v2` embedding model and Llama 3.1 running on Ollama.

I built the version without an LLM, with answers taken straight from the FAQ, and measured the retrieval step with 80 questions I wrote: 60 rewordings of the FAQ questions, three per pair, and 20 the FAQ does not answer.

[Notebook](support_chatbot.ipynb) (in Portuguese)

## Findings

- In the course app the vector store selects nothing. Each .docx becomes a single chunk (about 600 tokens, under LlamaIndex's 1,024 limit), and retrieval returns the top 2. Every question therefore gets the whole FAQ, and the LLM decides the answer. The prompt asks it to be proactive and make recommendations, and the app has no point at which it can say the answer is not in the knowledge base.
- With one index entry per pair, the course's embedding model, trained on English, ranks the right pair first for 52% of the reworded questions (67% when indexing question and answer). `multilingual-e5-small`, the same size, reaches 90% and 87%. A TF-IDF with no model at all gets 67% and 77%.
- The course wraps each question in a 37-word instruction prompt. On the first message `condense_question` passes that whole text on as the retrieval query. With a per-pair index, the wrapper hurts every retriever: e5 drops from 87% to 55%, multilingual MiniLM from 80% to 32%.
- Knowing when not to answer is the hard part. With a similarity threshold picked by cross-validation, e5 answers 51% of questions correctly, gets 9% wrong and hands off 20% that the FAQ did answer. The errors come from questions on a FAQ topic whose specific detail is missing: "Do loyalty points expire?" scores 0.902 against the loyalty sign-up pair, higher than 65% of the rewordings that found their pair.
- Suggestions are shown when they sit within 0.01 of the best similarity. Of the 15 needless handoffs, 10 show the right pair under "Did you mean". Counting answer and suggestions, the right pair is on screen for 53 of the 60 answerable questions.

![Best-pair similarity by question type, with the threshold](figures/threshold.png)

Business takeaway: with a FAQ this size, a retrieval-only bot resolves about half of the questions on its own. The app shows which FAQ question each answer came from, so the customer can tell when the match is wrong. The next step would be a sample of real customer questions with the agent's reply. That would measure retrieval against something other than my rewordings, tune the threshold and show which topics the FAQ is missing.

![Retrieval accuracy with the bare question and inside the course prompt](figures/retrieval.png)

## The app

```
pip install -r projects/09-support-chatbot/requirements.txt
cd projects/09-support-chatbot
streamlit run app.py
```

The sidebar switches between TF-IDF and e5-small (the model downloads about 470 MB on first use). Each answer shows the FAQ question it is based on. Suggestions are buttons that send that question, and below the threshold the bot gives the support contact details instead. Thanks and greetings are handled by a rule before retrieval. The interface text is in Portuguese, like the FAQ.

`SupportBot` takes a `generate(message, entries)` function that receives the message and the retrieved pairs and returns the reply text. That is where an LLM would plug in. It is not used here.

## Files

| file | contents |
|---|---|
| [support_bot.py](support_bot.py) | FAQ loading, TF-IDF and embedding retrieval, the bot with threshold and suggestions, metrics and cross-validated threshold choice |
| [app.py](app.py) | the Streamlit chat |
| [test_support_bot.py](test_support_bot.py) | 16 tests, offline (a stub encoder stands in for the embedding model) |
| [support_chatbot.ipynb](support_chatbot.ipynb) | the analysis |
| [data/FAQ1.docx](data/FAQ1.docx), [data/FAQ2.docx](data/FAQ2.docx) | the course FAQ, unchanged |
| [data/eval_questions.csv](data/eval_questions.csv) | the 80 test questions, each with its right pair |
| [requirements.txt](requirements.txt) | what the app and notebook need on top of the root requirements (sentence-transformers installs torch) |

```
python -m pytest projects/09-support-chatbot
```
