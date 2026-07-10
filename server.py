"""
My World — tiny backend for the kids' learning hub.

The ONLY thing this server does is keep the ElevenLabs API key safe and
speak text on the app's behalf (the key must never live in the browser).
Everything else in the app is self-contained in index.html.

Run locally:   pip install -r requirements.txt  &&  python server.py
Deploy:        Render web service (see DEPLOY.md). Set ELEVENLABS_API_KEY env var.
"""
import os
import requests
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

# Load a local .env if present (Render uses real env vars, so this is just for local dev)
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(HERE, "index.html")

app = FastAPI(title="My World")


@app.get("/", response_class=HTMLResponse)
def home():
    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/tts")
async def tts(req: Request):
    """Proxy to ElevenLabs text-to-speech. Body: {text, voice_id?, model_id?}. Returns audio/mpeg."""
    body = await req.json()
    text = body.get("text", "")
    voice_id = body.get("voice_id", "21m00Tcm4TlvDq8ikWAM")          # default: Rachel (replace with an Indian voice)
    model_id = body.get("model_id", "eleven_multilingual_v2")        # multilingual = best for Indian English

    key = os.getenv("ELEVENLABS_API_KEY", "").strip().strip('"').strip("'").strip()
    print(f"[TTS] key present: {bool(key)}, text length: {len(text)}, voice: {voice_id}", flush=True)

    if not key:
        return JSONResponse({"error": "no_key", "message": "ELEVENLABS_API_KEY is missing in the environment"}, status_code=400)
    if not text.strip():
        return JSONResponse({"error": "empty_text", "message": "No text to speak"}, status_code=400)

    try:
        r = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream?optimize_streaming_latency=3",
            headers={
                "xi-api-key": key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={
                "text": text,
                "model_id": model_id,
                # Warm, clear, low-variance settings suited to a children's narrator
                "voice_settings": {"stability": 0.42, "similarity_boost": 0.80, "style": 0.30, "use_speaker_boost": True},
            },
            stream=True,
            timeout=60,
        )
        print(f"[TTS] ElevenLabs status: {r.status_code} (model={model_id})", flush=True)
        if r.status_code != 200:
            err = r.content[:400].decode("utf-8", errors="replace")
            print(f"[TTS] ElevenLabs error: {err}", flush=True)
            return JSONResponse({"error": "elevenlabs", "status": r.status_code, "message": err}, status_code=502)

        def iterator():
            try:
                for chunk in r.iter_content(chunk_size=4096):
                    if chunk:
                        yield chunk
            finally:
                r.close()

        return StreamingResponse(
            iterator(),
            media_type="audio/mpeg",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
    except Exception as e:
        print(f"[TTS] connection error: {e}", flush=True)
        return JSONResponse({"error": "connection", "message": str(e)}, status_code=502)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
