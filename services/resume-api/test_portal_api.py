"""Contract tests for the live Talent Portal API.

Run from ``services/resume-api`` with ``python -m pytest -q``.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwt

from portal_api import create_app


class FakeQLoRAProvider:
    """Fast deterministic substitute for the GPU adapter in API contracts."""

    model_name = "phi3-amen-qlora-adapter"
    mode = "experimental_explanation_only"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def explain(self, **kwargs: Any) -> dict[str, str]:
        self.calls.append(kwargs)
        return {
            "explanation_en": "Experimental explanation from the trained adapter.",
            "explanation_am": "ከተሰለጠነው አስማሚ የሙከራ ማብራሪያ።",
        }


def client_for(tmp_path: Path, *, demo_mode: bool = True, qlora_provider: Any | None = None) -> TestClient:
    return TestClient(create_app(tmp_path / "portal.sqlite3", demo_mode=demo_mode, qlora_provider=qlora_provider))


def demo_headers(role: str = "platform_admin") -> dict[str, str]:
    return {"X-Talent-Role": role, "X-Talent-Actor": "test-user"}


def test_public_jobs_and_safety_metadata(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    response = client.get("/api/v1/jobs")
    assert response.status_code == 200
    assert len(response.json()) == 4
    meta = client.get("/api/v1/meta").json()
    assert meta["automatic_rejection_enabled"] is False
    assert meta["decision_support"] is True
    assert meta["qlora_explanation"]["affects_score_or_status"] is False


def test_application_is_always_sent_to_human_review(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    response = client.post(
        "/api/v1/jobs/job-0001/applications",
        data={"candidate_name": "Test Candidate", "candidate_email": "candidate@example.test"},
        files={"resume": ("resume.txt", b"Python, SQL, AWS cloud, Linux and backend engineering", "text/plain")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "review_required"
    assert "manual_review_required" in body["match"]["fairness_flags"]
    assert "Test Candidate" not in body["match"]["explanation_en"]


def test_roles_guard_admin_and_record_review_reason(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    assert client.get("/api/v1/admin/dashboard", headers=demo_headers("candidate")).status_code == 403
    items = client.get("/api/v1/admin/applications", headers=demo_headers()).json()
    response = client.patch(
        f"/api/v1/admin/applications/{items[0]['id']}/status",
        headers=demo_headers("reviewer"),
        json={"status": "screening", "reason": "Reviewed skills evidence manually."},
    )
    assert response.status_code == 200
    audit = client.get("/api/v1/admin/audit", headers=demo_headers()).json()
    assert any(entry["action"] == "updated_application_status" for entry in audit)


def test_recruiter_can_create_job_and_read_rankings(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    created = client.post(
        "/api/v1/jobs",
        headers=demo_headers("recruiter"),
        json={
            "title": "QA Engineer", "company": "Talent Lab", "description_en": "Test distributed systems.",
            "required_skills": [{"label_en": "Python", "importance": 0.8, "min_years": 2}],
        },
    )
    assert created.status_code == 201
    rankings = client.get("/api/v1/recruiter/jobs/job-0001/rankings", headers=demo_headers("recruiter"))
    assert rankings.status_code == 200
    assert rankings.json()["candidates"]


def test_qlora_explanation_is_supplementary_and_cannot_change_the_review_gate(tmp_path: Path) -> None:
    provider = FakeQLoRAProvider()
    client = client_for(tmp_path, qlora_provider=provider)
    response = client.post(
        "/api/v1/jobs/job-0001/applications",
        data={"candidate_name": "Test Candidate", "candidate_email": "candidate@example.test"},
        files={"resume": ("resume.txt", b"Python, SQL, AWS cloud, Linux and backend engineering", "text/plain")},
    )
    assert response.status_code == 201
    body = response.json()
    result = body["match"]
    assert body["status"] == "review_required"
    assert result["score"] == 100.0
    assert result["score_components"] == {"skill_overlap_baseline": 1.0}
    assert result["experimental_explanation_en"] == "Experimental explanation from the trained adapter."
    assert result["experimental_explanation_model"] == "phi3-amen-qlora-adapter"
    assert result["experimental_explanation_mode"] == "experimental_explanation_only"
    assert provider.calls and "candidate_name" not in provider.calls[0]


def test_non_demo_privileged_access_requires_a_signed_role_token(tmp_path: Path, monkeypatch: Any) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    monkeypatch.setenv("TALENT_PORTAL_JWT_ALGORITHM", "RS256")
    monkeypatch.setenv("TALENT_PORTAL_JWT_PUBLIC_KEY", public_pem)
    monkeypatch.setenv("TALENT_PORTAL_JWT_ISSUER", "https://issuer.example/")
    monkeypatch.setenv("TALENT_PORTAL_JWT_AUDIENCE", "talent-portal-api")
    client = client_for(tmp_path, demo_mode=False)
    assert client.get("/api/v1/recruiter/jobs").status_code == 401
    token = jwt.encode(
        {
            "sub": "recruiter-1", "role": "recruiter", "organization_id": "org-a",
            "iss": "https://issuer.example/", "aud": "talent-portal-api",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        private_pem,
        algorithm="RS256",
    )
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={"title": "QA Engineer", "company": "Org A", "description_en": "Test distributed systems."},
    )
    assert created.status_code == 201
    assert created.json()["organization_id"] == "org-a"
    assert client.get("/api/v1/recruiter/jobs", headers=headers).status_code == 200
