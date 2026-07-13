from django.db import models

TAG_COLORS = [
    "#f94144", "#f3722c", "#f8961e", "#f9c74f", "#90be6d",
    "#43aa8b", "#577590", "#9b5de5", "#f15bb5", "#00bbf9",
]


class Tag(models.Model):
    name = models.CharField(max_length=64, unique=True)
    color = models.CharField(max_length=7, default="#577590")

    @staticmethod
    def color_for(name):
        return TAG_COLORS[hash(name.lower()) % len(TAG_COLORS)]

    def __str__(self):
        return self.name


class Paper(models.Model):
    title = models.CharField(max_length=300, blank=True)
    file = models.FileField(upload_to="papers/")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=32, default="queued")
    raw_text = models.TextField(blank=True)
    summary = models.TextField(blank=True)
    tags = models.ManyToManyField(Tag, blank=True)

    @property
    def refs_total(self):
        return self.references.count()

    @property
    def refs_verified(self):
        return self.references.filter(verified=True).count()

    @property
    def all_refs_verified(self):
        total = self.refs_total
        return total > 0 and self.refs_verified == total

    def __str__(self):
        return self.title or self.file.name


class Reference(models.Model):
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="references")
    raw_text = models.TextField()
    matched_title = models.CharField(max_length=400, blank=True)
    source = models.CharField(max_length=32, blank=True)  # crossref, googlescholar
    score = models.FloatField(default=0.0)
    verified = models.BooleanField(default=False)


class MemoryEntry(models.Model):
    paper = models.OneToOneField(Paper, on_delete=models.CASCADE, related_name="memory")
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class ChatMessage(models.Model):
    session_key = models.CharField(max_length=64, db_index=True)
    role = models.CharField(max_length=16)  # user or assistant
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class MetricRecord(models.Model):
    operation = models.CharField(max_length=64, db_index=True)
    duration_ms = models.FloatField()
    cpu_percent = models.FloatField(default=0.0)
    mem_mb = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
