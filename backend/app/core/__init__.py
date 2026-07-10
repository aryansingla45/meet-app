from __future__ import annotations

import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Fix IV generation in security — rewrite encrypt to use os.urandom
