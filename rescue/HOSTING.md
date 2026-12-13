# Shared ClaimFresh desk

For local use, run `python3 rescue/app.py` and open http://localhost:8765 for Planning. For a separate live desk, run `python3 rescue/app.py --live --port 8766` and open http://localhost:8766. The default server accepts connections only from that computer. Use synthetic exports while evaluating the workflow.

## One shared server

Run one Python process behind an HTTPS reverse proxy on an approved host. Forward the entire site to 127.0.0.1:8765. Keep that port private. Configure these environment variables in the host’s secret manager before starting the process.

| Variable | Value |
| --- | --- |
| `CF_PUBLIC_URL` | Public HTTPS origin without a path, such as `https://claimfresh.example.org` |
| `CF_AUTH_USER` | Shared staff username |
| `CF_AUTH_PASSWORD` | Unique, randomly generated staff password |
| `CF_AUTH_SECRET` | Persistent signing secret of at least 32 characters. Generate once with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'` |
| `ANTHROPIC_API_KEY` | Optional server-side key for [Claude assistance](README.md#turning-claude-on) |

Give the service account a private, writable directory on persistent storage. Start in the project root.

```sh
python3 rescue/app.py --live --host 127.0.0.1 --port 8765 --state /var/lib/claimfresh/live-state.json
```

Keep the state file and the export folders beside it together when backing up or restoring. Do not run multiple processes against this file. There is no distributed lock or external database. Restarting with the same state resumes the desk. Recheck open partner links before changing the public address.

Live requires its own state file and cannot reuse a planning file. It follows the Houston clock, disallows `--today`, manual day reset and offline decision imports, and blocks actions when exports are for the wrong day. Update exports in **More → Update exports**, or start a separate dated live state with current exports using `--data`. The latest import time records the import, not the source data's timestamp.

## Before sharing a link

1. Disable proxy caching and redact partner tokens from request logs. Rate-limit sign-in attempts at the proxy. Keep all traffic on HTTPS.
2. Open the site in a private window. Verify that staff pages, files and APIs require sign-in. Staff sessions expire after 12 hours. Rotate the signing secret to invalidate existing sessions. Initials identify edits informally and do not establish individual identity.
3. With synthetic records, approve a draft and open its partner link in another signed-out browser. Anyone holding the link can view and answer that offer. Keep it private. Verify that the partner cannot open the staff desk.
4. Enter a partial reply. Check the other browser for the saved quantity. Before contact, staff check the exact draft quantities and pallets in Primarius and initial the check; it expires after 15 minutes and a draft change invalidates it. Confirm receiving and transport and check Primarius again before confirming the pull. Verify the rack and quantity on the sheet.
5. If a save stalls, keep the tab open until the retry finishes. Pending changes use that tab’s session storage when available. Resolve conflicts against the current offer before continuing. Offline HTML files and downloaded spreadsheets are separate copies outside the sign-in boundary.

The app does not provision hosting, deliver messages or write to Primarius. Have the food bank approve access, data handling and retention before using operational records.
