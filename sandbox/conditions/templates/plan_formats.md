<!-- section: subtasks -->
- subtasks.json: an ordered JSON list of objects {"id": string, "title": string, "text": string, "requirements": [requirement number ...], "depends_on": [subtask id ...]}. `text` is exactly what will be sent to the developer. A subtask may depend only on subtasks that come before it.

<!-- section: graph -->
- graph.json: {"nodes": [{"id": node id, "kind": string, "interface": string}], "edges": [{"from": node id, "to": node id, "kind": string}], "subtask_nodes": {subtask id: [node id ...]}}. Nodes are modules, their public interfaces, dependencies, data flows and the points where cross-cutting rules act. Every subtask maps to at least one node.

<!-- section: contracts -->
- contracts/index.json: {boundary name: {"between": [subtask id, subtask id], "files": [path ...], "crosscutting": [rule id ...]}}. For every pair of subtasks where one depends on the other write contracts/<boundary>.md with the interface (signatures, types, error codes) and contracts/test_<boundary>.py with executable boundary tests. `files` lists their paths relative to /work/plan.

<!-- section: requirements -->
Requirement identifiers are the numbers of the `### Requirement N:` sections of the specification. Write each requirement as an integer in `requirements`; do not repeat a requirement in two subtasks.

<!-- section: check -->
Check the plan with `python /opt/bus/plan validate --plan /work/plan`
