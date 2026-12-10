import os
from dotenv import load_dotenv

# Muat environment variable dari .env
load_dotenv()

from api.index import app  # noqa: E402

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # Debug MATI secara default (Werkzeug debugger = eksekusi kode bila
    # terekspos). Aktifkan hanya eksplisit untuk dev lokal: FLASK_DEBUG=true
    debug = os.environ.get("FLASK_DEBUG", "false").strip().lower() in ("true", "1", "yes")
    # Bind loopback secara default; set HOST=0.0.0.0 hanya bila memang perlu
    # dan ADMIN_API_KEY sudah diatur.
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"[*] Starting Gacha Builder REST API on http://{host}:{port} (debug={debug})")
    print(f"[*] Web UI Explorer: http://{host}:{port}/ui")
    print(f"[*] Endpoint Health: http://{host}:{port}/api/health")
    print(f"[*] Endpoint Characters: http://{host}:{port}/api/characters")
    if not os.environ.get("ADMIN_API_KEY"):
        print("[!] ADMIN_API_KEY belum diatur: POST/PUT/DELETE dinonaktifkan "
              "(atau set ALLOW_UNAUTHENTICATED_LOCAL_WRITES=true khusus dev lokal).")
    app.run(host=host, port=port, debug=debug)
