"""Start Yahoo Fantasy OAuth and optionally fetch league 864832.

First run prints an authorize URL. Open it, allow the app, then rerun:

    python -m fantasy.yahoo --code THE_CODE
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from common import ROOT, load_project_env

AUTH_DIR = ROOT / "auth"
TOKEN_PATH = AUTH_DIR / "yahoo_token.json"
AUTHORIZE_URL = "https://api.login.yahoo.com/oauth2/request_auth"
TOKEN_URL = "https://api.login.yahoo.com/oauth2/get_token"
FANTASY_API = "https://fantasysports.yahooapis.com/fantasy/v2"


def _creds() -> tuple[str, str, str, str]:
    load_project_env()
    key = os.environ.get("YAHOO_CONSUMER_KEY", "").strip()
    secret = os.environ.get("YAHOO_CONSUMER_SECRET", "").strip()
    league_id = os.environ.get("YAHOO_LEAGUE_ID", "864832").strip()
    redirect = os.environ.get("YAHOO_REDIRECT_URI", "https://localhost:8080").strip()
    if not key or not secret:
        raise SystemExit("Missing YAHOO_CONSUMER_KEY or YAHOO_CONSUMER_SECRET in .env")
    return key, secret, league_id, redirect


def authorization_url(key: str, redirect: str) -> str:
    params = {
        "client_id": key,
        "redirect_uri": redirect,
        "response_type": "code",
        "language": "en-us",
        "scope": "fspt-r fspt-w openid",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"


def exchange_code(code: str, key: str, secret: str, redirect: str) -> dict:
    basic = base64.b64encode(f"{key}:{secret}".encode()).decode()
    body = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "redirect_uri": redirect,
            "code": code.strip(),
        }
    ).encode()
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Token exchange failed ({exc.code}): {detail}") from exc

    payload["consumer_key"] = key
    payload["consumer_secret"] = secret
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def fantasy_get(path: str, access_token: str) -> dict:
    url = f"{FANTASY_API}/{path.lstrip('/')}?format=json"
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Yahoo API {exc.code} for {path}: {detail}") from exc


def load_token() -> dict:
    if not TOKEN_PATH.exists():
        raise SystemExit(
            "No token yet. Run python -m fantasy.yahoo, then python -m fantasy.yahoo --code ..."
        )
    return json.loads(TOKEN_PATH.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code", help="Verification code from Yahoo after you allow the app")
    parser.add_argument("--redirect", help="Override redirect URI if the app was created with a different one")
    args = parser.parse_args()

    key, secret, league_id, redirect = _creds()
    if args.redirect:
        redirect = args.redirect

    if not args.code:
        url = authorization_url(key, redirect)
        print("Open this URL while logged into wyatt.curtis@gmail.com:")
        print()
        print(url)
        print()
        print("Allow the app. Yahoo will send you to the redirect URL (often https://localhost:8080/?code=...).")
        print("The page may fail to load; that is fine. Copy the `code` query param.")
        print()
        print("Then run:")
        print("  python -m fantasy.yahoo --code PASTE_CODE_HERE")
        print()
        print(f"If Yahoo says redirect_uri mismatch, check the app's Redirect URI and rerun with --redirect.")
        return 0

    token = exchange_code(args.code, key, secret, redirect)
    print(f"Saved token to {TOKEN_PATH}")

    games = fantasy_get("users;use_login=1/games;game_keys=nfl", token["access_token"])
    print(json.dumps(games, indent=2)[:2000])
    print()
    league = fantasy_get(
        f"league/nfl.l.{league_id}/settings",
        token["access_token"],
    )
    print(json.dumps(league, indent=2)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
