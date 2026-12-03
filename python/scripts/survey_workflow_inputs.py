"""Compatibility entry point for ``python -m canvastekk_workflow_sdk survey``."""

from canvastekk_workflow_sdk._workflow_input_survey import main
from canvastekk_workflow_sdk._workflow_input_survey import survey as survey

if __name__ == "__main__":
    raise SystemExit(main())
