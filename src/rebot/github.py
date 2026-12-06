"""The only module that talks to GitHub's API.

Nothing else imports the GitHub client library, so it can be replaced without
touching commands, executors or the frontend. Not implemented yet.
"""

# Pinned so that the dispatch call's response shape (it returns the run id)
# does not depend on the client library's default. See assumption A4.
REST_API_VERSION = "2026-03-10"
