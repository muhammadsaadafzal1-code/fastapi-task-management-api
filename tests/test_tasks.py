"""Task tests: CRUD, user isolation, filtering, search, and pagination."""

from tests.conftest import register_and_login


def _create_task(client, headers, **overrides):
    payload = {"title": "Write tests"}
    payload.update(overrides)
    response = client.post("/tasks", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_task_crud_lifecycle(client, auth_headers):
    created = _create_task(
        client,
        auth_headers,
        description="Cover the API",
        priority="high",
        due_date="2026-12-31",
    )
    assert created["status"] == "todo"
    assert created["priority"] == "high"
    assert created["due_date"] == "2026-12-31"
    task_id = created["id"]

    fetched = client.get(f"/tasks/{task_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Write tests"

    patched = client.patch(
        f"/tasks/{task_id}", json={"status": "in_progress"}, headers=auth_headers
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "in_progress"
    assert patched.json()["title"] == "Write tests"  # untouched fields stay

    replaced = client.put(
        f"/tasks/{task_id}",
        json={"title": "Ship it", "status": "done", "priority": "low"},
        headers=auth_headers,
    )
    assert replaced.status_code == 200
    assert replaced.json()["title"] == "Ship it"
    assert replaced.json()["description"] is None  # PUT replaces everything

    deleted = client.delete(f"/tasks/{task_id}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"/tasks/{task_id}", headers=auth_headers).status_code == 404


def test_tasks_require_authentication(client):
    assert client.get("/tasks").status_code == 401
    assert client.post("/tasks", json={"title": "Nope"}).status_code == 401


def test_task_validation_errors(client, auth_headers):
    assert client.post("/tasks", json={"title": ""}, headers=auth_headers).status_code == 422
    assert (
        client.post(
            "/tasks", json={"title": "X", "priority": "urgent"}, headers=auth_headers
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/tasks", json={"title": "X", "status": "doing"}, headers=auth_headers
        ).status_code
        == 422
    )


def test_user_isolation(client):
    alice = register_and_login(client, email="alice@example.com", name="Alice")
    bob = register_and_login(client, email="bob@example.com", name="Bob")

    task = _create_task(client, alice, title="Alice's private task")

    # Bob cannot see it in his list...
    bob_list = client.get("/tasks", headers=bob).json()
    assert bob_list["total"] == 0

    # ...and direct access looks exactly like "does not exist".
    assert client.get(f"/tasks/{task['id']}", headers=bob).status_code == 404
    assert (
        client.patch(f"/tasks/{task['id']}", json={"title": "Hacked"}, headers=bob).status_code
        == 404
    )
    assert client.delete(f"/tasks/{task['id']}", headers=bob).status_code == 404

    # Alice's task is untouched.
    still_there = client.get(f"/tasks/{task['id']}", headers=alice)
    assert still_there.status_code == 200
    assert still_there.json()["title"] == "Alice's private task"


def test_filtering_by_status_priority_and_project(client, auth_headers):
    project = client.post(
        "/projects", json={"name": "Portfolio"}, headers=auth_headers
    ).json()
    _create_task(client, auth_headers, title="A", status="todo", priority="high",
                 project_id=project["id"])
    _create_task(client, auth_headers, title="B", status="done", priority="low")
    _create_task(client, auth_headers, title="C", status="todo", priority="low")

    by_status = client.get("/tasks", params={"status": "todo"}, headers=auth_headers).json()
    assert by_status["total"] == 2
    assert {t["title"] for t in by_status["items"]} == {"A", "C"}

    by_priority = client.get(
        "/tasks", params={"priority": "high"}, headers=auth_headers
    ).json()
    assert [t["title"] for t in by_priority["items"]] == ["A"]

    by_project = client.get(
        "/tasks", params={"project_id": project["id"]}, headers=auth_headers
    ).json()
    assert [t["title"] for t in by_project["items"]] == ["A"]

    combined = client.get(
        "/tasks", params={"status": "todo", "priority": "low"}, headers=auth_headers
    ).json()
    assert [t["title"] for t in combined["items"]] == ["C"]


def test_search_matches_title_and_description(client, auth_headers):
    _create_task(client, auth_headers, title="Buy groceries", description="Milk and eggs")
    _create_task(client, auth_headers, title="Call the bank", description="Ask about savings")
    _create_task(client, auth_headers, title="Gym", description="Leg day")

    by_title = client.get("/tasks", params={"search": "groceries"}, headers=auth_headers).json()
    assert [t["title"] for t in by_title["items"]] == ["Buy groceries"]

    by_description = client.get(
        "/tasks", params={"search": "savings"}, headers=auth_headers
    ).json()
    assert [t["title"] for t in by_description["items"]] == ["Call the bank"]


def test_pagination(client, auth_headers):
    for i in range(5):
        _create_task(client, auth_headers, title=f"Task {i}")

    page1 = client.get("/tasks", params={"limit": 2, "offset": 0}, headers=auth_headers).json()
    assert page1["total"] == 5
    assert page1["limit"] == 2
    assert page1["offset"] == 0
    assert len(page1["items"]) == 2

    page3 = client.get("/tasks", params={"limit": 2, "offset": 4}, headers=auth_headers).json()
    assert page3["total"] == 5
    assert len(page3["items"]) == 1

    # Pages do not overlap.
    ids = {t["id"] for t in page1["items"]} | {t["id"] for t in page3["items"]}
    assert len(ids) == 3

    # Out-of-range pagination parameters are rejected.
    assert client.get("/tasks", params={"limit": 0}, headers=auth_headers).status_code == 422
    assert client.get("/tasks", params={"limit": 101}, headers=auth_headers).status_code == 422
    assert client.get("/tasks", params={"offset": -1}, headers=auth_headers).status_code == 422


def test_task_with_unknown_or_foreign_project_rejected(client):
    alice = register_and_login(client, email="alice@example.com", name="Alice")
    bob = register_and_login(client, email="bob@example.com", name="Bob")
    bobs_project = client.post("/projects", json={"name": "Bob's"}, headers=bob).json()

    # Nonexistent project.
    response = client.post(
        "/tasks", json={"title": "X", "project_id": 9999}, headers=alice
    )
    assert response.status_code == 404

    # Another user's project.
    response = client.post(
        "/tasks", json={"title": "X", "project_id": bobs_project["id"]}, headers=alice
    )
    assert response.status_code == 404
