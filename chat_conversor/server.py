from http.server import HTTPServer, SimpleHTTPRequestHandler
from functools import partial
import json
import os
import tensorflow as tf
import numpy as np

# Directorio del script, para que las rutas no dependan del working directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Subclase de Dense que ignora quantization_config al cargar modelos .h5
class PatchedDense(tf.keras.layers.Dense):
    def __init__(self, *args, **kwargs):
        kwargs.pop('quantization_config', None)
        super().__init__(*args, **kwargs)

model = tf.keras.models.load_model(
    os.path.join(BASE_DIR, 'modelo', 'conversor.h5'),
    custom_objects={'Dense': PatchedDense}
)
port = 3000

# Unidades aceptadas (se normalizan a C, F o K)
ALIAS = {
    "c": "C", "celsius": "C",
    "f": "F", "fahrenheit": "F", "farenheit": "F",
    "k": "K", "kelvin": "K",
}

def normalizar_unidad(valor):
    return ALIAS.get(str(valor).strip().lower())

def a_celsius(valor, unidad):
    """Lleva una temperatura en C, F o K a Celsius (inversa exacta)."""
    if unidad == "C":
        return valor
    if unidad == "F":
        return (valor - 32.0) * 5.0 / 9.0
    return valor - 273.15  # K

class miServidor(SimpleHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.path = "chat/index.html"
        return SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self):
        try:
            longitud = int(self.headers.get("Content-Length", 0))
            datos = json.loads(self.rfile.read(longitud).decode("utf-8"))
            # Compatibilidad con el formato viejo: {"celsius": 100}
            if "valor" not in datos and "celsius" in datos:
                valor, desde, hasta = float(datos["celsius"]), "C", "F"
            else:
                valor = float(datos["valor"])
                desde = normalizar_unidad(datos.get("desde", "C"))
                hasta = normalizar_unidad(datos.get("hasta", "F"))
            if desde is None or hasta is None:
                raise ValueError("unidad invalida")
        except (ValueError, KeyError, TypeError):
            return self._json(400, {
                "error": "Envia {'valor': <numero>, 'desde': 'C|F|K', 'hasta': 'C|F|K'}"
            })

        # El modelo fue entrenado con salidas [farenheit, kelvin] a partir de Celsius
        celsius_in = a_celsius(valor, desde)
        fahrenheit, kelvin = model.predict(np.array([celsius_in]), verbose=0)[0]

        escalas = {"C": celsius_in, "F": float(fahrenheit), "K": float(kelvin)}
        self._json(200, {
            "valor": valor,
            "desde": desde,
            "hasta": hasta,
            "resultado": round(escalas[hasta], 4),
            "celsius": round(escalas["C"], 4),
            "fahrenheit": round(escalas["F"], 4),
            "kelvin": round(escalas["K"], 4),
        })

print("Servidor ejecutandose en el puerto", port, flush=True)
server = HTTPServer(("localhost", port), partial(miServidor, directory=BASE_DIR))
server.serve_forever()