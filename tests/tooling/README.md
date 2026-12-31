# Offline tooling tests

Run the helper tests from the dotfiles root:

```sh
uv run --with-requirements requirements-tooling-test.txt python -m pytest tests/tooling --disable-socket --strict-markers
```

Type-check the Python helpers with `script/typecheck-helpers`. CI runs it in its
own job.

CI tests Python 3.11 and 3.13. Installing dependencies may need network access
on the first run. The tests themselves need no credentials or network.
Sandbox tests also need Bash and Git on the local PATH
(`/usr/bin:/bin` in the child environment).

## Isolation

Each test uses temporary directories for its home, cache, config, and working
files. Python helpers without a `.py` extension load through `SourceFileLoader`.
Register loaded modules so dataclasses work.

Tests block real subprocess calls and Python socket connections by default.
Replace the command or API call being tested with a fake response.

Sandbox tests run the real Bash CLI in a temporary directory. They disable
system and global Git configuration and prevent Git from finding repos outside
that directory. These tests don't change Git state.

No test reads secret files, authenticates, contacts GitHub or Jira, launches
agents, or edits a user's repo.

## Coverage

| Helper and test file | What the tests check |
|---|---|
| [`gh-pr-body`](test_pr_body.py) | Section boundaries and footer preservation. Verified writes, repo selection, prose checks, and word limits. |
| [`gh-pr-grep`](test_pr_grep.py) | Diff parsing and line numbers, path prefilters, generated files, long lines, and sides. Failed diffs, JSON output, exit codes, repo selection, and retries on transient errors. |
| [`gh-pr-merge`](test_pr_merge.py) | Merge blockers, reason comments, admin overrides, and dry runs. Merge queues, already-queued PRs, `--wait`, checkbox parsing, and follow-up notes found by Jira key or GitHub issue. |
| [`gh-pr-state`](test_pr_state.py) | Reviews, threads and their first lines, checkboxes, checks, and branch protection. How far behind the base it is and when its checks last finished. Unknown states and repo selection. |
| [`gh-pr-trial`](test_pr_trial.py) | Push, cancel, wait, and revert order. Failed and unfinished runs, branch safety refusals, and repo selection. Real pushes aren't tested. |
| [`prose-lint`](test_prose_lint.py) | Rule matches and allowed text. Baselines, word limits, Markdown, Atlassian Document Format (ADF), and CLI exit codes. |
| [`mermaid-render`](test_mermaid_render.py) | Each layout and dark-mode rule, and a diagram in the house style that passes them all. Mermaid blocks in Markdown with file line numbers, Chrome lookup, the light and dark mmdc commands, and failed renders. Real renders aren't tested. |
| [`gh-review-body`](test_review_body.py) | Review selection, pagination, payloads, stdin editing, and verified writes. |
| [`gh-run-timings`](test_run_timings.py) | Duration calculations, pagination, filters, sorting, skipped steps, and empty results. Repo selection from a run URL or `-R`, and runs it can't find. |
| [`gh-queue-times`](test_queue_times.py) | Date-window run search, deduplication, job fetches, and caching. Rate-limit retries, queue-time stats, filters, output formats, and argument errors. |
| [`gh-run-failures`](test_run_failures.py) | Error extraction, cleanup, deduplication, and failed-step links. Polling, run states, exit codes, and retries on transient errors. Logs with escape sequences, which newer gh versions refuse to print by default. |
| [`gh-incidents`](test_incidents.py) | Open incidents behind an all-operational status, `--since` overlap including retroactive incidents, and components. Time parsing, JSON output, feed warnings, and unreachable or unexpected answers. |
| [`gh-artifact-file`](test_artifact_file.py) | Artifact selection, pagination, file reads, and citations. Missing artifacts, invalid options, and insufficient matches. |
| [`ci-sample`](test_ci_sample.py) | Branch safety, cleanup previews, summaries, timing calculations, and workflow selection. |
| [`md2adf`](test_md2adf.py) | Markdown conversion, nested lists, formatting, tables, links, and GitHub alerts as panels. File and stdin input. |
| [`alfred-jira`](test_alfred_jira.py) | JQL for no query, issue keys, bare numbers, and text. Alfred items, direct key links, search failures, the config file, and a missing site. |
| [`jira-put-description`](test_jira_description.py) | Input validation, prose checks, dry runs, payloads, and API failures. |
| [`jira-comment`](test_jira_comment.py) | Create and edit payloads, comment IDs, prose checks, dry runs, and API failures. |
| [`jira-create`](test_jira_create.py) | Defaults from config, the default component and which projects get it, overrides, missing settings, prose checks, dry runs, and response validation. |
| [`jira-link`](test_jira_link.py) | Link types by name or outward phrase, the payload's sides, and the new link read back from both issues. Links that already exist or only exist the other way, links that come out backwards or go missing, unknown types, dry runs, API failures, usage errors, and a missing site. |
| [`jira-move`](test_jira_move.py) | The transition picked by its target status, the status read back, issues already there, and the statuses an issue can reach. Dry runs, failed keys that don't stop the rest, API failures, usage errors, and a missing site. |
| [`jira-search`](test_jira_search.py) | Query encoding, pagination, result limits, output formats, API failures, and a missing site. |
| [`jira-sprints`](test_jira_sprints.py) | Pagination, keeping only the board's own sprints, state filters, output formats, API failures, usage errors, and a missing site. |
| [`jira-sprint-add`](test_jira_sprint_add.py) | A closed sprint stopped before any change, calls of at most 50 keys, and the search that finds each issue in the sprint or names the ones it doesn't. Moved issues' current keys, dry runs, API failures, usage errors, and a missing site. |
| [`jira-view`](test_jira_view.py) | ADF rendering, missing descriptions, raw output, and API errors. Markdown output that round-trips through md2adf, panels included, and the parts it names as lost. |
| [`claude-picture-cleanup`](test_picture_cleanup.py) | A made-up `~/.claude/projects` tree: only old pictures in `tool-results` go, and a dry run or a wrong option deletes nothing. |
| [`claude-context-nudge`](test_context_nudge.py) | Token totals, warning levels, saved state, invalid data, and disabled mode. Prompt wording isn't tested. |
| [`gh-step-anchor`](test_step_anchor.py) | Log matching, physical line numbers, skipped steps, and timestamps. Archive fallbacks and invalid or ambiguous logs. Job lookup by name, text output, and retries on transient errors. Logs with escape sequences, which newer gh versions refuse to print by default. `--show` lookups from a link back to its line, and links it can't resolve. |
| [`sandbox`](test_sandbox.py) | Real CLI help, unknown commands, and errors outside a repo. |
| [`openchamber-tailscale`](test_openchamber_tailscale.py) | Starts the native service on the detected Tailscale address without saving the environment, points Tailscale Serve's HTTPS proxy at it unless it already does, prints the `sudo` command when Serve refuses without a terminal, and refuses to stop an active service without terminal confirmation. |
| [`git-merge-check`](test_git_merge_check.py) | The real CLI in a throwaway repo: the command runs on the merge and its status comes back, conflicts, the default base and branch, `--keep`, skipped checkout hooks, cleanup, and usage errors. |
| [`oc-session-purge`](test_session_purge.py) | Session selection, ID validation, dry runs, file removal, and database failures. |
| [`oc-session-pending`](test_session_pending.py) | Running tool calls: a card's title and the choices in its openui-lang, an HTML card's text, questions, and other tools' input on one line. Queued messages in order, the note about cards, JSON output, the read-only database and its default path, unknown sessions, and missing tables. |
| [`oc-pin`](test_pin.py) | Pins, moves and unpins written as the sidebar writes them, with In work left alone. Pins that are already right, `--if-unpinned`, `--unpin LIST`, writes tried again when the metadata changes under them, unknown lists, the UI password and address from the running instance, a refused password, and usage errors. A session in a linked worktree pins the worktree, and one in a main checkout, a detached worktree or no repository pins itself. |
| [`rift-prices`](test_rift_prices.py) | A day's TCGCSV snapshot stored once, rises and drops between snapshots, lookups by words or product ID, a missing history or empty database, and TCGCSV errors. Collectr rows matched by product ID or by name and number, other games skipped, unmatched rows named, and the portfolio's value and change. Backfill of the days before the newest snapshot, with missing archives named. Real archive extraction isn't tested. |

The linked test files list the individual cases.

Work-only helpers and their tests live in the private `lmnotran/work-dotfiles`.
The tests give the Jira helpers placeholder settings (`example.atlassian.net`, `ABC`).

## Deliberate gaps

- No live services, authentication, remote API schema checks, or browser
  confirmation of GitHub log anchors.
- No CI collection commits, pushes, long-running polling, cleanup resets,
  amends, or force pushes. Cleanup tests use fake read responses and block writes.
- No sandbox worktree lifecycle, tmux, agents, or submodules.
- Jira input validation checks only the top-level ADF `type: doc`.
- Markdown conversion supports a subset of CommonMark.
- Not every Jira formatted metadata field or every CLI file-input variant is
  covered. Tests focus on behavior rather than line coverage.

The PR-body tests protect stdin argument intermixing on Python 3.11 as well as
newer interpreters.
