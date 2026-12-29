"""Erreur unique de l'application : un message lisible et un statut HTTP."""


class AppError(Exception):
    extra: dict[str, object] = {}  # informations en plus du message, pour l'appli

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message  # str(err) perdrait de quoi le traduire
        self.status = status
