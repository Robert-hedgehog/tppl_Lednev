class InterpreterError(Exception):
    def __init__(self, category: str, message: str, line: int, col: int):
        super().__init__(message)
        self.category = category
        self.message = message
        self.line = line
        self.col = col

    def format(self, filename: str) -> str:
        return f"{filename}:{self.line}:{self.col}: {self.category}: {self.message}"