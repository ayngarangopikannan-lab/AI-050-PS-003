from dataclasses import dataclass


VALID_BERTH_PREFERENCES = {
    "NO_PREFERENCE",
    "LOWER",
    "MIDDLE",
    "UPPER",
    "SIDE_LOWER",
    "SIDE_UPPER",
}


@dataclass
class Passenger:
    passenger_id: int
    name: str
    age: int
    gender: str
    berth_preference: str = "NO_PREFERENCE"

    @property
    def normalized_gender(self) -> str:
        g = (self.gender or "").strip().lower()
        if g in ("m", "male"):
            return "Male"
        if g in ("f", "female"):
            return "Female"
        return self.gender

    @property
    def is_infant(self) -> bool:
        return self.age < 5

    @property
    def is_child_under_12(self) -> bool:
        return self.age < 12

    @property
    def is_adult(self) -> bool:
        return self.age >= 18

    @property
    def is_senior_eligible(self) -> bool:
        g = self.normalized_gender
        return (g == "Male" and self.age >= 60) or (
            g == "Female" and self.age >= 58
        )

    @property
    def has_lower_berth_priority(self) -> bool:
        g = self.normalized_gender
        return (g == "Male" and self.age >= 60) or (
            g == "Female" and self.age >= 45
        )
