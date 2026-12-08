# Searches several job sources at the same time and merges the results.
# It only knows the JobSource interface, so any provider can be one of them.

import logging
from concurrent.futures import ThreadPoolExecutor

from ..domain.errors import JobSearchError
from ..domain.postings import JobSource, same_job_key

log = logging.getLogger(__name__)


class AggregateJobSource(JobSource):
    def __init__(self, sources):
        self.sources = sources
        self.name = " + ".join(source.name for source in sources)

    def search(self, keywords, location, limit):
        with ThreadPoolExecutor(max_workers=len(self.sources)) as pool:
            futures = [pool.submit(source.search, keywords, location, limit) for source in self.sources]
        found, problems = [], []
        for source, future in zip(self.sources, futures, strict=True):
            try:
                found.extend(future.result())
            except JobSearchError as problem:
                log.warning("%s search failed: %s", source.name, problem)
                problems.append(problem)
        if problems and len(problems) == len(self.sources):
            raise problems[0]  # one board being down is fine, all of them down is not
        return dedupe(found)


def dedupe(postings):
    # The same job often shows up on two boards, so keep the first one seen.
    seen, unique = set(), []
    for posting in postings:
        key = same_job_key(posting)
        if key not in seen:
            seen.add(key)
            unique.append(posting)
    return unique
