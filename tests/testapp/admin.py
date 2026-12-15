"""The admin, API and MCP sites of the tests."""

from admin_api_mcp import AdminApiSite
from admin_api_mcp.mcp import AdminMcpSite
from django.contrib import admin

from .models import Customer, Product


class CustomerAdmin(admin.ModelAdmin):
    """Searches name, email and tax id; the tax id is redacted and southern customers are out of scope."""

    search_fields = ["name", "email", "tax_id"]
    api_sensitive_fields = ("tax_id",)

    def get_queryset(self, request):
        """Customers of the north region only."""
        return super().get_queryset(request).filter(region="north")


class ProductAdmin(admin.ModelAdmin):
    """Searches name and sku, a code field."""

    search_fields = ["name", "sku"]
    search_index_code_fields = ("sku",)


site = admin.AdminSite(name="meili_admin")
site.register(Customer, CustomerAdmin)
site.register(Product, ProductAdmin)
api_site = AdminApiSite(site, name="meili_api")
mcp_site = AdminMcpSite(api_site, name="meili_mcp")
