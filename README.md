<p align="center">
  <img src="ideaforge/assets/logo.svg" alt="IdeaForge" width="420">
</p>

# IdeaForge

**Plug in your recorder. Get meeting notes — or song ideas.**

IdeaForge is a local-first pipeline for USB voice recorders (Z28/Z29 and similar). It copies recordings off the device, transcribes them on your Mac, optionally labels who said what, and produces either **structured meeting notes** (action items, decisions) or **Suno/Udio-ready song ideas** when you say a trigger phrase — powered by **Grok** (default), **Claude** (opt-in), or **Ollama** (fully local).

## How it works

```
USB recorder plugged in
        │
        ▼
┌───────────────────┐
│  Daemon detects   │  polls /Volumes every 5s (or run manually)
│  device mount     │
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Copy to archive  │  ~/IdeaForge/YYYY-MM-DD/  (SHA-256 dedup)
│  Merge chunks     │  consecutive splits → one session (e.g. 15 min max)
│  Verify + purge   │  optional: delete from device after verified copy
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Transcribe       │  mlx-whisper on Apple Silicon (~1 min / 40 min audio)
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Diarize          │  pyannote speaker labels [SPEAKER_00], etc. (optional)
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  Summarize        │  LLM infers names, action items, decisions
└─────────┬─────────┘
          ▼
   {session}_summary.md + {session}_summary.json
```

**Two ways to run:**

| Mode | Command | Best for |
|------|---------|----------|
| **Daemon** (recommended) | `./scripts/install-daemon.sh` | Hands-off — plug in and walk away |
| **Manual** | `ideaforge --auto-source` | One-off runs, testing, re-processing |

## Choose your LLM

| Backend | Config | API key | Notes |
|---------|--------|---------|-------|
| **Grok** | `backend = "auto"` or `"grok"` | `XAI_API_KEY` | **Default** — auto-selected when key is set |
| **Claude** | `backend = "claude"` | `ANTHROPIC_API_KEY` | Opt-in — same prompts and JSON output |
| **Ollama** | `backend = "ollama"` | — | Fully local fallback |

`auto` prefers Grok when `XAI_API_KEY` is present; otherwise Ollama. Claude is never auto-selected — set it explicitly.

## Features

| Stage | What it does |
|-------|-------------|
| **Detect** | Auto-finds Z28/Z29 recorders under `/Volumes` by `RECORD/` folder + `R*.WAV` pattern |
| **Ingest** | Copies to dated archive with SHA-256 dedup; merges consecutive recorder chunks into one session |
| **Purge** | Daemon removes recordings from device after hash-verified local copy |
| **Transcribe** | mlx-whisper on Apple Silicon (auto), faster-whisper fallback elsewhere |
| **Diarize** | pyannote speaker labels — runs on existing transcript, no re-transcription |
| **Summarize** | Grok, Claude, or Ollama — structured JSON + Markdown meeting notes |
| **Speakers** | LLM infers real names/roles from conversation; no manual mapping required |

### Processing modes

- **`meeting`** — Executive summary, speaker identities, action items, decisions, follow-ups
- **`creative`** — Force song-idea pipeline on every recording
- **`auto`** (recommended) — Meeting notes by default; **keyword trigger** at the start of a recording routes to song-idea mode

Meeting prompt domain (optional):

```toml
[processing]
meeting_domain = "auto"      # detect from transcript (default)
# meeting_domain = "general" # force neutral scribe
# meeting_domain = "fed_grc" # force OSCAL/Xacta/FedRAMP pack
```

With ``auto``, IdeaForge starts from the general pack and switches to **fed_grc** when the
transcript mentions Federal Reserve / FedRAMP / OSCAL / GRC / governance / systems architecture
language. The **fed_grc** pack is a full playbook (artifacts, lifecycle, ownership, anti-hallucination)
plus an optional org glossary:

```toml
[processing]
meeting_domain = "auto"
meeting_domain_terms = ["FedNow", "Telos", "CMCA", "OAL"]
```

### Song idea mode

Say a trigger at the **start** of your voice memo (defaults include **"song idea"**, **"lyric idea"**, **"write a song"**). Leading fillers like “yeah” / “um” and speaker labels are ignored. IdeaForge routes after transcription and produces copy-ready **Suno v5.5** and **Udio** blocks — style prompt, lyrics, and paste sidecars (`*_suno.txt`, `*_udio.txt`).

Example memo opening:

> "Song idea. Acoustic folk about fireflies on the porch — chorus should feel like a summer singalong."

Configure your default styles and variations in `~/.config/ideaforge/config.toml`:

```toml
[processing]
mode = "auto"            # meeting unless trigger phrase matches

[creative]
enabled = true
trigger_phrases = ["song idea", "lyric idea"]
temperature = 0.6

[creative.suno]
style_default = "acoustic folk, warm male vocal, fingerpicked guitar"
style_variations = [
  "acoustic folk, 85 BPM, porch-light ambience",
]

[creative.udio]
style_default = "folk, mellow, warm, acoustic guitar"
style_variations = [
  "folk, nostalgic, gentle fingerpicking",
]
```

