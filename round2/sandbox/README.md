# Round 2 sandbox: the virtual machine, the images and the runner

This folder runs the sessions of evaluation round 2 (`docs/drafts/evaluation_round2_design.md` in the planning
repository). Every session is one fresh container inside one Lima virtual machine on the external drive. It was built
as a local git repository (`round2-sandbox`) and is kept in `round2/sandbox/` of `health-mcp-eval` from 21 December
2026; `round2/sessions.py` writes its question file.

Nothing here has called a model. Every test uses `guest/fake_claude.py`, which prints recorded-style stream-json and
costs nothing. The first real sessions are the pilot, which Damir starts from the Terminal app (`STEPS_FOR_DAMIR.md`).

## Layout

| Path | What it is |
|---|---|
| `vm/round2.yaml` | Lima configuration of the machine |
| `vm/env.sh`, `vm/vm.sh` | create, start, check, build, set-key, forget-key, stop, remove |
| `vm/check.sh`, `vm/isolation.py` | checks of the machine and the network test from inside a container |
| `guest/round2ctl` | runs as root in the machine: one session per call, key handling, clean-up |
| `guest/r2guard.nft`, `guest/r2guard.service` | the network rules and the unit that loads them at boot |
| `guest/fake_claude.py` | the stand-in for `claude` in tests |
| `images/` | the two image definitions, `versions.env`, the hashed requirement files and the build script |
| `run.py` | the runner |
| `tests/` | unit tests without a machine, and `test_vm.py`, which needs the running machine |

## The virtual machine

Created on 21 December 2026 with Lima 2.3.1 from Homebrew.

