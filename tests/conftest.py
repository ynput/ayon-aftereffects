"""Python tests for the client code.

Importing 'ayon_aftereffects.api' needs ayon-core's client folder, its
vendored packages and the addon's runtime dependencies ('wsrpc_aiohttp',
'websocket-client', 'qtpy' with PySide6) on the path, for example:

    PYTHONPATH=<ayon-core>/client:<ayon-core>/client/ayon_core/vendor/python \
        python -m pytest tests
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
