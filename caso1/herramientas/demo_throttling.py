"""
Demostración de throttling (HTTP 429).

Uso:
    python herramientas/demo_throttling.py <url> <n_peticiones> [--token TOKEN] [--post JSON]

Envía N peticiones seguidas y muestra el código de estado de cada una; al
recibir el primer 429 imprime el cuerpo de la respuesta y la cabecera
Retry-After que devuelve DRF.
"""
import argparse
import json
import urllib.error
import urllib.request


def main():
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("n", type=int)
    p.add_argument("--token")
    p.add_argument("--post", help="Cuerpo JSON para enviar con POST")
    a = p.parse_args()

    codigos = []
    for i in range(1, a.n + 1):
        datos = a.post.encode() if a.post else None
        req = urllib.request.Request(a.url, data=datos, method="POST" if a.post else "GET")
        req.add_header("Accept", "application/json")
        if datos:
            req.add_header("Content-Type", "application/json")
        if a.token:
            req.add_header("Authorization", f"Token {a.token}")
        try:
            with urllib.request.urlopen(req) as r:
                codigos.append(r.status)
        except urllib.error.HTTPError as e:
            codigos.append(e.code)
            if e.code == 429:
                print(f"Petición {i:>3}: HTTP 429 Too Many Requests")
                print(f"  Retry-After: {e.headers.get('Retry-After')} segundos")
                print(f"  Cuerpo: {json.dumps(json.loads(e.read()), ensure_ascii=False)}")
                break
        if len(codigos) % 10 == 0 or i == 1:
            print(f"Petición {i:>3}: HTTP {codigos[-1]}")
    resumen = {c: codigos.count(c) for c in sorted(set(codigos))}
    print(f"Resumen de códigos: {resumen}")


if __name__ == "__main__":
    main()
