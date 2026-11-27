---
name: context-mode
description: Keep large tool output out of the context window. Use before running a command, reading a file or fetching a page whose output may be large (test suites, builds, logs, `git log`, `find`, big JSON, long docs, whole-file reads over ~16 KB) or when the user asks to save context. Runs it through a local SQLite FTS5 index and prints only a summary plus the chunks you search for.
---

# context-mode

The full output goes into a per-project SQLite index (`~/.context-mode/<project>-<hash>.db`). Your context only gets a short summary and the search hits you ask for. You don't need to install anything: it uses Python 3 and the `sqlite3` module that ships with it (FTS5 with the trigram tokenizer needs SQLite 3.34 or later).

```bash
CTX="python3 .claude/skills/context-mode/scripts/ctx.py"
```

## When to route through ctx

Go through ctx when the output is likely to be over about 4 KB, or when you only need part of it:

| Instead of | Use |
|---|---|
| `npm test`, `pytest`, `cargo build`, `make`, linters | `$CTX exec "npm test" -q "FAIL" -q "error"` |
| `cat big.log`, `tail -n 2000`, a full `Read` of a file over 16 KB | `$CTX index big.log -q "timeout"` |
| `git log`, `find .`, `grep -r` with many hits, `docker logs`, `kubectl describe` | `$CTX exec "<cmd>" -q "<what you need>"` |
| `curl`/WebFetch of a long page or a docs page | `curl -sL URL \| $CTX index - --label URL -q "<topic>"` |
| Several exploratory commands at once | `$CTX batch -c "cmd1" -c "cmd2" -q "term"` |

Keep using the normal tools when:
- the output is small, or you need all of it, such as a config file you're about to edit;
- you're reading a file with a line range (`Read` with `offset`/`limit`);
- you're using `Edit` or `Write`, and before an `Edit` you still need a real `Read` of the region you're changing;
- the command is interactive or changes state, and you need to watch it run.

## Commands

- `exec "<cmd>" [-q Q ...] [--label L] [--timeout S]`: runs a shell command (600 s timeout by default). Output of 4 KB or less with no `-q` is printed in full. Anything larger is indexed, and you get the exit code, size, the first and last 8 lines, and the hits for each `-q`.
- `batch -c CMD [-c CMD ...] [-q Q ...]`: runs each command, then searches across everything.
- `index PATH|- [...] [--label L] [-q Q ...]`: indexes files, or stdin when given `-`.
- `search Q [Q ...] [--source ID|LABEL] [--limit N]`: ranked search with BM25 on two tables, a Porter-stemmed one for words and a trigram one for paths, identifiers and partial words, merged with reciprocal rank fusion (K=60). Each hit is capped at 800 B.
- `show CHUNK_ID ...`: prints a whole chunk (at most 4 KB) when a snippet isn't enough.
- `list`, `stats`: list the indexed sources, and show how many bytes stayed out of context.
- `purge --source ID|LABEL` or `purge --all`: deletes indexed data. This can't be undone, so ask the user before running `--all`.

## Workflow

1. **Say what you're looking for.** Pass `-q` with words that will appear in the part you need (`FAIL`, `Error:`, a function name, a file path). You can repeat `-q` for several angles.
2. **Narrow down, don't dump.** If the hits aren't enough, run `search` again with other terms, or `--source N`, or `show` a chunk ID. Never `cat` the whole output back.
3. **Check the exit code** in the summary line before you decide that a run passed.
4. **After compaction, or later in the session,** run `$CTX list`. Earlier outputs are still searchable, so you don't need to run them again.

## Notes

- Commands run as the user with the user's network and files, exactly as Bash does, and the same permission prompts apply.
- Stdout and stderr are both captured, with stderr appended after a `[stderr]` marker.
- Set `CTX_HOME` to keep the index somewhere other than `~/.context-mode`.
- **Routing hook.** `.claude/settings.json` runs `scripts/route.py` as a PreToolUse hook on `Read` and `Bash`. It blocks a whole-file `Read` over 16 KB, a `cat`/`less` of a file that size, a `head`/`tail` asking for more than 400 lines, and commands known for long output (test runners, builds, `git log` with no limit, `find /`, `docker`/`kubectl logs`), unless they're already piped into `head`/`tail`/`grep`/`wc` or redirected. Its reply names the `ctx.py` call to use instead. To run a Bash call unchanged anyway, add `# ctx:skip`; to turn the hook off for a session, set `CTX_ROUTE=off`. If the hook itself fails, it allows the call.
- This replicates the core idea of the community `context-mode` plugin (sandboxed execution, FTS5/BM25 search and hook routing). It doesn't include that plugin's session journal or its resume after compaction.
