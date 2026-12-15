# AIOF Core

Experimental Python tools for multi-agent task workflows, context selection, handoff reports and observed metrics. No external Python dependencies. Python 3.11+ recommended.

Run `python -m unittest discover -s tests -v` from the repository root. Tests use synthetic temporary workspaces. The validator expects a separate workspace layout (see REQUIRED in scripts/validate.py); this public source repository is not itself an operational workspace. Library functions accept a workspace root; CLI defaults to the source repository root, so do not run write commands in a public checkout containing real data. Workspace integration is pending.

Owner confirmation is a manual convention, not authentication. No autonomous agent coordination or measured token savings are claimed. Public source preview; license decision pending.
