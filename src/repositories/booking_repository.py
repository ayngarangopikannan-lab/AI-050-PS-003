import json
from pathlib import Path


class BookingRepository:

    def __init__(self):
        self.file_path = Path("data/bookings.json")
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.file_path.exists():
            self.file_path.write_text("[]", encoding="utf-8")

    def save_all(self, bookings):
        with open(self.file_path, "w", encoding="utf-8") as file:
            json.dump(bookings, file, indent=4)

    def load_all(self):
        with open(self.file_path, "r", encoding="utf-8") as file:
            return json.load(file)