"""Design spike S1: does the App hear about workflow runs it started itself?

Dispatches a workflow as the App. Afterwards, look at the webhook relay for a
``workflow_run`` delivery. See ``docs/app-registration.md``, step 5.

Usage::

    export REBOT_APP_ID=... REBOT_PRIVATE_KEY_FILE=...
    uv run python scripts/spike_s1.py OWNER/REPO [--ref BRANCH]
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from rebot.github import AppClient

WORKFLOW = "rebot-spike.yml"
WORKFLOW_TEXT = """\
name: rebot spike
run-name: rebot spike ${{ inputs.tag }}
on:
  workflow_dispatch:
    inputs:
      tag:
        type: string
        required: true
permissions: {}
jobs:
  spike:
    runs-on: ubuntu-latest
    steps:
      - run: echo "tag=$TAG"
        env:
          TAG: ${{ inputs.tag }}
"""


def main() -> int:
    """Dispatch the spike workflow and say what to look for."""
    parser = argparse.ArgumentParser(description="Dispatch a workflow as the App (spike S1).")
    parser.add_argument("repo", help="an installed repository, as OWNER/REPO")
    parser.add_argument("--ref", default="main", help="branch holding the workflow")
    args = parser.parse_args()
    key = Path(os.environ["REBOT_PRIVATE_KEY_FILE"]).read_text(encoding="utf-8")
    client = AppClient(os.environ["REBOT_APP_ID"], key, bot_login="")
    try:
        run_id, url = asyncio.run(
            client.dispatch_workflow(args.repo, WORKFLOW, args.ref, {"tag": "s1"})
        )
    except Exception as error:  # noqa: BLE001 - report any failure with the fix
        print(f"Dispatch failed: {error!r}\n", file=sys.stderr)
        print(
            f"If the workflow is missing, add this as .github/workflows/{WORKFLOW} on "
            f"{args.ref!r} of {args.repo} and run again:\n\n{WORKFLOW_TEXT}",
            file=sys.stderr,
        )
        return 1
    print(f"Dispatched run {run_id}: {url}")
    print(
        "Now watch the webhook relay. S1 is confirmed if a `workflow_run` delivery with\n"
        "action `completed` arrives for this run id, with `triggering_actor.login` equal\n"
        "to the App's `<slug>[bot]` login. Give it two minutes after the run finishes."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
