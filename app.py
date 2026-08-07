import os
import hmac
import hashlib
from fastapi import FastAPI, Request, BackgroundTasks, HTTPException, Header
from github import Github, GithubException, RateLimitExceededException
from dotenv import load_dotenv
from autofix_service import create_autofix_pr

# Import compiled LangGraph engine, LLM instance & Redaction Sanitizer from main.py
from main import app as graph_engine, llm, sanitize_code_for_llm

load_dotenv()

app = FastAPI(
    title="CodeGuardian AI",
    description="Autonomous Multi-Agent DevSecOps PR Review & Auto-Fix Engine",
    version="1.0.0"
)

# Initialize PyGithub client & Webhook Secret
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")
gh_client = Github(GITHUB_TOKEN) if GITHUB_TOKEN else None


def verify_github_signature(raw_body: bytes, signature_header: str) -> bool:
    """GitHub Webhook Payload ke HMAC SHA256 signature ko verify karta hai."""
    if not WEBHOOK_SECRET:
        # Secret set nahi toh skip verification (Development fallback)
        return True
        
    if not signature_header or not signature_header.startswith("sha256="):
        return False
        
    expected_hash = signature_header.split("sha256=")[1]
    
    # Calculate HMAC SHA256 hash using the secret key and raw request body
    computed_hmac = hmac.new(
        key=WEBHOOK_SECRET.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256
    )
    computed_hash = computed_hmac.hexdigest()
    
    # Secure string comparison (prevents timing attacks)
    return hmac.compare_digest(computed_hash, expected_hash)


def fetch_real_pr_code(repo_name: str, pr_number: int):
    """GitHub PR se changed code/diff aur saari modified Python files ki list fetch karta hai."""
    if not gh_client:
        return "No GitHub token configured.", []
    
    try:
        repo = gh_client.get_repo(repo_name)
        pr = repo.get_pull(pr_number)
        files = list(pr.get_files())
        
        diff_text = ""
        python_files = []
        
        for file in files:
            # 🔴 Skip deleted/removed files
            if file.status in ["removed", "deleted"]:
                print(f"ℹ️ Skipping deleted file: {file.filename}")
                continue

            # Python files filter
            if file.filename.endswith(".py"):
                python_files.append(file.filename)
                
            diff_text += f"\n--- File: {file.filename} ---\n"
            if file.patch:
                diff_text += f"{file.patch}\n"
            else:
                diff_text += "(New binary or empty file change)\n"
                
        diff_result = diff_text if diff_text else "No textual code changes found."
        return diff_result, python_files

    except RateLimitExceededException:
        print("❌ [Fatal Error] GitHub API Rate limit reached! Skipping PR review.")
        return "GitHub API Rate limit reached.", []
    except GithubException as ge:
        print(f"❌ [GitHub API Error]: {ge}")
        return f"GitHub API error: {str(ge)}", []
    except Exception as e:
        print(f"⚠️ Error fetching PR diff from GitHub API: {e}")
        return f"Error loading PR code: {str(e)}", []


def fetch_full_file_content(repo_name: str, file_path: str, ref_branch: str) -> str:
    """GitHub API se target file ka COMPLETE source code read karta hai (Na ke sirf diff)."""
    if not gh_client:
        return ""
    try:
        repo = gh_client.get_repo(repo_name)
        file_content = repo.get_contents(file_path, ref=ref_branch)
        return file_content.decoded_content.decode("utf-8")
    except RateLimitExceededException:
        print("❌ [Fatal Error] GitHub API Rate limit reached! Skipping file fetch.")
        return ""
    except GithubException as ge:
        print(f"❌ [GitHub API Error fetching file]: {ge}")
        return ""
    except Exception as e:
        print(f"⚠️ Error fetching full file content: {e}")
        return ""

