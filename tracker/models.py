from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from .domain.ranking import RANKINGS
from .domain.stages import Stage, state_for
from .domain.undo import StageMemento, UndoHistory
from .scoping import OwnedQuerySet


class Via(models.TextChoices):
    # Which interface made a change; saved on every history row.
    WEB = "web", "Website"
    CLI = "cli", "Command line"
    IMPORT = "import", "CSV import"


class ResumeVersion(models.Model):
    owner_field = "user"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resume_versions")
    name = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["user", "name"], name="unique_resume_name_per_user")]

    def __str__(self):
        return self.name


class Application(models.Model):
    owner_field = "user"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applications")
    company = models.CharField(max_length=120)
    role = models.CharField(max_length=120)
    posting_url = models.URLField("link to posting", max_length=500, blank=True)
    location = models.CharField(max_length=120, blank=True)
    pay = models.CharField(max_length=60, blank=True, help_text='Free text, e.g. "$28/hr" or "$5,000/month".')
    date_applied = models.DateField(null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)
    stage = models.PositiveSmallIntegerField(choices=Stage, default=Stage.SAVED)
    notes = models.TextField(blank=True)
    resume_version = models.ForeignKey(
        ResumeVersion, on_delete=models.SET_NULL, null=True, blank=True, related_name="applications"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["user", "stage"]),
            models.Index(fields=["user", "deadline"]),
            models.Index(fields=["user", "updated_at"]),
        ]

    def __str__(self):
        return f"{self.role} at {self.company}"

    def save(self, *args, **kwargs):
        # Every stage change goes through here (form, drag and drop, menus, CSV, CLI),
        # so the history row can't be skipped. Both are saved in one transaction.
        is_new = self._state.adding
        previous = getattr(self, "_saved_stage", None)
        self.state.before_save(self)
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {*kwargs["update_fields"], "date_applied"}
        with transaction.atomic():
            super().save(*args, **kwargs)
            if is_new or self.stage != previous:
                StageChange.objects.create(
                    application=self,
                    from_stage=None if is_new else previous,
                    to_stage=self.stage,
                    via=getattr(self, "_change_via", Via.WEB),
                    is_undo=getattr(self, "_change_is_undo", False),
                )
        self._saved_stage = self.stage
        self._change_is_undo = False

    @classmethod
    def from_db(cls, *args, **kwargs):
        instance = super().from_db(*args, **kwargs)
        # Remember the loaded stage so save() can tell if it changed.
        instance._saved_stage = instance.__dict__.get("stage")
        return instance

    # State pattern: Application is the context, the stage rules live in its state object.

    @property
    def state(self):
        return state_for(self.stage)

    @property
    def allowed_moves(self):
        return [(stage.value, stage.label) for stage in self.state.next_stages]

    def move_to(self, stage, via=Via.WEB):
        # Use ApplicationService.move() instead; it also saves a memento for Undo.
        if self.stage == stage:
            return False
        self.state.move(self, Stage(stage))
        self._change_via = via
        self.save(update_fields=["stage", "updated_at"])
        return True

    # Memento pattern: Application is the originator.

    def create_memento(self):
        return StageMemento(self.stage, self.date_applied)

    def restore(self, memento, via=Via.WEB):
        # Going back to an earlier state isn't a move, so the stage rules don't apply.
        self.stage = memento._stage
        self.date_applied = memento._date_applied
        self._change_via = via
        self._change_is_undo = True
        self.save(update_fields=["stage", "date_applied", "updated_at"])

    @property
    def undo_history(self):
        return UndoHistory(self)


class StageChange(models.Model):
    owner_field = "application__user"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="history")
    from_stage = models.PositiveSmallIntegerField(choices=Stage, null=True, blank=True)
    to_stage = models.PositiveSmallIntegerField(choices=Stage)
    changed_at = models.DateTimeField(default=timezone.now)
    via = models.CharField(max_length=10, choices=Via, default=Via.WEB)
    is_undo = models.BooleanField(default=False)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        ordering = ["changed_at", "id"]
        indexes = [models.Index(fields=["application", "changed_at"])]

    def __str__(self):
        start = self.get_from_stage_display() or "Created"
        return f"{start} → {self.get_to_stage_display()}"


class ApplicationNote(models.Model):
    # One entry in an application's notes log: interview feedback, recruiter emails and so on.
    # Entries are only ever added, so the log doubles as a history of updates.
    owner_field = "application__user"

    class Kind(models.TextChoices):
        GENERAL = "general", "General"
        INTERVIEW = "interview", "Interview feedback"
        RECRUITER = "recruiter", "Recruiter"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="note_entries")
    kind = models.CharField(max_length=10, choices=Kind, default=Kind.GENERAL)
    text = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    via = models.CharField(max_length=10, choices=Via, default=Via.WEB)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["application", "-created_at"])]

    def __str__(self):
        return f"{self.get_kind_display()} note on {self.application}"


class SavedSearch(models.Model):
    # A job search the user wants to re-run later. Each check only shows postings that
    # aren't in `seen` yet, and seen ones are stored by "same job" key, not by provider id,
    # so a job that turns up on a second board later doesn't count as new.
    owner_field = "user"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_searches")
    keywords = models.CharField(max_length=200)
    location = models.CharField(max_length=120, blank=True)
    ranking = models.CharField(max_length=20, default="match")
    created_at = models.DateTimeField(default=timezone.now)
    last_checked = models.DateTimeField(null=True, blank=True)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "keywords", "location", "ranking"], name="one_search_each")
        ]

    def __str__(self):
        return f"{self.keywords} ({self.location or 'anywhere'})"

    @property
    def ranking_label(self):
        return RANKINGS[self.ranking].label


class SeenPosting(models.Model):
    search = models.ForeignKey(SavedSearch, on_delete=models.CASCADE, related_name="seen")
    key = models.CharField(max_length=500)
    first_seen = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["search", "key"], name="seen_once")]

    def __str__(self):
        return self.key


class StageSnapshot(models.Model):
    # Where UndoHistory (the Memento caretaker) keeps its mementos.
    owner_field = "application__user"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="snapshots")
    data = models.TextField()  # serialized StageMemento
    created_at = models.DateTimeField(default=timezone.now)

    objects = OwnedQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["application", "-created_at"])]

    def __str__(self):
        return f"Undo snapshot for {self.application}"


class JobPosting(models.Model):
    # Postings from recent searches, so "save" can find one by id. Public data, no owner.
    id = models.CharField(primary_key=True, max_length=60)
    title = models.CharField(max_length=300)
    company = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True)
    salary_min = models.FloatField(null=True, blank=True)
    salary_max = models.FloatField(null=True, blank=True)
    created = models.DateTimeField(null=True, blank=True)
    url = models.URLField(max_length=1000)
    description = models.TextField(blank=True)
    fetched_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} at {self.company}"
