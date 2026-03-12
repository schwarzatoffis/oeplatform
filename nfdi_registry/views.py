import logging
from django.shortcuts import render

logger = logging.getLogger("nfdi-registry")

def nfdi_registry_view(request):
    """Render an empty placeholder page for the NFDI Registry temporary link."""
    return render(request, "nfdi_registry/nfdi-registry.html", {})

def nfdi_registry_shacl_view(request):
    """Render an empty placeholder page for the NFDI Registry temporary link."""
    return render(request, "nfdi_registry/nfdi-registry-shacl.html", {})
