"""S4: Content moderation and community reviews (owner: Bryant). See docs/design/section1, 1.6."""
from pathlib import Path

# Package root directory
PACKAGE_ROOT = Path(__file__).resolve().parent.parent.parent.parent

# Data directory
DATA_ROOT = PACKAGE_ROOT / "data"
