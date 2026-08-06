"""Pydantic settings persistence."""

from app.core.config import AppSettings
from app.database.engine import Database
from app.database.models import SettingRecord


class SettingsRepository:
    KEY = "application"

    def __init__(self, database: Database) -> None:
        self.database = database

    def load(self) -> AppSettings:
        with self.database.session() as session:
            record = session.get(SettingRecord, self.KEY)
            return AppSettings.model_validate_json(record.value_json) if record else AppSettings()

    def save(self, settings: AppSettings) -> None:
        value = settings.model_dump_json()
        with self.database.session() as session:
            record = session.get(SettingRecord, self.KEY)
            if record:
                record.value_json = value
            else:
                session.add(SettingRecord(key=self.KEY, value_json=value))
