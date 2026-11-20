# A local stand-in for a job board: fixed postings, no network calls. It's the default
# provider, so the app, the demo and the tests work without any API keys.

import datetime

from ..domain.postings import JobSource, Posting


class SampleJobSource(JobSource):
    name = "local sample data"

    def search(self, keywords, location, limit):
        now = datetime.datetime.now(datetime.UTC)
        rows = [
            ("s-1", "Software Developer Co-op (Winter 2027)", "Northwind Software", "Hamilton, ON", 52000, 60000, 1,
             "Build Python and Django services with a small team. Co-op students welcome."),
            ("s-2", "Junior Backend Developer", "Lakeshore Analytics", "Toronto, ON", 65000, 75000, 3,
             "Python APIs, PostgreSQL and AWS. One year of experience preferred."),
            ("s-3", "Data Engineering Intern", "Maple Ridge Bank", "Toronto, ON", None, None, 0,
             "SQL, Python and dashboards. 4 or 8 month internship."),
            ("s-4", "QA Automation Student", "Harbourview Health", "Burlington, ON", 45000, 45000, 6,
             "Automated testing with Playwright and pytest for a patient-facing web app."),
            ("s-5", "Full-Stack Developer", "Escarpment Labs", "Remote (Canada)", 80000, 95000, 10,
             "Vue.js front end, Spring Boot back end. Mentorship for new developers."),
            ("s-6", "IT Support Co-op", "Niagara Region", "Thorold, ON", 40000, 46000, 14,
             "Help desk, Microsoft 365 and Sentinel alerts for a municipal IT team."),
        ]  # fmt: skip
        postings = [
            Posting(pid, title, company, place, low, high, now - datetime.timedelta(days=days),
                    f"https://example.com/jobs/{pid}", text)
            for pid, title, company, place, low, high, days, text in rows
        ]  # fmt: skip
        return postings[:limit]


def build():
    return SampleJobSource()
