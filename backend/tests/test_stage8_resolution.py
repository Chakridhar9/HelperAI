"""Stage 8 tests: Doubt Resolution & Closed-Loop Learning.

Tests cover:
1. Student follow-up transitions doubt to OPEN.
2. Teacher response after follow-up transitions to ANSWERED.
3. Student marks doubt as RESOLVED (sets resolved_at, notifies teacher).
4. Student reopens a resolved doubt (clears resolved_at, notifies teacher).
5. Unauthorized student cannot follow up on another student's doubt.
6. Unauthorized student cannot resolve another student's doubt.
7. Teacher cannot respond to another classroom's doubt.
8. Anonymous student privacy preserved throughout follow-up and resolution.
9. Notification correctness for resolution lifecycle.
10. Resolved doubts accessible in history and filtering.
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.doubt import DoubtStatus
from app.models.notification import NotificationType


@pytest.fixture()
def client_with_settings(tmp_path):
    """Factory: create TestClient with per-test settings override and isolated DB."""
    _created: list[TestClient] = []

    def _make(extra_settings: dict = None):
        db_file = tmp_path / f"test_stage8_{uuid.uuid4().hex[:8]}.db"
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
    email = f"{role}_{uuid.uuid4().hex[:6]}@example.com"
    res = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "Password123!",
            "role": role,
        },
    )
    assert res.status_code == 201, f"Registration failed: {res.status_code} {res.text}"
    token = res.json()["access_token"]
    user_id = res.json()["user"]["id"]
    return user_id, token


def _create_classroom(client: TestClient, teacher_token: str, name: str) -> tuple[str, str]:
    """Create a classroom and return (classroom_id, code)."""
    res = client.post(
        "/api/v1/classrooms",
        json={"name": name, "description": "Stage 8 test classroom"},
        headers={"Authorization": f"Bearer {teacher_token}"},
    )
    assert res.status_code == 201
    return res.json()["id"], res.json()["code"]


def _join_classroom(client: TestClient, student_token: str, code: str) -> None:
    res = client.post(
        "/api/v1/classrooms/join",
        json={"code": code},
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert res.status_code == 200


class TestStage8DoubtResolution:
    """Test suite for closed-loop doubt resolution and student-teacher interactions."""

    def test_01_student_followup_message_reopens_doubt(self, client_with_settings):
        """When student posts a follow-up, the doubt status transitions back to OPEN."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Resolution")
        _, student_token = _register_user(client, "student", "Student Followup")

        classroom_id, code = _create_classroom(client, teacher_token, "CS801 Algorithms")
        _join_classroom(client, student_token, code)

        # 1. Student submits doubt
        sub_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Recursion base case question",
                "structured_question": "Why does missing base case cause RecursionError?",
                "original_transcript": "Why does missing base case cause RecursionError?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert sub_res.status_code == 201
        doubt_id = sub_res.json()["doubt"]["id"]

        # 2. Teacher replies
        t_reply = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Without a base case, the stack frames accumulate until recursion depth is reached."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert t_reply.status_code == 201
        assert t_reply.json()["updated_status"] == DoubtStatus.ANSWERED.value

        # 3. Student posts follow-up
        s_followup = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Can we increase recursion depth with sys.setrecursionlimit?"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert s_followup.status_code == 201
        assert s_followup.json()["updated_status"] == DoubtStatus.OPEN.value

        # Verify doubt status is OPEN in DB
        get_res = client.get(f"/api/v1/doubts/{doubt_id}", headers={"Authorization": f"Bearer {student_token}"})
        assert get_res.status_code == 200
        doubt = get_res.json()["doubt"]
        assert doubt["status"] == DoubtStatus.OPEN.value
        assert len(doubt["replies"]) == 2

    def test_02_teacher_response_after_followup(self, client_with_settings):
        """Teacher can reply to a follow-up, returning status to ANSWERED with full chronological history."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. DataStructures")
        _, student_token = _register_user(client, "student", "Curious Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS802 Advanced DSA")
        _join_classroom(client, student_token, code)

        # Submit -> Teacher reply -> Student followup -> Teacher second reply
        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "AVL tree rotations",
                "structured_question": "When do we need a double rotation?",
                "original_transcript": "When do we need a double rotation?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Double rotation (LR or RL) is needed when the child node has an opposite-sign balance factor."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Could you provide a small numerical example?"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        final_reply = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Sure: inserting 10, then 30, then 20 creates an RL imbalance at 10. Rotate right at 30, then left at 10."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert final_reply.status_code == 201
        assert final_reply.json()["updated_status"] == DoubtStatus.ANSWERED.value

        # Check full thread
        d_res = client.get(f"/api/v1/doubts/{doubt_id}", headers={"Authorization": f"Bearer {student_token}"})
        replies = d_res.json()["doubt"]["replies"]
        assert len(replies) == 3
        assert replies[0]["author_role"] == "teacher"
        assert replies[1]["author_role"] == "student"
        assert replies[2]["author_role"] == "teacher"

    def test_03_student_marks_doubt_resolved(self, client_with_settings):
        """Student confirms understanding, transitioning doubt to RESOLVED."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Calculus")
        _, student_token = _register_user(client, "student", "Student Calc")

        classroom_id, code = _create_classroom(client, teacher_token, "MA101 Calculus")
        _join_classroom(client, student_token, code)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Chain rule intuition",
                "structured_question": "How to think about chain rule physically?",
                "original_transcript": "How to think about chain rule physically?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Think of gears turning: gear A turns gear B at 2x, gear B turns C at 3x, so A turns C at 6x."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )

        # Student resolves
        resolve_res = client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "RESOLVED"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert resolve_res.status_code == 200
        resolved_doubt = resolve_res.json()["doubt"]
        assert resolved_doubt["status"] == DoubtStatus.RESOLVED.value
        assert resolved_doubt["resolved_at"] is not None

        # Teacher receives notification that doubt was resolved
        t_notifs = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"})
        assert t_notifs.status_code == 200
        notifs = t_notifs.json()["notifications"]
        assert any(n["doubt_id"] == doubt_id and "resolved" in n["title"].lower() for n in notifs)

    def test_04_student_reopens_resolved_doubt(self, client_with_settings):
        """Student can reopen a previously resolved doubt if they need further clarification."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Physics")
        _, student_token = _register_user(client, "student", "Student Physics")

        classroom_id, code = _create_classroom(client, teacher_token, "PHY101 Mechanics")
        _join_classroom(client, student_token, code)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Friction force direction",
                "structured_question": "Does friction always oppose motion?",
                "original_transcript": "Does friction always oppose motion?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        # Teacher replies, student resolves
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Friction opposes relative motion between contacting surfaces, not always net motion."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "RESOLVED"},
            headers={"Authorization": f"Bearer {student_token}"},
        )

        # Student reopens
        reopen_res = client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "OPEN"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert reopen_res.status_code == 200
        reopened = reopen_res.json()["doubt"]
        assert reopened["status"] == DoubtStatus.OPEN.value
        assert reopened["resolved_at"] is None

        # Teacher receives reopen notification
        t_notifs = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"})
        notifs = t_notifs.json()["notifications"]
        assert any(n["doubt_id"] == doubt_id and "reopened" in n["title"].lower() for n in notifs)

    def test_05_unauthorized_student_cannot_followup(self, client_with_settings):
        """Another student enrolled in the same class cannot post a reply to someone else's doubt."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Guarded")
        _, student1_token = _register_user(client, "student", "Owner Student")
        _, student2_token = _register_user(client, "student", "Other Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS803 Security")
        _join_classroom(client, student1_token, code)
        _join_classroom(client, student2_token, code)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Private student doubt",
                "structured_question": "Only owner should reply here",
                "original_transcript": "Only owner should reply here",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student1_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        # Student 2 attempts to reply -> 403 Forbidden
        reply_res = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Unauthorized reply from student 2"},
            headers={"Authorization": f"Bearer {student2_token}"},
        )
        assert reply_res.status_code == 403

    def test_06_unauthorized_student_cannot_resolve_another_doubt(self, client_with_settings):
        """A student cannot mark another student's doubt as resolved or open."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Permissions")
        _, student1_token = _register_user(client, "student", "Student A")
        _, student2_token = _register_user(client, "student", "Student B")

        classroom_id, code = _create_classroom(client, teacher_token, "CS804 Networks")
        _join_classroom(client, student1_token, code)
        _join_classroom(client, student2_token, code)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "TCP handshake question",
                "structured_question": "Why 3-way handshake instead of 2-way?",
                "original_transcript": "Why 3-way handshake instead of 2-way?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student1_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        # Student 2 tries to resolve Student 1's doubt -> 403 Forbidden
        patch_res = client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "RESOLVED"},
            headers={"Authorization": f"Bearer {student2_token}"},
        )
        assert patch_res.status_code == 403

    def test_07_teacher_cannot_respond_to_another_classroom_doubt(self, client_with_settings):
        """A teacher cannot post replies to doubts in classrooms they do not teach."""
        client, _ = client_with_settings()
        _, teacher1_token = _register_user(client, "teacher", "Prof. Teacher One")
        _, teacher2_token = _register_user(client, "teacher", "Prof. Teacher Two")
        _, student_token = _register_user(client, "student", "Enrolled Student")

        classroom1_id, code1 = _create_classroom(client, teacher1_token, "CS805 Operating Systems")
        _create_classroom(client, teacher2_token, "CS806 Compilers")
        _join_classroom(client, student_token, code1)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom1_id,
                "structured_title": "Deadlock prevention",
                "structured_question": "Explain Coffman conditions",
                "original_transcript": "Explain Coffman conditions",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        # Teacher 2 (not the teacher of classroom 1) attempts to reply -> 403 Forbidden
        reply_res = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Unauthorized teacher response"},
            headers={"Authorization": f"Bearer {teacher2_token}"},
        )
        assert reply_res.status_code == 403

    def test_08_anonymous_privacy_preserved_throughout_lifecycle(self, client_with_settings):
        """Anonymous student name is never leaked in follow-ups, resolution, or notifications."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Anonymity Guardian")
        _, student_token = _register_user(client, "student", "Super Secret Identity")

        classroom_id, code = _create_classroom(client, teacher_token, "CS807 Cryptography")
        _join_classroom(client, student_token, code)

        # 1. Anonymous submission
        sub_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Confidential doubt",
                "structured_question": "Is RSA quantum resistant?",
                "original_transcript": "Is RSA quantum resistant?",
                "is_anonymous": True,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = sub_res.json()["doubt"]["id"]

        # 2. Teacher replies
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "No, Shor's algorithm can factor integers in polynomial time on a quantum computer."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )

        # 3. Student posts follow-up
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "What about lattice-based cryptography?"},
            headers={"Authorization": f"Bearer {student_token}"},
        )

        # 4. Student resolves
        client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "RESOLVED"},
            headers={"Authorization": f"Bearer {student_token}"},
        )

        # Teacher inspects doubt list and doubt detail
        t_list = client.get(f"/api/v1/doubts/{doubt_id}", headers={"Authorization": f"Bearer {teacher_token}"})
        assert t_list.status_code == 200
        d_data = t_list.json()["doubt"]
        assert d_data["is_anonymous"] is True
        assert d_data["student_name"] == "Anonymous Student"
        assert d_data["student_id"] is None

        # Check all replies in teacher view
        for r in d_data["replies"]:
            if r["author_role"] == "student":
                assert r["author_name"] == "Anonymous Student"
                assert r["author_id"] is None
                assert "Super Secret Identity" not in r["author_name"]

        # Check teacher notifications — no real student name
        t_notifs = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"})
        for n in t_notifs.json()["notifications"]:
            if n["doubt_id"] == doubt_id:
                assert "Super Secret Identity" not in n["message"]
                assert "Anonymous Student" in n["message"]

    def test_09_notification_correctness_and_uniqueness(self, client_with_settings):
        """Verifies notifications are generated with proper types, recipients, and doubt links."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Notifications")
        _, student_token = _register_user(client, "student", "Student Bell")

        classroom_id, code = _create_classroom(client, teacher_token, "CS808 Realtime Systems")
        _join_classroom(client, student_token, code)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Priority inversion problem",
                "structured_question": "How does priority inheritance fix it?",
                "original_transcript": "How does priority inheritance fix it?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        # Teacher notification on new doubt
        t_notifs1 = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"}).json()
        assert any(n["doubt_id"] == doubt_id and n["notification_type"] == NotificationType.NEW_DOUBT for n in t_notifs1["notifications"])

        # Teacher replies -> student gets TEACHER_REPLY
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Priority inheritance temporarily boosts the lower priority task holding the resource."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        s_notifs = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {student_token}"}).json()
        assert any(n["doubt_id"] == doubt_id and n["notification_type"] == NotificationType.TEACHER_REPLY for n in s_notifs["notifications"])

        # Student resolves -> teacher gets DOUBT_STATUS_CHANGED
        client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "RESOLVED"},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        t_notifs2 = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"}).json()
        status_notifs = [n for n in t_notifs2["notifications"] if n["doubt_id"] == doubt_id and n["notification_type"] == NotificationType.DOUBT_STATUS_CHANGED]
        assert len(status_notifs) >= 1

    def test_10_resolved_doubt_accessible_in_history_and_filtering(self, client_with_settings):
        """Resolved doubts remain accessible in list queries, filters, and detail views with complete thread history."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Archival")
        _, student_token = _register_user(client, "student", "Archive Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS809 Databases")
        _join_classroom(client, student_token, code)

        doubt_res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "ACID properties isolation levels",
                "structured_question": "What is phantom read in repeatable read?",
                "original_transcript": "What is phantom read in repeatable read?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = doubt_res.json()["doubt"]["id"]

        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "A phantom read occurs when a transaction reads rows matching a condition, and a concurrent transaction inserts new matching rows."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        client.patch(
            f"/api/v1/doubts/{doubt_id}/status",
            json={"status": "RESOLVED"},
            headers={"Authorization": f"Bearer {student_token}"},
        )

        # 1. Filter by status=RESOLVED as Student
        s_list = client.get("/api/v1/doubts?status=RESOLVED", headers={"Authorization": f"Bearer {student_token}"})
        assert s_list.status_code == 200
        assert any(d["id"] == doubt_id and d["status"] == DoubtStatus.RESOLVED.value for d in s_list.json()["doubts"])

        # 2. Filter by status=RESOLVED as Teacher
        t_list = client.get("/api/v1/doubts?status=RESOLVED", headers={"Authorization": f"Bearer {teacher_token}"})
        assert t_list.status_code == 200
        assert any(d["id"] == doubt_id and d["status"] == DoubtStatus.RESOLVED.value for d in t_list.json()["doubts"])

        # 3. Retrieve detail with full replies intact
        detail_res = client.get(f"/api/v1/doubts/{doubt_id}", headers={"Authorization": f"Bearer {student_token}"})
        assert detail_res.status_code == 200
        doubt_data = detail_res.json()["doubt"]
        assert doubt_data["status"] == DoubtStatus.RESOLVED.value
        assert doubt_data["resolved_at"] is not None
        assert len(doubt_data["replies"]) == 1
