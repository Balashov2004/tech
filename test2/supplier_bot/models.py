from dataclasses import dataclass


@dataclass
class SearchRequest:
    category: str
    region: str = ""
    limit: int = 5

    @property
    def label(self) -> str:
        if self.region:
            return f"{self.category} / {self.region}"
        return self.category
