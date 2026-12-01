"""Stage 7 tests: Persistent notifications, unread tracking, ownership, anonymity, and WebSocket updates."""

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
        db_file = tmp_path / f"test_stage7_{uuid.uuid4().hex[:8]}.db"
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
        json={"name": name, "description": "Test classroom"},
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


class TestStage7Notifications:
    """Test suite for notifications persistence, retrieval, read states, and triggers."""

    def test_01_teacher_receives_persistent_notification_on_student_doubt(self, client_with_settings):
        """When student submits a doubt, a persistent notification is created for the classroom teacher."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Stage7 Teacher")
        _, student_token = _register_user(client, "student", "Stage7 Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS701 Distributed Systems")
        _join_classroom(client, student_token, code)

        # Student submits doubt
        res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Understanding Event Loops in Python",
                "structured_question": "Why does an unclosed loop crash with 0xc0000008?",
                "original_transcript": "Why does an unclosed loop crash with error code?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert res.status_code == 201
        doubt_id = res.json()["doubt"]["id"]

        # Teacher lists notifications
        t_res = client.get(
            "/api/v1/notifications",
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert t_res.status_code == 200
        data = t_res.json()
        assert data["ok"] is True
        assert data["unread_count"] >= 1
        notifs = data["notifications"]
        assert any(n["doubt_id"] == doubt_id and n["notification_type"] == NotificationType.NEW_DOUBT for n in notifs)

    def test_02_anonymous_student_identity_privacy_in_notification(self, client_with_settings):
        """Anonymous doubt notification must NOT expose the student's real name."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Privacy Teacher")
        _, student_token = _register_user(client, "student", "Secret Student Name")

        classroom_id, code = _create_classroom(client, teacher_token, "CS702 Security")
        _join_classroom(client, student_token, code)

        res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Confidential Anonymous Question",
                "structured_question": "Does my real name appear in the notification?",
                "original_transcript": "Does my real name appear in the notification?",
                "is_anonymous": True,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert res.status_code == 201
        doubt_id = res.json()["doubt"]["id"]

        t_res = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"})
        assert t_res.status_code == 200
        matching = [n for n in t_res.json()["notifications"] if n["doubt_id"] == doubt_id]
        assert len(matching) == 1
        assert "Anonymous Student" in matching[0]["message"]
        assert "Secret Student Name" not in matching[0]["message"]

    def test_03_student_receives_notification_on_teacher_reply(self, client_with_settings):
        """When teacher replies to a doubt, the submitting student receives a persistent notification."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Algorithm Expert")
        _, student_token = _register_user(client, "student", "Alice Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS703 Algorithms")
        _join_classroom(client, student_token, code)

        # Student submits doubt
        res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Dijkstra negative weights",
                "structured_question": "Can Dijkstra handle negative weight cycles?",
                "original_transcript": "Can Dijkstra handle negative weight cycles?",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert res.status_code == 201
        doubt_id = res.json()["doubt"]["id"]

        # Teacher posts reply
        reply_res = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "No, Dijkstra assumes non-negative edge weights. Use Bellman-Ford instead."},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert reply_res.status_code == 201
        assert reply_res.json()["updated_status"] == DoubtStatus.ANSWERED.value

        # Student checks notifications
        s_res = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {student_token}"})
        assert s_res.status_code == 200
        s_data = s_res.json()
        assert s_data["unread_count"] >= 1
        reply_notifs = [n for n in s_data["notifications"] if n["doubt_id"] == doubt_id]
        assert len(reply_notifs) == 1
        assert reply_notifs[0]["notification_type"] == NotificationType.TEACHER_REPLY
        assert "Prof. Algorithm Expert" in reply_notifs[0]["message"]

    def test_04_notification_ownership_and_cross_user_isolation(self, client_with_settings):
        """Users can only view and modify their own notifications. Cross-user access is rejected."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. System Arch")
        _, student1_token = _register_user(client, "student", "Student One")
        _, student2_token = _register_user(client, "student", "Student Two")

        classroom_id, code = _create_classroom(client, teacher_token, "CS704 Architecture")
        _join_classroom(client, student1_token, code)
        _join_classroom(client, student2_token, code)

        # Student 1 doubt + Teacher reply -> Notification for Student 1
        res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Private Question from Student 1",
                "structured_question": "Private question body",
                "original_transcript": "Private question body",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student1_token}"},
        )
        doubt_id = res.json()["doubt"]["id"]

        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Teacher answer to Student 1"},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )

        # Student 1 gets notification
        s1_res = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {student1_token}"})
        s1_notif_id = s1_res.json()["notifications"][0]["id"]

        # Student 2 checks notifications -> Must NOT see Student 1's notification
        s2_res = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {student2_token}"})
        s2_notifs = s2_res.json()["notifications"]
        assert not any(n["id"] == s1_notif_id for n in s2_notifs)

        # Student 2 tries to mark Student 1's notification as read -> 403 Forbidden
        patch_res = client.patch(
            f"/api/v1/notifications/{s1_notif_id}/read",
            headers={"Authorization": f"Bearer {student2_token}"},
        )
        assert patch_res.status_code == 403

    def test_05_mark_single_and_all_notifications_read(self, client_with_settings):
        """Mark as read updates is_read flag, timestamps, and decrements unread count."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Tracking")
        _, student_token = _register_user(client, "student", "Student Mark")

        classroom_id, code = _create_classroom(client, teacher_token, "CS705 Tracking")
        _join_classroom(client, student_token, code)

        res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Read state test question",
                "structured_question": "Read state test question",
                "original_transcript": "Read state test question",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = res.json()["doubt"]["id"]
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Test response"},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )

        # Get unread notification
        list_res = client.get(
            "/api/v1/notifications?unread_only=true",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        unread_notifs = list_res.json()["notifications"]
        assert len(unread_notifs) >= 1
        notif_id = unread_notifs[0]["id"]
        initial_unread = list_res.json()["unread_count"]

        # Mark single as read
        read_res = client.patch(
            f"/api/v1/notifications/{notif_id}/read",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert read_res.status_code == 200
        assert read_res.json()["notification"]["is_read"] is True
        assert read_res.json()["notification"]["read_at"] is not None
        assert read_res.json()["unread_count"] == initial_unread - 1

        # Mark all as read
        all_res = client.post(
            "/api/v1/notifications/read-all",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert all_res.status_code == 200
        assert all_res.json()["unread_count"] == 0

    def test_06_websocket_classroom_authorization_and_connection(self, client_with_settings):
        """WebSocket connection requires valid JWT and verified classroom membership."""
        client, _ = client_with_settings()
        _, teacher1_token = _register_user(client, "teacher", "Prof. Class One")
        _, teacher2_token = _register_user(client, "teacher", "Prof. Class Two")
        _, student1_token = _register_user(client, "student", "Student Joined")

        classroom1_id, code1 = _create_classroom(client, teacher1_token, "CS706 Realtime")
        _create_classroom(client, teacher2_token, "CS707 Other Realtime")
        _join_classroom(client, student1_token, code1)

        # Authorized student connects successfully
        with client.websocket_connect(f"/api/v1/ws/classrooms/{classroom1_id}?token={student1_token}") as ws:
            connected_msg = ws.receive_json()
            assert connected_msg["type"] == "connected"
            assert connected_msg["classroom_id"] == classroom1_id

            # Heartbeat ping/pong
            ws.send_text("ping")
            pong = ws.receive_json()
            assert pong["type"] == "pong"

        # Unauthorized teacher2 (teaches classroom2, not classroom1) is rejected
        with pytest.raises(Exception):
            with client.websocket_connect(f"/api/v1/ws/classrooms/{classroom1_id}?token={teacher2_token}"):
                pass

    def test_07_no_duplicate_notifications_on_idempotent_operations(self, client_with_settings):
        """Duplicate doubt submission prevention means only one notification is created for the teacher."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. No Dupe")
        _, student_token = _register_user(client, "student", "Dupe Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS708 No Duplicates")
        _join_classroom(client, student_token, code)

        payload = {
            "classroom_id": classroom_id,
            "structured_title": "Duplicate Test Question",
            "structured_question": "Will this create two notifications?",
            "original_transcript": "Will this create two notifications?",
            "is_anonymous": False,
        }

        # Submit once
        res1 = client.post("/api/v1/doubts", json=payload, headers={"Authorization": f"Bearer {student_token}"})
        assert res1.status_code == 201
        doubt_id = res1.json()["doubt"]["id"]

        # Submit again (within 60s window -> same doubt returned, no new notification)
        res2 = client.post("/api/v1/doubts", json=payload, headers={"Authorization": f"Bearer {student_token}"})
        assert res2.status_code == 201
        assert res2.json()["doubt"]["id"] == doubt_id  # same doubt returned

        # Teacher should only have 1 notification for this doubt
        t_res = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {teacher_token}"})
        doubt_notifs = [n for n in t_res.json()["notifications"] if n["doubt_id"] == doubt_id]
        assert len(doubt_notifs) == 1

    def test_08_notification_404_on_missing_notification(self, client_with_settings):
        """Mark-as-read returns 404 for a notification ID that doesn't exist."""
        client, _ = client_with_settings()
        _, student_token = _register_user(client, "student", "Lonely Student")

        res = client.patch(
            f"/api/v1/notifications/nonexistent-notif-id-9999/read",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert res.status_code == 404

    def test_09_unauthenticated_notification_access_rejected(self, client_with_settings):
        """Notification endpoints require authentication (FastAPI returns 403 for missing bearer)."""
        client, _ = client_with_settings()

        # FastAPI's HTTPBearer returns 403 when no credentials are present
        list_res = client.get("/api/v1/notifications")
        assert list_res.status_code in (401, 403)

        mark_res = client.patch("/api/v1/notifications/some-id/read")
        assert mark_res.status_code in (401, 403)

        mark_all_res = client.post("/api/v1/notifications/read-all")
        assert mark_all_res.status_code in (401, 403)

    def test_10_student_followup_notifies_teacher(self, client_with_settings):
        """When student posts a follow-up reply, the teacher receives a notification."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Followup Watcher")
        _, student_token = _register_user(client, "student", "Followup Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS710 Followups")
        _join_classroom(client, student_token, code)

        # Student submits doubt
        res = client.post(
            "/api/v1/doubts",
            json={
                "classroom_id": classroom_id,
                "structured_title": "Initial Doubt",
                "structured_question": "Initial doubt question",
                "original_transcript": "Initial doubt question",
                "is_anonymous": False,
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        doubt_id = res.json()["doubt"]["id"]

        # Teacher replies first
        client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Initial teacher response"},
            headers={"Authorization": f"Bearer {teacher_token}"},
        )

        # Count teacher notifications after initial setup
        initial_notifs = client.get(
            "/api/v1/notifications",
            headers={"Authorization": f"Bearer {teacher_token}"},
        ).json()["unread_count"]

        # Student posts follow-up
        followup_res = client.post(
            f"/api/v1/doubts/{doubt_id}/replies",
            json={"message": "Actually I have a follow-up question on that..."},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert followup_res.status_code == 201
        assert followup_res.json()["updated_status"] == DoubtStatus.OPEN.value

        # Teacher should have a new notification for the follow-up
        final_notifs = client.get(
            "/api/v1/notifications",
            headers={"Authorization": f"Bearer {teacher_token}"},
        ).json()["unread_count"]
        assert final_notifs > initial_notifs

    def test_10_websocket_rejects_nonexistent_classroom_and_keeps_valid_session_stable(self, client_with_settings):
        """Placeholder classroom IDs are rejected while live classroom sockets stay open across heartbeats."""
        client, _ = client_with_settings()
        _, teacher_token = _register_user(client, "teacher", "Prof. Stable WS")
        _, student_token = _register_user(client, "student", "Stable WS Student")

        classroom_id, code = _create_classroom(client, teacher_token, "CS711 Stable WS")
        _join_classroom(client, student_token, code)

        # Placeholder/non-existent classroom ID must be rejected cleanly
        with pytest.raises(Exception):
            with client.websocket_connect(f"/api/v1/ws/classrooms/cls-cs201?token={student_token}"):
                pass

        # Live classroom socket accepts and sustains repeated heartbeats without closing
        with client.websocket_connect(f"/api/v1/ws/classrooms/{classroom_id}?token={student_token}") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "connected"
            for _ in range(3):
                ws.send_text("ping")
                assert ws.receive_json() == {"type": "pong"}
