from rest_framework import serializers

from .models import Role, User


class UserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    subcontractor_name = serializers.CharField(source="subcontractor.name", read_only=True, default=None)
    full_name = serializers.SerializerMethodField()
    can_see_costs = serializers.BooleanField(read_only=True)
    effective_role = serializers.CharField(read_only=True)
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    class Meta:
        model = User
        fields = (
            "id", "username", "first_name", "last_name", "email", "phone", "role", "role_label",
            "effective_role", "subcontractor", "subcontractor_name", "full_name", "can_see_costs",
            "is_active", "password",
        )

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username

    def validate(self, attrs):
        role = attrs.get("role", getattr(self.instance, "role", None))
        sub = attrs.get("subcontractor", getattr(self.instance, "subcontractor", None))
        if role == Role.SUBCONTRACTOR and not sub:
            raise serializers.ValidationError({"subcontractor": "Subcontractor users must be linked to a subcontractor."})
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "A password is required for new users."})
        return attrs

    def create(self, validated):
        password = validated.pop("password")
        user = User(**validated)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated):
        password = validated.pop("password", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        return instance
