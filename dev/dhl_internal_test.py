import urllib.request
import urllib.parse
import http.cookiejar
import re

# User's provided URL
USER_URL = 'https://login.dhl.de/af5f9bb6-27ad-4af4-9445-008e7a5cddb8/auth-ui/v2/login?__aic_csrf=P6hIzM125S_Rh8vx&claims={"id_token"%3A{"customer_type"%3Anull%2C"data_confirmation_required"%3Anull%2C"deactivate_account"%3Anull%2C"display_name"%3Anull%2C"email"%3Anull%2C"last_login"%3Anull%2C"post_number"%3Anull%2C"service_mask"%3Anull%2C"twofa"%3Anull}}&client_id=a4bd86e5-16b9-412d-9180-3f0935061868&login_hint=&nonce=EJFnnnR838qQDIMU1zD9DcBXcJ4qHL6iBnqGegsHC4o&prompt=login&redirect_uri=https%3A%2F%2Fwww.dhl.de%2Fint-login%2Flogin%2Ftoken&response_type=code&scope=openid&state=eyJpZCI6IjVmOGRhZWZkLTE4MWEtNDAzOC1iNjgwLTQ2NThmNDc4ZjJjNSIsInJ2Ijp0cnVlLCJycyI6ZmFsc2UsImZpZCI6bnVsbCwiaGlkIjoiY29udGV4dC1oZWFkZXJCb251cyIsInJpZCI6Im51bGwiLCJycCI6ZmFsc2V9&ui_locales=de-DE'

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}

def test():
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    
    print(f"Fetching user URL...")
    req = urllib.request.Request(USER_URL, headers=HEADERS)
    try:
        with opener.open(req) as resp:
            print(f"Status: {resp.getcode()}")
            content = resp.read().decode("utf-8")
            print(f"Content length: {len(content)}")
            print("Looking for login endpoint in scripts...")
            # Look for strings like "/api/v2/login" or similar in the content
            api_matches = re.findall(r'"/([^"]+/login)"', content)
            print(f"Potential API endpoints: {api_matches}")
    except Exception as e:
        print(f"Failed: {e}")

if __name__ == "__main__":
    test()
