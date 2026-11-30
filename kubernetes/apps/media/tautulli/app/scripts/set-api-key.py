"""Set Tautulli's API key in config.ini from TAUTULLI_API_KEY.

Runs as an init container, so Tautulli is stopped. Never prints the key.
"""
import os
import re
import sys

PATH = "/config/config.ini"
key = os.environ.get("TAUTULLI_API_KEY", "").strip()

if not re.fullmatch(r"[0-9a-f]{32}", key):
    # Do not block Tautulli over a bad secret; it starts with its own key.
    print("TAUTULLI_API_KEY is not 32 lowercase hex characters; leaving config.ini alone")
    sys.exit(0)
if not os.path.isfile(PATH) or os.path.getsize(PATH) == 0:
    print("no config.ini yet (first start); nothing to set")
    sys.exit(0)

with open(PATH, encoding="utf-8") as f:
    text = f.read()

new, count = re.subn(r"(?m)^api_key = .*$", "api_key = " + key, text, count=1)
if count == 0:
    print("config.ini has no api_key line; nothing to set")
    sys.exit(0)
if new == text:
    print("api_key already matches")
    sys.exit(0)

# Write next to the file and rename, so a crash cannot leave it half written.
tmp = PATH + ".api-key.tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(new)
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp, PATH)
print("api_key updated from the secret")
