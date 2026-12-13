# registry — evidence-ledger MCP

An append-only, six-table evidence registry for authorized penetration-test
engagements. The tables (CSV) live in the engagement's working directory on
the target host; this MCP server is a thin SSH transport — the CLI on the
target side owns all validation, E-numbering, and rollback. Zero validation
logic is replicated here: parameters are forwarded verbatim, rejection
reasons come back verbatim.

## Why append-only

Every probe result enters the ledger through one path (`append_evidence`).
Hand-editing `registry/*.csv` is a violation of the evidence discipline: the
baseline checker turns red and appends are refused until the ledger is
consistent again. Rows are never modified or deleted — only appended, under a
globally sequential evidence-number (E-number) scheme.

## Architecture

```
Claude Code --stdio--> this server --ssh--> remote host
    python3 -I <REG_BASE>/tools/append_evidence.py   (write path)
    python3 -I <REG_BASE>/tools/check_registry.py    (full audit)
```

- Payloads travel via stdin, not argv — sidesteps cross-shell quoting hell.
- A process-wide lock serializes appends (the agent may issue parallel tool calls).
- The remote CLI checks the baseline before appending, re-runs the checker
  after, and rolls back byte-for-byte (including README line-count
  declarations) on any failure.

## Tools

| Tool | Purpose |
|---|---|
| `next_e_number()` | Next available evidence number (global max + 1). Fetch before building any T6 row. |
| `registry_spec()` | Column definitions for the four writable CSVs, current row counts, next E-number. |
| `append_evidence(...)` | The only write path: appends to T6/T5/T2/T3. |
| `check_registry()` | Read-only full audit of all six tables, for independent re-verification. |

`append_evidence` accepts single rows or batches. `e`/`es`, `t2`/`t2s`,
`t3`/`t3s` are mutually exclusive pairs (rejected MCP-side, before any SSH
round-trip), and table arguments may be combined freely in one call.
`dry_run=True` validates everything but writes nothing.

Writable tables and their column layouts (field counts are hard-checked;
rejections are aligned to column names):

| Table | Cols | Columns |
|---|---|---|
| T6 (`e` / `es`) | 12 | E-number, date (YYYY-MM-DD), asset, target, probe (raw), location, response shape, verdict, verdict basis, confidence, evidence, notes |
| T5 (`t5`) | 9 | date, batch/script, target, probe, result, finding, evidence, status, evidence chain (E range covering all new E in this batch) |
| T2 (`t2` / `t2s`) | 16 | domain, path, HTTP method, action, method name, module, business name, module code (gnmkdm), authorization nature, discovery depth, source, status, error shape, param summary, evidence, security notes |
| T3 (`t3` / `t3s`) | 10 | interface path, param name, location, required, type/format, example value, goes-into-SQL, test status, evidence, notes |

E-numbers come from `next_e_number()` — no guessing, no gaps. In-table E
references must point to existing rows or to E-numbers introduced in the
same batch.

## Configuration

| Env var | Meaning | Default |
|---|---|---|
| `REG_BASE` | Engagement working directory on the target host (holds `tools/` + `registry/`) | must be set |
| `REG_SSH_TARGET` | SSH alias from `~/.ssh/config` | `kali` |
| `REG_SSH_EXE` | SSH binary override | resolved, see below |

SSH binary resolution: `REG_SSH_EXE` if set → pinned Git-for-Windows
`ssh.exe` if that path exists → `ssh` from `PATH`. On Windows, `PATH` often
resolves to the System32 built-in ssh, which hangs in non-console sshd
sessions (even `ssh -G` never returns — measured in practice), so the pinned
Git ssh is preferred when present; other deployments fall through to the
`PATH` lookup. If nothing resolves, the error echoes the candidate path so
`REG_SSH_EXE` can be pointed at a working binary.

## Target neutrality

No target names, hosts, or engagement paths are hardcoded. Switching
engagements means changing the `REG_BASE` line in `.mcp.json` — one edit on
each side of the dual-host setup.
