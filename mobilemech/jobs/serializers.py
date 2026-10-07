from rest_framework import serializers
from .models import Job, JobReview, JobFinding
from mechanics.models import Mechanic


class MechanicSummarySerializer(serializers.ModelSerializer):
    """
    Lightweight read-only snapshot of a mechanic for embedding in job responses
    and in the admin assignment roster.  We pull full_legal_name from the
    linked application so the customer sees a real name, not a username.
    """
    full_name = serializers.CharField(
        source="application.full_legal_name", read_only=True
    )
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Mechanic
        fields = [
            "id", "username", "full_name",
            "specializations", "rating", "is_available",
        ]


class JobReviewSerializer(serializers.ModelSerializer):
    customer_username = serializers.CharField(source="customer.username", read_only=True)

    class Meta:
        model = JobReview
        fields = [
            "id", "job", "customer", "customer_username",
            "mechanic", "rating", "comment", "created_at"
        ]
        read_only_fields = [
            "id", "job", "customer", "customer_username",
            "mechanic", "created_at"
        ]

    def validate(self, attrs):
        request = self.context["request"]
        job = self.context["job"]
        if job.customer != request.user:
            raise serializers.ValidationError("Only the customer who booked this job can review it.")
        if job.status != Job.Status.COMPLETED:
            raise serializers.ValidationError("You can only review a job after it has been marked completed.")
        if not job.mechanic:
            raise serializers.ValidationError("Cannot review a job without an assigned mechanic.")
        if hasattr(job, "review"):
            raise serializers.ValidationError("This job has already been reviewed.")
        return attrs

    def create(self, validated_data):
        job = self.context["job"]
        validated_data["job"] = job
        validated_data["customer"] = self.context["request"].user
        validated_data["mechanic"] = job.mechanic
        return super().create(validated_data)


class JobFindingSerializer(serializers.ModelSerializer):
    reported_by_name = serializers.CharField(
        source="reported_by.application.full_legal_name", read_only=True
    )
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = JobFinding
        fields = [
            "id", "job", "reported_by", "reported_by_name",
            "title", "severity", "description",
            "estimated_cost", "photo", "photo_url",
            "customer_status", "created_at", "updated_at"
        ]
        read_only_fields = [
            "id", "job", "reported_by", "reported_by_name",
            "customer_status", "created_at", "updated_at"
        ]

    def get_photo_url(self, obj):
        if not obj.photo:
            return None
        request = self.context.get("request")
        if request:
            return request.build_absolute_uri(obj.photo.url)
        return obj.photo.url


class JobFindingDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=["approved", "declined"],
        help_text="Customer decision on additional finding: 'approved' or 'declined'",
    )


class JobSerializer(serializers.ModelSerializer):
    """
    One serializer for both creating a job request and reading one back.
    `vehicle`/`issue_description`/`latitude`/`longitude` are writable (what
    the customer submits); everything else is system-managed.

    On reads, `mechanic` is expanded to a nested MechanicSummarySerializer,
    `review` is populated if reviewed, and `findings` lists any issues flagged.
    """
    mechanic = MechanicSummarySerializer(read_only=True)
    review = JobReviewSerializer(read_only=True)
    findings = JobFindingSerializer(many=True, read_only=True)

    class Meta:
        model = Job
        fields = [
            'id', 'customer', 'mechanic', 'vehicle', 'issue_description',
            'latitude', 'longitude',
            # Service booking fields
            'job_type', 'service_type', 'spares_handling',
            # On-site Diagnosis & Quotation
            'diagnosis_notes', 'spares_needed',
            'callout_fee', 'labor_fee', 'spares_total', 'total_amount',
            # Payment & Invoicing
            'payment_method', 'payment_reference', 'invoice_number',
            # Legacy / Completion notes
            'mechanic_notes', 'spares_bought',
            # Lifecycle timestamps
            'status', 'requested_at', 'updated_at',
            'accepted_at', 'en_route_at', 'arrived_at', 'diagnosed_at',
            'quoted_at', 'paid_at', 'started_at', 'completed_at', 'cancelled_at',
            'review', 'findings'
        ]
        read_only_fields = [
            "id", "customer", "mechanic", "status",
            "requested_at", "updated_at", "accepted_at", "en_route_at",
            "arrived_at", "diagnosed_at", "quoted_at", "paid_at",
            "started_at", "completed_at", "cancelled_at",
            "review", "findings", "mechanic_notes", "spares_bought",
            "callout_fee", "labor_fee", "spares_total", "total_amount",
            "invoice_number"
        ]

    def validate_vehicle(self, value):
        # make sure a customer will only request service for their own vehicle
        request = self.context["request"]
        if value.owner != request.user:
            raise serializers.ValidationError(
                "You can only request service or Repair for your own vehicle"
            )
        return value

    def validate(self, attrs):
        job_type = attrs.get("job_type", "repair")
        # Coordinates are required for roadside/repair jobs so the mechanic
        # can navigate to the customer. Scheduled service jobs are booked
        # by the customer and dispatched manually, so location is optional.
        if job_type == "repair":
            if not attrs.get("latitude") or not attrs.get("longitude"):
                raise serializers.ValidationError(
                    {"latitude": "Location is required for breakdown/repair requests."}
                )
        return attrs

    def create(self, validated_data):
        # customer is never supplied by client — always the logged-in user
        validated_data["customer"] = self.context["request"].user
        return super().create(validated_data)


class AssignJobSerializer(serializers.Serializer):
    """
    Staff-only. Accepts a mechanic UUID and assigns that mechanic to the job.
    """
    mechanic = serializers.PrimaryKeyRelatedField(
        queryset=Mechanic.objects.all(),
        help_text="UUID of an approved Mechanic to assign to this job.",
    )


class AdvanceJobStatusSerializer(serializers.Serializer):
    """
    Staff-only. Validates the target status for the advance-status endpoint.
    """
    ALLOWED_STATUSES = [
        "en_route",
        "diagnosing",
        "quoted",
        "paid",
        "in_progress",
        "completed",
        "cancelled",
    ]

    status = serializers.ChoiceField(
        choices=ALLOWED_STATUSES,
        help_text="The target status to transition this job to.",
    )


class SparePurchaseSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    quantity = serializers.IntegerField(min_value=1)
    unit_cost = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)


class MechanicSubmitDiagnosisSerializer(serializers.Serializer):
    diagnosis_notes = serializers.CharField(min_length=5, help_text="Detailed diagnosis notes from on-site inspection.")
    spares_needed = serializers.ListField(
        child=serializers.DictField(), required=False, default=list, help_text="List of parts needed: name, quantity, unit_cost"
    )


class AdminSendQuoteSerializer(serializers.Serializer):
    callout_fee = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=0)
    labor_fee = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=0)
    spares_needed = serializers.ListField(
        child=serializers.DictField(), required=False, default=list
    )


class CustomerPayJobSerializer(serializers.Serializer):
    payment_method = serializers.ChoiceField(
        choices=["ecocash", "cash", "innbucks", "transfer"], default="ecocash"
    )
    payment_reference = serializers.CharField(max_length=100, required=False, allow_blank=True)


class MechanicJobUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["en_route", "diagnosing", "in_progress", "completed"])
    mechanic_notes = serializers.CharField(required=False, allow_blank=True)
    spares_bought = SparePurchaseSerializer(many=True, required=False, allow_empty=True)

    def validate(self, attrs):
        if attrs["status"] == "completed":
            if not attrs.get("mechanic_notes", "").strip():
                raise serializers.ValidationError({"mechanic_notes": "Add completion notes."})
        return attrs