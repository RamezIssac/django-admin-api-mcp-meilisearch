from django.urls import path

from tests.testapp.admin import mcp_site

urlpatterns = [path("mcp/", mcp_site.urls)]
