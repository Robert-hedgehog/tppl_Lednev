class GlowError(Exception):
    def __init__(
        self,
        category: str,
        message: str,
        line: int | None = None,
        col: int | None = None,
        messages: list[str] | None = None,
    ):
        super().__init__(message)
        self.category = category
        self.message = message
        self.line = line
        self.col = col
        self.messages = messages or []

    def format(self, filename: str) -> str:
        if self.messages:
            return "\n".join(self.messages)
        if self.line is not None and self.col is not None:
            return f"{filename}:{self.line}:{self.col}: {self.category}: {self.message}"
        return f"{filename}: {self.category}: {self.message}"