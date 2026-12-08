"""In-memory MidiIO for tests: outputs record what was sent per port, inputs replay queued messages."""

import mido


class FakeOutput:
    def __init__(self, sent: list, echo: list | None = None):
        self.sent = sent
        self.echo = echo
        self.closed = False

    def send(self, message: mido.Message) -> None:
        self.sent.append(message)
        if self.echo is not None:
            self.echo.append(message)

    def close(self) -> None:
        self.closed = True


class FakeInput:
    def __init__(self, queue: list):
        self.queue = queue
        self.closed = False

    def iter_pending(self):
        while self.queue:
            yield self.queue.pop(0)

    def close(self) -> None:
        self.closed = True


class FakeIO:
    """Ports by name. With loopback, whatever is sent to a port also arrives on the input of that name."""

    def __init__(self, ports: list[str], loopback: bool = False):
        self.ports = list(ports)
        self.loopback = loopback
        self.sent: dict[str, list[mido.Message]] = {name: [] for name in ports}
        self.incoming: dict[str, list[mido.Message]] = {name: [] for name in ports}

    def input_names(self) -> list[str]:
        return list(self.ports)

    def output_names(self) -> list[str]:
        return list(self.ports)

    def open_input(self, name: str) -> FakeInput:
        return FakeInput(self.incoming[name])

    def open_output(self, name: str) -> FakeOutput:
        return FakeOutput(self.sent[name], self.incoming[name] if self.loopback else None)

    def queue(self, name: str, *incoming: mido.Message) -> None:
        """Messages the next reads of input `name` will return, as if the device had sent them."""
        self.incoming[name].extend(incoming)
