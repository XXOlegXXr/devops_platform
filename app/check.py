import os
from urllib.request import urlopen

port = int(os.getenv("HEALTH_PORT", "8000"))
with urlopen(f"http://127.0.0.1:{port}/health", timeout=3):
    pass
