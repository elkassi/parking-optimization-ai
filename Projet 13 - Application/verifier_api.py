"""Démonstration HTTP reproductible sur une base temporaire, sans clé à copier."""

import os
from pathlib import Path
from secrets import token_urlsafe
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import uvicorn


def demonstrate(url: str, key: str):
    client = build_opener(ProxyHandler({}))

    def check(path: str, expected: int, label: str, credential: str = ""):
        headers = {"X-API-Key": credential} if credential else {}
        try:
            response = client.open(Request(url + path, headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            print(f"HTTP {response.status}  {path:<24}  {label}")
            if response.status != expected:
                raise RuntimeError(f"Réponse attendue pour {path} : HTTP {expected}")
            if expected == 429:
                print(f"Délai annoncé par le serveur : {response.headers['Retry-After']} s")

    check("/api/v1/sante", 200, "Serveur disponible")
    check("/api/v1/analyses", 401, "Clé absente")
    check("/studio-api/plans", 401, "Clé incorrecte", token_urlsafe())
    check("/api/v1/analyses", 200, "Clé acceptée", key)
    check("/analyses", 200, "Ancienne adresse compatible", key)
    check("/api/v1/studio/plans", 429, "Quota commun atteint", key)


def main():
    with TemporaryDirectory() as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        os.environ.update(
            PARKING_DB_PATH=str(Path(directory) / "demo.sqlite3"),
            P13_API_KEY=token_urlsafe(32),
            P13_RATE_LIMIT="4",
            P13_RATE_WINDOW_SECONDS="60",
            P13_MLFLOW_DISABLED="1",
        )
        server = uvicorn.Server(uvicorn.Config("studio_api:app", proxy_headers=False, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 60
            while not server.started:
                if not thread.is_alive() or monotonic() >= deadline:
                    raise RuntimeError("Le serveur temporaire n’a pas démarré.")
                sleep(0.05)
            demonstrate(f"http://127.0.0.1:{sock.getsockname()[1]}", os.environ["P13_API_KEY"])
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Contrôles réussis. La base de démonstration a été supprimée.")


if __name__ == "__main__":
    main()
