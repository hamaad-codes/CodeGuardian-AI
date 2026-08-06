import os
from fastapi import FastAPI, Request, BackgroundTasks
from github import Github
from dotenv import load_dotenv

# Import compiled LangGraph engine from main.py
from main import app as graph_engine

load_dotenv()

app = FastAPI(
    title="CodeGuardian AI",
    description="Autonomous Multi-Agent DevSecOps PR Review Engine",
    version="1.0.0"
)

# Initialize PyGithub client
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
gh_client = Github(GITHUB_TOKEN) if GITHUB_TOKEN else None


def fetch_real_pr_code(repo_name: str, pr_number: int) -> str:
    """GitHub PR se actual changed code/diff dynamically fetch karta hai."""
    if not gh_client:
        return "No GitHub token configured."
    
    try:
        repo = gh_client.get_repo(repo_name)
        pr = repo.get_pull(pr_number)
        files = pr.get_files()
        
        diff_text = ""
        for file in files:
            diff_text += f"\n--- File: {file.filename} ---\n"
            if file.patch:
                diff_text += f"{file.patch}\n"
            else:
                diff_text += "(New binary or empty file change)\n"
                
        return diff_text if diff_text else "No textual code changes found."
    except Exception as e:
        print(f"⚠️ Error fetching PR diff from GitHub API: {e}")
        return f"Error loading PR code: {str(e)}"


# Function to process graph and auto-post report on GitHub
def process_pr_review(repo_name: str, pr_number: int):
    print(f"\n🚀 Fetching Real PR Code for Repo: {repo_name} | PR #{pr_number}...")
    
    # 1. Fetch DYNAMIC code changes directly from GitHub PR
    code_snippet = fetch_real_pr_code(repo_name, pr_number)
    print(f"📄 Real Code Snippet Fetched ({len(code_snippet)} chars):\n{code_snippet[:300]}...\n")
    
    initial_state = {
        "code_snippet": code_snippet,
        "deterministic_sec_issues": "",
        "company_guidelines": "",
        "security_reviews": [],
        "quality_reviews": [],
        "final_report": ""
    }
    
    # 2. Run LangGraph Engine
    result = graph_engine.invoke(initial_state)
    final_report = result["final_report"]
    
    print("\n" + "="*50)
    print(f"📋 FINAL PR REPORT GENERATED FOR {repo_name} #{pr_number}")
    print("="*50)
    
    # 3. Post Comment directly to GitHub PR
    if gh_client and GITHUB_TOKEN and GITHUB_TOKEN != "ghp_your_copied_github_token_here":
        try:
            print(f"💬 Posting review comment on GitHub PR #{pr_number}...")
            repo = gh_client.get_repo(repo_name)
            pr = repo.get_pull(pr_number)
            
            # Post the Markdown PR Report as a Comment
            pr.create_issue_comment(final_report)
            print(f"✅ SUCCESSFULLY POSTED REVIEW COMMENT ON GITHUB PR #{pr_number}!")
        except Exception as e:
            print(f"⚠️ Could not post to GitHub (Check repo name or permissions): {str(e)}")
    else:
        print("ℹ️ GITHUB_TOKEN not configured in .env — Report printed to console only.")


@app.get("/")
def read_root():
    return {
        "status": "online",
        "system": "CodeGuardian AI Engine",
        "version": "1.0.0"
    }


@app.post("/webhook/github")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    event_type = request.headers.get("X-GitHub-Event")
    
    if event_type == "pull_request":
        payload = await request.json()
        action = payload.get("action")
        
        if action in ["opened", "synchronize"]:
            repo = payload.get("repository", {})
            
            repo_full_name = repo.get("full_name", "")
            pr_number = payload.get("number", 0)
            
            # Trigger review in background with REAL repository & PR data
            background_tasks.add_task(
                process_pr_review, 
                repo_name=repo_full_name, 
                pr_number=pr_number
            )
            
            return {
                "message": f"PR #{pr_number} review queued successfully!",
                "status": "processing"
            }
            
    return {"message": f"Event {event_type} ignored."}


if __name__ == "__main__":
    import uvicorn
    print("⚡ Starting CodeGuardian FastAPI Server on http://localhost:8000 ...")
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)

import os

def run_system_ping(host_ip):
    # Testing CodeGuardian AI Live Diff Scanner
    print(f"Pinging host: {host_ip}")
    os.system("ping -c 1 " + host_ip)
    return "Ping executed"
