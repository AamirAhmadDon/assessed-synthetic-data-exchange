"""ML/NLP worker package.

The worker intentionally uses only the Python standard library at the protocol
layer. Heavy dependencies (SDV, CTGAN, Presidio, spaCy) are imported lazily by
the individual commands that need them.
"""

from __future__ import annotations

PROTOCOL_VERSION = 1
WORKER_VERSION = "0.4.0"
