import os
import re
import ast
from pathlib import PurePosixPath
from github import Github, Auth, GithubException, RateLimitExceededException

def clean_llm_code(raw_code: str) -> str:
    """LLM ke response se Markdown formatting (```python) ko safaf karta hai."""
    pattern = r"```(?:python)?\n?(.*?)\n?```"
    match = re.search(pattern, raw_code, re.DOTALL)
    if match:
        return match.group(1).strip()
    return raw_code.strip()

def is_llm_response_truncated(raw_code: str, response_metadata: dict = None) -> bool:
    """
    Checks if the LLM response was truncated due to max_tokens limit or incomplete structural generation.
    """
    if response_metadata:
        finish_reason = response_metadata.get("finish_reason") or response_metadata.get("stop_reason")
        if finish_reason in ["length", "max_tokens"]:
            return True
            
    # Check structural truncation (e.g. odd number of ``` backticks indicating unclosed code block)
    backtick_count = raw_code.count("```")
    if backtick_count % 2 != 0:
        return True
        
    return False

def get_imports(code_str: str) -> set:
    """Python code se top-level imported package names extract karta hai."""
    try:
        tree = ast.parse(code_str)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module.split('.')[0])
        return imports
    except Exception:
        return set()


def create_autofix_pr(
    repo_name: str,
    pr_number: int,
    files_dict: dict,  # 🟢 Dictionary of { file_path: (original_code, fixed_code) or fixed_code }
    github_token: str = None,
    gh_client: Github = None
) -> str:
    """
    1. Base Branch se new branch banata hai (`codeguardian/fix-pr-X`)
    2. Multiple files par AST (Syntax) Level check karta hai
    3. LLM Hallucinated Imports Check karta hai (Supply Chain Guard)
    4. Saari modified files ko single branch par commit karta hai
    5. Single targeted Fix PR open karta hai
    """
    try:
        g = gh_client
        if not g:
            if github_token:
                g = Github(auth=Auth.Token(github_token))
            else:
                g = Github()
        repo = g.get_repo(repo_name)
        original_pr = repo.get_pull(pr_number)

        # 1. Base Branch details & Dynamic Latest Head SHA (Mid-Review Push Defense)
        head_branch = original_pr.head.ref
        new_branch_name = f"codeguardian/fix-pr-{pr_number}"
        latest_head_sha = original_pr.head.sha

        # 2. Check & Create New Branch with latest HEAD SHA
        try:
            repo.create_git_ref(ref=f"refs/heads/{new_branch_name}", sha=latest_head_sha)
            print(f"🌿 Created new branch: {new_branch_name} from SHA {latest_head_sha[:7]}")
        except Exception:
            print(f"ℹ️ Branch {new_branch_name} already exists. Updating existing branch.")

        committed_files_count = 0

        # 3. Iterate over ALL modified files and commit them to the same branch
        for raw_path, payload in files_dict.items():
            file_path = PurePosixPath(raw_path).as_posix()

            if isinstance(payload, tuple):
                original_code, raw_fixed_code = payload
            else:
                original_code, raw_fixed_code = "", payload

            clean_code = clean_llm_code(raw_fixed_code)
            
            # AST check ONLY for Python files
            if file_path.endswith(".py"):
                try:
                    ast.parse(clean_code)
                    print(f"✅ [AST Check Passed] {file_path}")
                except SyntaxError as syntax_err:
                    err_msg = str(syntax_err).lower()
                    if "eof" in err_msg or "end of file" in err_msg or "unclosed" in err_msg:
                        print(f"❌ [Truncated Code / Syntax Error] EOF syntax error in {file_path}: {syntax_err}. Auto-Fix aborted for this file.")
                    else:
                        print(f"❌ Syntax Error in {file_path}: {syntax_err}")
                    continue

                # 🛡️ Import Guard: Prevent LLM Hallucinated Package Imports (Supply Chain Defense)
                if original_code:
                    orig_imports = get_imports(original_code)
                    fixed_imports = get_imports(clean_code)
                    new_unauthorized_imports = fixed_imports - orig_imports
                    
                    if new_unauthorized_imports:
                        print(f"⚠️ [Security Alert] LLM added unauthorized imports in {file_path}: {new_unauthorized_imports}. Skipping Auto-Fix.")
                        continue

            try:
                # 🔄 Fresh SHA fetch & Update/Create fallback (Prevents 409 Race Condition conflicts)
                try:
                    file_contents = repo.get_contents(file_path, ref=new_branch_name)
                    file_sha = file_contents.sha
                    repo.update_file(
                        path=file_path,
                        message=f"🤖 [CodeGuardian AI] Auto-fix for {file_path} in PR #{pr_number}",
                        content=clean_code,
                        sha=file_sha,
                        branch=new_branch_name
                    )
                except Exception:
                    # New file creation fallback if file does not exist on branch yet
                    repo.create_file(
                        path=file_path,
                        message=f"🤖 [CodeGuardian AI] Create auto-fix for {file_path} in PR #{pr_number}",
                        content=clean_code,
                        branch=new_branch_name
                    )

                committed_files_count += 1
                print(f"📝 Committed fixed code for '{file_path}' to {new_branch_name}")
            except Exception as commit_err:
                print(f"⚠️ Race condition / commit conflict skipped for '{file_path}': {commit_err}")

        if committed_files_count == 0:
            print("⚠️ No valid files were committed. Aborting Auto-Fix PR.")
            return None

        # 4. Open Single Multi-File Auto-Fix PR
        fix_pr = repo.create_pull(
            title=f"🤖 [Auto-Fix] Proposed fixes for PR #{pr_number}",
            body=(
                f"## 🛡️ CodeGuardian AI Multi-File Auto-Fix Engine\n\n"
                f"This PR was automatically generated in response to issues found in PR #{pr_number}.\n\n"
                f"### ⚙️ Files Refactored ({committed_files_count}):\n"
                + "\n".join([f"- `{f}`" for f in files_dict.keys()]) + "\n\n"
                f"**Please review and merge if acceptable!**"
            ),
            head=new_branch_name,
            base=head_branch
        )

        print(f"🚀 Multi-File Fix PR Opened: {fix_pr.html_url}")
        return fix_pr.html_url

    except RateLimitExceededException:
        print("❌ [Fatal Error] GitHub API Rate limit reached! Skipping Auto-Fix PR creation.")
        return None
    except GithubException as ge:
        print(f"❌ [GitHub API Error during Auto-Fix PR]: {ge}")
        return None
    except Exception as e:
        print(f"❌ Auto-Fix PR creation failed: {e}")
        return None