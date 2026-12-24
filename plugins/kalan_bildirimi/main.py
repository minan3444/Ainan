from pathlib import Path

TARGET = Path(__file__).resolve().parents[2] / "logs" / "kalanlar.txt"


def register(registry):
    def note(event):
        if event.status != "passed":
            TARGET.parent.mkdir(exist_ok=True)
            with TARGET.open("a", encoding="utf-8") as file:
                file.write(f"{event.status}\t{event.test}\t{event.run_id}\n")

    registry.on_run_finished(note)
