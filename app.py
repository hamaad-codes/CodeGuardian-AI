import os
from fastapi import FastAPI, Request, BackgroundTasks
from github import Github
from dotenv import load_dotenv
from autofix_service import create_autofix_pr

# Import compiled LangGraph engine & LLM instance from main.py
from main import app as graph_engine, llm

load_dotenv()

app = FastAPI(
    title="CodeGuardian AI",
    description="Autonomous Multi-Agent DevSecOps PR Review & Auto-Fix Engine",
    version="1.0.0"
)

# Initialize PyGithub client
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
gh_client = Github(GITHUB_TOKEN) if GITHUB_TOKEN else None


def fetch_real_pr_code(repo_name: str, pr_number: int):
    """GitHub PR se actual changed code/diff aur modified file path dynamically fetch karta hai."""
    if not gh_client:
        return "No GitHub token configured.", "app.py"
    
    try:
        repo = gh_client.get_repo(repo_name)
        pr = repo.get_pull(pr_number)
        files = pr.get_files()
        
        diff_text = ""
        target_file_path = "app.py"  # Default fallback
        
        file_list = list(files)
        if file_list:
            target_file_path = file_list[0].filename  # Pehli changed file catch karega
        
        for file in file_list:
            diff_text += f"\n--- File: {file.filename} ---\n"
            if file.patch:
                diff_text += f"{file.patch}\n"
            else:
                diff_text += "(New binary or empty file change)\n"
                
        diff_result = diff_text if diff_text else "No textual code changes found."
        return diff_result, target_file_path

    except Exception as e:
        print(f"⚠️ Error fetching PR diff from GitHub API: {e}")
        return f"Error loading PR code: {str(e)}", "app.py"


def fetch_full_file_content(repo_name: str, file_path: str, ref_branch: str) -> str:
    """GitHub API se target file ka COMPLETE source code read karta hai (Na ke sirf diff)."""
    if not gh_client:
        return ""
    try:
        repo = gh_client.get_repo(repo_name)
        file_content = repo.get_contents(file_path, ref=ref_branch)
        return file_content.decoded_content.decode("utf-8")
    except Exception as e:
        print(f"⚠️ Error fetching full file content: {e}")
        return ""

# Function to process graph, generate auto-fix PR, and post report on GitHub
def process_pr_review(repo_name: str, pr_number: int):
    print(f"\n🚀 Fetching Real PR Code for Repo: {repo_name} | PR #{pr_number}...")
    
    # 1. Fetch DYNAMIC code changes & target file directly from GitHub PR
    code_snippet, target_file_path = fetch_real_pr_code(repo_name, pr_number)
    print(f"📄 Real Code Snippet Fetched ({len(code_snippet)} chars) for file '{target_file_path}':\n{code_snippet[:300]}...\n")
    
    initial_state = {
        "code_snippet": code_snippet,
        "deterministic_sec_issues": "",
        "company_guidelines": "",
        "security_reviews": [],
        "quality_reviews": [],
        "final_report": ""
    }
    
    # 2. Run LangGraph Engine (Review Report Generation)
    result = graph_engine.invoke(initial_state)
    final_report = result["final_report"]
    
    print("\n" + "="*50)
    print(f"📋 FINAL PR REPORT GENERATED FOR {repo_name} #{pr_number}")
    print("="*50)
    
    # 3. AUTO-FIX PR ENGINE (Refactoring & Branch Creation)
    try:
        repo = gh_client.get_repo(repo_name)
        pr = repo.get_pull(pr_number)
        
        # Target file ka FULL content uthao (Sirf diff nahi)
        full_file_code = fetch_full_file_content(repo_name, target_file_path, pr.head.ref)
        
        if full_file_code:
            print(f"🛠️ [Auto-Fix Engine] Refactoring FULL file '{target_file_path}' ({len(full_file_code)} chars)...")
            
            fix_prompt = f"""You are an expert Python Refactoring Agent. 
Below is the COMPLETE source code of the file '{target_file_path}' and the diff/issues identified.

Refactor and fix all quality, syntax, unused imports, and security issues in this code.
IMPORTANT: Return the ENTIRE updated file content so no existing code is lost. Do NOT truncate or omit any logic.
Return ONLY the raw executable Python code without any markdown formatting or markdown code blocks (no ```python).

Complete Original Code:
{full_file_code}

PR Diff & Identified Context:
{code_snippet}
"""
            fixed_code_response = llm.invoke(fix_prompt).content
            
            # GitHub par Auto-Fix PR Create karo
            fix_pr_url = create_autofix_pr(
                repo_name=repo_name,
                pr_number=pr_number,
                file_path=target_file_path,
                fixed_code=fixed_code_response,
                github_token=GITHUB_TOKEN
            )
            
            # Auto-Fix PR ka link main report mein attach karo
            if fix_pr_url:
                final_report += (
                    f"\n\n---\n"
                    f"🛠️ **Auto-Fix Available:** CodeGuardian has automatically created a fix PR for you! "
                    f"[**Review & Merge Auto-Fix PR Here**]({fix_pr_url})"
                )
                print(f"✅ Auto-Fix PR Link appended to report: {fix_pr_url}")
        else:
            print("⚠️ Full file code fetch nahi ho saka, Auto-Fix step skipped.")

    except Exception as e:
        print(f"⚠️ Auto-Fix PR step skipped/failed: {e}")

    # 4. Post Comment directly to GitHub PR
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
            pr_data = payload.get("pull_request", {})
            
            repo_full_name = repo.get("full_name", "")
            pr_number = payload.get("number", 0)
            pr_title = pr_data.get("title", "")
            head_branch = pr_data.get("head", {}).get("ref", "")
            
            # 🛑 BOT GUARD: Infinite Loop Recursion se bachne ke liye filter
            if "[Auto-Fix]" in pr_title or head_branch.startswith("codeguardian/fix-pr-"):
                print(f"🛑 [Bot Guard] PR #{pr_number} ko ignore kar diya gaya kyunki yeh AI Auto-Fix PR hai.")
                return {"message": "Ignored bot-generated Auto-Fix PR to prevent loop."}

            # Trigger review in background with REAL repository & PR data
            background_tasks.add_task(
                process_pr_review, 
                repo_name=repo_full_name, 
                pr_number=pr_number
            )
            
            return {
                "message": f"PR #{pr_number} review & auto-fix queued successfully!",
                "status": "processing"
            }
            
    return {"message": f"Event {event_type} ignored."}

if __name__ == "__main__":
    import uvicorn
    print("⚡ Starting CodeGuardian FastAPI Server on http://localhost:8000 ...")
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)