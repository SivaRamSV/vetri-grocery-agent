"""Annachi Kadai agent demo: local server with Gemini on Vertex AI (ADC, no API key).

Setup once on your Mac:
    pip3 install google-auth requests
    gcloud auth application-default login

Run (from the folder that has index.html):
    python3 serve.py --project YOUR_GCP_PROJECT --location global
Then open http://localhost:8000
"""
import argparse, json, re, subprocess, sys, urllib.error, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer as HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

import google.auth
from google.auth.transport.requests import Request

ap = argparse.ArgumentParser()
ap.add_argument("--project", help="GCP project id (default: gcloud's current project)")
ap.add_argument("--location", default="global", help="Vertex AI location, e.g. global or us-central1")
ap.add_argument("--port", type=int, default=8000)
args = ap.parse_args()

creds, adc_project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
project = args.project or adc_project
if not project:
    try:
        project = subprocess.check_output(["gcloud", "config", "get-value", "project"], text=True).strip()
    except Exception:
        pass
if not project:
    sys.exit("No GCP project found. Pass --project YOUR_PROJECT_ID")

host = "aiplatform.googleapis.com" if args.location == "global" else f"{args.location}-aiplatform.googleapis.com"
ROOT = Path(__file__).resolve().parent


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/health":
            return self._send(200, {"ok": True, "project": project, "location": args.location})
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/vertex/"):
            return self._send(404, {"error": "not found"})
        # Only this demo's own pages may use your Google login, not other sites open in the browser.
        origin = urllib.parse.urlparse(self.headers.get("origin", ""))
        if origin.hostname not in ("localhost", "127.0.0.1"):
            return self._send(403, {"error": "open the demo from http://localhost"})
        model = self.path.rsplit("/", 1)[-1]
        if not re.fullmatch(r"gemini-[a-z0-9.-]+", model):
            return self._send(400, {"error": "unknown model"})
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        try:
            if not creds.valid:
                creds.refresh(Request())
        except Exception as e:
            return self._send(401, {"error": f"Google login problem: {e}. Run: gcloud auth application-default login"})
        url = (f"https://{host}/v1/projects/{project}/locations/{args.location}"
               f"/publishers/google/models/{model}:generateContent")
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "authorization": f"Bearer {creds.token}", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return self._send(200, json.loads(r.read()))
        except urllib.error.HTTPError as e:
            return self._send(e.code, {"error": e.read().decode(errors="replace")[:2000]})
        except Exception as e:
            return self._send(502, {"error": f"{type(e).__name__}: {e}"})


print(f"Vertex AI project={project} location={args.location}")
print(f"Open http://localhost:{args.port}")
try:
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
except OSError as e:
    sys.exit(f"Could not start on port {args.port}: {e}. Is the demo already running in another Terminal window?")
except KeyboardInterrupt:
    print("Stopped.")
