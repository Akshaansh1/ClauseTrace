# ClauseTrace

ClauseTrace reads a contract PDF, extracts five key facts, and links every value to the exact
clause it came from. A quote that is not in the contract is never marked as verified.

**Live site:** <https://clausetrace-prl3.onrender.com>. You need an invite code to create an account.
After a quiet period, the first visit takes about a minute while the free server wakes up.

![The review page: each value beside its source clause, with two fields flagged for review](docs/review-page.png)

*A made-up contract with scripted answers, not real AI output, to show each kind of result: the "Texas"
quote is invented and 2021-02-30 is not a real date.*

## Why

An LLM can answer questions about a contract in seconds, but it can also return an invented answer
that looks right. ClauseTrace shows which answers can be trusted:

1. The LLM must return a quote for every value.
2. Code, not the LLM, checks that the quote is in the contract.
3. Code checks the value, for example that a date is real and appears in the quote.
4. Anything that fails goes to a person, with the reason.

**Known limit:** a real quote proves that the text exists. It does not prove that the LLM understood
it. That is why accuracy is measured separately, and why a person can correct any value.

## Run it

You need Docker and an API key from one of these services:

- [Google Gemini](https://aistudio.google.com) (the default). It has a free tier.
- [Mistral](https://console.mistral.ai). It needs prepaid API credit. Set `LLM_PROVIDER=mistral`.

```sh
cp .env.example .env      # then put your key in .env
docker compose up
```

Open <http://localhost:8080>. The API's own documentation is at <http://localhost:8000/docs>.

**Use public contracts only.** The contract's text is sent to the AI service, and Google may use text
sent on the free tier to improve its products. The ports accept connections from your own computer
only. Before opening them to others, serve the site over HTTPS and set `COOKIE_SECURE=true`.

Create an account on the first page. Each person sees only their own contracts.

Requests are spaced out to respect the free tier, so one contract takes about 30 seconds or longer.
Set `LLM_REQUESTS_PER_MINUTE` to match your account's limit.

## Put it online

This uses the free plans of [Neon](https://neon.com) (database) and [Render](https://render.com)
(everything else). [render.yaml](render.yaml) holds the settings, and the main [Dockerfile](Dockerfile)
puts the website and the API in one container.

1. In Neon, create a project in the Singapore region. Copy its **direct** connection string, with
   connection pooling switched off.
2. In Render, choose **New > Blueprint** and select this repository. Paste the connection string as
   `DATABASE_URL`, and your key as `GEMINI_API_KEY`.
3. When it is live, copy `SIGNUP_CODE` from the service's **Environment** page. People need this invite
   code to create an account.

After that, every push to `main` is deployed once CI has passed. To use another region, change it in
both Neon and `render.yaml`.

**Limits of the free plan:** the site sleeps after 15 minutes without visitors, and the next visit takes
about a minute. Uploaded PDF files are lost when it sleeps. The app does not need them again: the
contract's text and the results are in the database.

## How it works

![Workflow: a PDF is uploaded and split into chunks, the AI proposes a value and a quote for each field, code checks both, and a person reviews the result](docs/workflow.png)

The same steps in short:

```
PDF -> text by page -> chunks -> BM25 search finds likely chunks for each field
    -> LLM returns JSON (value, quote, chunk ID)
    -> check quote -> check value -> save status -> human review
```

| File in `backend/app/services` | Job |
|---|---|
| `pdf_parser.py` | Splits the PDF into chunks that remember their page |
| `fields.py` | The five fields: search keywords and questions |
| `retriever.py` | BM25 keyword search |
| `llm.py` | Calls Gemini or Mistral, and spaces out the requests |
| `extractor.py` | The prompt, the retries, and the steps for one field |
| `verifier.py` | Finds the quote in the contract. **Start reading here** |
| `validators.py` | Checks dates, names, places and clauses |
| `pipeline.py` | Runs all five fields and saves the results |

### Accounts

The specification leaves accounts out of version 1. They were added later, on request.

| Part | How it works |
|---|---|
| Passwords | Hashed with Argon2id and a new random salt for each one, in `services/passwords.py`. The password itself is never stored or logged |
| Sessions | A random token in a cookie that page scripts cannot read. The database holds only a hash of it. It lasts 7 days, or until sign-out |
| Privacy | Every query checks the owner. Someone else's contract looks the same as one that does not exist |
| Invites | When `SIGNUP_CODE` is set, people need that code to create an account |
| Guessing | After 5 wrong passwords for an email, sign-in for it is blocked for 15 minutes |
| Other websites | Their requests are refused, using `SameSite` cookies and the `Sec-Fetch-Site` header |

### Choices worth knowing

- **Gemini instead of Mistral.** The specification names Mistral, but Mistral's free mode has no API
  access. Both services accept the same request format, so switching is one setting.
- **Exact matching.** Quotes are compared exactly, after standardizing spaces, quotation marks and
  dashes. Fuzzy matching could accept a quote in which "not" was dropped.
- **Whole words and numbers.** "able to assign" does not match "unable to assign", and "$1,000" does
  not match "$1,000,000".
- **Unclear dates go to a person.** 3/4/2020 can mean March 4 or 3 April.
- **The AI value is never overwritten.** Corrections are stored beside it, with a history. A reviewer can
  also say that a clause is not in the contract.
- **Fields appear one by one.** Each is saved as soon as it is ready, so a slow AI service does not leave
  the reviewer with an empty page.
- **Extracting again keeps reviewed fields.** Only fields nobody has reviewed are replaced.

## Results

Measured once, on 20 contracts that were never used for tuning. Model `gemini-3.5-flash-lite`, prompt
v2, 29 December 2026. Every answer is in
[eval/results](backend/eval/results/test_gemini-3.5-flash-lite_v2.json).

| Field | Accuracy | Verified accuracy | Review rate | Missed clauses |
|---|---|---|---|---|
| parties | 12/20 (60%) | 12/19 (63%) | 0/20 (0%) | 1/20 (5%) |
| agreement_date | 18/20 (90%) | 14/16 (88%) | 2/20 (10%) | 1/18 (6%) |
| effective_date | 15/20 (75%) | 12/17 (71%) | 1/20 (5%) | 0/14 (0%) |
| governing_law | 17/20 (85%) | 12/14 (86%) | 1/20 (5%) | 1/15 (7%) |
| liability_cap | 17/20 (85%) | 6/6 (100%) | 0/20 (0%) | 3/9 (33%) |
| **all fields** | **79/100 (79%)** | **56/72 (78%)** | 4/100 (4%) | 6/76 (8%) |

**Do not trust `verified` without looking.** About one verified value in five did not match the label.
Every one of those values had a real quote: the AI found the words but misread them, or the label
differs.

What went wrong in the 21 answers that did not match:

- **The signing date was given as the effective date (4).** This is the clearest weakness. The quote is
  real, so the quote check cannot catch it.
- **The parties look right, but the label or the scoring does not fit (4).** For example, a label lists
  "Network Affiliate" as an extra party, and the scoring dropped "(International)" from a name. These
  still count as wrong above, because the scoring was fixed before the test and was not changed after.
- **The liability clause has no amount, or was missed (3).** At least two of these labels only exclude
  indirect damages, which this project does not count as a cap.
- **Others (10).** These include a missing party, a company named differently in the signature block, an
  amendment whose dates differ from the original contract, and arbitration places labelled as governing
  law.

The search step was measured without an LLM, on 180 contracts outside the 20 test contracts. For
effective dates, the hardest field, the right clause was among the searched chunks in 109 of 113
contracts.

### Run the evaluation

The data is [CUAD v1](https://zenodo.org/records/4595826), 510 contracts labelled by lawyers. You
need Python 3.14.

```sh
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

mkdir -p eval/data
curl -L -o eval/data/CUAD_v1.zip "https://zenodo.org/records/4595826/files/CUAD_v1.zip?download=1"
python -m zipfile -e eval/data/CUAD_v1.zip eval/data

python -m eval.run_eval --split tune    # the 10 contracts used to improve the prompts
python -m eval.run_eval                 # the final score, on 20 other contracts
```

Every answer is saved in `eval/results/`, with the model and prompt version. `eval/split.json` lists
the contracts, which were chosen at random. The 20 test contracts must not be used for tuning.

| Metric | Question it answers |
|---|---|
| Accuracy | How often is the value right, including a correct "not found"? |
| Verified accuracy | When the system says `verified`, how often is it right? |
| Review rate | How much work is left for a person? |
| Missed clauses | How often does it say "not found" when the clause exists? |

## Tests

```sh
docker compose up -d db                 # the tests use a separate database, clausetrace_test
cd backend && . .venv/bin/activate      # created in the section above
pytest
```

The tests use a fake LLM, so they need no API key. On every push, GitHub Actions runs the linter and
the tests, builds the images and scans them for known security problems. On `main` it also publishes
them, tagged with the commit ID.

## Limitations

- Only PDFs with selectable text. Scanned contracts are refused.
- A correct quote can still be misunderstood by the LLM.
- Some correct answers go to review, for example when a page number splits a quote across two pages.
- "Liability cap" means a limit on the amount. CUAD also labels some clauses that only exclude kinds
  of damages, and not consistently, so the score for this field will look lower.
- CUAD has some label mistakes, and 20 contracts is a small sample.
- One API process only. Work that was running when it stops is marked as failed and can be repeated.
- Accounts have no email check and no password reset, because the app cannot send email.
- This is not legal advice.

## How AI was used

Most of this code was written with Claude Code, from the author's specification in
[SPEC.md](SPEC.md). It was checked in these ways:

- Automated tests, including invented quotes, changed words and an instruction hidden in a contract.
- The parser and quote check were run on 150 real contracts from CUAD: 845 of 862 labelled quotes were
  found, and no quote with a changed word was accepted.
- The complete system was tested in a browser, with scripted answers in place of the LLM.
- Accuracy was measured with the real LLM, as described above.

## Credits and licences

- Contracts and labels: Contract Understanding Atticus Dataset (CUAD) v1, The Atticus Project,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- PyMuPDF is licensed under the GNU AGPL 3.0 or a commercial licence. Check its terms before you host
  or distribute this project.
