from fastapi import FastAPI

app = FastAPI(title="MeetingMind API")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}