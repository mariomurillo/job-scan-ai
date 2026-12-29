"""Ephemeral soft-skill wording suggestions use only submitted context."""

import json
import logging

import pytest
from fact_api_helpers import setup
from fastapi.testclient import TestClient
from rewrite_api_helpers import P

from app.errors import AppError
from app.services import rewrite_service
from app.services.rewrite_fact_suggestions import _unsupported_reason


class FakeCompleter:
    name = "fake"
    is_local = True

    def __init__(self, answer: str):
        self.answer = answer
        self.prompts: list[str] = []
        self.schemas: list[dict | None] = []

    def complete(self, prompt, timeout_s=None, *, schema=None):  # type: ignore[no-untyped-def]
        self.prompts.append(prompt)
        self.schemas.append(schema)
        return self.answer


@pytest.mark.parametrize("context", [
    "explained release changes to the team before each release",
    "explicaba los cambios de cada entrega al equipo",
])  # fmt: skip
def test_suggest_validates_and_does_not_write(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch, context: str
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    before = rw.get(f"{P}/rewrites/{rid}").json()
    fake = FakeCompleter(
        json.dumps(
            {
                "statement": "Demonstrated communication skills by explaining release changes "
                "to the team before each release."
            }
        )
    )
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    response = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": f"{context} (Sky Tester, sky.tester@example.com)",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["statement"] == (
        "Demonstrated communication skills by explaining release changes "
        "to the team before each release."
    )
    assert response.json()["verified"] is True
    assert response.json()["draft_revision"]
    after = rw.get(f"{P}/rewrites/{rid}").json()
    assert before["items"] == after["items"] and before["user_facts"] == after["user_facts"] == []
    assert fake.schemas[0]["title"] == "soft_skill_statement"
    assert "Sky Tester" not in fake.prompts[0] and "sky.tester@example.com" not in fake.prompts[0]
    sent = json.loads(fake.prompts[0].split("\nDATA: ", 1)[1])
    assert set(sent) == {"skill", "note", "experience_fragments"}
    assert sent["note"].startswith(context) and sent["experience_fragments"] == []
    assert "Lumen Works" not in fake.prompts[0] and "Cobalt Labs" not in fake.prompts[0]
    assert (
        rw.post(
            f"{P}/rewrites/{rid}/facts",
            json={
                "canonical": "communication",
                "entry_ids": ["e1"],
                "statement": response.json()["statement"],
                "target": "bullet",
                "attested": True,
            },
        ).status_code
        == 201
    )


def test_suggest_rejects_added_metric_and_keeps_draft(rw: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "statement": "Demonstrated communication skills by explaining release changes "
                "to 12 teams before each release."
            }
        )
    )
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    response = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "explained release changes to the team before each release",
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["error"]["code"] == "llm_suggestion_invalid"
        or response.json()["error"]["code"] == "llm_suggestion_unsupported"
    )
    assert rw.get(f"{P}/rewrites/{rid}").json()["user_facts"] == []


def test_suggest_rejects_invented_leadership_and_outcome(rw: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "statement": "Demonstrated communication skills by leading the team and "
                "improving quality."
            }
        )
    )
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    response = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "explained release changes to the team before each release",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "llm_suggestion_unsupported"


@pytest.mark.parametrize(
    "statement,context",
    [
        (
            "Demonstrated communication skills by coordinating release changes to the team.",
            "explained release changes to the team",
        ),
        (
            "Demonstrated communication skills by explaining release changes to the whole "
            "department.",
            "explained release changes to the team",
        ),
        (
            "Demonstrated communication skills by explaining release changes to clients.",
            "explained release changes to the team",
        ),
    ],
)
def test_suggest_rejects_action_or_scope_not_in_note(
    rw: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    statement: str,
    context: str,
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(json.dumps({"statement": statement}))
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    response = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={"canonical": "communication", "entry_id": "e1", "context": context},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "llm_suggestion_unsupported"


def test_skill_name_is_not_mistaken_for_action_evidence() -> None:
    assert (
        _unsupported_reason(
            "Demonstrated leadership skills by coordinating a meeting with colleagues.",
            "coordiné una reunión con colegas",
            ["leadership", "leading others"],
        )
        is None
    )
    assert (
        _unsupported_reason(
            "Demonstrated leadership skills by leading a team.",
            "coordiné una reunión con colegas",
            ["leadership", "leading others"],
        )
        is not None
    )


def test_unmapped_inflected_action_fails_closed() -> None:
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by explaining changes and streamlining reviews.",
            "explained release changes to the team",
            ["communication"],
        )
        is not None
    )
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by explaining changes and fielding questions.",
            "explaining changes and fielding questions",
            ["communication"],
        )
        is None
    )
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by explaining changes and fielding questions.",
            "explained changes",
            ["communication"],
        )
        is not None
    )
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by fielding questions.",
            "fielded questions",
            ["communication"],
        )
        is None
    )