Re-run on an existing transcript:

```bash
ideaforge --source ~/IdeaForge/2026-06-27 --llm-only --force
```

## Quick start

### 1. Install

```bash
git clone https://github.com/sm00thindian/IdeaForge.git
cd IdeaForge
python3 -m venv venv
source venv/bin/activate
pip install -e ".[all]"
brew install ffmpeg    # MP3/FLAC ingest and silence/window splitting (0.9.0+)
```

`ffmpeg` is optional for WAV-only Z28 workflows; required for `normalize_audio` on MP3/FLAC and for `chunk_mode = silence | fixed_window`. `rsync` is required only when `[sync]` remote push is enabled.

Minimal install:

```bash
pip install -r requirements.txt
pip install mlx-whisper scipy          # Apple Silicon transcription
pip install pyannote.audio torch       # speaker diarization
pip install anthropic                  # only if using Claude backend
```

### 2. Secrets

Set API keys in your shell **or** in a `.env` file (project root or `~/.config/ideaforge/.env`):

```bash
# Pick one or both — Grok is used by default when XAI_API_KEY is set
export XAI_API_KEY=xai-...       # Grok (default with backend=auto)
export HF_TOKEN=hf_...           # pyannote diarization
```

Or in `.env`:

```bash
XAI_API_KEY=xai-...
ANTHROPIC_API_KEY=sk-ant-...     # Claude (requires backend=claude)
HF_TOKEN=hf_...
```

**CLI / foreground** (`ideaforge --daemon`) picks up exported shell variables and loads `.env` without overwriting them.

**LaunchAgent daemon** does *not* inherit your login-shell environment. When you run `./scripts/install-daemon.sh`, it snapshots keys from your current shell **or** `.env` into the LaunchAgent plist. If you only export keys in `~/.zshrc`, open a terminal where they are set and reinstall:

```bash
./scripts/install-daemon.sh
```

Accept the pyannote license at [speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1) before using diarization.

### 3. Configure

```bash
mkdir -p ~/.config/ideaforge
cp config.toml.example ~/.config/ideaforge/config.toml
```

Example for a full hands-off setup (Grok + diarization + daemon purge):

```toml
archive = "~/IdeaForge"

[llm]
backend = "auto"          # Grok when XAI_API_KEY is set
grok_model = "grok-4.3"

[processing]
diarize = true
merge_chunks = true       # join consecutive recorder splits into one session
chunk_gap_seconds = 30    # max gap between chunk end and next start
merge_min_chunk_seconds = 600  # prior chunk must be long enough to merge (filters short clips)
max_parallel_sessions = 1      # 2+ pipelines sessions (GPU serialized, LLM overlaps)

[diarization]
min_speakers = 2
max_speakers = 6

[daemon]
poll_interval_seconds = 5
settle_seconds = 5
delete_after_copy = true      # remove from device after verified copy
unmount_after_ingest = true   # eject volume after ingest completes
notify = true                 # macOS popup when pipeline finishes
sync_device_clock = true      # fix recset.txt before ingest
clock_skew_threshold_seconds = 60
notify_on_failure = false     # opt-in alert when a session fails
```

For Claude instead of Grok:

```toml
[llm]
backend = "claude"
claude_model = "claude-sonnet-4-20250514"
```

### 4. Your recorder

Z28/Z29 devices mount as exFAT volumes (often `NO NAME` on macOS):

```
/Volumes/NO NAME/
├── RECORD/
│   └── R2026-06-27-07-43-11.WAV   # 12 kHz mono PCM
└── recset.txt
```

### 5. Run

**Daemon (set and forget):**

```bash
./scripts/install-daemon.sh          # creates venv if needed, no manual activate
tail -f ~/Library/Logs/ideaforge/daemon.log
```

Plug in the recorder — IdeaForge copies, transcribes, diarizes, summarizes, and clears the device.

> **Note:** Run `./scripts/install-daemon.sh` before `launchctl kickstart`. The LaunchAgent must be installed first.

**Manual (one-shot):**

```bash
ideaforge --auto-source
ideaforge --detect                    # list attached recorders
ideaforge --auto-source --list-only   # preview files without processing
```

## Daemon

The daemon watches `/Volumes` and runs the full pipeline when exactly one recorder is detected.

Re-run `./scripts/install-daemon.sh` after changing API keys — the installer reads from your shell environment and `.env` files and writes them into the LaunchAgent.

```bash
# Install as macOS LaunchAgent (creates project venv + pip install if needed)
./scripts/install-daemon.sh

# Foreground (good for debugging)
ideaforge --daemon

# Restart after code or config changes
launchctl kickstart -k gui/$(id -u)/com.ideaforge.daemon

# Watch logs (auto-rotated at 10 MiB — keeps daemon.log.1 … .log.3;
# daily rotation also prunes leftover *_merged.wav older than merged_wav_retain_days, default 3)
tail -f ~/Library/Logs/ideaforge/daemon.log

# Stop (keeps install — restart with install-daemon.sh)
./scripts/stop-daemon.sh

# Uninstall completely
./scripts/uninstall-daemon.sh
```

