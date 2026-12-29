"""Notifications sur les téléphones, par Firebase (FCM).

La clé de service est la même que pour App-visio et Jeux à 2 : son fichier JSON
encodé en base64 dans FIREBASE_CREDENTIALS_BASE64. Sans elle, rien n'est envoyé.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import time
from typing import Any

import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from .store import Store
from .words import say

LOG = logging.getLogger("push")

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
SEND = "https://fcm.googleapis.com/v1/projects/{}/messages:send"
TTL = 12 * 3600  # s : au-delà, la nouvelle n'intéresse plus un téléphone resté éteint
PAUSES = (0, 5, 30)  # s avant chaque essai


def load_account(encoded: str) -> dict[str, Any] | None:
    """La clé de service, ou rien si elle est absente ou illisible : le reste du serveur marche sans."""
    if not encoded.strip():
        return None
    try:
        # Les retours à la ligne ajoutés au copier-coller sont ignorés.
        account = json.loads(base64.b64decode("".join(encoded.split()), validate=True))
        if account["project_id"] and account["client_email"] and account["private_key"]:
            return account
    except (binascii.Error, ValueError, KeyError, TypeError):
        pass
    LOG.error("FIREBASE_CREDENTIALS_BASE64 illisible : colle le fichier JSON encodé en base64, sur une seule ligne")
    return None


class Push:
    def __init__(self, store: Store, encoded: str):
        self.store = store
        self._url = ""
        self._session: requests.Session | None = None
        if account := load_account(encoded):
            try:
                credentials = service_account.Credentials.from_service_account_info(account, scopes=[SCOPE])
            except (ValueError, GoogleAuthError):
                LOG.error("FIREBASE_CREDENTIALS_BASE64 : la clé de service est refusée")
                return
            self._url = SEND.format(account["project_id"])
            self._session = AuthorizedSession(credentials)

    @property
    def enabled(self) -> bool:
        return self._session is not None

    def send(self, title: str, text: str) -> None:
        """Prévient tous les téléphones, chacun dans sa langue. Un échec est noté, jamais propagé."""
        if not self.enabled:
            return
        for token in self.store.devices:
            self._send_one(token, say({"title": title, "text": text}, self.store.device_language(token)))

    def _send_one(self, token: str, data: dict[str, str]) -> None:
        # Message « data » en priorité haute : il réveille l'appli même en veille, et c'est elle qui l'affiche.
        message = {"token": token, "data": data, "android": {"priority": "HIGH", "ttl": f"{TTL}s"}}
        problem = ""
        for pause in PAUSES:
            time.sleep(pause)
            try:
                reply = self._session.post(self._url, json={"message": message}, timeout=15)  # type: ignore[union-attr]
            except (requests.RequestException, GoogleAuthError) as err:
                problem = type(err).__name__
                continue
            if reply.status_code == 200:
                return
            problem = f"HTTP {reply.status_code}"
            if reply.status_code == 404:
                # Appli désinstallée, ou jeton renouvelé par Google.
                self.store.forget_device(token)
                LOG.info("un téléphone n'existe plus pour Firebase, il est oublié")
                return
            if reply.status_code < 500 and reply.status_code != 429:
                break
        LOG.warning("notification non envoyée : %s", problem)
