import os
import re
import ast
from github import Github, GithubException, RateLimitExceededException

def clean_llm_code(raw_code: str) -> str:
    """LLM ke response se Markdown formatting (```python) ko safaf karta hai."""
    pattern = r"```(?:python)?\n?(.*?)\n?```"
    match = re.search(pattern, raw_code, re.DOTALL)
    if match:
        return match.group(1).strip()
    return raw_code.strip()

def create_autofix_pr(
    repo_name: str,
    pr_number: int,
    files_dict: dict,  # 🟢 Dictionary of { file_path: fixed_code }
    github_token: str
) -> str:
    """
    1. Base Branch se new branch banata hai (`codeguardian/fix-pr-X`)
    2. Multiple files par AST (Syntax) Level check karta hai
    3. Saari modified files ko single branch par commit karta hai
    4. Single targeted Fix PR open karta hai
    """
    try:
        g = Github(github_token)
        repo = g.get_repo(repo_name)
        original_pr = repo.get_pull(pr_number)

        # 1. Base Branch details
        head_branch = original_pr.head.ref
        new_branch_name = f"codeguardian/fix-pr-{pr_number}"
        base_sha = repo.get_branch(head_branch).commit.sha

        # 2. Check & Create New Branch
        try:
            repo.create_git_ref(ref=f"refs/heads/{new_branch_name}", sha=base_sha)
            print(f"🌿 Created new branch: {new_branch_name}")
        except Exception:
            print(f"ℹ️ Branch {new_branch_name} already exists. Updating existing branch.")

        committed_files_count = 0

        # 3. Iterate over ALL modified files and commit them to the same branch
        for file_path, raw_fixed_code in files_dict.items():
            clean_code = clean_llm_code(raw_fixed_code)
            
            # AST check ONLY for Python files
            if file_path.endswith(".py"):
                try:
                    ast.parse(clean_code)
                    print(f"✅ [AST Check Passed] {file_path}")
                except SyntaxError as syntax_err:
                    print(f"❌ Syntax Error in {file_path}: {syntax_err}")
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