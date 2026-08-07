# 🛡️ CodeGuardian AI
> **Autonomous Multi-Agent DevSecOps PR Review & Auto-Fix Engine**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Orchestration-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![LLM-Groq](https://img.shields.io/badge/LLM-Groq%20Llama--3.3--70B-purple.svg)](https://groq.com/)
[![Security-Bandit](https://img.shields.io/badge/Security-Bandit%20AST-red.svg)](https://bandit.readthedocs.io/)
[![License-MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 🌟 Overview

**CodeGuardian AI** is an enterprise-grade, autonomous DevSecOps engine designed to automate real-time security auditing, style guide compliance verification, and multi-file code refactoring for GitHub Pull Requests. 

Powered by **LangGraph**, **Groq Llama-3.3-70B**, **Bandit AST Static Analysis**, and **PyGithub**, CodeGuardian AI catches security vulnerabilities and style violations, then automatically opens targeted, syntax-validated **Auto-Fix PRs** directly on GitHub.

---

## 💡 How It Works (High-Level View)

```mermaid
graph TD
    classDef dev fill:#1f2937,stroke:#3b82f6,color:#fff,stroke-width:2px;
    classDef bot fill:#064e3b,stroke:#10b981,color:#fff,stroke-width:2px;
    classDef output fill:#4c1d95,stroke:#8b5cf6,color:#fff,stroke-width:2px;

    Developer["👨‍💻 Developer opens Pull Request on GitHub"]:::dev
    Developer -->|Automatic Trigger| Trigger["🚀 CodeGuardian AI Wakes Up"]

    subgraph ReviewTeam ["🤖 AI Security & Quality Reviewers"]
        SecAudit["🔒 Security AI: Scans for Bugs & Vulnerabilities"]
        QualAudit["🎨 Quality AI: Checks Corporate Coding Standards"]
        Manager["👑 Supervisor AI: Synthesizes All Reviews"]
    end

    Trigger --> SecAudit
    Trigger --> QualAudit
    SecAudit --> Manager
    QualAudit --> Manager

    Manager --> AuditReport["📝 Posts Detailed Audit Report on GitHub PR"]:::output
    Manager --> FixEngine["🛠️ Auto-Fix AI: Rewrites Code to Fix All Found Issues"]
    FixEngine --> PRResult["🎉 Opens Ready-to-Merge Fix PR Automatically!"]:::bot
```

---

## 📐 Technical System Architecture

```mermaid
graph TD
    A[GitHub Event: Pull Request] -->|HMAC SHA256 Verification| B[FastAPI Webhook Gateway]
    B -->|Async Background Task| C[LangGraph Multi-Agent Orchestrator]
    
    subgraph Parallel Review & Audit Phase
        C --> D[Bandit AST Static Scanner]
        C --> E[Style Guide RAG Retriever]
        
        D --> F[AppSec Specialist Agent]
        E --> G[Quality Specialist Agent]
        
        F --> H[Executive Supervisor Agent]
        G --> H
    end
    
    H --> I[Synthesized PR Audit Report]
    
    subgraph Autonomous Auto-Fix Engine
        I --> J[Groq Llama-3.3-70B Refactoring Sandbox]
        J --> K[LLM Truncation Guard max_tokens=8000]
        K --> L[AST Syntax Validator ast.parse]
        L --> M[Supply Chain Import Defense Guard]
        M --> N[PyGithub API Client]
    end
    
    N -->|Automated PR & Comment| O[GitHub Auto-Fix PR & PR Comment]
```

---

## 🔥 Key Features

### 🤖 Multi-Agent RAG Orchestration
- **Bandit Static Scanner**: Runs deterministic AST security scans to detect SQL injection risks, unsafe deserialization, and dangerous execution paths.
- **AppSec Specialist Agent**: Synthesizes Bandit AST scanner findings with LLM analysis.
- **Quality Specialist Agent**: Retrieves corporate guidelines from `company_style_guide.md` (RAG) to enforce docstrings, logging over `print()`, and strict exception handling rules.
- **Executive Supervisor Agent**: Combines security and quality reviews into a professional Markdown PR report.

### 🛠️ Multi-File Auto-Fix PR Engine
- **Full File Context Refactoring**: Refactors entire modified files rather than diff fragments, preserving existing logic.
- **Automated Branch & PR Creation**: Creates a dedicated branch (`codeguardian/fix-pr-X`), commits fixes for all modified Python files, and opens a targeted Auto-Fix PR linked directly in the review comment.

### 🛡️ Enterprise Security & Reliability Layer
- **HMAC SHA256 Webhook Verification**: Validates request signatures to reject unauthorized webhook requests.
- **Redaction Layer**: Automatically masks API keys, secrets, and tokens (`ghp_*`, `gsk_*`, `sk-*`) before sending code to LLMs.
- **LLM Truncation Guard (`max_tokens=8000`)**: Configures 8000 token output limits, inspects `finish_reason`, and validates code fence syntax to safely drop incomplete/truncated generations.
- **AST Syntax Validation (`ast.parse()`)**: Validates python syntax before committing, ensuring no broken code is pushed to GitHub.
- **Supply Chain Import Guard**: Compares imports pre- and post-refactoring to detect and block unauthorized/hallucinated third-party dependencies added by LLMs.
- **GitHub App (`CodeGuardian[bot]`) & PAT Support**: Authenticates as `CodeGuardian[bot]` via GitHub App credentials or seamlessly falls back to Personal Access Tokens (PAT).
- **Bot Guard & Thread Isolation**: Automatically ignores bot-generated PRs (`[Auto-Fix]`) to prevent infinite recursive review loops, and uses isolated thread IDs to eliminate cross-PR state bleed.

---

## 🚀 How to Run Locally

### 1. Prerequisites
- Python 3.10+
- Git

### 2. Clone Repository & Setup Environment
```bash
git clone https://github.com/hamaad-codes/CodeGuardian-AI.git
cd CodeGuardian-AI

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install fastapi uvicorn PyGithub langchain-groq langgraph python-dotenv bandit
```

### 3. Environment Variables Setup (`.env`)
Create a `.env` file in the root directory:
```env
# Required for LLM inference
GROQ_API_KEY=gsk_your_groq_api_key_here

# GitHub Authentication (Choose Option A or Option B)

# Option A: Personal Access Token (PAT)
GITHUB_TOKEN=ghp_your_github_token_here
GITHUB_WEBHOOK_SECRET=your_webhook_secret_here

# Option B: GitHub App Identity (CodeGuardian[bot])
GITHUB_APP_ID=123456
GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----"
# OR GITHUB_APP_PRIVATE_KEY_PATH="path/to/private-key.pem"
GITHUB_INSTALLATION_ID=98765432
```

### 4. Start Server
```bash
python app.py
```
The server will start on `http://localhost:8000`.

---

## ⚙️ Environment Variables Reference

| Variable | Required | Description |
| :--- | :---: | :--- |
| `GROQ_API_KEY` | **Yes** | Groq API key for `llama-3.3-70b-versatile` model. |
| `GITHUB_TOKEN` | Optional | GitHub Personal Access Token (used if GitHub App is not configured). |
| `GITHUB_WEBHOOK_SECRET` | Optional | HMAC SHA256 secret for verifying GitHub webhook payloads. |
| `GITHUB_APP_ID` | Optional | GitHub App ID for `CodeGuardian[bot]` identity. |
| `GITHUB_APP_PRIVATE_KEY` | Optional | RSA Private Key string for GitHub App authentication. |
| `GITHUB_APP_PRIVATE_KEY_PATH` | Optional | Path to `.pem` private key file for GitHub App authentication. |
| `GITHUB_INSTALLATION_ID` | Optional | Default GitHub App installation ID. |

---

## 🧪 Testing Webhook Locally

Simulate a GitHub webhook event locally:
```bash
python test_webhook.py
```

---

## 📜 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
