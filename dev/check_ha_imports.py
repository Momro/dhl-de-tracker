import sys
import os

# Mock Home Assistant
class MockHass:
    def __init__(self):
        self.data = {}
        self.helpers = type('obj', (object,), {'aiohttp_client': type('obj', (object,), {'async_get_clientsession': lambda x: None})})

def test_imports():
    try:
        from custom_components.dhl_tracking import config_flow
        from custom_components.dhl_tracking import api
        from custom_components.dhl_tracking import coordinator
        print("Imports successful!")
    except Exception as e:
        print(f"Import failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_imports()
