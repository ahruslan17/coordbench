Granularity rule for this plan: create exactly one subtask per numbered requirement of the specification,
in an order in which every subtask can be implemented after the ones before it. The `requirements` field of each
subtask lists exactly that one requirement, and every requirement appears in exactly one subtask. Work that several
requirements need (data model, the public facade, shared helpers) goes into the text of the earliest subtask that
needs it. Write a contract for every pair of subtasks where one depends on the other, and list in it the
cross-cutting rules of the specification that cross that boundary.
