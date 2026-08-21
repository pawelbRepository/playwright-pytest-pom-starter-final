"""Run ShopMock v2 on http://localhost:5002."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mock_app.v2 import create_app

if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5002, debug=True, use_reloader=False)
