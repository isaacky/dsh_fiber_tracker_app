import base64
import binascii
import uuid

from django.core.files.base import ContentFile
from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from config.mixins import parse_client_id

from .models import Attachment, AttachmentKind, TargetType

MAX_BYTES = 12 * 1024 * 1024
PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic"}


def target_queryset(user, target_type):
    """Records of this type the user may see — attachments follow the same access rules."""
    from network.scoping import filter_by_hub_scope

    if target_type == TargetType.DAILY_LOG:
        from fieldwork.models import DailyLog
        return filter_by_hub_scope(user, DailyLog.objects.all())
    if target_type == TargetType.INSPECTION:
        from quality.models import Inspection
        return filter_by_hub_scope(user, Inspection.objects.all())
    if target_type == TargetType.TICKET:
        from maintenance.scoping import tickets_for
        return tickets_for(user)
    if target_type == TargetType.EQUIPMENT:
        from fieldwork.models import Equipment
        return filter_by_hub_scope(user, Equipment.objects.all())
    if target_type == TargetType.VISIT:
        from maintenance.scoping import visits_for
        return visits_for(user)
    raise NotFound("Unknown target type.")


class AttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    image_base64 = serializers.CharField(write_only=True, required=False,
                                         help_text="Alternative to 'file' for the mobile app: base64 JPEG/PNG")
    uploaded_by_name = serializers.SerializerMethodField()
    item_text = serializers.CharField(source="checklist_item.text", read_only=True, default=None)

    class Meta:
        model = Attachment
        fields = ("id", "target_type", "target_id", "kind", "url", "file", "strokes", "signer_name", "signer_role",
                  "caption", "checklist_item", "item_text", "latitude", "longitude", "taken_at", "client_id",
                  "uploaded_by_name", "created_at", "image_base64")
        extra_kwargs = {"file": {"write_only": True, "required": False}, "client_id": {"validators": [], "required": False}}

    def get_url(self, obj):
        if not obj.file:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.file.url) if request else obj.file.url

    def get_uploaded_by_name(self, obj):
        return str(obj.uploaded_by) if obj.uploaded_by_id else None

    def validate(self, attrs):
        kind = attrs.get("kind", AttachmentKind.PHOTO)
        b64 = attrs.pop("image_base64", None)
        if b64 and kind == AttachmentKind.PHOTO:
            if "," in b64[:100]:
                b64 = b64.split(",", 1)[1]  # strip data:image/jpeg;base64,
            try:
                raw = base64.b64decode(b64, validate=True)
            except (binascii.Error, ValueError):
                raise serializers.ValidationError({"image_base64": "Not valid base64 image data."})
            if raw[:3] == b"\xff\xd8\xff":
                ext = "jpg"
            elif raw[:8] == b"\x89PNG\r\n\x1a\n":
                ext = "png"
            else:
                raise serializers.ValidationError({"image_base64": "Only JPEG or PNG photos are accepted."})
            attrs["file"] = ContentFile(raw, name=f"{uuid.uuid4().hex}.{ext}")
        if kind == AttachmentKind.PHOTO:
            f = attrs.get("file")
            if not f:
                raise serializers.ValidationError({"file": "Attach the photo."})
            if f.size > MAX_BYTES:
                raise serializers.ValidationError({"file": "Photo is larger than 12 MB."})
            ctype = getattr(f, "content_type", "") or ""
            if ctype and ctype not in PHOTO_TYPES:
                raise serializers.ValidationError({"file": f"Unsupported file type {ctype} — send a JPEG or PNG photo."})
        else:
            strokes = attrs.get("strokes")
            if not isinstance(strokes, list) or not strokes:
                raise serializers.ValidationError({"strokes": "The signature is empty."})
            attrs.pop("file", None)
        return attrs


class AttachmentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                        mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Photos and signatures. List with ?target_type=daily_log&target_id=12.

    Upload: multipart POST with target_type, target_id, file (+ caption, checklist_item, latitude,
    longitude, taken_at, client_id). Signature: JSON POST with kind=signature, strokes, signer_name.
    """

    queryset = Attachment.objects.select_related("uploaded_by", "checklist_item")
    serializer_class = AttachmentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    read_roles = "*"
    write_roles = "*"
    pagination_class = None

    def _check_target(self, target_type, target_id):
        if target_type not in TargetType.values:
            raise NotFound("Unknown target type.")
        if not target_queryset(self.request.user, target_type).filter(pk=target_id).exists():
            raise PermissionDenied("You do not have access to that record.")

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            t, i = self.request.query_params.get("target_type"), self.request.query_params.get("target_id")
            if not (t and i and str(i).isdigit()):
                return qs.none()
            self._check_target(t, int(i))
            return qs.filter(target_type=t, target_id=int(i))
        return qs

    def get_object(self):
        obj = super().get_object()
        self._check_target(obj.target_type, obj.target_id)
        return obj

    def create(self, request, *args, **kwargs):
        cid = parse_client_id(request.data.get("client_id"))
        if cid:
            existing = Attachment.objects.filter(client_id=cid).first()
            if existing:
                return Response(self.get_serializer(existing).data, status=200)
        t, i = request.data.get("target_type"), request.data.get("target_id")
        if not (t and i and str(i).isdigit()):
            return Response({"target_id": "target_type and target_id are required."}, status=400)
        self._check_target(t, int(i))
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)

    def perform_destroy(self, instance):
        if instance.uploaded_by_id != self.request.user.id and self.request.user.effective_role != "pm":
            raise PermissionDenied("Only the person who added it (or the PM) can remove it.")
        if instance.file:
            instance.file.delete(save=False)
        instance.delete()
