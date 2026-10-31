from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User
from .serializers import UserSerializer


class MeView(APIView):
    read_roles = "*"

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.select_related("subcontractor").order_by("username")
    serializer_class = UserSerializer
    read_roles = ("pm",)
    write_roles = ("pm",)
    filterset_fields = ("role", "subcontractor", "is_active")
    search_fields = ("username", "first_name", "last_name", "email")
