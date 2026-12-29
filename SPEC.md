# ClauseTrace: Specification

ClauseTrace turns contract PDFs into structured data and links every value to the exact clause it came from.

## 1. Problem

Legal and operations teams need key facts from contracts, such as who the parties are, when the agreement starts and which law applies. Reading each contract by hand is slow. Asking an LLM is fast, but it can return a wrong or invented answer that looks correct.

The hard part is not getting an answer. It is knowing which answers can be trusted.

ClauseTrace addresses this by:

1. Requiring a quote from the contract for every extracted value.
2. Checking in code, not with the LLM, that the quote exists in the document.
3. Validating the value, for example that a date is a real date.
4. Sending anything that fails to a person, with the reason shown.

**Known limit:** a real quote proves the text exists. It does not prove the LLM interpreted it correctly. That is why accuracy is measured separately and a person can correct any value.

## 2. Users

| User | Need |
|---|---|
| Reviewer (legal or operations) | See each value beside its source clause, then approve or correct it |
| Developer | Measure accuracy and see whether a prompt or model change made it worse |

## 3. Scope

### Version 1

Five fields:

| Field | Output | Validation |
|---|---|---|
| Parties | List of names | Each name appears in its quote |
| Agreement date | YYYY-MM-DD | Valid date, supported by the quote |
| Effective date | YYYY-MM-DD | Valid date, supported by the quote |
| Governing law | State or country | Name appears in the quote |
| Liability cap | Clause text | Clause appears in the contract |

### Not in version 1

Scanned PDFs (OCR), user accounts, legal advice, contract comparison, search across contracts, Legend export.

## 4. Functional requirements

| ID | Requirement | Accepted when |
|---|---|---|
| F1 | Upload a text-based PDF of up to 10 MB | A valid PDF gets an ID; other files get a clear 4xx error |
| F2 | Extract text and keep page numbers | Every chunk stores its page and position |
| F3 | Extract the five fields with an LLM | Each field returns a value and quote, or "not found" |
| F4 | Verify every quote | A quote missing from the contract is never marked verified |
| F5 | Validate every value | An impossible date such as 2025-02-30 goes to review |
| F6 | Show value, quote, page, status and reason | A reviewer can check a value without searching the PDF |
| F7 | Approve or correct a value | The original AI value is kept beside the correction |
| F8 | Evaluate against labelled contracts | One command prints accuracy for each field |

### Field statuses

| Status | Meaning |
|---|---|
| `verified` | The quote exists and the value passed validation |
| `needs_review` | A check failed; the reason is stored |
| `not_found` | The LLM found no such clause; the reviewer can still add one |
| `approved` | A person accepted the value |
| `corrected` | A person changed the value |

## 5. Quality requirements

- **Reliability:** LLM calls have a timeout and up to 3 tries. One failed field does not fail the whole document.
- **Security:** API keys stay in environment variables. Files are saved under generated IDs, never the uploaded file name. Contract text is treated as data, so instructions inside a contract are not followed.
- **Traceability:** each result stores the model name and prompt version.
- **Testability:** automated tests use a fake LLM, so CI needs no API key.
- **Privacy:** use public contracts only. Uploaded text is sent to an outside LLM provider.

## 6. How it works

```
PDF -> text by page -> chunks -> find likely chunks for each field
    -> LLM returns JSON (value, quote, chunk ID)
    -> check quote -> validate value -> save status -> human review
```

### Quote check

1. Normalize both the quote and the chunk: collapse spaces and line breaks, and standardize quotation marks and dashes.
2. Look for the quote inside the chunk the LLM named.
3. If it is not there, search the whole contract.
4. If it is still missing, set `needs_review` with the reason `quote_not_found`.

Start with exact matching after normalization. Fuzzy matching can accept a changed word such as "not", which may reverse a clause's meaning.

### LLM response format

```json
{
  "found": true,
  "value": "New York",
  "quote": "This Agreement shall be governed by the laws of the State of New York",
  "chunk_id": 14
}
```

## 7. Technology

| Part | Choice | Reason |
|---|---|---|
| API | FastAPI, Pydantic | Already used in GenAI Flow Studio; validates LLM output |
| Database | PostgreSQL, SQLAlchemy | Structured data with clear relationships |
| PDF text | PyMuPDF | Keeps page numbers |
| Retrieval | BM25 keyword search | Simple, explainable and suited to legal terms |
| LLM | Mistral API in JSON mode | Existing client can be adapted |
| Interface | React, TypeScript | Matches the target role |
| Tests and CI | pytest, Ruff, GitHub Actions | Runs on every push |
| Containers | Docker, Docker Compose | Same setup on every machine |
| Image registry | GitHub Container Registry | Works directly with GitHub Actions |

## 8. Data model

- **documents:** id, original_name, status, page_count, created_at
- **chunks:** id, document_id, page, position, text
- **extractions:** id, document_id, field, value, quote, page, status, reason, model, prompt_version
- **reviews:** id, extraction_id, action, old_value, new_value, created_at

