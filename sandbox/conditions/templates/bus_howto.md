<!-- section: common -->
send a task with `cb send --body <text>` and optionally `--acceptance <item>`, `--scope <path>` and `--attach plan/<path>`; it prints the message id and thread.
`cb wait <id>` blocks until the developer's reply; `cb show <id>` prints the reply, `cb patch <id>` prints its diff, `cb apply <id>` applies the diff and commits it, `cb read <id>` marks the reply as read, `cb inbox` lists unread replies.
Send review feedback with `cb reply <message id> --kind verdict --body <text>` (use `--kind question` only for a question).

<!-- section: fragment -->
A graph fragment for a subtask is `plan/graph/<subtask id>.json`; `/opt/bus/plan fragment <subtask id> --plan /work/plan` writes it.

<!-- section: contracts -->
`/opt/bus/plan contracts <subtask id> --plan /work/plan` prints the contract files of that subtask's boundaries.
