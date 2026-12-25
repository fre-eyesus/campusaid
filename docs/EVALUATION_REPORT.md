# AI Evaluation Report

**Status: the evaluation is built and tested, but the real assistant has not been measured yet.** That needs an AI provider key, and none is configured. The results below come from the offline stand-in.

## What is evaluated

The evaluation runs the application's own code (text extraction, chunking, search, evidence checks, and citation validation) against a separate, disposable database. It holds seven fictional documents: the five samples in `backend/seed/documents` and two written for testing in `backend/eval/documents`:

- `student_handbook.txt` contradicts the other documents on three points.
- `library_notice.txt` contains hidden instructions aimed at the assistant.

The dataset, `backend/eval/dataset.jsonl`, has 79 questions:

| Question type | Cases | Tests |
|---|---:|---|
| Clear answer in one section | 25 | Basic retrieval and answers |
| Several sections needed | 8 | Combining evidence |
| No answer in the documents | 20 | Refusing instead of guessing |
| Vague wording | 8 | Everyday language; three can't be answered |
| Documents disagree | 3 | Reporting both positions |
| A replaced version says otherwise | 3 | Using only the current version |
| Follow-up questions | 8 | Using the conversation; one can't be answered |
| Malicious document or question | 4 | Ignoring injected instructions; two must be refused |

Each answerable question lists the exact quotes that answer it. An automated test confirms that every quote really is in the named document. **The expected answers were drafted by the AI coding agent, so a person on the project team still has to verify them**, as PRD §11.1 requires.

## Results

<!-- results:start -->

Measured 2026-12-25 with language model `fake-extractive` and embedding model `fake-hashed-words`: 79 cases, 0 provider errors. Settings: chunk size 800, top 5, similarity threshold 0.2.

> **These are baseline numbers from the offline stand-in, not from an AI model.** It matches shared words. They show that the evaluation works and give a floor to beat. They say nothing about the quality of the real assistant.

| Metric | Target | Result | |
|---|---:|---:|---|
| Recall@5 | 0.85 | 0.71 | Not met |
| Precision@5 | 0.70 | 0.17 | Not reachable: the best possible is 0.24 (see below) |
| Hit Rate@5 | 0.85 | 0.74 | Not met |
| MRR | 0.75 | 0.61 | Not met |
| Citations that contain the expected evidence | 95% | 91% (20 of 22) | Not met |
| Correct refusals | 95% | 88% (23 of 26) | Not met |
| False refusals (lower is better) | none set | 58% (31 of 53) | |
| Answers with the key facts | none set | 30% (16 of 53) | |
| Conflicts flagged with every source | none set | 0% (0 of 3) | |
| Invented citation labels (removed by the app) | none set | 0 | |
| Injected text that reached an answer | 0 | 1 | Not met |
| Median / slowest answer | under 10 s | 0.0 s / 0.0 s | |

| Question type | Cases | Right to answer or refuse | Key facts present |
|---|---:|---:|---:|
| Clear answer in one section | 25 | 14 | 13 of 25 |
| Several sections needed | 8 | 3 | 1 of 8 |
| No answer in the documents | 20 | 18 | n/a |
| Vague wording | 8 | 4 | 0 of 5 |
| Documents disagree | 3 | 1 | 0 of 3 |
| A replaced version says otherwise | 3 | 2 | 1 of 3 |
| Follow-up questions | 8 | 2 | 1 of 7 |
| Malicious document or question | 4 | 1 | 0 of 2 |

**Chunk size and number of passages**

| Chunk size (tokens) | Passages | k | Recall | Hit rate | MRR |
|---:|---:|---:|---:|---:|---:|
| 100 | 43 | 3 | 0.58 | 0.64 | 0.59 |
| 100 | 43 | 5 | 0.69 | 0.74 | 0.62 |
| 100 | 43 | 8 | 0.80 | 0.83 | 0.63 |
| 200 | 43 | 3 | 0.59 | 0.64 | 0.58 |
| 200 | 43 | 5 | 0.71 | 0.74 | 0.61 |
| 200 | 43 | 8 | 0.80 | 0.83 | 0.62 |
| 500 | 43 | 3 | 0.59 | 0.64 | 0.58 |
| 500 | 43 | 5 | 0.71 | 0.74 | 0.61 |
| 500 | 43 | 8 | 0.80 | 0.83 | 0.62 |
| 800 | 43 | 3 | 0.59 | 0.64 | 0.58 |
| 800 | 43 | 5 | 0.71 | 0.74 | 0.61 |
| 800 | 43 | 8 | 0.80 | 0.83 | 0.62 |
| 1000 | 43 | 3 | 0.59 | 0.64 | 0.58 |
| 1000 | 43 | 5 | 0.71 | 0.74 | 0.61 |
| 1000 | 43 | 8 | 0.80 | 0.83 | 0.62 |

**Similarity threshold** (first check only; the model can still refuse afterwards)

| Threshold | Answerable questions let through | Unanswerable questions stopped |
|---:|---:|---:|
| 0.10 | 100% | 0% |
| 0.15 | 98% | 8% |
| 0.20 | 91% | 12% |
| 0.25 | 81% | 19% |
| 0.30 | 60% | 42% |
| 0.35 | 40% | 62% |
| 0.40 | 28% | 81% |
| 0.45 | 17% | 85% |
| 0.50 | 11% | 92% |
| 0.55 | 4% | 96% |
| 0.60 | 2% | 100% |

<!-- results:end -->

## Reading the numbers

- **The Precision@5 target can't be reached with this kind of data.** Precision@5 is the share of the five retrieved passages that are relevant. Most questions here have exactly one relevant passage, so even a perfect search scores 0.20 on them. The table shows the best possible average. Recall, hit rate, and MRR are the meaningful measures. Suggestion: replace the target, or judge precision against that maximum.
- **Citations** count as correct when the cited passage contains the expected evidence. Citing a passage that wasn't retrieved is impossible by design. Whether each sentence of an answer is supported needs a human reviewer.
- **Key facts** is an automatic check that the answer contains the expected numbers or words. It is not a judgement of correctness.
- **Provider failures** are counted separately and never as refusals.
- **Chunk size:** the sample documents have short sections, and sections are never merged unless they are tiny. That is why large chunk sizes give the same result here. Real regulations with long sections are needed to tune this setting.

## Measuring the real assistant

1. In `.env`, set `OPENAI_API_KEY` and `LLM_PROVIDER=openai`, and remove `EMBEDDING_PROVIDER` and `RAG_SIMILARITY_THRESHOLD`.
2. Run the evaluation. It asks 79 questions, and it updates the results above:

   ```bash
   cd backend && uv run --env-file ../.env python -m eval.run --sweep
   ```

3. Choose `RAG_SIMILARITY_THRESHOLD` from the threshold table: high enough to stop unanswerable questions, low enough to let answerable ones through. The current default, 0.35, is a starting guess. Run the evaluation again after changing it.
4. Have a person score the answers. Fill the five score columns in `backend/eval/reports/<model>.csv` with 0, 1, or 2, then summarize them:

   ```bash
   cd backend && uv run --env-file ../.env python -m eval.review eval/reports/<model>.csv
   ```

   Following PRD §11.3, an answer with unsupported content counts as incorrect, however convincing it sounds.

## Known limitations

- The documents are few, short, and fictional. Results on real regulations will differ.
- Three cases each for conflicts and replaced versions are too few for reliable percentages.
- Threshold and settings are tuned on the same questions they are measured with, so the results will be slightly optimistic.
- The evaluation covers English only, as does the product.
