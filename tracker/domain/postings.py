import datetime
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Posting:
    id: str
    title: str
    company: str
    location: str
    salary_min: float | None
    salary_max: float | None
    created: datetime.datetime | None
    url: str
    description: str = ""

    @property
    def pay(self):
        # Same free-text style as Application.pay, e.g. "$55,000–$65,000/yr".
        low, high = self.salary_min, self.salary_max
        if not (low or high):
            return ""
        if low and high and round(low) != round(high):
            return f"${low:,.0f}–${high:,.0f}/yr"
        return f"${(high or low):,.0f}/yr"


class JobSource:
    # The service only knows this interface. Each provider (see tracker/providers)
    # implements search() and sets a name that the pages show.
    name = "job source"

    def search(self, keywords, location, limit):
        raise NotImplementedError


COMPANY_ENDINGS = {"inc", "ltd", "limited", "corp", "corporation", "llc", "co"}


def same_job_key(posting):
    """What makes two postings the same job, whichever board they came from."""
    company = [word for word in _words(posting.company) if word not in COMPANY_ENDINGS]
    city = _words(posting.location.split(",")[0])  # "Toronto, ON" and "Toronto, Ontario" match
    return " ".join(_words(posting.title)), " ".join(company), " ".join(city)


def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())
