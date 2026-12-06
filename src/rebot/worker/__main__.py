"""Allow ``python -m rebot.worker``."""

import sys

from rebot.worker.cli import main

sys.exit(main())
