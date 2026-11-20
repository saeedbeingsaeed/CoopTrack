# A second local stand-in, pretending to be a campus job board. Two of its postings are
# the same jobs as ones in the sample provider (written a bit differently), so searching
# both together shows the duplicates being removed.

import datetime

from ..domain.postings import JobSource, Posting


class CampusBoardSource(JobSource):
    name = "campus board"

    def search(self, keywords, location, limit):
        now = datetime.datetime.now(datetime.UTC)
        rows = [
            ("c-1", "SOFTWARE DEVELOPER CO-OP - Winter 2027", "Northwind Software Inc.",
             "Hamilton, Ontario", 54000, 60000, 2,
             "Django and Python co-op placement. Apply through the co-op office."),
            ("c-2", "Data Engineering Intern", "Maple Ridge Bank", "Toronto, Ontario", 48000, 52000, 1,
             "SQL, Python and reporting. Four month term."),
            ("c-3", "Mobile App Developer Co-op", "Bayfront Studios", "Hamilton, ON", 50000, 56000, 4,
             "React Native app for a local transit start-up."),
            ("c-4", "Cybersecurity Analyst Co-op", "Steelworks Credit Union", "Hamilton, ON", 47000, 52000, 5,
             "Monitor alerts in Microsoft Sentinel and write short incident reports."),
            ("c-5", "Research Assistant (Software)", "McMaster University", "Hamilton, ON", 38000, 42000, 8,
             "Help build tools for a lab that studies human-computer interaction."),
        ]  # fmt: skip
        postings = [
            Posting(pid, title, company, place, low, high, now - datetime.timedelta(days=days),
                    f"https://campus.example.com/postings/{pid}", text)
            for pid, title, company, place, low, high, days, text in rows
        ]  # fmt: skip
        return postings[:limit]


def build():
    return CampusBoardSource()
