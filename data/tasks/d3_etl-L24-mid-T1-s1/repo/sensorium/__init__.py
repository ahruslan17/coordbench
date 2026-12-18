"""Declarative data pipeline engine. See spec.md."""


class Issue:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class Reject:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class StepReport:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class PlanStep:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class RunResult:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class PipelineError(Exception):
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class Pipeline:
    def __init__(self, definition, clock, state=None):
        raise NotImplementedError
