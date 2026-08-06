import requests

url = "http://localhost:8000/webhook/github"

headers = {
    "X-GitHub-Event": "pull_request"
}

payload = {
    "action": "opened",
    "number": 1,
    "repository": {
        "full_name": "hamaad-codes/codeguardian-demo"
    },
    "pull_request": {
        "diff_url": "https://github.com/hamaad-codes/codeguardian-demo/pull/1.diff"
    }
}

print("📡 Sending Trigger to CodeGuardian AI Webhook...")
response = requests.post(url, json=payload, headers=headers)
print("Server Response:", response.json())