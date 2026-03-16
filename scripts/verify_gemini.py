import os
import json
import sys

def main():
    print("Verifying Gemini Configuration...")
    
    # Load config
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config_path = os.path.join(repo_root, "xeno.config.json")
    
    if not os.path.exists(config_path):
        print(f"Error: Config file not found at {config_path}")
        return

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception as e:
        print(f"Error loading config: {e}")
        return

    api_keys = config.get("api_keys", {})
    gemini_key = api_keys.get("gemini", "")
    
    if not gemini_key:
        print("Error: GEMINI_API_KEY is empty in config.")
        print("Run '/settings set-gemini <YOUR_KEY>' inside XENO.")
        return

    print(f"Found API Key: {gemini_key[:4]}...{gemini_key[-4:]}")
    os.environ["GEMINI_API_KEY"] = gemini_key
    
    try:
        print("Importing google.genai...")
        from google import genai
        print("Initializing Client...")
        client = genai.Client()
        
        print("Testing generation (model: gemini-2.0-flash)...")
        # Try a known working model for testing, or use config model
        model = config.get("gemini_model", "gemini-2.0-flash")
        print(f"Model: {model}")
        
        response = client.models.generate_content(
            model=model,
            contents="Hello, are you working?"
        )
        
        print("\n--- RESPONSE ---")
        print(response.text)
        print("----------------")
        print("SUCCESS: Gemini is working correctly.")
        
    except ImportError:
        print("Error: google-genai library not installed.")
        print("Run: pip install -U google-genai")
    except Exception as e:
        print(f"\nError during execution: {e}")
        print("Check if your API Key is valid and has access to the selected model.")

if __name__ == "__main__":
    main()
