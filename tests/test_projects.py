"""Project tests: CRUD, user isolation, and task detachment on delete."""

from tests.conftest import register_and_login


def _create_project(client, headers, name="Portfolio", **overrides):
    payload = {"name": name}
    payload.update(overrides)
    response = client.post("/projects", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_project_crud_lifecycle(client, auth_headers):
    created = _create_project(client, auth_headers, description="GitHub portfolio work")
    project_id = created["id"]
    assert created["description"] == "GitHub portfolio work"

    listed = client.get("/projects", headers=auth_headers)
    assert listed.status_code == 200
    assert [p["id"] for p in listed.json()] == [project_id]

    fetched = client.get(f"/projects/{project_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Portfolio"

    patched = client.patch(
        f"/projects/{project_id}", json={"name": "Renamed"}, headers=auth_headers
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["description"] == "GitHub portfolio work"

    replaced = client.put(
        f"/projects/{project_id}", json={"name": "Final"}, headers=auth_headers
    )
    assert replaced.status_code == 200
    assert replaced.json()["description"] is None

    assert client.delete(f"/projects/{project_id}", headers=auth_headers).status_code == 204
    assert client.get(f"/projects/{project_id}", headers=auth_headers).status_code == 404


def test_projects_require_authentication(client):
    assert client.get("/projects").status_code == 401
    assert client.post("/projects", json={"name": "Nope"}).status_code == 401


def test_project_user_isolation(client):
    alice = register_and_login(client, email="alice@example.com", name="Alice")
    bob = register_and_login(client, email="bob@example.com", name="Bob")

    project = _create_project(client, alice, name="Alice's project")

    assert client.get("/projects", headers=bob).json() == []
    assert client.get(f"/projects/{project['id']}", headers=bob).status_code == 404
    assert (
        client.patch(f"/projects/{project['id']}", json={"name": "Hacked"}, headers=bob).status_code
        == 404
    )
    assert client.delete(f"/projects/{project['id']}", headers=bob).status_code == 404


def test_deleting_project_detaches_its_tasks(client, auth_headers):
    project = _create_project(client, auth_headers)
    task = client.post(
        "/tasks",
        json={"title": "In project", "project_id": project["id"]},
        headers=auth_headers,
    ).json()
    assert task["project_id"] == project["id"]

    assert client.delete(f"/projects/{project['id']}", headers=auth_headers).status_code == 204

    # The task survives, now unassigned.
    fetched = client.get(f"/tasks/{task['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["project_id"] is None
