from fastapi import FastAPI

from app import auth, complaints, workflow

app = FastAPI(title="Smart City AI")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(complaints.router, prefix="/api/v1")
app.include_router(workflow.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
