"""Run ShopMock v1 on http://localhost:5001."""
from __future__ import annotations

import sys
from pathlib import Path

# Make repo root importable so `from mock_app.v1 ...` works when this file is
# executed directly with `python run_v1.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mock_app.v1 import create_app

if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5001, debug=True, use_reloader=False)
