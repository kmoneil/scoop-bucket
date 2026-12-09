# kmoneil/scoop-bucket

A [Scoop](https://scoop.sh) bucket for the tools in this account.

```powershell
scoop bucket add kmoneil https://github.com/kmoneil/scoop-bucket
```

## `jr`

A Jira client whose output is a versioned contract, built for scripts and agents
first and humans second. [kmoneil/jr](https://github.com/kmoneil/jr).

```powershell
scoop bucket add kmoneil https://github.com/kmoneil/scoop-bucket
scoop install kmoneil/jr
jr version
```

On amd64 and arm64. It installs two things: the **full** profile's `jr.exe`, on
your `PATH` through Scoop's shims, and jr's agent skill, in
`~\.agents\skills\jr` and `~\.claude\skills\jr`. Nothing else comes with it,
not even 7-Zip: the release ships a zip, which Scoop extracts on its own.

The next step is `jr auth login`, which
[getting started](https://github.com/kmoneil/jr/blob/main/docs/getting-started.md)
walks through, token and all. Everything it writes lives under your profile:
contexts in `%USERPROFILE%\.config\jr`, the stored credential in
`%USERPROFILE%\.local\state\jr`, readable by your account alone.

**The skill** goes where agents look: `~\.agents\skills\jr`, the cross-agent
folder read by Codex, Cursor, Gemini CLI and most other loaders, and
`~\.claude\skills\jr`, where Claude Code reads it. The binary writes both with
`jr skill --dir`, so they always describe the binary you have. `scoop update jr`
rewrites both at the new version. jr refuses to write into a directory holding
a file the skill does not include, and the install fails with the refusal,
which names the file: usually a reference an older release carried, to delete.

**Tab completion.** jr prints a PowerShell completion script; this line in your
`$PROFILE` loads it in every session:

```powershell
jr completion powershell | Out-String | Invoke-Expression
```

**Updating and removing.** `scoop update jr` moves the binary and both skill
copies together. `scoop uninstall jr` removes the binary and leaves the skills,
your contexts and your credential where they are.

**The other profiles.** Every release also carries `jr-agent`, `jr-reader` and
`jr-ci` for Windows, the same tool with capabilities compiled out rather than
switched off, and those are fetched from
[the releases page](https://github.com/kmoneil/jr/releases) rather than through
this bucket. `jr-reader` is the one to hand an agent: it cannot change anything
in Jira, because it does not contain the code that could.

## `hunk`

A transactional multi-file text editor for coding agents: every edit must match
exactly as many times as it claims, or nothing is written.
[kmoneil/hunk](https://github.com/kmoneil/hunk).

```powershell
scoop install kmoneil/hunk
hunk --version
```

It installs hunk's agent skill as well, into `~\.claude\skills\hunk`, where
Claude Code finds it, and `scoop update hunk` keeps the skill at the binary's
version. `scoop uninstall hunk` leaves the skill where it is.

`--verify` and `--try` run their command with `sh`, which Windows does not
have. `scoop install git` provides one.

## `zigvet`

Things Zig compiles that are wrong: code the Zig compiler accepts in every
build mode that is almost certainly a bug, such as a pointer into stack memory
that outlives the function that made it.
[kmoneil/zigvet](https://github.com/kmoneil/zigvet).

```powershell
scoop install kmoneil/zigvet
zigvet --version
```

On amd64 and arm64. It installs one thing, `zigvet.exe`, on your `PATH`
through Scoop's shims. To run zigvet as a `zig build lint` step instead, a
project fetches it as a Zig package; its README has
[the step](https://github.com/kmoneil/zigvet#use-it-in-a-build).

## `chartshot`

Draws a chart described in JSON as a PNG or SVG file, or as a link that draws
it wherever it is opened, through [charts.littleguy.dev](https://charts.littleguy.dev).
[kmoneil/chartshot-cli](https://github.com/kmoneil/chartshot-cli).

```powershell
scoop install kmoneil/chartshot
chartshot examples bar > option.json
chartshot render option.json -o chart.png
```

On amd64 and arm64. It installs two things: `chartshot.exe`, on your `PATH`
through Scoop's shims, and chartshot's agent skill, in
`~\.agents\skills\chartshot` and `~\.claude\skills\chartshot`, written by the
binary at install as copies, since Windows gives no symlink without asking.
The skill has the agent run `chartshot skill` for the guide to the chartshot
it has, and `scoop update chartshot` rewrites both. Nothing else comes with
it, not even 7-Zip: the release ships a zip, which Scoop extracts on its own.

## `platen`

Makes a PDF from HTML and CSS, or from a Liquid template and the JSON data
that fills it, through [pdf.littleguy.dev](https://pdf.littleguy.dev).
[kmoneil/platen-cli](https://github.com/kmoneil/platen-cli).

```powershell
scoop install kmoneil/platen
platen examples invoice -d invoice
platen validate invoice
platen render invoice
```

On amd64 and arm64. It installs two things, as chartshot's does:
`platen.exe`, on your `PATH` through Scoop's shims, and platen's agent
skill, in `~\.agents\skills\platen` and `~\.claude\skills\platen`, written by
the binary at install as copies. The skill has the agent run `platen skill`
for the guide to the platen it has, and `scoop update platen` rewrites both.
No 7-Zip: the release ships a zip.

## `zigdep`

Finds uses of names Zig has deprecated or removed, and says what to write
instead, read from the standard library of the Zig you build with.
[kmoneil/zigdep](https://github.com/kmoneil/zigdep).

```powershell
scoop install kmoneil/zigdep
zigdep --version
zigdep build.zig src
```

On amd64 and arm64. It installs one thing, `zigdep.exe`, on your `PATH`
through Scoop's shims. It asks the `zig` on your `PATH` where its standard
library is, so there is nothing to configure;
[Which Zig](https://kmoneil.github.io/zigdep/zig-versions.html) says how to
name another, and what it does with none.

## How it stays current

Each hunk, jr, zigvet, chartshot, platen and zigdep release tells this repository that it exists, and
its `bump-*.yml` does the rest: it rewrites the manifest's version, URLs and
digests, reading each digest from the release's own manifest (`SHA256SUMS`
for hunk, zigvet and zigdep, `checksums.txt` for jr, chartshot and platen) and re-deriving it from the
download; verifies that every file carries build provenance from the
release's workflow, built from the tag; installs the result with Scoop on a
Windows runner; and only then moves `main`. `scoop.yml` installs each manifest
the same way on every change.

GitHub sometimes has no runner to give a job: it waits about 15 minutes,
then ends cancelled with no step run. `rerun.yml` re-runs the failed jobs of
a scoop or bump run whose every failure is that, up to four times, and leaves
any other failure alone.

hunk's, zigvet's, chartshot's, platen's and zigdep's bumps never move the manifest back: a tag older than the
version it already carries is refused before anything is downloaded, so a
release run again on an old tag cannot undo a newer one. Going back on
purpose is a hand edit.

The skill is downloaded as `skill.download` rather than under its own name, on
purpose: Scoop extracts a `.tar.gz` only after installing 7-Zip, and the
manifest extracts it with Windows' own `tar` instead.
