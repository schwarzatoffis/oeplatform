"""
Custom template tags and filters for nfdi_registry app.
"""
from django import template
from django.template.loader import render_to_string
from django.conf import settings
import os

register = template.Library()


@register.filter
def read_file_content(filename):
    """
    Read the content of a template file and return it as a string.

    The path is relative to the templates directory.

    Usage: {{ 'demo.shacl'|read_file_content }}
    """
    try:
        app_dir = os.path.dirname(os.path.dirname(__file__))
        templates_dir = os.path.join(app_dir, 'templates', 'nfdi_registry')
        file_path = os.path.join(templates_dir, filename)

        with open(file_path, 'r') as f:
            return f.read()
    except Exception as e:
        return f"Error loading file {filename}: {e}"