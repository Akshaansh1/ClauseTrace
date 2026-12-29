import json
import logging
import uuid

import pymupdf
import pytest
from conftest import GOOD_ANSWERS, PAGE_1, FakeLLM, make_pdf, post_raw
from sqlalchemy import create_engine, select, update

from app.config import settings
from app.db import SessionLocal
from app.logs import JsonFormatter
from app.models import Document, Review
from app.routes import documents as documents_route
from app.services.llm import LLMError
from app.services.pipeline import fail_interrupted_documents


def upload(client, data: bytes, name: str = "contract.pdf"):
    return client.post("/documents", files={"file": (name, data, "application/pdf")})


@pytest.fixture
def extracted(client, use_llm, contract_pdf):
    """Upload a contract, extract it with the given fake LLM and return the document."""

    def run(llm=None):
        use_llm(llm or FakeLLM())
        document_id = upload(client, contract_pdf).json()["id"]
        assert client.post(f"/documents/{document_id}/extract").status_code == 202
        return client.get(f"/documents/{document_id}").json()

    return run


def field(document: dict, name: str) -> dict:
    return next(item for item in document["extractions"] if item["field"] == name)


def test_one_contract_returns_five_fields(client, extracted):
    document = extracted()
    assert document["status"] == "completed"
    assert document["page_count"] == 2
    assert [item["field"] for item in document["extractions"]] == list(GOOD_ANSWERS)
    assert {item["status"] for item in document["extractions"]} == {"verified"}
    law = field(document, "governing_law")
    assert (law["value"], law["page"], law["model"]) == ("New York", 2, "fake-model")
    assert law["prompt_version"]
    assert [item["id"] for item in client.get("/documents").json()] == [document["id"]]


def test_file_is_saved_under_its_id(client, contract_pdf):
    response = upload(client, contract_pdf, name="../../evil\x00.pdf")
    assert response.status_code == 201
    assert (settings.upload_dir / f"{response.json()['id']}.pdf").read_bytes() == contract_pdf
    assert not list(settings.upload_dir.parent.glob("evil*"))


def _encrypted_pdf() -> bytes:
    with pymupdf.open(stream=make_pdf(PAGE_1), filetype="pdf") as pdf:
        return pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")


@pytest.mark.parametrize(
    ("data", "status"),
    [
        (b"just some text", 415),
        (b"", 415),
        (b"%PDF-1.7 but then nonsense", 422),
        (make_pdf(""), 422),
        (_encrypted_pdf(), 422),
        (b"%PDF-" + b"0" * documents_route.MAX_BYTES, 413),
    ],
    ids=["text", "empty", "damaged", "no text", "password", "too large"],
)
def test_unusable_upload_gets_a_clear_4xx(client, data, status):
    response = upload(client, data)
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)
    assert client.get("/documents").json() == []


def test_one_failed_field_does_not_fail_the_others(extracted):
    document = extracted(FakeLLM(parties=LLMError("HTTP 500", True), governing_law=KeyError("bug")))
    assert document["status"] == "completed"
    assert field(document, "parties")["reason"] == "llm_error"
    assert field(document, "governing_law")["reason"] == "internal_error"
    assert field(document, "effective_date")["status"] == "verified"


def test_correction_keeps_the_original_value(client, extracted):
    law = field(extracted(), "governing_law")
    url = f"/extractions/{law['id']}/review"
    corrected = client.post(url, json={"action": "correct", "value": " Ohio "}).json()
    assert corrected["status"] == "corrected"
    assert (corrected["value"], corrected["corrected_value"]) == ("New York", "Ohio")
    assert corrected["quote"] == law["quote"]

    client.post(url, json={"action": "correct", "value": "Texas"})
    approved = client.post(url, json={"action": "approve"}).json()
    assert (approved["status"], approved["value"]) == ("approved", "New York")
    assert approved["corrected_value"] is None
    with SessionLocal() as session:
        history = session.execute(
            select(Review.action, Review.old_value, Review.new_value).order_by(Review.id)
        ).all()
    assert history == [
        ("correct", "New York", "Ohio"),
        ("correct", "Ohio", "Texas"),
        ("approve", "Texas", "New York"),
    ]


def test_missing_clause_can_be_added_or_accepted(client, extracted):
    missing = {"found": False}
    document = extracted(FakeLLM(parties=missing, governing_law=missing))
    parties, law = field(document, "parties"), field(document, "governing_law")
    assert parties["status"] == law["status"] == "not_found"
    body = {"action": "correct", "value": ["Acme", "Bolt"]}
    added = client.post(f"/extractions/{parties['id']}/review", json=body).json()
    assert (added["value"], added["corrected_value"]) == (None, ["Acme", "Bolt"])
    accepted = client.post(f"/extractions/{law['id']}/review", json={"action": "approve"}).json()
    assert (accepted["status"], accepted["value"]) == ("approved", None)


def test_bad_reviews_are_refused(client, extracted):
    document = extracted(FakeLLM(governing_law=LLMError("HTTP 401", False)))
    date_url = f"/extractions/{field(document, 'effective_date')['id']}/review"
    law_url = f"/extractions/{field(document, 'governing_law')['id']}/review"
    for url, body in [
        (date_url, {"action": "correct", "value": "2025-02-30"}),
        (date_url, {"action": "correct"}),
        (date_url, {"action": "delete"}),
        (law_url, {"action": "approve"}),  # the LLM failed, so there is nothing to approve
        (law_url, {"action": "correct", "value": "Oh\x00io"}),
        (law_url, {"action": "correct", "value": "Oh\ud800io"}),
    ]:
        assert post_raw(client, url, body).status_code == 422, body
    assert client.post("/extractions/999999/review", json={"action": "approve"}).status_code == 404


