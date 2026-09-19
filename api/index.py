"""
Punto de entrada para Vercel.

Vercel ejecuta este archivo como funcion serverless y expone la aplicacion
Flask que encuentra en la variable 'app'. Todas las rutas llegan aqui por la
regla de vercel.json.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from geotop_saas import create_app  # noqa: E402

app = create_app()
