import asyncio
import json
import sys
from contextlib import asynccontextmanager

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, AIMessageChunk
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from pydantic import BaseModel

load_dotenv(override=True)

from context import DeskContext
from db import get_connection, get_database_url
from graph import build_graph

UNKNOWN_PHONE = (
    "I can't find that number on our customer list. Please contact support "
    "if you think this is a mistake."
)

sessions: dict[str, int] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    saver_context = AsyncPostgresSaver.from_conn_string(get_database_url())
    saver = await saver_context.__aenter__()
    app.state.graph = build_graph(saver)
    try:
        yield
    finally:
        await saver_context.__aexit__(None, None, None)


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


class LoginBody(BaseModel):
    session_id: str
    phone: str


class ChatBody(BaseModel):
    session_id: str
    message: str


def sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.post("/api/login")
def login(body: LoginBody):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "select id, name from customers where phone = %s",
                (body.phone.strip(),),
            )
            row = cursor.fetchone()
    if row is None:
        return {"ok": False, "message": UNKNOWN_PHONE}
    sessions[body.session_id] = row[0]
    return {"ok": True, "name": row[1]}


@app.post("/api/chat")
async def chat(body: ChatBody):
    customer_id = sessions.get(body.session_id)
    if customer_id is None:
        raise HTTPException(status_code=401, detail="Please sign in with your phone number.")

    async def events():
        graph = app.state.graph
        emitted = False
        stream = graph.astream(
            {"messages": [{"role": "user", "content": body.message}]},
            config={"configurable": {"thread_id": body.session_id}},
            context=DeskContext(customer_id=customer_id, channel="web"),
            stream_mode=["messages", "updates"],
        )
        async for mode, payload in stream:
            if mode == "messages":
                chunk, metadata = payload
                if metadata.get("langgraph_node") == "triage":
                    continue
                if isinstance(chunk, AIMessageChunk) and chunk.text:
                    emitted = True
                    yield sse({"token": chunk.text})
            else:
                if "__interrupt__" in payload:
                    yield sse(
                        {"notice": "A staff member will review this credit request."}
                    )
                    continue
                if emitted:
                    continue
                for update in payload.values():
                    if not isinstance(update, dict):
                        continue
                    messages = update.get("messages") or []
                    if messages and isinstance(messages[-1], AIMessage) and messages[-1].text:
                        emitted = True
                        yield sse({"token": messages[-1].text})
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

def selector_loop_factory():
    return asyncio.SelectorEventLoop()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        loop="app:selector_loop_factory",
    )
