"""Stage 3 tests: authentication, RBAC, classroom isolation, demo login, and WebSocket auth."""

from datetime import timedelta

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.core.security import create_access_token
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_stage3.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file}",
        _env_file=None,
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as c:
        yield c, settings


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_login_me_and_invalid_tokens(client) -> None:
    c, settings = client

    # Register student
    reg = c.post(
        "/api/v1/auth/register",
        json={
            "name": "Ananya Rao",
            "email": "ananya@example.com",
            "password": "StrongPassword123!",
            "role": "student",
            "preferred_language": "te",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["user"]["email"] == "ananya@example.com"
    assert reg_body["user"]["role"] == "student"
    assert reg_body["user"]["is_verified"] is False
    assert reg_body["user"]["is_demo"] is False
    assert "hashed_password" not in reg_body["user"]
    token = reg_body["access_token"]

    # Duplicate email rejected
    dup = c.post(
        "/api/v1/auth/register",
        json={
            "name": "Ananya Duplicate",
            "email": "ananya@example.com",
            "password": "StrongPassword123!",
            "role": "student",
        },
    )
    assert dup.status_code == 409

    # Login succeeds
    login = c.post(
        "/api/v1/auth/login",
        json={"email": "ananya@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["id"] == reg_body["user"]["id"]

    # Wrong password fails
    bad_login = c.post(
        "/api/v1/auth/login",
        json={"email": "ananya@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # /me succeeds with valid token
    me = c.get("/api/v1/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["email"] == "ananya@example.com"

    # /me rejects missing/malformed/expired token
    assert c.get("/api/v1/auth/me").status_code in (401, 403)
    assert c.get("/api/v1/auth/me", headers=_auth_header("not.a.jwt")).status_code == 401

    expired_token = create_access_token(
        reg_body["user"]["id"],
        "student",
        settings=settings,
        expires_delta=timedelta(minutes=-5),
    )
    assert c.get("/api/v1/auth/me", headers=_auth_header(expired_token)).status_code == 401


def test_demo_logins_and_disabled_demo_mode(tmp_path) -> None:
    db_file = tmp_path / "test_demo.db"
    enabled_settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file}",
        demo_mode_enabled=True,
        _env_file=None,
    )
    app = create_app(settings_override=enabled_settings)
    with TestClient(app) as c:
        s_res = c.post("/api/v1/auth/demo/student")
        assert s_res.status_code == 200
        assert s_res.json()["user"]["role"] == "student"
        assert s_res.json()["user"]["is_demo"] is True
        assert s_res.json()["user"]["is_verified"] is True

        t_res = c.post("/api/v1/auth/demo/teacher")
        assert t_res.status_code == 200
        assert t_res.json()["user"]["role"] == "teacher"
        assert t_res.json()["user"]["is_demo"] is True

    disabled_settings = Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file}",
        demo_mode_enabled=False,
        _env_file=None,
    )
    app_disabled = create_app(settings_override=disabled_settings)
    with TestClient(app_disabled) as c2:
        assert c2.post("/api/v1/auth/demo/student").status_code == 403
        assert c2.post("/api/v1/auth/demo/teacher").status_code == 403


def test_classroom_rbac_and_isolation(client) -> None:
    c, _ = client

    t1 = c.post(
        "/api/v1/auth/register",
        json={
            "name": "Teacher One",
            "email": "t1@example.com",
            "password": "Password123!",
            "role": "teacher",
        },
    ).json()["access_token"]

    t2 = c.post(
        "/api/v1/auth/register",
        json={
            "name": "Teacher Two",
            "email": "t2@example.com",
            "password": "Password123!",
            "role": "teacher",
        },
    ).json()["access_token"]

    s1 = c.post(
        "/api/v1/auth/register",
        json={
            "name": "Student One",
            "email": "s1@example.com",
            "password": "Password123!",
            "role": "student",
        },
    ).json()["access_token"]

    s2 = c.post(
        "/api/v1/auth/register",
        json={
            "name": "Student Two",
            "email": "s2@example.com",
            "password": "Password123!",
            "role": "student",
        },
    ).json()["access_token"]

    # Student cannot create classroom
    assert (
        c.post(
            "/api/v1/classrooms",
            json={"name": "Illegal Class"},
            headers=_auth_header(s1),
        ).status_code
        == 403
    )

    # Teacher 1 creates classroom
    create_res = c.post(
        "/api/v1/classrooms",
        json={"name": "CS201 Data Structures", "description": "Trees and Graphs"},
        headers=_auth_header(t1),
    )
    assert create_res.status_code == 201
    cls = create_res.json()
    cls_id = cls["id"]
    cls_code = cls["code"]

    # Teacher 1 adds a subject
    subj_res = c.post(
        f"/api/v1/classrooms/{cls_id}/subjects",
        json={"name": "Recursion"},
        headers=_auth_header(t1),
    )
    assert subj_res.status_code == 201
    assert subj_res.json()["name"] == "Recursion"

    # Teacher 2 cannot view or modify Teacher 1's classroom
    assert c.get(f"/api/v1/classrooms/{cls_id}", headers=_auth_header(t2)).status_code == 403
    assert (
        c.post(
            f"/api/v1/classrooms/{cls_id}/subjects",
            json={"name": "Hacked"},
            headers=_auth_header(t2),
        ).status_code
        == 403
    )

    # Student 2 (not enrolled) cannot view classroom
    assert c.get(f"/api/v1/classrooms/{cls_id}", headers=_auth_header(s2)).status_code == 403

    # Teacher cannot use student join endpoint
    assert (
        c.post(
            "/api/v1/classrooms/join",
            json={"code": cls_code},
            headers=_auth_header(t2),
        ).status_code
        == 403
    )

    # Student 1 joins via code
    join_res = c.post(
        "/api/v1/classrooms/join",
        json={"code": cls_code.lower()},
        headers=_auth_header(s1),
    )
    assert join_res.status_code == 200
    assert join_res.json()["ok"] is True
    assert join_res.json()["classroom"]["id"] == cls_id

    # Student 1 can now view classroom and sees it in list
    assert c.get(f"/api/v1/classrooms/{cls_id}", headers=_auth_header(s1)).status_code == 200
    s1_list = c.get("/api/v1/classrooms", headers=_auth_header(s1)).json()["classrooms"]
    assert len(s1_list) == 1
    assert s1_list[0]["member_count"] == 1

    # Student 2 still sees 0 classrooms
    s2_list = c.get("/api/v1/classrooms", headers=_auth_header(s2)).json()["classrooms"]
    assert len(s2_list) == 0


def test_websocket_auth_and_classroom_authorization(client) -> None:
    c, _ = client

    t1 = c.post(
        "/api/v1/auth/register",
        json={
            "name": "WS Teacher",
            "email": "wst@example.com",
            "password": "Password123!",
            "role": "teacher",
        },
    ).json()["access_token"]

    s_out = c.post(
        "/api/v1/auth/register",
        json={
            "name": "WS Outsider",
            "email": "wso@example.com",
            "password": "Password123!",
            "role": "student",
        },
    ).json()["access_token"]

    cls_id = c.post(
        "/api/v1/classrooms",
        json={"name": "WS Physics"},
        headers=_auth_header(t1),
    ).json()["id"]

    # Missing token rejected
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect(f"/api/v1/ws/classrooms/{cls_id}"):
            pass

    # Unauthorized student rejected
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect(f"/api/v1/ws/classrooms/{cls_id}?token={s_out}"):
            pass

    # Owner teacher succeeds
    with c.websocket_connect(f"/api/v1/ws/classrooms/{cls_id}?token={t1}") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        assert hello["classroom_id"] == cls_id
        assert hello["role"] == "teacher"
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}
