# Black-box history checks used on #326

Synthetic Claude transcripts, read through the `WrapperMachine` entry points (first page, paging, turn details, plan recovery). Not meant to be merged.

Run from a checkout of the tree under test, with its Python environment (3.12+ for `rw.py`):

```sh
cd repro-326
# one finding at a time
PYTHONPATH=<tree>:. python repro.py turn-rows|turn-text|turn-mcp-img|batch|plan|team|rewrite
# matrices (slow; s_split takes about 25 minutes)
PYTHONPATH=<tree>:. python h.py s_split out.json      # split assistant replies
PYTHONPATH=<tree>:. python h.py s_rest  out.json      # teammate rows, compaction, read limits
PYTHONPATH=<tree>:. python rw.py out.json rewrites    # byte-identical rewrites
PYTHONPATH=<tree>:. python rw.py out.json mutations
```

To compare with a release, point `<tree>` at `93da9e68` (v6.0.23) instead.
