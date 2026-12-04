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
        with urllib.request.urlopen(req, timeout=180) as r:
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
                 and not any(x in m["name"] for x in ("image", "tts", "live", "audio"))]
        model = names[0] if names else ""
        status, resp = call(f"{BASE}/{model}:generateContent",
                            {"contents": [{"parts": [{"text": QUESTION}]}]})
        if status != 200:
            err = resp.get("error", {})
            answer = f"ERROR HTTP {status} {err.get('status', '')}: {err.get('message', '')[:200]}"
        else:
            cand = (resp.get("candidates") or [{}])[0]
            parts = [p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought")]
            answer = " ".join(t.strip() for t in parts if t) or f"EMPTY (finishReason={cand.get('finishReason')})"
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
