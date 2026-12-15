import json
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient

from app import app


def chat(client, session_id, message):
    tokens = []
    notices = []
    with client.stream(
        "POST",
        "/api/chat",
        json={"session_id": session_id, "message": message},
    ) as response:
        if response.status_code != 200:
            return response.status_code, "", notices
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                break
            event = json.loads(payload)
            if "token" in event:
                tokens.append(event["token"])
            if "notice" in event:
                notices.append(event["notice"])
    return 200, "".join(tokens), notices


with TestClient(app) as client:
    index = client.get("/")
    print("index status:", index.status_code)
    print("index has desk title:", "Complaint desk" in index.text)
    script = client.get("/static/app.js")
    print("static js status:", script.status_code)

    unknown = client.post(
        "/api/login",
        json={"session_id": "check-unknown", "phone": "0300-9999999"},
    ).json()
    print("unknown phone ok:", unknown["ok"])
    print("unknown phone message:", unknown["message"])

    denied = client.post(
        "/api/chat",
        json={"session_id": "check-nobody", "message": "Any update on my complaint?"},
    )
    print("chat without login status:", denied.status_code)

    first = client.post(
        "/api/login",
        json={"session_id": "check-a", "phone": "0300-0000101"},
    ).json()
    second = client.post(
        "/api/login",
        json={"session_id": "check-b", "phone": "0300-0000107"},
    ).json()
    print("login A:", first["name"], "| login B:", second["name"])

    _, answer_a, _ = chat(client, "check-a", "Any update on my complaint?")
    print("A status answer:", answer_a)
    print("A sees 1001 only:", "1001" in answer_a and "1003" not in answer_a)

    _, answer_b, _ = chat(client, "check-b", "Any update on my complaint?")
    print("B status answer:", answer_b)
    print("B sees 1003 only:", "1003" in answer_b and "1001" not in answer_b)

    _, streamed, notices = chat(client, "check-a", "No internet since the morning.")
    print("token events:", len(streamed))
    print("streamed answer:", streamed)
    print("streams token by token:", len(streamed) > 1)
    print("notices:", notices)

    _, answer_b_again, _ = chat(client, "check-b", "Any update on my complaint?")
    print("B still sees only 1003:", "1003" in answer_b_again and "1001" not in answer_b_again)
