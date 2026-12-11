# OpsPilot NLP Foundations Lab Notes

## 1. Classical NLP Pipeline
- **Normalization & Tokenization:** Lowercasing, punctuation cleanup, and splitting text into tokens.
- **Stopwords:** Removing high-frequency function words (`the`, `is`, `in`) reduces noise for Bag of Words / TF-IDF, **but** removing negations (`not`, `never`) can invert meaning in semantic search.
- **Stemming vs. Lemmatization:** Stemming chops suffixes heuristically (`studies` → `studi`), whereas lemmatization maps words to valid dictionary base forms (`studies` → `study`, `better` → `good`).
- **POS Tagging & NER:** Assigns grammatical roles (`NOUN`, `VERB`, `ADJ`) and extracts structured entities (`ORG`, `MONEY`, `DATE`, `EMAIL`).

## 2. Sparse vs. Static vs. Contextual Representations
| Representation | Example | Strengths | Limitations |
| :--- | :--- | :--- | :--- |
| **Sparse Vectors** | Bag of Words, TF-IDF, BM25 | Exact keyword/ID matching, interpretable | High-dimensional, no synonym understanding |
| **Static Embeddings** | Word2Vec, GloVe | Compact dense vectors, captures word analogies | Single vector per word (ignores polysemy/context) |
| **Contextual Embeddings** | Transformer encoders | Context-aware meaning, powers semantic RAG | Higher compute cost; still benefits from hybrid keyword search |
