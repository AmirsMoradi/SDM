"""Settings use-case service."""

from app.core.config import AppSettings
from app.database.repositories.settings import SettingsRepository


class SettingsService:
    def __init__(self, repository: SettingsRepository) -> None:
        self.repository = repository
        self.settings = repository.load()

    def update(self, **changes: object) -> AppSettings:
        validated = AppSettings.model_validate({**self.settings.model_dump(), **changes})
        for key, value in validated.model_dump().items():
            setattr(self.settings, key, value)
        self.repository.save(self.settings)
        return self.settings
