import os
import urllib.request
import urllib.parse
import re
import secrets
import hashlib
import base64
import json
import ssl

CLIENT_ID = "30137634-5668-4661-8856-563735373336"
AUTH_URL = "https://mobil.dhl.de/oauth-web/oauth/grant"
TOKEN_URL = "https://app.dhl.de/oauth/grant/exchange"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
}

def generate_pkce():
    verifier = secrets.token_urlsafe(64)
    sha256 = hashlib.sha256(verifier.encode("utf-8")).digest()
    challenge = base64.urlsafe_b64encode(sha256).decode("utf-8").replace("=", "")
    return verifier, challenge

def test_login():
    username = "achimpfister@gmail.com"
    password = os.environ.get("DHL_PASSWORD", "")
    
    verifier, challenge = generate_pkce()
    state = secrets.token_urlsafe(16)
    
    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "scope": "openid profile email shipments tan",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "redirect_uri": "https://mobil.dhl.de/oauth-web/oauth/success",
    }
    
    query = urllib.parse.urlencode(params)
    full_auth_url = f"{AUTH_URL}?{query}"
    
    # Use a cookie jar
    import http.cookiejar
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    
    print("Step 1: Getting login page...")
    req = urllib.request.Request(full_auth_url, headers=DEFAULT_HEADERS)
    with opener.open(req) as resp:
        content = resp.read().decode("utf-8")
        
    print("Step 2: Submitting credentials...")
    login_data = {
        "username": username,
        "password": password,
        "dispatch": "login",
        "client_id": CLIENT_ID,
        "response_type": "code",
        "scope": "openid profile email shipments tan",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "redirect_uri": "https://mobil.dhl.de/oauth-web/oauth/success",
    }
    
    # We need to handle the redirect manually to get the code
    class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            if code in (301, 302, 303, 307):
                raise Exception(f"REDIRECT:{newurl}")
            return super().redirect_request(req, fp, code, msg, hdrs, newurl)

    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj), NoRedirectHandler())
    
    encoded_data = urllib.parse.urlencode(login_data).encode("utf-8")
    headers = DEFAULT_HEADERS.copy()
    headers["Content-Type"] = "application/x-www-form-urlencoded"
    headers["Referer"] = full_auth_url
    
    req = urllib.request.Request(full_auth_url, data=encoded_data, headers=headers)
    
    auth_code = None
    try:
        with opener.open(req) as resp:
            print(f"Post status: {resp.getcode()}")
    except Exception as e:
        msg = str(e)
        if "REDIRECT:" in msg:
            new_url = msg.split("REDIRECT:")[1]
            print(f"Redirected to: {new_url}")
            match = re.search(r"code=([^&]+)", new_url)
            if match:
                auth_code = match.group(1)
                print("Auth code obtained!")
        else:
            print(f"Error during POST: {e}")
            return

    if not auth_code:
        print("Failed to get auth code.")
        return

    print("Step 3: Exchanging code for token...")
    token_headers = {
        "Authorization": f"Grant {auth_code}",
        "Content-Type": "application/json",
        "User-Agent": DEFAULT_HEADERS["User-Agent"]
    }
    token_data = json.dumps({"code_verifier": verifier}).encode("utf-8")
    
    req = urllib.request.Request(TOKEN_URL, data=token_data, headers=token_headers, method="POST")
    try:
        with opener.open(req) as resp:
            token_res = json.loads(resp.read().decode("utf-8"))
            print("SUCCESS! Access Token obtained.")
            print(f"Token keys: {token_res.keys()}")
    except Exception as e:
        print(f"Token exchange failed: {e}")
        if hasattr(e, 'read'):
            print(e.read().decode("utf-8"))

if __name__ == "__main__":
    test_login()