# Function to process graph, generate auto-fix PR, and post report on GitHub
def process_pr_review(repo_name: str, pr_number: int):
    print(f"\n🚀 Fetching Real PR Code for Repo: {repo_name} | PR #{pr_number}...")
    
    # 1. Fetch DYNAMIC code changes & target files directly from GitHub PR
    code_snippet, target_file_paths = fetch_real_pr_code(repo_name, pr_number)
    print(f"📄 Real Code Snippet Fetched ({len(code_snippet)} chars) for files '{target_file_paths}':\n{code_snippet[:300]}...\n")
    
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
    
    # 3. AUTO-FIX PR ENGINE (Multi-File Aware)
    try:
        repo = gh_client.get_repo(repo_name)
        pr = repo.get_pull(pr_number)
        
        files_to_fix = {}  # { file_path: fixed_code_string }
        
        # Har modified Python file par iterate karo
        for file_path in target_file_paths:
            full_file_code = fetch_full_file_content(repo_name, file_path, pr.head.ref)
            
            if full_file_code:
                # 🛑 Token / Rate Limit Guard: Skip files with > 1500 lines to prevent LLM context overflow
                if len(full_file_code.splitlines()) > 1500:
                    print(f"⚠️ File '{file_path}' is too large ({len(full_file_code.splitlines())} lines) for automated refactoring. Skipping Auto-Fix.")
                    continue

                print(f"🛠️ [Auto-Fix Engine] Refactoring file '{file_path}' ({len(full_file_code)} chars)...")
                
                sanitized_full_code = sanitize_code_for_llm(full_file_code)
                sanitized_snippet = sanitize_code_for_llm(code_snippet)
                
                fix_prompt = f"""You are an expert Python Refactoring Agent. 
Below is the COMPLETE source code of the file '{file_path}' and the diff/issues identified.

Refactor and fix all quality, syntax, unused imports, and security issues in this specific file.
IMPORTANT: Return the ENTIRE updated file content so no existing code is lost. Do NOT truncate or omit any logic.
Return ONLY the raw executable Python code without any markdown formatting or markdown code blocks (no ```python).

Complete Original Code:
{sanitized_full_code}

PR Diff & Identified Context:
{sanitized_snippet}
"""
                fixed_code_response = llm.invoke(fix_prompt).content
                files_to_fix[file_path] = fixed_code_response
            else:
                print(f"⚠️ Skipping '{file_path}': Could not fetch content.")
        
        # Agar kam se kam 1 file fix hui hai toh PR create karo
        if files_to_fix:
            fix_pr_url = create_autofix_pr(
                repo_name=repo_name,
                pr_number=pr_number,
                files_dict=files_to_fix,
                github_token=GITHUB_TOKEN
            )
            
            if fix_pr_url:
                final_report += (
                    f"\n\n---\n"
                    f"🛠️ **Auto-Fix Available:** CodeGuardian has automatically created a fix PR covering all modified files! "
                    f"[**Review & Merge Auto-Fix PR Here**]({fix_pr_url})"
                )
                print(f"✅ Multi-File Auto-Fix PR Link appended to report: {fix_pr_url}")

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
        except RateLimitExceededException:
            print("❌ [Fatal Error] GitHub API Rate limit reached while posting comment!")
        except GithubException as ge:
            print(f"❌ [GitHub API Error posting comment]: {ge}")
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
async def github_webhook(
    request: Request, 
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str = Header(None)  # GitHub se aane wala header
):
    # 🔒 1. SECURITY CHECK: Verify HMAC Signature
    raw_body = await request.body()
    
    if WEBHOOK_SECRET and not verify_github_signature(raw_body, x_hub_signature_256):
        print("❌ [Security Alert] Invalid Webhook Signature! Request Rejected.")
        raise HTTPException(status_code=401, detail="Invalid signature. Unauthorized webhook request.")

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
                print(f"🛑 [Bot Guard] PR #{pr_number} ko ignore kar diya gaya (AI Auto-Fix PR).")
                return {"message": "Ignored bot-generated Auto-Fix PR to prevent loop."}

            # Trigger review in background with REAL repository & PR data
            background_tasks.add_task(
                process_pr_review, 
                repo_name=repo_full_name, 
                pr_number=pr_number
            )
            
            return {
                "message": f"PR #{pr_number} review & multi-file auto-fix queued successfully!",
                "status": "processing"
            }
            
    return {"message": f"Event {event_type} ignored."}


# --- Test Bug 1 ---
import sys, math  # Unused imports

def calculate_temp_sum(a, b):
    return a + b
if __name__ == "__main__":
    import uvicorn
    print("⚡ Starting CodeGuardian FastAPI Server on http://localhost:8000 ...")
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
