from django.utils import timezone
from rest_framework import serializers
from . models import MechanicApplication, Mechanic


class MechanicApplicationSerializer(serializers.ModelSerializer):
    #used by the applicant to submit their application for review
    applicant_username = serializers.CharField(source="applicant.username", read_only=True)
    applicant_email = serializers.CharField(source="applicant.email", read_only=True)
    applicant_phone = serializers.CharField(source="applicant.phone_number", read_only=True)

    class Meta:
        model = MechanicApplication
        fields = [
            "id",
            "applicant",
            "applicant_username",
            "applicant_email",
            "applicant_phone",
            "status",
            "full_legal_name",
            "id_document",
            "years_experience",
            "certification_document",
            "specializations",
            "references",
            "insurance_document",
            "business_registration",
            "background_check_consent",
            "service_area",
            "has_own_tools",
            "reviewer_notes",
            "reviewed_by",
            "submitted_at",
            "reviewed_at"
        ]
        
        # Applicant-managed identity / competence fields stay writable.
        # All review-trail fields are server-managed — never written by the client.
        read_only_fields = [
            "applicant",
            "status",
            "reviewer_notes",
            "reviewed_by",
            "reviewed_at",
        ]
    
    def validate(self, attrs):
        #Hard gates for the application to be valid
        if not attrs.get("background_check_consent"):
            raise serializers.ValidationError("You must consent to a background check.")
        if not attrs.get("insurance_document"):
            raise serializers.ValidationError("You must provide proof of insurance.")
        
        return attrs
    
    def create(self, validated_data):
        # Set the submitted_at timestamp to the current time
        #client never submitted by user only logged in usr
        validated_data["applicant"] = self.context["request"].user
        return super().create(validated_data)
    

class MechanicApplicationReviewSerializer(serializers.ModelSerializer):
    """
    Used by staff only, to action an application in the review queue.
    `decision` is write-only input, not a model field — it's what drives
    which status the application actually ends up in.
    """
    
    decision = serializers.ChoiceField(choices=["approve", "reject", "needs_info"], write_only=True)
    
    class Meta:
        model = MechanicApplication
        fields = ['decision', 'reviewer_notes']
        
    def update(self, instance, validated_data):
        decision = validated_data.pop('decision')
        instance.reviewer_notes = validated_data.get("reviewer_notes", instance.reviewer_notes)
        instance.reviewed_by = self.context["request"].user
        instance.reviewed_at = timezone.now()

        if decision == 'approve':
            instance.status = MechanicApplication.Status.APPROVED
            instance.save()
            # Create a Mechanic profile for the applicant
            Mechanic.objects.get_or_create(
                user=instance.applicant,
                application=instance,
                defaults={"specializations": instance.specializations},
            )
        elif decision == 'reject':
            instance.status = MechanicApplication.Status.REJECTED
            instance.save()
        else:
            instance.status = MechanicApplication.Status.NEEDS_INFO
            instance.save()

        return instance


class MechanicResubmitSerializer(serializers.ModelSerializer):
    """
    Applicant-facing update serializer — only available when the application
    is in NEEDS_INFO state. Resets status back to SUBMITTED so the staff
    review queue picks it up again.
    """

    class Meta:
        model = MechanicApplication
        fields = [
            "full_legal_name",
            "id_document",
            "years_experience",
            "certification_document",
            "specializations",
            "references",
            "insurance_document",
            "business_registration",
            "background_check_consent",
            "service_area",
            "has_own_tools",
        ]

    def validate(self, attrs):
        if not attrs.get("background_check_consent", self.instance.background_check_consent):
            raise serializers.ValidationError("You must consent to a background check.")
        if not (attrs.get("insurance_document") or self.instance.insurance_document):
            raise serializers.ValidationError("You must provide proof of insurance.")
        return attrs

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        # Reset to submitted so it re-enters the review queue
        instance.status = MechanicApplication.Status.SUBMITTED
        instance.save()
        return instance


class MechanicAvailabilitySerializer(serializers.ModelSerializer):
    """Mechanic-facing: toggle own availability on/off."""

    class Meta:
        model = Mechanic
        fields = ["is_available"]


class MechanicSerializer(serializers.ModelSerializer):
    """Read-only — the operational profile, once approved."""

    class Meta:
        model = Mechanic
        fields = ["id", "specializations", "rating", "is_available", "created_at"]
        read_only_fields = fields


class MechanicRosterSerializer(serializers.ModelSerializer):
    """
    Staff-only roster view — gives admins everything they need to make a
    smart assignment: real name, username, specializations, rating, and
    whether the mechanic is currently marked as available.
    """
    full_name = serializers.CharField(
        source="application.full_legal_name", read_only=True
    )
    username = serializers.CharField(source="user.username", read_only=True)
    service_area = serializers.CharField(
        source="application.service_area", read_only=True
    )

    class Meta:
        model = Mechanic
        fields = [
            "id", "username", "full_name", "service_area",
            "specializations", "rating", "is_available", "created_at",
        ]
        read_only_fields = fields