def test_wrong_value_can_be_marked_as_not_in_the_contract(client, extracted):
    document = extracted()
    date = field(document, "effective_date")
    url = f"/extractions/{date['id']}/review"
    marked = client.post(url, json={"action": "not_in_contract"}).json()
    assert (marked["status"], marked["corrected_value"]) == ("corrected", None)
    assert marked["value"] == "2020-04-01"  # the AI value is still there
    with SessionLocal() as session:
        review = session.scalars(select(Review)).one()
    assert (review.old_value, review.new_value) == ("2020-04-01", None)
    summary = client.get("/documents").json()[0]
    assert (summary["reviewed_count"], summary["needs_review_count"]) == (1, 0)


def test_fields_are_saved_one_by_one(client, use_llm, contract_pdf):
    document_id = upload(client, contract_pdf).json()["id"]
    seen = []

    class WatchingLLM(FakeLLM):
        def complete(self, system, user):
            document = client.get(f"/documents/{document_id}").json()
            seen.append((document["status"], len(document["extractions"])))
            return super().complete(system, user)

    use_llm(WatchingLLM())
    client.post(f"/documents/{document_id}/extract")
    assert seen == [("processing", count) for count in range(5)]


def test_impossible_date_cannot_be_approved(client, extracted):
    impossible = GOOD_ANSWERS["effective_date"] | {"value": "2025-02-30"}
    date = field(extracted(FakeLLM(effective_date=impossible)), "effective_date")
    assert date["reason"] == "invalid_date"
    url = f"/extractions/{date['id']}/review"
    assert client.post(url, json={"action": "approve"}).status_code == 422
    corrected = client.post(url, json={"action": "correct", "value": "2025-03-01"}).json()
    assert (corrected["value"], corrected["corrected_value"]) == ("2025-02-30", "2025-03-01")


def test_repeat_extraction_keeps_reviewed_fields(client, use_llm, extracted):
    document = extracted()
    law = field(document, "governing_law")
    client.post(f"/extractions/{law['id']}/review", json={"action": "correct", "value": "Ohio"})
    llm = use_llm(FakeLLM(parties={"found": False}))
    client.post(f"/documents/{document['id']}/extract")
    repeated = client.get(f"/documents/{document['id']}").json()
    assert "governing_law" not in llm.calls
    assert field(repeated, "governing_law")["corrected_value"] == "Ohio"
    assert field(repeated, "parties")["status"] == "not_found"
    assert len(repeated["extractions"]) == 5


def test_nothing_can_start_or_change_while_extraction_runs(client, extracted):
    document = extracted()
    with SessionLocal.begin() as session:
        session.execute(update(Document).values(status="processing"))
    assert client.post(f"/documents/{document['id']}/extract").status_code == 409
    url = f"/extractions/{document['extractions'][0]['id']}/review"
    assert client.post(url, json={"action": "approve"}).status_code == 409

    fail_interrupted_documents()  # what a restart does
    assert client.get(f"/documents/{document['id']}").json()["status"] == "failed"
    assert client.post(f"/documents/{document['id']}/extract").status_code == 202


def test_extract_without_api_key_or_document(client, use_llm, contract_pdf):
    document_id = upload(client, contract_pdf).json()["id"]
    assert client.post(f"/documents/{document_id}/extract").status_code == 503
    use_llm(FakeLLM())
    assert client.post(f"/documents/{uuid.uuid4()}/extract").status_code == 404
    assert client.get(f"/documents/{uuid.uuid4()}").status_code == 404


def test_ready_reports_a_missing_database(client, monkeypatch):
    assert client.get("/ready").status_code == 200
    unreachable = create_engine("postgresql+psycopg://nobody@127.0.0.1:1/none")
    monkeypatch.setattr("app.routes.health.engine", unreachable)
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200


def test_logs_follow_one_request_and_hide_contract_text(client, use_llm, contract_pdf, caplog):
    caplog.set_level(logging.INFO)
    # Fail in a way that puts contract text into the error message.
    use_llm(FakeLLM(parties=ValueError("Acme Widgets secret"), governing_law="Acme Widgets secret"))
    document_id = upload(client, contract_pdf).json()["id"]
    caplog.clear()
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(JsonFormatter().format(record))
    logging.getLogger().addHandler(handler)
    try:
        response = client.post(
            f"/documents/{document_id}/extract", headers={"X-Request-ID": "test-request-1"}
        )
    finally:
        logging.getLogger().removeHandler(handler)
    assert response.headers["X-Request-ID"] == "test-request-1"
    logged = [line for line in map(json.loads, lines) if line["request_id"] == "test-request-1"]
    messages = [line["message"] for line in logged]
    assert {"request", "field failed", "extraction completed"} <= set(messages)
    request = next(line for line in logged if line["message"] == "request")
    assert request["status"] == 202 and request["duration_ms"] > 0
    assert "Acme" not in "".join(lines)
