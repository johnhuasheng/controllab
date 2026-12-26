"""面向用户的可读错误。"""


class ControlLabError(ValueError):
    """携带中文说明的业务错误，API 层统一转换为 422 响应。"""

    def __init__(self, message: str, position: int | None = None):
        super().__init__(message)
        self.message = message
        self.position = position
