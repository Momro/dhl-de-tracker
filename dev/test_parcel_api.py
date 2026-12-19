import os
import urllib.request
import json

API_KEY = os.environ.get("DHL_API_KEY", "")
URL = "https://api.dhl.com/parcel/de/receiver/v1/parcels"

def test():
    headers = {
        "dhl-api-key": API_KEY,
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    req = urllib.request.Request(URL, headers=headers)
    print(f"Testing Parcel API at {URL}...")
    try:
        with urllib.request.urlopen(req) as resp:
            print(f"Status: {resp.getcode()}")
            print(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"Failed: {e}")
        if hasattr(e, 'read'):
            print(e.read().decode('utf-8'))

if __name__ == "__main__":
    test()
