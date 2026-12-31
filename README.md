<img src="app/static/ikon.svg" alt="" width="64">

# Paper Assistant

Ask a research paper a question in Turkish and see the sentence in the PDF that the answer comes from.

![The home page: question cards on top and the library of papers below](docs/home.png)

Most AI papers are in English, and it takes time to find one detail in 20 pages. Paper Assistant reads the PDF, answers in Turkish or English and marks the source on the page. Everything runs on your own computer, with no paid service.

- **Six papers included:** Transformer, BERT, RAG, LoRA, Chain of Thought and ReAct.
- **Your own PDFs:** drop a paper on the window and ask about it.
- **One paper or all of them:** "What is the difference between BERT and LoRA?" searches both papers.
- **Follow-up questions:** "And the dropout rate?" keeps the topic of the last question.
- **Says when it does not know:** if the papers do not have the answer, it says so. If a number in the answer is not in the source, you get a warning.

![An answer with page numbers, and the marked sentence in the PDF](docs/answer.png)

## About this repository

This repository has the PDF reader, the library, the model manager, the server and the interface. The search and answer engine is not public, so the app does not start from this repository alone. The screenshots show the full app.

## How it works

1. **Read:** PyMuPDF gives the text with its place on the page. The reader follows two-column pages, finds section titles by font size and weight, and leaves out the reference list (`app/makale.py`).
2. **Search:** a local model turns the Turkish question into an English search query. Search by meaning (EmbeddingGemma 300M) and by words (BM25) are combined.
3. **Answer:** Gemma 4 E2B writes a short answer from the five best passages only, with llama.cpp on the CPU.
4. **Check:** code checks the source numbers and the numbers in the answer. If the model starts to repeat itself, the answer is stopped and written again.
5. **Mark:** the closest sentence in the source is found and marked on the PDF page.

## Accuracy

The questions are in Turkish and every answer was checked by hand.

- 18 of 21 questions were right on the first try. The app had not seen these questions before.
- 21 of 24 questions that were used during development were right.

Known limits: numbers that are only in a table or a figure can be missed or read from the wrong column. The marked sentence is the closest one, and sometimes it is not the exact proof.

The questions are in `eval`. The tests for the PDF reader run with `python -m pytest tests`.

## Papers and fonts

The papers are not in this repository. The app downloads them from arXiv, and they belong to their authors. The fonts are Bricolage Grotesque and Figtree (SIL Open Font License).
