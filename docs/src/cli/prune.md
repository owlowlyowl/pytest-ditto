::: mkdocs-click
    :module: ditto.cli._pytest
    :command: cmd_prune
    :prog_name: ditto prune
    :style: plain

## Examples

```bash
# Prune all stale snapshots
ditto prune

# List what would be pruned
ditto prune --check

# Also prune a remote target that no other branch or project writes to
ditto prune --shared
```

## Behaviour

- Runs pytest with `--ditto-prune`, then compares each target the run used with
  `ditto.lock`.
- Deletes each snapshot the lock doesn't record, under the test modules the
  suite owns. A snapshot created during the same run is never deleted; run
  `ditto lock` to record it. Snapshots this run created but the lock doesn't
  record, and keys the lock records but the backend lacks, are each reported
  against the target that holds them.
- The session report groups each deleted snapshot under the target it was
  deleted from, so a suite with several backends can tell them apart. A
  snapshot it couldn't delete is listed as not pruned.
- Needs a `ditto.lock`; without one it deletes nothing and fails.
- Fails the run if it can't finish: a target it can't read (with `--check`
  too), or a snapshot it couldn't delete. It still processes the other
  targets, then says how many snapshots it deleted from each target and which
  ones it couldn't, with the error.
- Deletes nothing from a target that other checkouts might share (a remote URI,
  or a `file://` path outside the project, after following symlinks) unless
  you pass `--shared`. Without
  it, the run fails and says how many snapshots it left there. Pass `--shared`
  only when no other branch or project writes to the target: their snapshots
  look like orphans. See
  [Sharing a target](../concepts/lock-file.md#sharing-a-target).
- `--check` lists the deletion candidates for this run, grouped by target
  under **would prune**. Orphans in a shared target are listed apart, under
  **shared**, because prune only deletes them with `--shared`; with
  `ditto prune --check --shared` they're listed under **would prune** too.

!!! note "Pruning with `-k` or `-m`"
    A filtered run doesn't delete the snapshots of the tests it deselects:
    `ditto.lock` records them, so they aren't orphans. The filter only narrows
    which targets prune examines, to those at least one selected test uses,
    and prune warns that it was partial. In each target it examines, it deletes
    every orphan, including those left by deselected tests.

!!! note "A deletion preview still runs tests"
    Prune can record missing snapshots during its test run, including with
    `--check`. If the preview warns that a snapshot was produced but is absent
    from the lock, stop before pruning. The next run can delete that snapshot
    even though the preview didn't list it for deletion. Review the snapshot,
    run `ditto lock` if the addition is intended, and repeat the preview.
    Use `ditto verify` to run tests without writing snapshots or the lock.

!!! note "Renaming or removing a test module"
    Once neither the lock nor the run references the old module in a target,
    prune and verify can both miss its leftover snapshots. Compare the previous
    lock and storage inventory with the remaining files before removing any
    confirmed obsolete snapshots.

!!! note
    Prune needs a single process. Under pytest-xdist distribution (`-n N`, or
    `--dist` with `--tx`) it stops with a usage error before running any tests
    and deletes nothing; if your `addopts` sets `-n`, run `ditto prune -n 0`.
    See [Running tests in parallel](../guides/ci.md#running-tests-in-parallel).
