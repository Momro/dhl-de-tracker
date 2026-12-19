import urllib.request
import urllib.parse
import http.cookiejar
import re
import json
import secrets

# OIDC Setup for login.dhl.de
CLIENT_ID = "a4bd86e5-16b9-412d-9180-3f0935061868"
AUTH_BASE_URL = "https://login.dhl.de/af5f9bb6-27ad-4af4-9445-008e7a5cddb8/auth-ui/v2/login"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9",
}

def test():
    username = "achimpfister@gmail.com"
    password = os.environ.get("DHL_PASSWORD", "")
    
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    
    state = "eyJpZCI6IjVmOGRhZWZkLTE4MWEtNDAzOC1iNjgwLTQ2NThmNDc4ZjJjNSIsInJ2Ijp0cnVlLCJycyI6ZmFsc2UsImZpZCI6bnVsbCwiaGlkIjoiY29udGV4dC1oZWFkZXJCb251cyIsInJpZCI6Im51bGwiLCJycCI6ZmFsc2V9"
    nonce = "EJFnnnR838qQDIMU1zD9DcBXcJ4qHL6iBnqGegsHC4o"
    
    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "scope": "openid",
        "redirect_uri": "https://www.dhl.de/int-login/login/token",
        "state": state,
        "nonce": nonce,
        "ui_locales": "de-DE",
        "prompt": "login"
    }
    
    query = urllib.parse.urlencode(params)
    url = f"{AUTH_BASE_URL}?{query}"
    
    print(f"Step 1: Fetching login page...")
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with opener.open(req) as resp:
            content = resp.read().decode("utf-8")
            final_url = resp.geturl()
            print(f"Page fetched. Final URL: {final_url}")
    except Exception as e:
        print(f"Failed to fetch page: {e}")
        return

    # Extract CSRF from cookies or URL
    csrf_token = None
    for cookie in cj:
        if cookie.name == "_csrf_token":
            csrf_token = cookie.value
            break
    
    if not csrf_token:
        match = re.search(r'__aic_csrf=([^&"]+)', content) or re.search(r'__aic_csrf=([^&"]+)', final_url)
        if match:
            csrf_token = match.group(1)
            
    if not csrf_token:
        print("CRITICAL: CSRF token not found in cookies or URL.")
        return
    
    print(f"CSRF Token: {csrf_token}")

    print("Step 2: Submitting login...")
    # The actual POST endpoint for the CIAM v2 login is often the same URL
    login_data = {
        "username": username,
        "password": password,
        "__aic_csrf": csrf_token,
    }
    
    encoded_data = urllib.parse.urlencode(login_data).encode("utf-8")
    
    # DHL CIAM v2 often requires the same params in the POST URL
    post_url = f"{AUTH_BASE_URL}?{query}&__aic_csrf={csrf_token}"
    
    req = urllib.request.Request(post_url, data=encoded_data, headers={
        **HEADERS, 
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": final_url
    }, method="POST")
    
    # Use a custom handler to catch redirects
    class RedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            print(f"Redirected ({code}) to: {newurl}")
            if "code=" in newurl or "error=" in newurl:
                raise Exception(f"TARGET_REACHED:{newurl}")
            return super().redirect_request(req, fp, code, msg, hdrs, newurl)

    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj), RedirectHandler())
    
    try:
        with opener.open(req) as resp:
            print(f"POST Response Code: {resp.getcode()}")
            body = resp.read().decode("utf-8")
            print("Response body preview (first 500 chars):")
            print(body[:500])
            if "captcha" in body.lower():
                print("!!! CAPTCHA DETECTED !!!")
    except Exception as e:
        msg = str(e)
        if "TARGET_REACHED:" in msg:
            target_url = msg.split("TARGET_REACHED:")[1]
            print(f"SUCCESS! Target URL reached: {target_url}")
            if "code=" in target_url:
                code = re.search(r"code=([^&]+)", target_url).group(1)
                print(f"Authorization Code: {code}")
            else:
                print("No code found in target URL.")
        else:
            print(f"Login POST failed: {e}")

if __name__ == "__main__":
    test()
