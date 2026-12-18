"""Mini-language interpreter package. See spec.md."""


class Diagnostic:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class RunResult:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError


class Interpreter:
    def __init__(self, files=None):
        raise NotImplementedError
