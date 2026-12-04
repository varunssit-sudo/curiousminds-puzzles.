"""Checks that GEMINI_API_KEY works by re-solving one puzzle. Never prints the key."""
import json
import os
import urllib.error
import urllib.request

KEY = os.environ.get("GEMINI_API_KEY", "")
BASE = "https://generativelanguage.googleapis.com/v1beta"
QUESTION = ("Solve and reply with only the final answer: A notebook and a pen cost $11 together. "
            "The notebook costs $10 more than the pen. How much is the pen?")


def call(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except Exception:
            return e.code, {}
    except Exception as e:  # timeout, network
        return 0, {"error": {"status": type(e).__name__, "message": str(e)}}


def main():
    lines = []
    status, models = call(f"{BASE}/models")
    if status != 200:
        lines.append(f"Gemini: FAILED to list models (HTTP {status}) {models.get('error', {}).get('message', '')[:200]}")
    else:
        names = [m["name"] for m in models.get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])
                 and "flash" in m["name"]
                 and not any(x in m["name"] for x in ("image", "tts", "live", "audio", "preview", "exp"))]
        lines.append("Flash models available: " + ", ".join(n.split("/")[-1] for n in names[:12]))
        model, answer = "", "no model answered"
        for name in sorted(names, key=lambda n: ("lite" not in n, n))[:4]:
            body = {"contents": [{"parts": [{"text": QUESTION}]}],
                    "generationConfig": {"maxOutputTokens": 50, "thinkingConfig": {"thinkingBudget": 0}}}
            status, resp = call(f"{BASE}/{name}:generateContent", body)
            if status == 400:  # model may not accept thinkingConfig
                body["generationConfig"].pop("thinkingConfig")
                status, resp = call(f"{BASE}/{name}:generateContent", body)
            if status == 200:
                cand = (resp.get("candidates") or [{}])[0]
                parts = [p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought")]
                model, answer = name, " ".join(t.strip() for t in parts if t) or f"EMPTY ({cand.get('finishReason')})"
                break
            err = resp.get("error", {})
            lines.append(f"{name.split('/')[-1]}: HTTP {status} {err.get('status', '')} {err.get('message', '')[:120]}")
        lines += ["Gemini: key accepted", f"Model: {model}", f"Answer: {answer}", "Expected: $0.50"]
    text = "\n".join(lines)
    print(text)
    os.makedirs("samples", exist_ok=True)
    open("samples/key_check.txt", "w").write(text + "\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        open(summary, "a").write(text + "\n")


if __name__ == "__main__":
    main()