## 9. API

| Method | Path | Purpose |
|---|---|---|
| POST | `/documents` | Upload a contract |
| GET | `/documents` | List contracts |
| GET | `/documents/{id}` | Get status and extracted fields |
| POST | `/documents/{id}/extract` | Run or repeat extraction |
| POST | `/extractions/{id}/review` | Approve or correct a value |
| GET | `/health` | Is the API process running? |
| GET | `/ready` | Can the API reach the database? |

## 10. Folder structure

```
clausetrace/
  SPEC.md
  README.md
  docker-compose.yml
  .env.example
  .github/workflows/ci.yml
  k8s/              (phase 2)
  backend/
    Dockerfile
    alembic/
    app/
      main.py
      models.py
      schemas.py
      routes/
      services/
        pdf_parser.py
        retriever.py
        extractor.py
        verifier.py
        validators.py
    tests/
    eval/run_eval.py
  frontend/
    Dockerfile
    src/pages/   (Upload, Review)
```

## 11. Build order

### Day 1: backend

1. Set up the repo, FastAPI and PostgreSQL with Docker Compose. Create tables with Alembic.
2. Build upload and PDF parsing, with page-aware chunks.
3. **Write `verifier.py` and its tests first.** It is the core of the project and needs no LLM.
4. Add BM25 retrieval, using keywords for each field.
5. Add the Mistral call and Pydantic validation of its JSON.
6. Connect the steps and save results.

**Done when:** one contract returns five fields, each with a status.

### Day 2: interface, proof and release

1. Build the upload page and the review page.
2. Bring the test count to 8-10 and finish the CI pipeline (section 14).
3. Run the evaluation on 20 contracts.
4. Write the README with a screenshot, results and limitations.

**If time runs short:** cut interface styling first, then the image scan and publishing, then the liability cap field. Do not cut the verifier, tests, basic CI or evaluation.

## 12. Tests

1. An exact quote is verified.
2. A quote with different spacing or line breaks is verified.
3. An invented quote goes to review.
4. A quote with one word changed goes to review.
5. An impossible date goes to review.
6. A missing clause returns `not_found`.
7. Invalid JSON from the LLM does not crash extraction.
8. A non-PDF upload is rejected.
9. A correction keeps the original value.
10. An instruction hidden in a contract cannot make an invented quote pass.

## 13. Evaluation

**Data:** CUAD, a public dataset of 510 contracts with expert labels. Check its licence and credit it in the README.

**Method**

1. Use 10 contracts to improve prompts.
2. Pick 20 different contracts at random for the final score. Do not tune on them.
3. Record the contract IDs, model and prompt version.

**Report**

| Metric | Question it answers |
|---|---|
| Accuracy by field | How often is the value right, including correct "not found" results? |
| Verified accuracy | When the system says `verified`, how often is it right? |
| Review rate | How much work is left for a person? |
| Missed clauses | How often does it say "not found" when the clause exists? |

Verified accuracy matters most, because those are the values people will trust. Twenty contracts is a small sample, so report counts as well as percentages.

## 14. DevOps

### Phase 1: part of the 2-day build

| Item | What to do | Accepted when |
|---|---|---|
| Docker | One image each for the API and interface; run the API as a non-root user | Both images build from a clean clone |
| Docker Compose | Start the API, interface and PostgreSQL together | `docker compose up` starts everything |
| Migrations | Manage tables with Alembic | A new database is set up with one command |
| CI pipeline | Run on every push and pull request | A failing check marks the pull request as failed |
| Secrets | Keep keys in `.env`, commit only `.env.example` | No key appears in the repo or its history |
| Health checks | Add `/health` and `/ready` | `/ready` returns 503 when the database is down |
| Logs | Write JSON logs with a request ID, duration and status | One request can be followed through the logs |

Do not log contract text or API keys.

**CI pipeline**

```
lint (Ruff) -> tests (pytest + PostgreSQL) -> build images -> scan images (Trivy)
    -> on main only: publish to GitHub Container Registry
```

Tag images with the Git commit ID, so every image can be traced to its code and an older version can be restored.

### Phase 2: after applying

1. **Deploy a live demo.** Use sample contracts, disable public uploads or add a login, and set a spending limit on the API key.
2. **Kubernetes:** run it locally with kind, using a Deployment, Service, ConfigMap, Secret, and liveness and readiness probes.
3. **Monitoring:** use Prometheus and Grafana to track request time, errors, LLM failures and review rate.
4. **Terraform:** create the cloud resources from code.

List a tool on a resume only after using it in this project.

## 15. Definition of done

- [ ] A new user can run it with `docker compose up`, following the README
- [ ] Five fields are extracted with quotes and page numbers
- [ ] No unsupported quote is marked `verified` in the tests
- [ ] Lint, tests and image builds pass in GitHub Actions
- [ ] Results on 20 contracts are published, including failures
- [ ] The README explains where AI tools helped and how their code was checked
- [ ] The author can explain every file without notes
