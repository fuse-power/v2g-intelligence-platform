"""Deprecated entry — use Dashboard.py so the sidebar shows Dashboard.

    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

import warnings

warnings.warn(
    "src/ui/app.py is deprecated; run streamlit against src/ui/Dashboard.py "
    "so the nav label shows Dashboard.",
    DeprecationWarning,
    stacklevel=1,
)

# Re-export the Dashboard page when someone still runs app.py.
from Dashboard import *  # noqa: F401, F403, E402
