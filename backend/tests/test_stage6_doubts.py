"""Stage 6 tests: Doubt submission, classroom workflow, replies, lifecycle, and strict anonymity."""

import asyncio
from unittest.mock import AsyncMock, patch
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.doubt import DoubtPriority, DoubtStatus


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture()
def client_with_settings(tmp_path):
    """Factory: create TestClient with per-test settings override and isolated DB."""
    _created: list[TestClient] = []

    def _make(extra_settings: dict = None):
        db_file = tmp_path / f"test_stage6_{uuid.uuid4().hex[:8]}.db"
        kw = {
            "app_env": "test",
            "database_url": f"sqlite:///{db_file}",
            "_env_file": None,
        }
        if extra_settings:
            kw.update(extra_settings)
        settings = Settings(**kw)
        app = create_app(settings_override=settings)
        client = TestClient(app)
        client.__enter__()
        _created.append(client)
        return client, settings

    yield _make

    for c in _created:
        try:
            c.__exit__(None, None, None)
        except Exception:
            pass


def _register_user(client: TestClient, role: str, name: str) -> tuple[str, str]:
    """Register a user and return (user_id, jwt_token)."""
    email = f"{role}_{uuid.uuid4().hex[:8]}@test.com"
    res = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "Password123!",
            "role": role,
        },
    )
    data = res.json()
    return data["user"]["id"], data["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_classroom_and_enroll(
    client: TestClient,
    teacher_token: str,
    student_token: str,
    name: str = "CS 101",
) -> tuple[str, str]:
    """Create classroom with teacher and enroll student. Returns (classroom_id, code)."""
    create_res = client.post(
        "/api/v1/classrooms",
        headers=_auth(teacher_token),
        json={"name": name, "description": "Intro to CS"},
    )
    classroom = create_res.json()
    c_id = classroom["id"]
    code = classroom["code"]

    # Student joins
    join_res = client.post(
        "/api/v1/classrooms/join",
        headers=_auth(student_token),
        json={"code": code},
    )
    assert join_res.status_code == 200
    return c_id, code


# ---------------------------------------------------------------------------
# Test Suite
# ---------------------------------------------------------------------------

