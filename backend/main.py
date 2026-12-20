from fastapi import FastAPI

from presentation.handlers import register_exception_handlers

app = FastAPI(title="BattleHub API")
register_exception_handlers(app)


@app.get("/health")
def health():
    return {"status": "ok"}