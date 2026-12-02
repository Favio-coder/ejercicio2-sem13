# Semana 13 · Ejercicio 2 · APIs REST con Django REST Framework

| Carpeta | Contenido |
|---|---|
| [`caso1/`](caso1/README.md) | **Biblioteca Central UNCP**: libros, préstamos, usuarios, reservas; frontend con portadas reales |
| [`caso2/`](caso2/README.md) | **TecnoMarket Perú**: e-commerce con productos, carrito, órdenes, reseñas, JWT y webhooks; tienda web con imágenes reales |
| [`capturas/caso1/`](capturas/caso1/) | 55 capturas del procedimiento y de la aplicación en funcionamiento |
| [`capturas/caso2/`](capturas/caso2/) | 71 capturas del procedimiento y de la aplicación en funcionamiento |

Cada caso es un proyecto Django independiente con su propio `venv`, `requirements.txt`,
`populate_data.py`, tests, colección de Postman (`postman_collection.json`) y README.

```powershell
cd caso1   # o caso2
python -m venv venv; .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python populate_data.py
python manage.py runserver
```