@pytest.mark.parametrize("provider_passes", [True, False])
def test_communication_note_gets_valid_wording(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch, provider_passes: bool
) -> None:
    context = (
        "Alta comunicacion con stakeholders y con miembros del equipo y de otros "
        "equipos para poder implementar requerimientos de negocio"
    )
    reply = (
        "Communicated with stakeholders and members of my team and other teams "
        "to implement business requirements."
    )
    assert _unsupported_reason(reply, context, ["Communication"]) is None
    assert (
        _unsupported_reason(
            reply.replace("implement business requirements", "reduce costs"),
            context,
            ["Communication"],
        )
        == "action_or_scope"
    )
    assert (
        _unsupported_reason(reply.replace("Communicated", "Negotiated"), context, ["Communication"])
        == "action_or_scope"
    )
    _, draft = setup(rw)
    original = (
        "Used clear communication with stakeholders and members of my team and other teams "
        "to implement business requirements."
    )
    statement = original.replace("business requirements", "requirements from the business")

    class RetryCompleter(FakeCompleter):
        def complete(self, prompt, timeout_s=None, *, schema=None):  # type: ignore[no-untyped-def]
            self.answer = json.dumps(
                {"statement": statement if self.prompts and provider_passes else original}
            )
            return super().complete(prompt, timeout_s, schema=schema)

    fake = RetryCompleter("")
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    response = rw.post(
        f"{P}/rewrites/{draft['id']}/facts/suggest",
        json={"canonical": "communication", "entry_id": "e1", "context": context},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    if provider_passes:
        assert result["statement"] == statement
    else:
        assert result["source"] == "template"
        assert result["statement"] == (
            "Used communication skills with stakeholders and members of my team and "
            "other teams to implement requirements from the business."
        )
    assert result["verified"] is True
    assert len(fake.prompts) == 2
    saved = rw.post(
        f"{P}/rewrites/{draft['id']}/facts",
        json={
            "canonical": "communication",
            "entry_ids": ["e1"],
            "statement": result["statement"],
            "target": "bullet",
            "attested": True,
        },
    )
    assert saved.status_code == 201, saved.text


def test_retries_rejected_suggestion_once_with_the_same_note(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, draft = setup(rw)
    good = "Demonstrated communication skills by explaining changes to the team."
    invented = "Demonstrated communication skills by leading the team."

    class RetryCompleter(FakeCompleter):
        def complete(self, prompt, timeout_s=None, *, schema=None):  # type: ignore[no-untyped-def]
            self.answer = json.dumps({"statement": good if self.prompts else invented})
            return super().complete(prompt, timeout_s, schema=schema)

    fake = RetryCompleter("")
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    path = f"{P}/rewrites/{draft['id']}/facts/suggest"
    response = rw.post(
        path,
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "expliqué cambios al equipo",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["statement"] == good
    assert response.json()["verified"] is True
    assert len(fake.prompts) == 2
    assert fake.prompts[0].split("\nDATA: ")[1] == fake.prompts[1].split("\nDATA: ")[1]
    assert "leading the team" not in fake.prompts[1]


def test_suggest_checks_consent_before_provider_call(rw: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, draft = setup(rw)
    rid = draft["id"]
    rw.app.state.llm_keys = object()

    def no_consent(*_):
        raise AppError("resume_consent_required", "Consent required.", 409)

    monkeypatch.setattr(rewrite_service, "_completer", no_consent)
    response = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "explained release changes to the team before each release",
        },
    )
    assert (
        response.status_code == 409
        and response.json()["error"]["code"] == "resume_consent_required"
    )


def test_selected_context_preview_is_redacted_and_bound_to_draft(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "statement": "Demonstrated communication skills by organizing weekly "
                "planning meetings."
            }
        )
    )
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    preview = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest/context-preview",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "Organized weekly planning meetings",
            "context_mode": "selected_experience",
        },
    )
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["selected_bullets"]
    assert "Lumen Works" not in data["preview_text"]
    assert data["draft_revision"] and data["preview_token"]
    result = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "Organized weekly planning meetings",
            "context_mode": "selected_experience",
            "draft_revision": data["draft_revision"],
            "preview_token": data["preview_token"],
            "consent_to_share": True,
        },
    )
    assert result.status_code == 200, result.text
    sent = json.loads(fake.prompts[0].split("\nDATA: ", 1)[1])
    assert sent["note"] == "Organized weekly planning meetings"
    assert sent["experience_fragments"] == data["selected_bullets"]
    assert result.json()["verified"] is True


def test_selected_context_requires_consent_and_fresh_preview(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "statement": "Demonstrated communication skills by organizing weekly "
                "planning meetings."
            }
        )
    )
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    body = {
        "canonical": "communication",
        "entry_id": "e1",
        "context": "Organized weekly planning meetings",
        "context_mode": "selected_experience",
    }
    preview = rw.post(f"{P}/rewrites/{rid}/facts/suggest/context-preview", json=body).json()
    path = f"{P}/rewrites/{rid}/facts/suggest"
    no_consent = rw.post(
        path,
        json={
            **body,
            "draft_revision": preview["draft_revision"],
            "preview_token": preview["preview_token"],
        },
    )
    assert no_consent.status_code == 409
    stale = rw.post(
        path,
        json={
            **body,
            "draft_revision": "stale",
            "preview_token": preview["preview_token"],
            "consent_to_share": True,
        },
    )
    assert stale.status_code == 409
    assert fake.prompts == []


