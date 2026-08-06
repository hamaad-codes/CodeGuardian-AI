import os
import re
from github import Github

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
    file_path: str,
    fixed_code: str,
    github_token: str
) -> str:
    """
    1. New branch banata hai (`codeguardian/fix-pr-X`)
    2. Corrected code commit karta hai
    3. Original PR par targeting Fix PR open karta hai
    """
    try:
        g = Github(github_token)
        repo = g.get_repo(repo_name)
        original_pr = repo.get_pull(pr_number)

        # 1. Base Branch details
        head_branch = original_pr.head.ref  # Target branch (e.g. 'live-test-branch')
        new_branch_name = f"codeguardian/fix-pr-{pr_number}"
        base_sha = repo.get_branch(head_branch).commit.sha

        # 2. Check & Create New Branch
        try:
            repo.create_git_ref(ref=f"refs/heads/{new_branch_name}", sha=base_sha)
            print(f"🌿 Created new branch: {new_branch_name}")
        except Exception:
            print(f"ℹ️ Branch {new_branch_name} already exists. Updating existing branch.")

        # 3. Get file SHA & Commit Updated Code
        clean_code = clean_llm_code(fixed_code)
        file_contents = repo.get_contents(file_path, ref=new_branch_name)

        commit_msg = f"🤖 [CodeGuardian AI] Automated code refactoring for PR #{pr_number}"
        repo.update_file(
            path=file_path,
            message=commit_msg,
            content=clean_code,
            sha=file_contents.sha,
            branch=new_branch_name
        )
        print(f"📝 Committed fixed code to {new_branch_name}")

        # 4. Open Auto-Fix PR
        fix_pr = repo.create_pull(
            title=f"🤖 [Auto-Fix] Suggested fixes for PR #{pr_number}",
            body=(
                f"## 🛡️ CodeGuardian AI Auto-Fix Engine\n\n"
                f"This PR was automatically generated in response to issues found in PR #{pr_number}.\n\n"
                f"### ⚙️ Summary of Improvements:\n"
                f"- Applied automated security & quality refactoring.\n"
                f"- Cleaned unused dependencies & syntax issues.\n\n"
                f"**Please review and merge if acceptable!**"
            ),
            head=new_branch_name,
            base=head_branch
        )

        print(f"🚀 Fix PR Opened: {fix_pr.html_url}")
        return fix_pr.html_url

    except Exception as e:
        print(f"❌ Auto-Fix PR creation failed: {e}")
        return None