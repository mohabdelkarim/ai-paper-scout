# Publication and recovery

## Publisher identity

The original repository requires the Actions secret `PUSH_TOKEN`. Use a fine-grained token for the owner, restricted to this repository, with Contents read/write and account Email addresses read. Set an expiry reminder. Never put this token in a checkout, issue or log.

The workflow checks the GitHub CLI login, HTTPS remote, primary verified email, author and committer before committing. A missing credential fails generation. A rejected push leaves the remote unchanged. Inspect the error, update expired credentials and rerun from the current default branch. Avoid force pushes.

Forks need only their provider key and Pages enabled. The workflow retains an archive artifact, then calls the site workflow in the same run. No Git credential is needed for writing fork content. For a separate local collection, set SCOUT_ARCHIVE to an empty directory for generation and build. Restore a saved fork artifact into that directory when needed.

## Failure modes

- A complete same-day edition skips model calls. A missing README entry is repaired on retry. Interrupted report or health writes may require another provider call.
- Coverage starts no further than 28 days back. A partial fetch retains the earlier start for retry. If the cap or date boundary is reached, audit the dates in the health record and recover older material separately before claiming full coverage.
- Pages verifies the date on the homepage, report and RSS. If deployment failed after the owner push, rerun Site using the same commit. A manual rebuild or a retry suppresses automatic notifications to avoid duplicates. Check delivery separately.
- A scheduled check rejects a latest edition more than eight days old or dated in the future. Check the distillation run, deployment and provider status in that order.
- CI pins external actions to reviewed commits. When updating a release, resolve the upstream tag, review its changes, update the SHA and version comment together, then run actionlint. The scan blocks secret findings, missing dependency results and high or critical findings with available fixes.
