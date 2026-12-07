# Registering the GitHub App

rebot runs as a GitHub App. Registering it takes a few minutes and has to be
done by an owner of the account or organisation that will own the App.

The App's settings are recorded in
[`deploy/github-app-manifest.json`](https://github.com/grAItools/rebot/blob/HEAD/deploy/github-app-manifest.json).
They are the permissions and events from section 8 of the [design](design.md).

| Setting       | Value                       | Why                                              |
| ------------- | --------------------------- | ------------------------------------------------ |
| Metadata      | Read                        | Look up a commenter's role                       |
| Contents      | Read                        | Read `.github/rebot.yml` from the default branch |
| Issues        | Read and write              | React to comments; post and edit status comments |
| Pull requests | Read and write              | Same, on pull requests; read the head commit     |
| Actions       | Read and write              | Dispatch the worker workflow; read its result    |
| Events        | Issue comment, Workflow run | Receive commands and job outcomes                |

## 1. Get a webhook URL

The App needs a URL to deliver webhooks to. Until the frontend is deployed,
use a relay channel:

1. Open <https://smee.io/new> and copy the channel URL it shows.
1. Keep the page open. It lists every delivery, which is all the first
    verification step needs.

Replace it with the frontend's `/webhook` URL once the frontend is deployed.

## 2. Create the App

Open this link while signed in as an organisation owner. It pre-fills every
setting except the webhook URL and secret:

<https://github.com/organizations/grAItools/settings/apps/new?name=rebot&description=Runs%20development%20and%20review%20tasks%20when%20mentioned%20in%20a%20comment.&url=https%3A%2F%2Fgithub.com%2FgrAItools%2Frebot&public=false&webhook_active=true&metadata=read&contents=read&issues=write&pull_requests=write&actions=write&events%5B%5D=issue_comment&events%5B%5D=workflow_run>

For a personal account, use `https://github.com/settings/apps/new` with the
same query string.

Then, on the form:

1. If the name `rebot` is taken, choose another. The name becomes the mention
    (`@<name>`), so check that no user account has it: mentions would notify
    that person.
1. Paste the webhook URL from step 1.
1. Generate a random webhook secret and enter it. Keep it; the frontend needs it.
1. Check the permissions and events against the table above.
1. Choose **Only on this account**, then **Create GitHub App**.

## 3. Collect the credentials

On the App's settings page:

1. Note the **App ID**.
1. Under **Private keys**, generate a key. A `.pem` file downloads. It is the
    App's master credential: store it in the frontend host's secret store and
    nowhere else. Never commit it.

## 4. Install it on a repository

Under **Install App**, install it on the repositories that should use rebot.
Choose **Only select repositories**.

## 5. Verify event delivery (design spike S1)

This checks the one platform behaviour the design relies on that GitHub does
not document: whether an App receives `workflow_run` events for runs it
dispatched itself.

1. In an installed repository, add a workflow with a `workflow_dispatch`
    trigger on the default branch.
1. Dispatch it **as the App**: create an installation access token for the
    App and call the "create a workflow dispatch event" REST endpoint with it.
    Dispatching from the web page or with a personal token does not test this.
1. Watch the smee.io page. A `workflow_run` delivery with action `completed`
    and `triggering_actor.login` equal to `<app-name>[bot]` confirms the
    behaviour.

Record the outcome in section 13 of the [design](design.md). If no delivery
arrives, the design's fallback applies: the periodic recovery loop becomes the
only way results are collected.
