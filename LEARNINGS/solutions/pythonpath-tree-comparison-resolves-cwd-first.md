# A PYTHONPATH "base vs PR" comparison can silently run the PR tree twice

**Source:** #357 upgrade-safety proof · **Date:** 2026-12-03 · **Confidence:** high

`python -c` and `python script.py` put the current directory (or the script's directory) first on `sys.path`, ahead of `PYTHONPATH`. A base-vs-PR check run from the PR checkout therefore imports the PR tree on both sides and reports "identical". Run with `-P` and prove which tree resolved with a marker the other tree lacks (here: the new module exists only on the PR).