- `LIMA_HOME` is `/Volumes/healthdev/lima`, a short path on the APFS image `dev.sparsebundle` that lies on the Transcend drive. Lima's socket paths must stay under 104 characters.
- `limactl` always runs with `HOME=/Volumes/healthdev/lh`. Lima's download cache is `$HOME/Library/Caches/lima`, so the Ubuntu image (617 MB) and its raw copy (1.8 GB on disk) went to the APFS image, and the internal disk stayed untouched.
- `vz` driver, 4 CPUs, 5 GiB of memory, 30 GiB sparse disk, Ubuntu 24.04 cloud image of 17 October 2026 pinned by its SHA-256, no fallback image.
- No folder of the Mac is mounted (`mounts: []`), no port is forwarded to the Mac, no SSH agent is forwarded, no proxy settings are copied in.
- The user inside is `evaluser` with home `/home/evaluser`, the time zone is UTC, and `vm/check.sh` confirms that the Mac user's name appears in no account of the machine.
- `networkOpts.hostLoopback` is false, so the Lima gateway 192.168.5.2 does not lead to the Mac's loopback services.
- Root-owned containerd 2.4.3 with nerdctl 2.4.3 and BuildKit 0.35.1 (Lima's default archive, checked by Lima against its digest).

## Network rules

`guest/r2guard.nft` is loaded at every boot before containerd and again by `vm/vm.sh start`. Everything that a
container sends passes through the machine's forward or input hook:

- Forwarded traffic to 0/8, 10/8, 100.64/10, 127/8, 169.254/16, 172.16/12, 192.0.0/24, 192.168/16 (which holds the Mac's LAN address, the router and Lima's gateway), 198.18/15, 224/4 and 240/4 is rejected. All forwarded IPv6 is dropped.
- A container cannot reach any service of the machine itself, the DNS stub and SSH included, and two containers cannot reach each other.
- Containers use 1.1.1.1 and 8.8.8.8 for DNS, so DNS and the open internet work without any private address.
- The machine's own traffic may go to Lima's 192.168.5.0/24 (SSH and DNS) and to public addresses only.

`vm/check.sh` tested this on 21 December 2026. Two listeners ran on the Mac, one on 127.0.0.1 and one on all
addresses, and the Mac reached both. From a container, api.anthropic.com, dw.euro.who.int, cdn.who.int, pypi.org and
1.1.1.1 were reachable. The Mac's LAN address with the open listener, the Lima gateway on both listener ports and on
port 53, the router, 10.0.0.1, 172.16.0.1, 169.254.169.254, 100.100.100.100 and the machine itself were not ("No
route to host" or a timeout). As a control, the rules were removed for one run of the same test: the container then
reached the Mac's listener on the LAN address, the router and the gateway's DNS, so the test does detect a hole. The
rules were loaded again straight after. The loopback listener stayed unreachable even without the rules, which is the
effect of `hostLoopback: false`.

The Mac's home folder is out of reach because nothing of the Mac is mounted: there is no `/Users` in the machine or
in the containers, and `mount` shows no virtiofs, 9p or sshfs.

## The images

`images/versions.env` holds every version; `images/lock.sh` regenerates the hashed requirement files from it, and
`images/build.sh` refuses to build when they disagree. The server version is the single variable
`WHO_EUROPE_MCP_VERSION`.

**`round2-base:current`** (image id `sha256:801394a8454fe87beedb7aee79cafc02ad9a5da17f6cb6138182fee45a0884c9`), for
conditions (a) and (b):

- `python:3.12-slim-bookworm` pinned by digest (Debian 12.15, Python 3.12.16, 156 Debian packages in total).
- Added Debian packages: ca-certificates, curl 7.88.1, git 2.39.5, poppler-utils 22.12.0 (pdftotext), procps 4.0.2 and unzip 6.00. procps is the one addition to the list in the task: Claude Code finds the child processes of a shell command with `ps` when it stops the command.
- Node 24.24.0 and npm 11.21.3, copied from `node:24-bookworm-slim` pinned by digest.
- Python packages installed with `--require-hashes`: pandas 3.1.2, requests 2.34.2, numpy 2.5.5, python-dateutil 4.0.0, tzdata 2026.6, certifi 2026.11.20, charset-normalizer 3.5.3, idna 3.22, urllib3 2.8.1.
- `@anthropic-ai/claude-code@2.1.304` installed globally with npm (276 MB); the build fails unless `claude --version` reports 2.1.304.
- A user `agent` (uid 1000) without sudo, working folder `/work`, `DISABLE_AUTOUPDATER=1`, `~/.local/bin` first on PATH so that `pip install --user` works.
- `/opt/round2/contents-base.txt` lists every Debian package, Python package and global npm package of the image.
- No WHO file, no MCP server and no file of this project.

**`round2-servers:current`** (image id `sha256:b8c5dc44801439c3c4e94674d6107b9ee9204141d4cf7c2f160925da24edd7e8`),
for condition (c):

- Everything of the base image.
- `who-europe-mcp==0.1.4` with its 33 dependencies in a virtual environment at `/opt/who-europe-mcp`, installed with `--require-hashes` (list in `/opt/round2/contents-servers.txt`).
- `/opt/round2/servers.json`, the MCP configuration with that one server.
- The server's cache in `/home/agent/.cache/who-europe-mcp` (70 MB), filled at build time by the server's own download code (`images/servers/fill_cache.py`): the seven raw files of the WHO Mortality Database (`morticd09.zip` and `morticd10_part1.zip` to `part6.zip`, `Last-Modified` 2 September 2026, downloaded 20 December 2026 at 20:20 UTC), WHO's documentation of their cause lists, and the WHO GHE methods PDF with the loss function for years of life lost. The build checks the seven files against `images/servers/who_files.sha256`, which holds the SHA-256 of the copies downloaded for the sprint on 20 December; they matched.
- Nothing from the WHO/Europe API is stored, because the server keeps those answers for one to seven days.
- The server downloads its raw files again once they are 30 days old, so `run.py` refuses condition (c) when the files in the image are 29 days old. Before the main run, check the date and rebuild if needed (`vm/vm.sh build` downloads them again; when WHO has changed them, the checksum step fails and the new files have to be accepted on purpose).
- A real tool call in this image with no network at all (`tests/vm/mcp_call.py`) returned 133,128 deaths for Kazakhstan in 2019, the value of round 1's practice question, in 2.1 s after a 0.7 s start, with a memory peak of 81 MiB.

The WHO files stay inside the machine on the external drive. The images are never pushed to a registry, because WHO
asks that the raw files are not passed on.

## The key

- `vm/vm.sh set-key` asks for the key inside the machine with no echo and writes `/etc/round2/claude.env` (root, mode 0600). It accepts only something shaped like an Anthropic API key and refuses to run when an assistant runs the terminal.
- `round2ctl` hands the file to nerdctl with `--env-file`, so the key never stands in a command line, a log or the specification that the Mac sends.
- Inside a session the key is an environment variable of Claude Code. In condition (b) the agent's shell inherits it, because `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` would hide it but, in 2.1.304, also forces the permission mode back to default, which cannot be combined with skipping the permissions (the message is in the program's own text). This build has no scrub sandbox either, so the environment of the `claude` process stays readable to the agent's user. So the agent of condition (b) can read the key and could send it somewhere. The spend limit of the key's workspace caps the damage, and the key is deleted after the run.
- The same agent could start another Claude session (`claude` is on its PATH) or call Anthropic's API with the key, which breaks the rule that one session is one agent and leaves that cost out of `total_cost_usd` and `modelUsage`. The runner cannot stop this, so it records every tool call that names `claude` in a shell command, Anthropic's API or SDK, the key's variables or the environment of a process as `model_access_calls`, and the amendment fixes what happens to such runs: they are counted by region and a sensitivity analysis leaves out their pairs. The only real fix would be a proxy inside the machine that adds the key to the requests, so that no container ever holds it; that is Damir's decision before the amendment. The Console's IP allowlisting for keys (a beta feature on the Developer API keys page) would make a key that leaves the machine useless elsewhere.
- `set-key` refuses a subscription token (`sk-ant-oat...`) unless it is called as `set-key --subscription`, and `run.py` refuses such a token unless it gets `--subscription`, because the round is paid with API credits. `run_config.json` holds the type of the credential and every record holds Claude Code's `apiKeySource`.
- Before a transcript leaves the machine, `round2ctl` replaces every stretch of 20 characters or more of the key, also reversed, in hex and in base64 at each alignment, with `[REDACTED-KEY]`, and reports the count as `key_redactions`. The runner then refuses to store any transcript or record that still holds anything shaped like `sk-ant-...`, stops, and keeps only a line in `discarded.jsonl`.
- containerd keeps the environment of every container it has run in its metadata database (`/var/lib/containerd/io.containerd.metadata.v1.bolt/meta.db`), also after the container is removed, so the key stays on the machine's disk, inside `dev.sparsebundle` on the Transcend drive, until the machine is deleted. `vm/vm.sh forget-key` deletes the key file only, and `shred` cannot overwrite blocks reliably inside a disk image on exFAT, so that step is cosmetic. The key ends only when it is deleted in the Console. After the main run, `vm/vm.sh remove` deletes the machine with its disk.

## Running

```bash
export UV_CACHE_DIR=/Volumes/healthdev/cache/uv TMPDIR=/Volumes/healthdev/tmp
uv run run.py --questions pilot/questions.jsonl --out runs/pilot --seed pilot-2026-12-22 --reps 1 --budget-usd 12
uv run run.py --questions questions.jsonl --out runs/main --seed <beacon outputValue> --questions-sha256 <hash>
```

- Question file: one JSON object per line with `id` (letters, digits, points, hyphens), `question` and `lang` (`en` or `ru`, `en` when absent); two lines may share an id when their languages differ. An optional `prompt` is sent word for word instead of round 1's wording, which is how the Russian arm and the common-indicator wording come in; it should still ask for a last line `ANSWER: ...`. An optional `conditions` list limits the question to some conditions (the Russian arm: `["no_tools", "servers"]`). `round2/sessions.py` writes this file from a drawn `questions.jsonl`, for the main run and with `--pilot` for the pilot.
- Session names: `<condition>__<question id>__<language>__r<run>`, so a Russian session never takes the name or the record file of the English session of the same question. `--plan` lists the sessions and their number by condition and language.
- Order: SHA-256 of `<seed>|<run id>`, so it can be recomputed anywhere, and adding or leaving out a condition does not reorder the rest.
- Conditions: `no_tools` (`--tools ""`), `default_tools` (`--tools default`, `--disallowedTools` Task, Agent, Workflow, ListAgents, SendMessage, RemoteTrigger, CronCreate, CronDelete, CronList, ScheduleWakeup, DesignSync and `Agent(web-fetch)`, `--dangerously-skip-permissions`), `servers` (`--tools ""`, `--mcp-config /opt/round2/servers.json`, `--allowedTools mcp__who-europe`). All share round 1's `--model claude-sonnet-5-5 --effort high --setting-sources "" --strict-mcp-config --no-session-persistence --permission-prompts none --output-format stream-json --verbose`. Every flag was checked against `claude --help` of 2.1.304 inside the image, which is identical to the help of the Mac's 2.1.304. ListAgents and SendMessage are switched off in addition to the design's list, since they address other agents.
- Each session: a container named `r2-<run id>-<6 hex>`, 2 GiB of memory without swap, 2 CPUs, 512 processes, no capabilities, `no-new-privileges`, an init process, its own cgroup above it for the out-of-memory count and the memory peak. Two sessions run at once. At the timeout (900 s) the machine kills the container by name, then the whole cgroup if needed, and checks that the container is gone.
- Before the first session: the guest files in the machine must match this folder, the rules must be loaded, the key must be present, leftover containers are removed, the images must carry Claude Code 2.1.304, the WHO files must be younger than 29 days, and a container must reach api.anthropic.com and must not reach the Mac's LAN address, Lima's gateway or 169.254.169.254.
- `run_config.json` fixes the question hash, seed, model, version, timeout, image ids, arguments, the prompt template, the banned and required tools, the exact tool list of (b) once it is pinned, the type of the credential and the runner's own code on the first invocation; a later invocation with other values is refused. A changed `run.py` is accepted only with `--allow-runner-change`, and each change is noted in `run_config.json`.
- One runner at a time: `run.py` holds a lock on `<out>/run.lock` and one on `/Volumes/healthdev/round2/runner.lock` and refuses to start when another invocation holds either, because a second runner would run the same sessions and its preflight would sweep the first one's containers.
- `journal.jsonl` gets a line before and after every session. A session whose runner died without its clean-up (SIGKILL, a crash, power loss) shows as started and never finished; its container runs on until the timeout of the machine, and the next preflight removes what is left, the session's redacted transcript in `/var/lib/round2/out` included, and prints the names.
- `EXPECTED_DEFAULT_TOOLS` in `run.py` is empty until the pilot has shown the tool list of 2.1.304 on Linux with an API key; after the pilot it holds that list, and any difference stops the run as a setup error.
- Stops, finishing the sessions in progress: used-up credits or spend limit, a usage or rate limit, a sign-in error, a wrong setup (wrong tools, a server that is not connected, another version or model, a start-up failure), an API error that the runner cannot classify (`api_error_unclassified`), three server errors in a row, a key-shaped text in a transcript, less than 2 GB free on the internal disk, 5 GB on the APFS image or 3 GB inside the machine, the budget of `--budget-usd` (discarded sessions count too), Ctrl+C, a container that the machine could not remove, and a failure of the machine.
- API errors: a session counts only when no error signal is present, whatever `is_error` says: no error terminal reason, no `api_error_status`, `api_error` or `api_error_code` on the result, and no assistant event with `error` or `is_api_error_message`. The typed kinds of 2.1.304 (`api_error`) are mapped to credits, sign-in, usage limit, server or setup; a kind that describes the session's own content (`max_output_tokens`, `autocompact_thrashing`, a refused PDF or image, `safety_monitor_blocked`) and the terminal reasons `prompt_too_long`, `blocking_limit`, `rapid_refill_breaker`, `image_error` and `malformed_tool_use_exhausted` make the session a result.
- Never recorded: all of the above, and a session during which the Mac slept more than 5 s (wall clock against the monotonic clock). Each goes to `discarded.jsonl` with its reason and its transcript to `discarded/`. A repeated invocation runs them again.
- Recorded as results: a timeout, an out-of-memory kill of the session, and a session that breaks off by itself. Round 1's `score.py` counts all three as not answered, because their `is_error` is true.
- Transcripts: `/Volumes/healthdev/round2/transcripts/<out>/` and `/Volumes/Transcend/health-agent-tools-work/round2/transcripts/<out>/`, each read back and compared with the SHA-256 that the machine computed. Both lie on the same physical drive, because the APFS image is stored on Transcend.
- Record: round 1's fields plus `lang`, `session_end`, `oom_kills`, `memory_peak_bytes`, `container_seconds`, `permission_mode`, `api_key_source`, `duration_api_ms`, `model_usage` (modelUsage, which includes subagent and helper calls), `api_retries`, `model_access_calls`, `key_redactions`, `transcript_sha256`, `transcript_bytes`, `prompt_sha256`, `image_id`, `container` and `config_sha256`.

## Tests

```bash
uv run pytest                 # 43 tests, no machine, no network, under a minute
uv run pytest -m vm           # the whole path through the machine with the fake claude, about 2 minutes
```

The fake covers: an answer in each condition, a shell command in the container, a timeout, an out-of-memory kill of
the session and of a child process, a crash, used-up credits, a workspace spend limit, a usage limit, a sign-in error,
a server error, an API error with an unknown text, a typed error kind, a start-up failure reported with is_error false,
an API status on a result without an error flag, a full context, a session that hangs on an overloaded API, a session
that never starts, a wrong tool list, a tool list that differs from the pinned one, a server that is not connected, a
printed key in five forms, a nested `claude` call, sleep of the Mac, Ctrl+C, a resume after the credits come back, a
container that the machine could not remove, a second runner, a changed runner, the budget, and a changed question
file. The raw transcripts of round 1 were not available, so the fake's events are rebuilt from
round 1's records, Anthropic's documentation of the message types and the error texts inside Claude Code 2.1.304. The
first pilot sessions will show whether real transcripts differ.

## Measurements on 21 December 2026

- Internal disk: 6.0 GiB free at the start, 8.9 GiB at the end; it moves with the other jobs on the Mac. Lima itself took 118 MB in `/opt/homebrew`; nothing else of this work went to the internal disk.
- APFS image: Lima cache 2.7 GB, machine 5.4 GB (images 1.4 GB, build cache 1.7 GB inside it). The fake smoke run of `run.py` left its records in `/Volumes/healthdev/round2/smoke-fake` and its transcripts in both transcript folders under `smoke-fake`.
- Disk inside the machine (APFS image on exFAT over USB): 40 MB/s writing 1 GiB with fdatasync, 41 MB/s reading it back with a cold cache, 133 ms per small synced write. An agent that unzips or installs much will be slower here than on the internal disk.
- First creation of the machine: 11 minutes, mostly the download and conversion of the Ubuntu image. A later start: 91 s; the rules were active at boot 46 s before containerd. Building both images from scratch: 4 min 51 s.
- A fake session takes 2 to 10 s from the start of the container to its removal, which is the fixed cost of a fresh container per session.
- Memory: the machine reserves its 5 GiB (macOS reports a footprint of 5,126 MB from the start). Two sessions holding 1.5 GB each at once did not add swap on the Mac (5.9 GB used before and after, free memory 43 to 46 %), and no container was killed. After a session the Mac keeps the pages that the machine touched, so stop the machine when no run is going on.

## Known limits

- Real Claude Code sessions have not run in this setup. The memory of a real session, its time on this drive, the tool list that 2.1.304 reports on Linux with an API key, and whether `Agent(web-fetch)` is accepted in `--disallowedTools` are for the pilot.
- The agent of condition (b) can read the API key (see "The key").
- The two copies of every transcript are on one physical drive.
- The network rules block the private address ranges. On a network whose hosts have public addresses, or behind a VPN, other hosts of that network are not blocked, and the preflight probes only the Mac's own address. The run belongs on the home network, and `vm/vm.sh check` should run again after every change of network. Access to the router through its public address was not tested.
- Containers have no disk quota of their own; the runner stops when less than 3 GB is left inside the machine.
- The images rebuild from Debian's and npm's servers; the digests and hashes pin the inputs, but apt package versions come from the Debian mirror on the day of the build. `contents-base.txt` records them.
