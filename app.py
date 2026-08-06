import uvicorn
from fastapi import FastAPI, Request, BackgroundTasks

app = FastAPI()

@app.post("/github_webhook")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    event_type = request.headers.get("X-GitHub-Event")
    if event_type not in ["push", "pull_request"]:
        return {"message": f"Event {event_type} ignored."}

if __name__ == "__main__":
    print("⚡ Starting CodeGuardian FastAPI Server on http://localhost:8000 ...")
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)