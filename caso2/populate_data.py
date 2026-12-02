"""
Script de población de datos de prueba (requisito de entrega).

Uso:
    python populate_data.py           # pobla si la base está vacía
    python populate_data.py --reset   # elimina y regenera los datos

Internamente ejecuta el comando de gestión `populate_data`.
"""
import os
import sys

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.core.management import call_command  # noqa: E402

if __name__ == "__main__":
    call_command("migrate", verbosity=0)
    call_command("populate_data", *sys.argv[1:])
