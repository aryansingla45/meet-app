"""Notes, voice, conversation, slack."""

import pytest


@pytest.mark.asyncio
async def test_notes_crud(auth_client):
    create = await auth_client.post(
        "/api/v1/notes/",
        json={
            "title": "Product FAQ",
            "content": "Enterprise pricing starts at $99 per seat. Action item: update deck.",
            "generate": True,
        },
        headers={"Idempotency-Key": "note-create-1"},
    )
    assert create.status_code == 201
    note_id = create.json()["id"]

    get_one = await auth_client.get(f"/api/v1/notes/{note_id}")
    assert get_one.status_code == 200

    lst = await auth_client.get("/api/v1/notes/")
    assert lst.status_code == 200

    stats = await auth_client.get("/api/v1/notes/stats")
    assert stats.status_code == 200

    imp = await auth_client.post(
        "/api/v1/notes/import",
        json={"title": "Import", "text": "Imported knowledge about refunds."},
    )
    assert imp.status_code == 201

    files = await auth_client.post(
        "/api/v1/notes/import-file",
        files={"file": ("doc.txt", b"File content for RAG", "text/plain")},
    )
    assert files.status_code == 201

    search = await auth_client.post(
        "/api/v1/notes/search",
        json={"question": "pricing"},
    )
    assert search.status_code == 200

    ask = await auth_client.post(
        "/api/v1/notes/ask",
        json={"question": "What is enterprise pricing?"},
    )
    assert ask.status_code == 200

    reindex = await auth_client.post(f"/api/v1/notes/{note_id}/reindex")
    assert reindex.status_code == 200

    delete = await auth_client.delete(f"/api/v1/notes/{note_id}")
    assert delete.status_code == 200


@pytest.mark.asyncio
async def test_voice_endpoints(auth_client, monkeypatch):
    parse = await auth_client.post(
        "/api/v1/voice/parse",
        json={"text": "schedule meeting tomorrow at 3pm"},
    )
    assert parse.status_code == 200

    speak = await auth_client.post(
        "/api/v1/voice/speak",
        json={"text": "Hello from pytest"},
    )
    assert speak.status_code == 200
    assert speak.json().get("text")


@pytest.mark.asyncio
async def test_conversation_route(auth_client):
    r = await auth_client.post(
        "/api/v1/conversation/route",
        json={"text": "what meetings do I have"},
    )
    assert r.status_code == 200
    assert r.json().get("action")


@pytest.mark.asyncio
async def test_slack_dev_command(client):
    r = await client.post(
        "/api/v1/slack/dev-command",
        data={"command": "schedule", "text": "tomorrow 2pm"},
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_slack_route(auth_client):
    r = await auth_client.post(
        "/api/v1/slack/route",
        json={"text": "ask what did we decide about pricing"},
    )
    assert r.status_code == 200
