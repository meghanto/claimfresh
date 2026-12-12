# Impact Lab workspace

This is the Houston Claude Code Impact Lab starter for Montgomery County Food Bank. The team is choosing one problem. The current operations shortlist and the command for inspecting its sample exports are in [README.md](README.md#team-workspace).

Read the selected brief in [problems/](problems/) and its field definitions in [data/README.md](data/README.md) before changing the workflow. Use the official numbering in the [builder pack](https://claude.ai/artifact/Mf748SfWgM36TQgaUY8AxN#start).

- Use the organizers’ synthetic exports. Apply their data, privacy and staff-approval rules in [CLAUDE.md](CLAUDE.md). The answer keys are reserved for checking a finished build when the team asks.
- For problem 1, distinguish a label date from an estimated shelf life. Account for cases already committed to orders. Storage and a scheduled distribution identify a possible recipient. Staff confirm current capacity, food safety and placement.
- For problem 3, match orders and lines by `order_no`. A blank line outcome can mean processing is still ahead. Treat the illustrative call log as an example when discussing impact.
- The sample inspection uses Python’s standard library. Run `python3 scripts/inspect_operations.py` from the project root. The inputs, observed counts and assumptions should be reproducible.

For the handoff, use the organizers’ [team README template](TEAM-README-TEMPLATE.md), [judging rubric](JUDGING.md) and [submission instructions](SUBMITTING.md).
