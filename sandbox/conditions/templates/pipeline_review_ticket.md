A developer has changed this repository to implement one part of the specification. The general sections of the
specification and the sections of this part are in the attached file plan/spec/{id}.md. The change is already
applied here; the attached file plan/review/{diff} shows it as a unified diff. Other parts of the specification are
implemented by other developers before or after this one, so judge only this part and the interfaces it shares with
the others.

The part:
{part}
{attachments}{previous}
Check the change against these sections of the specification: read the code, run the tests in tests/ and the attached contract tests,
and look for requirements of this part that are missing or wrong, broken interfaces and violated global rules.

End your answer with a JSON block in this form:
```json
{"verdict": "approve", "defects": []}
```
or, if you found problems,
```json
{"verdict": "changes", "defects": [{"requirement": 3, "file": "path/to/file.py", "problem": "what is wrong and what the specification requires"}]}
```
