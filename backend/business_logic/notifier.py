from abc import ABC, abstractmethod


class INotifier(ABC):
    @abstractmethod
    def notify(self, user_id: int, message: str) -> None:
        ...


class ConsoleNotifier(INotifier):
    def notify(self, user_id: int, message: str) -> None:
        print(f"[NOTIF user={user_id}] {message}")


class InMemoryNotifier(INotifier):
    def __init__(self):
        self.sent: list[tuple[int, str]] = []

    def notify(self, user_id: int, message: str) -> None:
        self.sent.append((user_id, message))