**What happens on plug-in:**

1. Device detected → wait `settle_seconds` for mount to stabilize
2. **Clock sync** — read `recset.txt` and write system time when skew exceeds `clock_skew_threshold_seconds` (`sync_device_clock = true`, default). Existing on-device WAV filenames are unchanged; this fixes the recorder for future sessions.
3. **Ingest** — copy all new recordings to `~/IdeaForge/YYYY-MM-DD/`, hash-verify each copy, delete verified sources from device (`delete_after_copy = true`)
4. **Unmount** — eject the volume when ingest succeeds and no recordings remain on device (`unmount_after_ingest = true`)
5. **Process locally** — merge consecutive chunks, transcribe, diarize, LLM (runs on archive only; device is already unmounted)
6. Skip sessions already in `.processed_log.json` (SHA-256 dedup per chunk)
7. macOS notification with meeting title and action item summary (`notify = true`)

Manual `ideaforge --auto-source` still copies and processes in one pass (no auto-unmount).

**Retry failed sessions** (stored in `~/IdeaForge/.processed_log.json`):

```bash
ideaforge --source ~/IdeaForge --retry-failed
```

The daemon also picks up pending failures automatically on the next plug-in (even if there are no new recordings). The menu bar shows `⚠N` when failures are pending.

**Reprocess archived sessions** (full pipeline redo, no copy):

```bash
ideaforge --reprocess --source ~/IdeaForge/2026-06-27
ideaforge --reprocess --source ~/IdeaForge --from 2026-06-25 --to 2026-06-30
ideaforge --reprocess --source ~/IdeaForge/2026-06-27 --session R2026-06-27-07-43-11
ideaforge --reprocess --source ~/IdeaForge/2026-06-27 --llm-only   # stage-specific
```

**Check status** (pipeline, services, pending failures — aggregates per-device archives when `[[devices]]` is set):

```bash
ideaforge --status
ideaforge --status --watch                    # live refresh (Ctrl+C to stop)
ideaforge --status --watch --watch-interval 5
ideaforge --status-json                       # for scripting
ideaforge fleet                               # per-device queues and failures (1.0.0+)
ideaforge fleet --serve --port 8765           # read-only web dashboard (localhost)
```

The menu bar **Open Log** item opens Terminal with `tail -f` on the daemon log.

**Ingest only** (test copy/verify/purge without ML):

```bash
ideaforge --auto-source --ingest-only
ideaforge --auto-source --ingest-only --no-unmount   # keep volume mounted
```

