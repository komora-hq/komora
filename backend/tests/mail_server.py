"""A small mail server that keeps every email. It can refuse some of them, or break off."""

from asyncio import StreamReader
from asyncio import StreamWriter
from email import message_from_bytes
from email.message import EmailMessage
from email.policy import default


class FakeMailServer:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.delivered: list[EmailMessage] = []
        self.heard: list[str] = []
        """Every command."""
        self.refuse = ""
        """An address that does not exist."""
        self.spam = ""
        """Emails that contain this are refused."""
        self.break_after: int | None = None
        """How many emails to take before the connection breaks."""

    async def serve(self, reader: StreamReader, writer: StreamWriter) -> None:
        def answer(line: str) -> None:
            writer.write(f"{line}\r\n".encode())

        answer("220 ready")
        while line := (await reader.readline()).decode().strip():
            self.heard.append(line)
            command = line.split()[0].upper()
            if command == "RCPT" and self.refuse and self.refuse in line:
                answer("550 nobody has this address")
            elif command == "DATA":
                if self.break_after == len(self.delivered):
                    break
                answer("354 go on")
                data = await reader.readuntil(b"\r\n.\r\n")
                email = message_from_bytes(data, policy=default)
                if self.spam and self.spam in email["Subject"]:
                    answer("554 this looks like spam")
                else:
                    self.delivered.append(email)
                    answer("250 kept")
            elif command == "QUIT":
                answer("221 bye")
                break
            else:
                answer("250 fine")
        writer.close()
