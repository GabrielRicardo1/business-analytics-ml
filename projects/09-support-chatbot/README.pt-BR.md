# Chatbot de suporte com recomendação

[English](README.md) · **Português**

Projeto 9 do curso. Um chatbot de atendimento responde dúvidas de clientes a partir do FAQ de uma loja de varejo (20 perguntas e respostas em dois arquivos .docx) e sugere outras perguntas relacionadas. O app do curso usa Streamlit, LlamaIndex, o modelo de embeddings `all-MiniLM-L6-v2` e o Llama 3.1 rodando no Ollama.

Fiz a versão sem LLM, com a resposta tirada direto do FAQ, e medi a busca com 80 perguntas que escrevi: 60 reescritas das perguntas do FAQ, três para cada par, e 20 que o FAQ não responde.

[Notebook](support_chatbot.ipynb)

## O que saiu

- No app do curso, o banco vetorial não escolhe nada. Cada .docx vira um pedaço só (uns 600 tokens, abaixo do limite de 1.024 do LlamaIndex), e a busca devolve os 2 mais parecidos. Ou seja, toda pergunta recebe o FAQ inteiro, e quem decide a resposta é o LLM. O prompt pede que ele seja pró-ativo e faça recomendações, e o app não tem nenhum ponto em que possa dizer que a resposta não está na base.
- Com cada par indexado separado, o modelo de embeddings do curso, treinado em inglês, põe o par certo em primeiro em 52% das perguntas reescritas (67% indexando pergunta e resposta). O `multilingual-e5-small`, do mesmo porte, chega a 90% e 87%. Um TF-IDF, sem modelo nenhum, faz 67% e 77%.
- O curso embrulha a pergunta num prompt de 37 palavras de instrução. Na primeira mensagem, o `condense_question` repassa esse texto inteiro como consulta da busca. Com o índice por par, o embrulho derruba o acerto de todas as buscas: o e5 cai de 87% para 55%, o MiniLM multilíngue de 80% para 32%.
- A parte difícil é saber quando não responder. Com um limiar de similaridade escolhido em validação cruzada, o e5 responde certo 51% das perguntas, erra 9% e manda para o atendente 20% que tinham resposta no FAQ. Os erros vêm de perguntas sobre um assunto do FAQ cujo detalhe não está lá: "Os pontos do programa de fidelidade expiram?" tem similaridade de 0,902 com o par do cadastro na fidelidade, mais alta que a de 65% das reescritas que acertaram o par.
- As sugestões entram quando ficam a até 0,01 da melhor similaridade. Das 15 perguntas encaminhadas sem necessidade, 10 mostram o par certo no "Você quis dizer". Contando resposta e sugestões, o par certo aparece na tela em 53 das 60 perguntas que têm resposta.

![Similaridade do melhor par por tipo de pergunta, com o limiar](figures/threshold.png)

Para o negócio: com um FAQ deste tamanho, um bot só de busca resolve sozinho perto de metade das dúvidas. O app mostra em qual pergunta do FAQ a resposta se baseou, para o cliente perceber quando o casamento errou. O próximo passo seria uma amostra de perguntas reais com a resposta que o atendente deu. Ela serve para medir a busca com outra coisa que não as minhas reescritas, ajustar o limiar e mostrar quais assuntos o FAQ não cobre.

![Acerto da busca com a pergunta pura e dentro do prompt do curso](figures/retrieval.png)

## O app

```
pip install -r projects/09-support-chatbot/requirements.txt
cd projects/09-support-chatbot
streamlit run app.py
```

Na barra lateral dá para escolher entre o TF-IDF e o e5-small (o modelo baixa uns 470 MB na primeira vez). A resposta vem com a pergunta do FAQ em que se baseou. As sugestões viram botões que mandam aquela pergunta, e abaixo do limiar o bot passa o contato do atendimento. Agradecimentos e cumprimentos são tratados por uma regra antes da busca.

O `SupportBot` aceita uma função `generate(mensagem, pares)`, que recebe a mensagem e os pares recuperados e devolve o texto da resposta. Esse é o lugar de ligar um LLM. Aqui ela não é usada.

## Arquivos

| arquivo | conteúdo |
|---|---|
| [support_bot.py](support_bot.py) | leitura do FAQ, buscas TF-IDF e por embeddings, o bot com limiar e sugestões, métricas e validação cruzada do limiar |
| [app.py](app.py) | o chat em Streamlit |
| [test_support_bot.py](test_support_bot.py) | 16 testes, sem rede (o modelo de embeddings é trocado por um codificador falso) |
| [support_chatbot.ipynb](support_chatbot.ipynb) | a análise |
| [data/FAQ1.docx](data/FAQ1.docx), [data/FAQ2.docx](data/FAQ2.docx) | o FAQ do curso, sem alteração |
| [data/eval_questions.csv](data/eval_questions.csv) | as 80 perguntas de teste, com o par certo de cada uma |
| [requirements.txt](requirements.txt) | o que o app e o notebook pedem além do requirements da raiz (o sentence-transformers instala o torch) |

```
python -m pytest projects/09-support-chatbot
```
