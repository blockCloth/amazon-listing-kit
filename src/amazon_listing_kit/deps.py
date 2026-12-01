"""Optional dependency guards for the studio extra."""

from __future__ import annotations

STUDIO_INSTALL = (
    "This tool needs the studio extra (numpy, onnxruntime). Install it with:\n"
    "  pip install 'amazon-listing-kit[studio]'\n"
    "or run the MCP server with:\n"
    "  uvx --from 'amazon-listing-kit[studio] @ git+https://github.com/blockCloth/amazon-listing-kit' amazon-listing-kit"
)


def require_numpy():
    try:
        import numpy as np
    except ImportError as exc:
        raise ImportError(STUDIO_INSTALL) from exc
    return np


def require_onnxruntime():
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise ImportError(STUDIO_INSTALL) from exc
    return ort