class TestDoubtSubmissionAndClassroomWorkflow:
    """Covers complete student-to-teacher doubt submission lifecycle."""

    def test_01_student_doubt_submission(self, client_with_settings):
        """Scenario 1: Enrolled student submits doubt -> 201 Created with status SUBMITTED."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        s_id, s_token = _register_user(client, "student", "Ananya Student")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        payload = {
            "classroom_id": c_id,
            "subject": "Computer Science",
            "original_transcript": "How does binary search work on sorted arrays?",
            "structured_title": "Understanding Binary Search Mechanics",
            "structured_question": "Why is it necessary for an array to be sorted before applying binary search?",
            "topic": "Algorithms",
            "subtopic": "Binary Search",
            "original_language": "en",
            "is_anonymous": False,
            "priority": "NORMAL",
        }

        resp = client.post("/api/v1/doubts", headers=_auth(s_token), json=payload)
        assert resp.status_code == 201
        body = resp.json()
        assert body["ok"] is True
        doubt = body["doubt"]
        assert doubt["status"] == DoubtStatus.SUBMITTED.value
        assert doubt["structured_title"] == payload["structured_title"]
        assert doubt["student_id"] == s_id
        assert doubt["student_name"] == "Ananya Student"
        assert doubt["is_mine"] is True

    def test_02_duplicate_submission_prevention(self, client_with_settings):
        """Scenario 2: Sending identical doubt within 60s returns existing doubt without duplication."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya Student")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        payload = {
            "classroom_id": c_id,
            "subject": "Math",
            "original_transcript": "Derivative of sin x",
            "structured_title": "Derivative of trigonometric sine",
            "structured_question": "Why is the derivative of sin(x) equal to cos(x)?",
        }

        res1 = client.post("/api/v1/doubts", headers=_auth(s_token), json=payload)
        assert res1.status_code == 201
        d1_id = res1.json()["doubt"]["id"]

        # Duplicate attempt immediately
        res2 = client.post("/api/v1/doubts", headers=_auth(s_token), json=payload)
        assert res2.status_code == 201 or res2.status_code == 200
        d2_id = res2.json()["doubt"]["id"]
        assert d1_id == d2_id

        # Total count should be 1
        list_res = client.get(f"/api/v1/doubts?classroom_id={c_id}", headers=_auth(s_token))
        assert list_res.json()["total"] == 1

    def test_03_anonymous_submission_masks_identity_for_teacher(self, client_with_settings):
        """Scenario 3: Anonymous doubt masks student identity completely from teacher."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        s_id, s_token = _register_user(client, "student", "Secret Student")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        payload = {
            "classroom_id": c_id,
            "subject": "Physics",
            "original_transcript": "I am afraid to ask about friction.",
            "structured_title": "Clarification on Static Friction Coefficient",
            "structured_question": "Why does static friction have a maximum threshold before motion occurs?",
            "is_anonymous": True,
        }

        create_res = client.post("/api/v1/doubts", headers=_auth(s_token), json=payload)
        assert create_res.status_code == 201
        doubt_id = create_res.json()["doubt"]["id"]

        # Student perspective: knows they are anonymous to teacher
        s_view = client.get(f"/api/v1/doubts/{doubt_id}", headers=_auth(s_token)).json()["doubt"]
        assert s_view["is_anonymous"] is True
        assert s_view["is_mine"] is True

        # Teacher perspective: server-side masking guarantees NO student identity leaks!
        t_view = client.get(f"/api/v1/doubts/{doubt_id}", headers=_auth(t_token)).json()["doubt"]
        assert t_view["is_anonymous"] is True
        assert t_view["student_id"] is None
        assert t_view["student_name"] == "Anonymous Student"
        assert t_view["is_mine"] is False

    def test_04_identified_submission_shows_student_identity(self, client_with_settings):
        """Scenario 4: Non-anonymous doubt reveals student identity to teacher."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        s_id, s_token = _register_user(client, "student", "Open Student")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        payload = {
            "classroom_id": c_id,
            "structured_title": "Open Question",
            "structured_question": "Can you explain this step?",
            "original_transcript": "Can you explain this step?",
            "is_anonymous": False,
        }
        create_res = client.post("/api/v1/doubts", headers=_auth(s_token), json=payload)
        d_id = create_res.json()["doubt"]["id"]

        t_view = client.get(f"/api/v1/doubts/{d_id}", headers=_auth(t_token)).json()["doubt"]
        assert t_view["student_id"] == s_id
        assert t_view["student_name"] == "Open Student"

    def test_05_student_ownership_and_isolation(self, client_with_settings):
        """Scenario 5: Student A cannot view Student B's doubt by ID (returns 403 Forbidden)."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s1_token = _register_user(client, "student", "Student One")
        _, s2_token = _register_user(client, "student", "Student Two")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s1_token)

        # S2 also joins
        classrooms = client.get("/api/v1/classrooms", headers=_auth(t_token)).json()["classrooms"]
        code = classrooms[0]["code"]
        client.post("/api/v1/classrooms/join", headers=_auth(s2_token), json={"code": code})

        # S1 creates doubt
        d_res = client.post(
            "/api/v1/doubts",
            headers=_auth(s1_token),
            json={
                "classroom_id": c_id,
                "structured_title": "S1 Private Doubt",
                "structured_question": "Help me with homework.",
                "original_transcript": "Help me with homework.",
            },
        )
        d_id = d_res.json()["doubt"]["id"]

        # S2 tries to inspect S1's doubt by ID -> 403 Forbidden
        hack_res = client.get(f"/api/v1/doubts/{d_id}", headers=_auth(s2_token))
        assert hack_res.status_code == 403

    def test_06_non_enrolled_student_cannot_submit_doubt(self, client_with_settings):
        """Scenario 6: Student who has not joined the classroom cannot submit (403 Forbidden)."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Unenrolled Student")

        # Teacher creates classroom, student does NOT join
        c_res = client.post(
            "/api/v1/classrooms",
            headers=_auth(t_token),
            json={"name": "Restricted Room", "description": "Private"},
        )
        c_id = c_res.json()["id"]

        resp = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Intruder Doubt",
                "structured_question": "Can I submit here?",
                "original_transcript": "Can I submit here?",
            },
        )
        assert resp.status_code == 403

    def test_07_teacher_classroom_authorization(self, client_with_settings):
        """Scenario 7: Teacher sees doubts in their own classroom."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Classroom Doubt 1",
                "structured_question": "Explain this.",
                "original_transcript": "Explain this.",
            },
        )

        t_list = client.get(f"/api/v1/doubts?classroom_id={c_id}", headers=_auth(t_token))
        assert t_list.status_code == 200
        assert t_list.json()["total"] == 1

    def test_08_cross_classroom_teacher_access_denial(self, client_with_settings):
        """Scenario 8: Teacher B cannot view or reply to doubts in Teacher A's classroom (403 Forbidden)."""
        client, _ = client_with_settings()
        _, t1_token = _register_user(client, "teacher", "Teacher One")
        _, t2_token = _register_user(client, "teacher", "Teacher Two")
        _, s_token = _register_user(client, "student", "Ananya")
        c1_id, _ = _create_classroom_and_enroll(client, t1_token, s_token)

        d_res = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c1_id,
                "structured_title": "Classroom 1 Doubt",
                "structured_question": "Question for Teacher 1",
                "original_transcript": "Question for Teacher 1",
            },
        )
        d_id = d_res.json()["doubt"]["id"]

        # Teacher 2 tries to view -> 403 Forbidden
        view_res = client.get(f"/api/v1/doubts/{d_id}", headers=_auth(t2_token))
        assert view_res.status_code == 403

        # Teacher 2 tries to reply -> 403 Forbidden
        reply_res = client.post(
            f"/api/v1/doubts/{d_id}/replies",
            headers=_auth(t2_token),
            json={"message": "I am not your teacher."},
        )
        assert reply_res.status_code == 403

    def test_09_teacher_reply_transitions_status_to_answered(self, client_with_settings):
        """Scenario 9: Teacher replies -> reply stored, status becomes ANSWERED, answered_at is set."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_res = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Recursion Question",
                "structured_question": "What is the base case?",
                "original_transcript": "What is the base case?",
            },
        )
        d_id = d_res.json()["doubt"]["id"]

        # Teacher replies
        reply_msg = "The base case is the terminating condition that stops recursion."
        r_res = client.post(
            f"/api/v1/doubts/{d_id}/replies",
            headers=_auth(t_token),
            json={"message": reply_msg},
        )
        assert r_res.status_code == 201
        assert r_res.json()["updated_status"] == DoubtStatus.ANSWERED.value

        # Check doubt state
        updated = client.get(f"/api/v1/doubts/{d_id}", headers=_auth(s_token)).json()["doubt"]
        assert updated["status"] == DoubtStatus.ANSWERED.value
        assert updated["answered_at"] is not None
        assert len(updated["replies"]) == 1
        assert updated["replies"][0]["message"] == reply_msg
        assert updated["replies"][0]["author_role"] == "teacher"

    def test_10_anonymous_reply_masking(self, client_with_settings):
        """Scenario 10: Student follow-up on anonymous doubt masks student identity for teacher."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Secret Student")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_res = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Anonymous Doubt",
                "structured_question": "Why?",
                "original_transcript": "Why?",
                "is_anonymous": True,
            },
        )
        d_id = d_res.json()["doubt"]["id"]

        # Student sends follow-up
        client.post(
            f"/api/v1/doubts/{d_id}/replies",
            headers=_auth(s_token),
            json={"message": "Can you elaborate further?"},
        )

        # Teacher views thread -> author_name must be 'Anonymous Student' and author_id must be None!
        t_view = client.get(f"/api/v1/doubts/{d_id}", headers=_auth(t_token)).json()["doubt"]
        student_reply = t_view["replies"][0]
        assert student_reply["author_id"] is None
        assert student_reply["author_name"] == "Anonymous Student"

    def test_11_student_followup_reopens_doubt(self, client_with_settings):
        """Scenario 11: When student posts reply on ANSWERED doubt, status transitions to OPEN."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_res = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Recursion Question",
                "structured_question": "What is base case?",
                "original_transcript": "What is base case?",
            },
        )
        d_id = d_res.json()["doubt"]["id"]

        # Teacher replies -> ANSWERED
        client.post(
            f"/api/v1/doubts/{d_id}/replies",
            headers=_auth(t_token),
            json={"message": "It stops infinite loop."},
        )

        # Student replies -> transitions to OPEN
        r_res = client.post(
            f"/api/v1/doubts/{d_id}/replies",
            headers=_auth(s_token),
            json={"message": "What happens if there are multiple base cases?"},
        )
        assert r_res.status_code == 201
        assert r_res.json()["updated_status"] == DoubtStatus.OPEN.value

    def test_12_student_resolves_doubt(self, client_with_settings):
        """Scenario 12: Student marks doubt RESOLVED -> status becomes RESOLVED with resolved_at."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_id = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Simple Question",
                "structured_question": "Understood now.",
                "original_transcript": "Understood now.",
            },
        ).json()["doubt"]["id"]

        patch_res = client.patch(
            f"/api/v1/doubts/{d_id}/status",
            headers=_auth(s_token),
            json={"status": "RESOLVED"},
        )
        assert patch_res.status_code == 200
        doubt = patch_res.json()["doubt"]
        assert doubt["status"] == DoubtStatus.RESOLVED.value
        assert doubt["resolved_at"] is not None

    def test_13_student_reopens_resolved_doubt(self, client_with_settings):
        """Scenario 13: Student reopens resolved doubt -> status becomes OPEN, resolved_at cleared."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_id = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Resolve and Reopen",
                "structured_question": "Details",
                "original_transcript": "Details",
            },
        ).json()["doubt"]["id"]

        # Resolve
        client.patch(f"/api/v1/doubts/{d_id}/status", headers=_auth(s_token), json={"status": "RESOLVED"})

        # Reopen
        reopen_res = client.patch(
            f"/api/v1/doubts/{d_id}/status",
            headers=_auth(s_token),
            json={"status": "OPEN"},
        )
        assert reopen_res.status_code == 200
        doubt = reopen_res.json()["doubt"]
        assert doubt["status"] == DoubtStatus.OPEN.value
        assert doubt["resolved_at"] is None

    def test_14_invalid_status_transition_rejection(self, client_with_settings):
        """Scenario 14: Setting invalid status returns 422."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_id = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Test Title",
                "structured_question": "Test Question",
                "original_transcript": "Test Transcript",
            },
        ).json()["doubt"]["id"]

        bad_res = client.patch(
            f"/api/v1/doubts/{d_id}/status",
            headers=_auth(s_token),
            json={"status": "NONEXISTENT_STATUS"},
        )
        assert bad_res.status_code == 422

    def test_15_filtering_and_pagination(self, client_with_settings):
        """Scenario 15: List doubts supports search, status, and subject filtering."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        # Create 2 doubts with different subjects
        client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "subject": "Math",
                "structured_title": "Calculus question",
                "structured_question": "Derivatives",
                "original_transcript": "Derivatives",
            },
        )
        client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "subject": "Physics",
                "structured_title": "Optics question",
                "structured_question": "Refraction index",
                "original_transcript": "Refraction index",
            },
        )

        # Filter by subject Math
        math_res = client.get(f"/api/v1/doubts?subject=Math", headers=_auth(s_token)).json()
        assert math_res["total"] == 1
        assert math_res["doubts"][0]["subject"] == "Math"

        # Search for Optics
        search_res = client.get(f"/api/v1/doubts?search=Optics", headers=_auth(s_token)).json()
        assert search_res["total"] == 1
        assert "Optics" in search_res["doubts"][0]["structured_title"]

    def test_16_invalid_input_validation(self, client_with_settings):
        """Scenario 16: Empty title or empty reply message returns 422 Unprocessable Entity."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        # Empty title
        empty_title_res = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "   ",
                "structured_question": "Valid Question",
                "original_transcript": "Valid Transcript",
            },
        )
        assert empty_title_res.status_code == 422

    def test_17_nonexistent_doubt_returns_404(self, client_with_settings):
        """Scenario 17: Querying nonexistent doubt returns 404 Not Found."""
        client, _ = client_with_settings()
        _, s_token = _register_user(client, "student", "Ananya")
        res = client.get("/api/v1/doubts/nonexistent-uuid", headers=_auth(s_token))
        assert res.status_code == 404

    def test_18_websocket_broadcast_on_new_doubt(self, client_with_settings):
        """Scenario 18: Verify WebSocket manager broadcast is triggered on doubt creation."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        with patch("app.api.v1.doubts.ws_manager.broadcast_to_classroom", new=AsyncMock()) as mock_bcast:
            res = client.post(
                "/api/v1/doubts",
                headers=_auth(s_token),
                json={
                    "classroom_id": c_id,
                    "structured_title": "WS Test Doubt",
                    "structured_question": "Checking real-time broadcast",
                    "original_transcript": "Checking real-time broadcast",
                },
            )
            assert res.status_code == 201
            assert mock_bcast.called is True
            call_kwargs = mock_bcast.call_args[1]
            assert call_kwargs["classroom_id"] == c_id
            assert call_kwargs["message"]["type"] == "new_doubt"

    def test_19_websocket_broadcast_on_reply_and_status(self, client_with_settings):
        """Scenario 19: Verify WebSocket broadcast is triggered on reply and status change."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_id = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "WS Event Flow",
                "structured_question": "Events testing",
                "original_transcript": "Events testing",
            },
        ).json()["doubt"]["id"]

        with patch("app.api.v1.doubts.ws_manager.broadcast_to_classroom", new=AsyncMock()) as mock_bcast:
            # Reply
            client.post(f"/api/v1/doubts/{d_id}/replies", headers=_auth(t_token), json={"message": "Good question."})
            assert mock_bcast.called is True
            assert mock_bcast.call_args[1]["message"]["type"] == "new_reply"

            # Status update
            client.patch(f"/api/v1/doubts/{d_id}/status", headers=_auth(s_token), json={"status": "RESOLVED"})
            assert mock_bcast.call_args[1]["message"]["type"] == "doubt_status_changed"

    def test_20_teacher_updates_doubt_priority(self, client_with_settings):
        """Scenario 20: Teacher can escalate priority (e.g. to URGENT)."""
        client, _ = client_with_settings()
        _, t_token = _register_user(client, "teacher", "Prof. Vikram")
        _, s_token = _register_user(client, "student", "Ananya")
        c_id, _ = _create_classroom_and_enroll(client, t_token, s_token)

        d_id = client.post(
            "/api/v1/doubts",
            headers=_auth(s_token),
            json={
                "classroom_id": c_id,
                "structured_title": "Exam Tomorrow Doubt",
                "structured_question": "Urgent conceptual bug",
                "original_transcript": "Urgent conceptual bug",
                "priority": "NORMAL",
            },
        ).json()["doubt"]["id"]

        p_res = client.patch(
            f"/api/v1/doubts/{d_id}/status",
            headers=_auth(t_token),
            json={"priority": "URGENT"},
        )
        assert p_res.status_code == 200
        assert p_res.json()["doubt"]["priority"] == "URGENT"
