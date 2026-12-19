# -*- coding: utf-8 -*-
# Hamdel Technology Team - encrypted bot loader.
# The bot's code and data live in app.enc (AES-256-CBC, PBKDF2-SHA256).
# state.json holds the bot state, gzip-compressed and encrypted with the same key.
# The key is only in GitHub Actions secrets; nothing secret is stored in this repo.
import base64, gzip, io, json, os, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARK = "||HARK_KEY="
FMT = "hamdel-enc-v1"


def _key_and_env():
    env = dict(os.environ)
    key = env.pop("BOT_ARCHIVE_KEY", "").strip()
    chat = env.get("CHAT_ID", "")
    if MARK in chat:
        chat_id, k = chat.split(MARK, 1)
        env["CHAT_ID"] = chat_id.strip()
        key = key or k.strip()
    if not key:
        print("ERROR: archive key missing (BOT_ARCHIVE_KEY)")
        sys.exit(1)
    return key, env


def _openssl(args, data, key):
    e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HK": key}
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
                        "-md", "sha256", "-pass", "env:HK"] + args,
                       input=data, capture_output=True, env=e)
    if r.returncode != 0:
        print("ERROR: openssl failed (wrong key or damaged file)")
        sys.exit(1)
    return r.stdout


def run(script):
    key, env = _key_and_env()
    tmp = Path(tempfile.mkdtemp(prefix="hamdel-"))
    try:
        raw = _openssl(["-d"], (ROOT / "app.enc").read_bytes(), key)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as t:
            t.extractall(tmp)
        sp = ROOT / "state.json"
        before = None
        if sp.exists():
            txt = sp.read_text(encoding="utf-8")
            try:
                obj = json.loads(txt)
            except Exception:
                obj = None
            if isinstance(obj, dict) and obj.get("format") == FMT:
                before = gzip.decompress(_openssl(["-d"], base64.b64decode(obj["data"]), key))
            else:
                before = txt.encode("utf-8")
            (tmp / "state.json").write_bytes(before)
        rc = subprocess.call([sys.executable, str(tmp / script)] + sys.argv[1:], cwd=str(tmp), env=env)
        after_p = tmp / "state.json"
        if after_p.exists():
            after = after_p.read_bytes()
            if after != before:
                enc = _openssl([], gzip.compress(after, mtime=0), key)
                sp.write_text(json.dumps({"format": FMT, "note": "Encrypted by Hamdel Technology Team",
                                          "data": base64.b64encode(enc).decode()}) + "\n", encoding="utf-8")
        return rc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
