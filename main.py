"""
Main Server Runner for KLS VDIT Event Management System
Department of CSE (AI & ML)
"""

import uvicorn
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import threading
import time
import webbrowser

def open_browser():
    """Waits for server to start, then automatically opens the web browser to the frontend."""
    time.sleep(1.2)
    try:
        webbrowser.open("http://127.0.0.1:8000/")
    except Exception as e:
        print("[BROWSER] Could not auto-launch browser:", e)

if __name__ == "__main__":
    print("=" * 70)
    print("STARTING KLS VDIT EVENT MANAGEMENT SYSTEM")
    print("Department of Computer Science & Engineering (AI & ML)")
    print("Web Application UI: http://127.0.0.1:8000")
    print("Backend API Docs:   http://127.0.0.1:8000/docs")
    print("=" * 70)
    
    # Only enable reload in development mode
    is_dev = os.environ.get("DEV_MODE", "false").lower() == "true"
    
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run("backend.app:app", host="127.0.0.1", port=8000, reload=is_dev)
