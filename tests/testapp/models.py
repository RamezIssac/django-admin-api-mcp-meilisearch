from django.db import models


class Customer(models.Model):
    name = models.CharField(max_length=100)
    email = models.CharField(max_length=100, blank=True)
    tax_id = models.CharField(max_length=20, blank=True)
    region = models.CharField(max_length=10, default="north")

    def __str__(self):
        return self.name


class Product(models.Model):
    sku = models.CharField(max_length=20, primary_key=True)
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name