Notifications use the IdeaForge icon when [terminal-notifier](https://github.com/julienXX/terminal-notifier) is installed (`brew install terminal-notifier`). Without it, macOS falls back to the default Script Editor icon.

Manual `ideaforge --auto-source` runs do **not** delete device files — only the daemon does.

### LaunchAgent reload

The daemon and menu bar run as LaunchAgents. They do **not** re-read `config.toml` or your shell on their own — restart them after changes.

| What changed | Action |
|--------------|--------|
| **`config.toml`** (archive path, daemon flags, models, `sync_device_clock`, etc.) | `launchctl kickstart -k gui/$(id -u)/com.ideaforge.daemon` (or menubar **Restart Daemon**) |
| **API keys or secrets** (`XAI_API_KEY`, `HF_TOKEN`, …) | `./scripts/install-daemon.sh` then kickstart (installer snapshots env into the plist) |
| **Code upgrade** (`git pull`, `pip install -e`) | Reinstall in project venv, then kickstart — plist uses `$PROJECT/venv/bin/ideaforge` |
| **Invalid config / missing ffmpeg** | `ideaforge --doctor` and `ideaforge --validate-config`; fix, then kickstart |
| **Menu bar app** (code or reinstall) | Menubar **Restart Menubar**, or `launchctl kickstart -k gui/$(id -u)/com.ideaforge.menubar` |

```bash
# Health check (services, ffmpeg PATH, keys, failures, layout)
ideaforge --doctor

# Restart daemon (picks up config.toml + refreshed venv binary)
launchctl kickstart -k gui/$(id -u)/com.ideaforge.daemon

# Restart menu bar (only needed after menubar code changes)
launchctl kickstart -k gui/$(id -u)/com.ideaforge.menubar

# Confirm services
ideaforge --status
```

LaunchAgent installers set `PATH` to include **Homebrew** (`/opt/homebrew/bin` and `/usr/local/bin`) so `ffmpeg` works for `merge_to_mp3` / normalize under launchd — not only in your interactive shell.

Foreground `ideaforge --daemon` reads config and env from your current shell each run — useful when iterating on settings without kickstart.

## Menu bar progress

Optional live progress in the macOS menu bar (stage, percent, ETA). The pipeline writes `~/Library/Application Support/IdeaForge/status.json`; the menubar app polls it every second.

**Menu actions**

| Item | What it does |
|------|----------------|
| **Open Notes** | Opens markdown from the last notes run (seeded from archive if empty) |
| **Retry Failed Sessions** | Background `ideaforge --retry-failed` when failures are pending |
| **Restart Daemon / Menubar** | `launchctl kickstart` for each LaunchAgent (independent) |
| **Open Archive / Log / Status** | Finder / Terminal tail / `status.json` |

After a run, the completion notification can open the notes file when **terminal-notifier** is installed (`brew install terminal-notifier`); click the banner to open the markdown.

```bash
./scripts/install-menubar.sh    # LaunchAgent (singleton — one instance)
./scripts/stop-menubar.sh         # stop before reinstall if you see duplicates
tail -f ~/Library/Logs/ideaforge/daemon.log
```

Uninstall: `./scripts/uninstall-menubar.sh`

## Parallel sessions

When `max_parallel_sessions > 1`, the daemon can process multiple sessions at once in a pipelined way: while one session waits on the LLM, the next can transcribe/diarize. Transcription and diarization share a GPU lock so only one heavy ML job runs at a time.

```toml
[processing]
max_parallel_sessions = 1   # safest default; use 2 on 16 GB+ machines
```

Start with `1` on memory-constrained machines; `2` is a good balance on Apple Silicon with Grok for summarization.

## Multi-recorder devices (0.8.0)

Map volume labels to **device profiles** in config. Built-in profiles: `z28` (RECORD/R*.WAV + `recset.txt`) and `generic_wav` (recursive audio on mass-storage volumes).

```toml
[[devices]]
name = "office-z28"
mount_glob = "NO NAME"
profile = "z28"

[[devices]]
name = "field-recorder"
mount_glob = "RECORDER"
profile = "generic_wav"
```

- **Without `[[devices]]`** — legacy behavior: auto-detect Z28/Z29 volumes; single recorder at a time.
- **With `[[devices]]`** — each named device archives under `~/IdeaForge/{name}/YYYY-MM-DD/`; daemon can process multiple configured mounts (one per poll cycle).
- **`mount_glob`** — case-insensitive glob on the volume label. Exact labels also match macOS duplicates (`NO NAME 1`). A Z28 that remounts as `NO NAME` still binds when it is the only unused `[[devices]]` profile. Use `"*"` if you have a single recorder and the label keeps changing.
- **`ideaforge --detect`** — shows profile and config name for each matched volume; prints unmatched recorder-looking volumes and current `/Volumes` labels when nothing binds.

### Upgrading from flat archive to `[[devices]]`

If you added `[[devices]]` after sessions already lived at `~/IdeaForge/YYYY-MM-DD/`, older folders remain at the archive root. New ingest goes to `~/IdeaForge/{name}/YYYY-MM-DD/`. Both layouts work — no forced migration.

| Situation | What to do |
|-----------|------------|
| Re-run notes on old sessions | `ideaforge --reprocess --source ~/IdeaForge/2026-06-29` (root date folder) |
| Re-run notes on new device path | `ideaforge --reprocess --source ~/IdeaForge/z28/2026-06-30` |
| Optional tidy-up | Move date folders under the device subdir manually; keep `.processed_log.json` per root |
| Failure retry with `[[devices]]` | `ideaforge --source ~/IdeaForge/z28 --retry-failed` (device archive root) |

`ideaforge --status` and the menubar failure badge aggregate failures from each device archive (not only the root log).

## Heterogeneous audio (0.9.0)

Non-WAV sources (MP3, FLAC, M4A, etc.) are converted to PCM WAV via ffmpeg before transcribe/diarize when `normalize_audio = true` (default).

```toml
[processing]
normalize_audio = true
chunk_mode = "gap"              # gap | silence | fixed_window | none
split_silence_seconds = 3.0     # for silence mode
split_window_seconds = 900      # for fixed_window mode (15 min segments)
```

- **`gap`** (default) — Z28-style: merge consecutive `R*` chunks; no splitting of long generic files.
- **`silence`** / **`fixed_window`** — split long non-`R*` recordings into separate sessions.

Per-device override (1.1.0) — set `chunk_mode` on a `[[devices]]` entry when one recorder needs different splitting than another:

```toml
[[devices]]
name = "field-recorder"
mount_glob = "RECORDER"
profile = "generic_wav"
chunk_mode = "fixed_window"
```

Meeting notes include YAML frontmatter with authoritative `date` and `recording_date_source` (`recset`, `filename`, or `mtime`).

## Fleet ops (1.0.0+)

```bash
ideaforge fleet                 # TUI: pipeline + per-device failures and pending queue
ideaforge fleet --json
ideaforge speakers list         # known speaker embeddings (after diarized sessions)
ideaforge speakers register R2026-06-30-10-00-00 SPEAKER_00 "Alex"   # 1.1.0
```

**Remote archive sync** (optional, after notes are generated):

```toml
[sync]
enabled = true
target = "user@nas:/backups/ideaforge"
after_notes = true
scope = "session"    # session | device | archive
```

Requires `rsync` on PATH. Sync runs automatically at the end of the summarize step when enabled.

**Manual sync** (1.1.0) — push archive data on demand without waiting for the pipeline:

```bash
ideaforge sync --source ~/IdeaForge/z28/2026-06-30 --dry-run
ideaforge sync --source ~/IdeaForge/z28 --scope device
ideaforge sync --source ~/IdeaForge --scope archive --force
```

`--dry-run` previews rsync; `--force` repeats a path already recorded in `.sync_log.json`.

**Speaker library** — when diarization is on, voice embeddings are matched against `~/Library/Application Support/IdeaForge/speaker_library.json`. Seed your own voice once after a good meeting (you appear in most recordings):

```bash
# After a diarized session where you are SPEAKER_05 (see Participants table):
ideaforge speakers register V2014-10-06-07-44-57 SPEAKER_05 "Ki"
ideaforge speakers list
```

Embeddings use `pyannote/wespeaker-voxceleb-resnet34-LM` (public) by default; requires `HF_TOKEN` the same as diarization. Auto-learn only stores speakers that already have a non-`SPEAKER_xx` name (from the library or `[speakers.map]`), so the first enrollment is usually a manual `register`.

```toml
[speakers]
library_enabled = true
library_auto_apply = true       # apply known names to new sessions
library_auto_learn = true       # learn new named labels after match/map
library_match_threshold = 0.75
```

## Archive layout

Everything lands under the archive root from config (default `~/IdeaForge`). With `[[devices]]` configured, each device gets a subdirectory (`~/IdeaForge/office-z28/`, etc.). There is no separate `sessions/` or `notes/` tree — each **session** is a recorder filename stem (e.g. `R2026-06-27-07-43-11`), and all artifacts for that session live in the same **date folder**.

```
~/IdeaForge/
├── .processed_log.json          # legacy dedup log (root; pre-[[devices]] sessions)
├── office-z28/                  # when [[devices]] is configured
│   ├── .processed_log.json      # per-device state (failures, hashes)
│   └── YYYY-MM-DD/
│       ├── 20260627 - Standup notes.md   # human-facing notes (date root — easy to find)
│       └── R2026-06-27-07-43-11/         # one package per session
│           ├── R2026-06-27-07-43-11.WAV
│           ├── R2026-06-27-07-58-22.WAV   # extra chunk (same session if gap rule matches)
│           ├── R2026-06-27-07-43-11_merged.wav
│           ├── R2026-06-27-07-43-11.txt
│           ├── R2026-06-27-07-43-11_*.json  # whisper / segments / turns / diarized / summary
│           └── R2026-06-27-07-43-11_suno.txt  # creative sidecars when applicable
└── YYYY-MM-DD/                  # legacy flat root (coexists after enabling [[devices]])
```

**Sessions vs chunks:** Consecutive recorder splits (same meeting, gap ≤ `chunk_gap_seconds`, each chunk ≥ `merge_min_chunk_seconds`) merge into one session. The session stem is the **first chunk's filename**; outputs use that stem even when several `R*.WAV` files were merged.

**Layout:** New runs write **Markdown notes at the date-folder root** (`YYYYMMDD - Title.md`) and put audio, transcripts, and ML sidecars under `R…/` session packages. Older flat date folders still work (dual-read). To reorganize an existing archive:

```bash
ideaforge --migrate-layout --source ~/IdeaForge --dry-run
ideaforge --migrate-layout --source ~/IdeaForge
```

**Derived files:** Multi-chunk joins are pipeline artifacts (`*_merged.wav` during ML; after success `*_merged.mp3` when `merge_to_mp3 = true`). They are not re-ingested as source audio. The daemon prunes leftovers older than `merged_wav_retain_days` (default 3) during daily log rotation; set to `0` to keep them.

**Runtime state (outside the archive):**

| Path | Purpose |
|------|---------|
| `~/Library/Application Support/IdeaForge/status.json` | Live pipeline stage/progress for menu bar and `ideaforge --status` |
| `~/Library/Logs/ideaforge/daemon.log` | Daemon stdout |
| `~/Library/Logs/ideaforge/daemon.err.log` | Daemon stderr |

Point Obsidian export or your own tools at `*_summary.md` / `*_summary.json` under the date folders. Use `ideaforge --reprocess --source ~/IdeaForge/YYYY-MM-DD` to regenerate outputs without copying from the device again.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---------|--------------|------------|
| Wrong meeting date in notes | Recorder clock wrong when recording (battery reset → factory year like 2014) | Daemon syncs `recset.txt` on connect for *future* files; existing WAV names stay wrong. Dating rejects implausible filename/mtime years and prefers the archive `YYYY-MM-DD` folder. Re-run notes or fix `recording_date` in `*_summary.json`. |
| Short clip merged into long session | Gap rule matched unrelated files | Raise `merge_min_chunk_seconds` (default 600). Short recordings no longer chain onto prior long chunks. |
| Reprocess picked `*_merged.WAV` | Derived merge artifact in folder | Fixed in 0.5.0 — derived audio is skipped. Update and re-run. |
| Daemon log shows "skipping" | No new files since last pass | Normal idle behavior after processing; plug in new recordings or check device `RECORD/` folder. |
| Two menu bar icons | Multiple menubar instances | `./scripts/stop-menubar.sh` then `./scripts/install-menubar.sh`. |
| Diarize very slow | pyannote on CPU for long audio | Expected for 60+ min sessions; watch menubar progress. See [ROADMAP.md](ROADMAP.md) for ETA improvements. |
| API key not picked up by daemon | LaunchAgent env | Re-run `./scripts/install-daemon.sh` from a shell where keys are exported or in `.env`. |
| Device plugged in but Finder/daemon show nothing | Ingest used `diskutil unmount` (disk still in USB mode) or leftover `/Volumes/LABEL` remounted as `LABEL 1` / `NO NAME` missed `mount_glob` | Unplug and replug. `ideaforge --detect` shows labels vs `mount_glob`. Restart the daemon after updating IdeaForge — ingest now **ejects**, prunes leftover mount dirs, and binds a unique profile miss. |
| `--detect` says no recorder, volume is `NO NAME` | `[[devices]] mount_glob` set to a renamed label like `IDEAFORGE` | Broaden `mount_glob` (e.g. `"*"` for a single recorder) or rename the volume; unique Z28 fallback should still bind. |

### Recorder clock

Z28/Z29 devices store wall time in `recset.txt` (e.g. `TIME:14:24 2025/7/7`). Filenames use that clock. If the battery dies, the clock often resets to a factory default year (commonly ~2014), so new WAVs get `R2014-…` / `V2014-…` names even though you recorded today.

The daemon can fix `recset.txt` before ingest (`sync_device_clock = true`) so **future** recordings are named correctly. Existing on-device WAV names are unchanged. At ingest and note generation, IdeaForge skips implausible timestamps (more than ~13 months from now) and falls back to: recset (when plausible) → filename → archive date folder → mtime → system time. Session package folders still keep the original stem (including a wrong year) for dedup/identity.

Treat archive date folders and `*_summary.json` `recording_date` as ground truth, not the year embedded in the session stem.

```bash
ideaforge device clock              # compare device vs system time
ideaforge device clock --sync       # write system time when skew is large
ideaforge --device-clock            # alias
ideaforge --validate-config         # check config.toml before restarting daemon
```

## Speaker names

Transcripts use pyannote labels: `[SPEAKER_00]`, `[SPEAKER_01]`, etc.

The LLM (Grok or Claude) analyzes the conversation and infers who each speaker is — from self-introductions, direct address, and context. Results appear in meeting notes as:

```json
"speaker_identities": [
  {
    "speaker_id": "SPEAKER_00",
    "inferred_name": "Alex",
    "confidence": "high",
    "rationale": "Said 'I'm Alex' at the start"
  }
]
```

Inferred names are used in action items, decisions, and speaker contributions — not raw `SPEAKER_XX` labels.

Optional: override labels in the saved transcript with `[speakers.map]` in `config.toml` if you already know who is who.

## Pipeline stages

Run the full pipeline or individual stages:

```bash
# Full pipeline (default)
ideaforge --auto-source

# Re-run LLM only (~10 seconds)
ideaforge --source ~/IdeaForge/2026-06-27 --llm-only --force

# Diarize without re-transcribing (~25 min CPU; uses cached _turns.json on re-run)
ideaforge --source ~/IdeaForge/2026-06-27 --diarize-only --no-copy

# Transcribe only (fast mlx pass)
ideaforge --auto-source --transcribe-only
```

| Flag | Pipeline |
|------|----------|
| *(default)* | copy → transcribe → diarize* → llm |
| `--transcribe-only` | copy → transcribe |
| `--diarize-only` | diarize → llm |
| `--llm-only` | llm |
| `--no-llm` | skip summarization |
| `--no-copy` | process in-place on device/archive folder |
| `--force` | reprocess even if outputs exist |

\*Diarize runs when `diarize = true` in config or `--diarize` flag is set.

## CLI reference

```
ideaforge [--source PATH | --auto-source | --daemon] [options]

Source:
  --source PATH       Mounted recorder or folder
  --auto-source       Auto-detect USB recorder under /Volumes
  --daemon            Watch for recorder plug-in (foreground)
  --detect            List detected recorders and exit

Pipeline:
  --transcribe-only   Copy + transcribe only
  --diarize-only      Diarize existing transcript
  --llm-only          Re-summarize existing transcript
  --no-copy           Skip copying to archive
  --no-llm            Skip LLM summarization
  --force             Reprocess even if outputs exist

Transcription:
  --whisper-backend   auto | mlx | faster
  --whisper-model     tiny | base | small | medium | large-v3
  --diarize           Enable speaker diarization
  --min-speakers      pyannote hint (e.g. 2)
  --max-speakers      pyannote hint (e.g. 6)

LLM:
  --llm-backend       auto | ollama | grok | claude
  --grok-model        Default: grok-4.3
  --claude-model      Default: claude-sonnet-4-20250514
  --ollama-model      Default: llama3.1
  --mode              meeting | creative | auto
  --output-format     md | json | both

Daemon:
  --daemon-interval   Poll interval in seconds (default: 5)
  --daemon-settle     Seconds to wait after mount (default: 5)

Export:
  --export-only       Export from existing *_summary.json (requires --source)
  --export-reminders  Push action items to Apple Reminders (macOS)
  --export-obsidian   Append action items to Obsidian note
  --no-export         Skip action item export this run

Config:
  --archive           Archive root (default: ~/IdeaForge)
  --config            Path to config.toml
```

## Output structure

After processing `R2026-06-27-07-43-11.WAV`:

```
~/IdeaForge/2026-06-27/
├── R2026-06-27-07-43-11.WAV              # archived audio
├── R2026-06-27-07-43-11.txt              # transcript ([SPEAKER_XX] if diarized)
├── R2026-06-27-07-43-11_whisper.json     # transcription metadata
├── R2026-06-27-07-43-11_segments.json    # timestamped segments (for --diarize-only)
├── R2026-06-27-07-43-11_turns.json       # cached pyannote turns
├── R2026-06-27-07-43-11_diarized.json    # speaker-labeled segments
├── R2026-06-27-07-43-11_summary.md       # formatted meeting notes
├── R2026-06-27-07-43-11_merged.WAV       # temporary merge when session has multiple chunks
└── R2026-06-27-07-43-11_summary.json     # structured data
```

**Chunked recordings:** Recorders with a max clip length (e.g. 15 minutes) split long sessions into consecutive `R*.WAV` files. IdeaForge detects chunks whose end-to-start gap is within `chunk_gap_seconds` (default 30s), merges them for transcription/diarization/LLM, and writes one transcript + summary per session (stem = first chunk). Individual chunk files are still archived separately.

```toml
[processing]
merge_chunks = true
chunk_gap_seconds = 30
merge_min_chunk_seconds = 600   # avoid merging short clips into long sessions
```

### Meeting JSON (excerpt)

```json
{
  "title": "Q2 Planning Sync",
  "meeting_type": "planning",
  "executive_summary": "...",
  "speaker_identities": [
    {
      "speaker_id": "SPEAKER_00",
      "inferred_name": "Alex",
      "confidence": "high",
      "rationale": "Introduced themselves at the start"
    }
  ],
  "speakers": [
    {"speaker": "Alex (SPEAKER_00)", "summary": "...", "key_quotes": ["..."]}
  ],
  "action_items": [
    {
      "who": "Alex",
      "what": "Send deck",
      "when": "Friday",
      "priority": "high",
      "confidence": "explicit",
      "source_quote": "I'll send the deck Friday"
    }
  ],
  "decisions": [{"decision": "Delay launch", "rationale": "...", "made_by": "Alex"}],
  "follow_ups": [{"topic": "Capacity", "owner": "Alex", "by_when": "next week"}],
  "metadata": {"llm_backend": "grok", "llm_model": "grok-4.3"}
}
```

## LLM backends

### Grok (default)

```bash
export XAI_API_KEY="your-key"
ideaforge --auto-source                    # auto picks Grok
ideaforge --auto-source --llm-backend grok # explicit
```

### Claude (opt-in)

```bash
pip install anthropic                      # or: pip install -e ".[claude]"
export ANTHROPIC_API_KEY="your-key"
ideaforge --auto-source --llm-backend claude
```

```toml
# ~/.config/ideaforge/config.toml
[llm]
backend = "claude"
claude_model = "claude-sonnet-4-20250514"
```

### Ollama (fully local)

```bash
ollama pull llama3.1
ideaforge --auto-source --llm-backend ollama
```

Grok and Claude fall back to Ollama automatically if the API call fails.

## Export action items

Optionally push action items from meeting notes to **Apple Reminders** (macOS) and/or **Obsidian**. **Both are off by default** — enable only what you use.

```toml
# ~/.config/ideaforge/config.toml
[export]
reminders = false          # opt-in: Apple Reminders (macOS)
reminders_list = "IdeaForge"
obsidian = false           # opt-in: append to Obsidian note
obsidian_vault = "~/Documents/Obsidian/MyVault"
obsidian_note = "IdeaForge/Action Items.md"
```

Exports run automatically after LLM summarization when enabled. Duplicate items are skipped via a fingerprint log at `~/IdeaForge/.action_export_log.json`.

```bash
# Export from existing summaries without re-running the LLM
ideaforge --source ~/IdeaForge/2026-06-27 --export-only --export-reminders --export-obsidian

# One-off flags override config for a single run
ideaforge --source ~/IdeaForge/2026-06-27 --llm-only --export-reminders
ideaforge --auto-source --no-export          # disable export this run
```

**Reminders** — creates tasks in a named list with owner, deadline, priority, and source quote in the notes.

**Obsidian** — appends checkbox tasks with Dataview-friendly `priority::` / `source::` fields and wikilinks back to the recording summary.

## Transcription

**Apple Silicon** — mlx-whisper is auto-selected (~1 min per 40 min of audio with `small` model):

```bash
pip install mlx-whisper scipy
ideaforge --auto-source
```

**Other platforms** — falls back to faster-whisper on CPU.

Audio is loaded without ffmpeg (numpy/scipy WAV reader) for reliability.

## Speaker diarization

Diarization runs **after** transcription via pyannote — speaker labels are applied to the existing transcript, not a second transcription pass.

```bash
pip install pyannote.audio torch
export HF_TOKEN="hf_..."
```

Enable in config (`diarize = true`) or per-run (`--diarize`). Tune speaker count hints:

```bash
ideaforge --auto-source --min-speakers 2 --max-speakers 6
```

Cached `_turns.json` and `_segments.json` make re-runs fast — use `--diarize-only` to re-label without re-transcribing.

## Architecture

```
ideaforge/
├── cli.py          # CLI entry point
├── daemon.py       # USB watcher — plug-and-process
├── runner.py       # Pipeline orchestration (source → sessions)
├── session_worker.py  # Per-session copy / transcribe / summarize
├── session_pool.py    # Parallel session executor
├── state_db.py        # Versioned .processed_log.json schema
├── log_util.py        # Daemon log rotation
├── pipeline.py     # Stage resolution (--llm-only, etc.)
├── ingest.py       # Copy, dedup, device purge, derived-audio filter
├── chunks.py       # Detect and group consecutive recorder chunks
├── device.py       # Z28/Z29 detection
├── transcribe.py   # mlx-whisper / faster-whisper orchestration
├── diarize.py      # pyannote speaker labeling
├── gpu_lock.py     # Serialize transcribe/diarize across parallel sessions
├── status.py       # status.json for menu bar / progress UI
├── menubar_app.py  # macOS menu bar app (ideaforge-menubar)
├── speakers.py     # Speaker map formatting
├── audio_util.py   # ffmpeg-free audio loader + WAV merge
├── llm.py          # Grok / Claude / Ollama backends
├── export.py       # Apple Reminders + Obsidian action item export
├── prompts.py      # Meeting and song-idea prompts
├── creative_intent.py   # Keyword trigger detection
├── creative_platforms.py  # Suno/Udio formatters and sidecars
├── schema.py       # MeetingNotes, SpeakerIdentity, etc.
├── config.py       # TOML + .env loading
├── notify.py       # macOS completion notifications
├── branding.py     # Logo/icon asset paths
└── assets/         # logo.svg, icon.png, social-preview.png

scripts/
├── common.sh            # Venv setup + binary resolution
├── install-daemon.sh    # macOS LaunchAgent installer
├── run-daemon.sh        # Daemon wrapper (loads .env without overriding plist env)
├── stop-daemon.sh       # Stop daemon without uninstalling
├── uninstall-daemon.sh
├── install-menubar.sh   # Menu bar LaunchAgent
├── run-menubar.sh
├── stop-menubar.sh
└── uninstall-menubar.sh
```

## Privacy

- **Local by default** — audio and transcripts stay on your machine
- **Cloud LLMs are opt-in** — Grok (auto default) needs `XAI_API_KEY`; Claude needs `ANTHROPIC_API_KEY` and `backend = "claude"`
- **No telemetry** — no analytics, no cloud storage
- **Dedup log** — `~/IdeaForge/.processed_log.json` tracks file hashes and failed sessions for retry (see [Archive layout](#archive-layout))

## Grok session continuity

IdeaForge keeps a local, gitignored snapshot at `.last-grok-session.json` so you can resume long Grok/Cursor sessions.

```bash
./scripts/save-grok-session.sh
grok --resume <session_id>   # id from .last-grok-session.json
grok -c                      # continue most recent session in this repo
```

Project hooks in `.grok/hooks/` auto-save on session end. Trust the repo once with `/hooks-trust` (or `grok --trust`) so hooks run. Agents read `AGENTS.md` and `.grok/rules/session-continuity.md` at session start.

## Branding

Logo and icon assets live in `ideaforge/assets/`. For GitHub, set the repository social preview image to `ideaforge/assets/social-preview.png` (Settings → General → Social preview).

Install [terminal-notifier](https://github.com/julienXX/terminal-notifier) (`brew install terminal-notifier`) so daemon notifications show the IdeaForge icon.

## Roadmap

See [ROADMAP.md](ROADMAP.md) for tiered milestones (0.5.1 → 1.0), tech debt, and the multi-recorder/device strategy. [CHANGELOG.md](CHANGELOG.md) lists what shipped in each release. [PERFORMANCE.md](PERFORMANCE.md) documents indicative RTF baselines for planning batch runs.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).