def test_transparency_note_typo_and_work_verb_grounding() -> None:
    note = "work with transparency about my assignations and responsabilities"
    assert (
        _unsupported_reason(
            "Worked with transparency regarding my responsibilities and assignments.",
            note,
            ["transparency"],
        )
        is None
    )
    assert (
        _unsupported_reason(
            "Led a 10-person team with transparency regarding my responsibilities.",
            note,
            ["transparency"],
        )
        == "quantity"
    )
    assert (
        _unsupported_reason(
            "Led transparency initiatives across the department.",
            note,
            ["transparency"],
        )
        == "action_or_scope"
    )


def test_selected_experience_allowed_entities_keeps_actions_grounded() -> None:
    note = "explained tickets to the team"
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by explaining Jira tickets to the team.",
            note,
            ["communication"],
            allowed_entities={"Jira"},
        )
        is None
    )
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by explaining Confluence pages to the team.",
            note,
            ["communication"],
            allowed_entities={"Jira"},
        )
        == "entity"
    )
    assert (
        _unsupported_reason(
            "Demonstrated communication skills by leading Jira planning.",
            note,
            ["communication"],
            allowed_entities={"Jira"},
        )
        == "action_or_scope"
    )


def test_suggest_422_returns_verification_reason_and_suggested_notes(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "statement": "Demonstrated communication skills by having led 12 teams "
                "on release changes."
            }
        )
    )
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    response = rw.post(
        f"{P}/rewrites/{rid}/facts/suggest",
        json={
            "canonical": "communication",
            "entry_id": "e1",
            "context": "explained release changes to the team",
        },
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "llm_suggestion_unsupported"
    details = error["details"]
    assert details["verification_reason"] in {"quantity", "action_or_scope"}
    suggested_notes = details["suggested_notes"]
    assert len(suggested_notes) == 2
    for item in suggested_notes:
        assert "note" in item
        assert "has_placeholders" in item
        assert "focus" in item


def test_suggest_note_ai_validates_redacts_and_never_logs_user_text(
    rw: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "suggestions": [
                    {
                        "note": "Shared regular status updates on [tasks] with [team]",
                        "focus": "clarify_current_note",
                    },
                    {
                        "note": "Communicated priorities clearly with [stakeholders]",
                        "focus": "action_and_audience",
                    },
                ]
            }
        )
    )
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    with caplog.at_level(logging.DEBUG, logger="resumatch.rewrite.suggestions"):
        response = rw.post(
            f"{P}/rewrites/{rid}/facts/suggest-note",
            json={
                "canonical": "communication",
                "entry_id": "e1",
                "draft_note": "work with Sky Tester (sky.tester@example.com) on secret_marker_9981",
                "failure_reason": "action_or_scope",
            },
        )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["source"] == "ai"
    assert len(data["suggestions"]) == 2
    assert data["suggestions"][0]["has_placeholders"] is True
    assert "Sky Tester" not in fake.prompts[0]
    assert "sky.tester@example.com" not in fake.prompts[0]
    assert "secret_marker_9981" not in caplog.text
    assert "Shared regular status updates" not in caplog.text


def test_suggest_note_falls_back_to_template_when_ai_invents_or_unconsented(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, draft = setup(rw)
    rid = draft["id"]
    fake = FakeCompleter(
        json.dumps(
            {
                "suggestions": [
                    {
                        "note": "Communicated with 50 clients at AcmeCorp in 2024",
                        "focus": "action_and_audience",
                    }
                ]
            }
        )
    )
    rw.app.state.llm_keys = object()
    monkeypatch.setattr(rewrite_service, "_completer", lambda *_: fake)
    body = {
        "canonical": "communication",
        "entry_id": "e1",
        "draft_note": "explained release changes to the team",
        "failure_reason": "action_or_scope",
    }
    invented = rw.post(f"{P}/rewrites/{rid}/facts/suggest-note", json=body)
    assert invented.status_code == 200, invented.text
    invented_data = invented.json()
    assert invented_data["source"] == "template"
    assert len(invented_data["suggestions"]) >= 2

    def no_consent(*_: object) -> FakeCompleter:
        raise AppError("resume_consent_required", "Consent required.", 409)

    monkeypatch.setattr(rewrite_service, "_completer", no_consent)
    unconsented = rw.post(f"{P}/rewrites/{rid}/facts/suggest-note", json=body)
    assert unconsented.status_code == 200, unconsented.text
    unconsented_data = unconsented.json()
    assert unconsented_data["source"] == "template"
    assert len(unconsented_data["suggestions"]) >= 2
