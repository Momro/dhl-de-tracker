import urllib.request
import urllib.parse
import json

USER = "achimpfister@gmail.com"
PASS = os.environ.get("DHL_PASSWORD", "")
API_KEY = os.environ.get("DHL_API_KEY", "")
API_SECRET = os.environ.get("DHL_API_SECRET", "")

def test_unified_tracking():
    print("\n--- Testing Method: Unified Tracking API (Public/Developer) ---")
    # This API doesn't list the inbox, but verifies the Key works.
    # We need a sample tracking number. If we don't have one, we just test auth.
    url = "https://api-eu.dhl.com/track/shipments?trackingNumber=00340434292135100123"
    headers = {
        "dhl-api-key": API_KEY,
        "Accept": "application/json"
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            print(f"Status: {resp.getcode()}")
            print("API Key is VALID and working for Tracking API!")
    except Exception as e:
        print(f"API Key Test failed: {e}")
        if hasattr(e, 'read'):
            print(e.read().decode('utf-8'))

if __name__ == "__main__":
    test_unified_tracking()
