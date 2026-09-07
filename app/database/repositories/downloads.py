"""Download aggregate persistence."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import delete, select

from app.core.enums import DownloadStatus, SegmentStatus
from app.database.engine import Database
from app.database.models import DownloadRecord, SegmentRecord
from app.models.download import Download
from app.models.segment import Segment


class DownloadRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def save(self, item: Download) -> None:
        with self.database.session() as session:
            record = session.get(DownloadRecord, item.id)
            values = self._values(item)
            if record is None:
                record = DownloadRecord(**values)
                session.add(record)
            else:
                for key, value in values.items():
                    setattr(record, key, value)
            session.execute(delete(SegmentRecord).where(SegmentRecord.download_id == item.id))
            session.flush()
            for segment in item.segments:
                session.add(SegmentRecord(
                    download_id=item.id, segment_index=segment.index,
                    start_byte=segment.start_byte, end_byte=segment.end_byte,
                    current_byte=segment.current_byte, temp_path=str(segment.temp_path),
                    status=segment.status.value, retry_count=segment.retry_count,
                ))

    def get(self, download_id: str) -> Download | None:
        with self.database.session() as session:
            record = session.scalar(select(DownloadRecord).where(DownloadRecord.id == download_id))
            return self._domain(record) if record else None

    def list_all(self) -> list[Download]:
        with self.database.session() as session:
            records = session.scalars(select(DownloadRecord).order_by(DownloadRecord.queue_position, DownloadRecord.created_at)).all()
            return [self._domain(record) for record in records]

    def delete(self, download_id: str) -> None:
        with self.database.session() as session:
            session.execute(delete(DownloadRecord).where(DownloadRecord.id == download_id))

    @staticmethod
    def _values(item: Download) -> dict[str, object]:
        return {
            "id": item.id, "url": item.url, "final_url": item.final_url,
            "filename": item.filename, "destination": str(item.destination),
            "temp_path": str(item.temp_path), "mime_type": item.mime_type,
            "total_size": item.total_size, "downloaded_size": item.downloaded_size,
            "status": item.status.value, "etag": item.etag,
            "last_modified": item.last_modified, "supports_ranges": item.supports_ranges,
            "connections": item.connections, "created_at": item.created_at,
            "started_at": item.started_at, "completed_at": item.completed_at,
            "scheduled_at": item.scheduled_at, "updated_at": item.updated_at,
            "error_message": item.error_message, "category": item.category,
            "queue_position": item.queue_position,
            "request_headers_json": json.dumps(item.request_headers, ensure_ascii=True),
        }

    @staticmethod
    def _domain(record: DownloadRecord) -> Download:
        segments = [Segment(
            index=s.segment_index, start_byte=s.start_byte, end_byte=s.end_byte,
            current_byte=s.current_byte, temp_path=Path(s.temp_path),
            status=SegmentStatus(s.status), retry_count=s.retry_count,
        ) for s in sorted(record.segments, key=lambda value: value.segment_index)]
        return Download(
            id=record.id, url=record.url, final_url=record.final_url,
            filename=record.filename, destination=Path(record.destination),
            temp_path=Path(record.temp_path), mime_type=record.mime_type,
            total_size=record.total_size, downloaded_size=record.downloaded_size,
            status=DownloadStatus(record.status), etag=record.etag,
            last_modified=record.last_modified, supports_ranges=record.supports_ranges,
            connections=record.connections, created_at=record.created_at,
            started_at=record.started_at, completed_at=record.completed_at,
            scheduled_at=record.scheduled_at, updated_at=record.updated_at,
            error_message=record.error_message, category=record.category,
            queue_position=record.queue_position,
            request_headers=DownloadRepository._headers(record.request_headers_json),
            segments=segments,
        )

    @staticmethod
    def _headers(raw: str | None) -> dict[str, str]:
        try:
            value = json.loads(raw or "{}")
        except (TypeError, json.JSONDecodeError):
            return {}
        if not isinstance(value, dict):
            return {}
        return {
            str(key): str(item)
            for key, item in value.items()
            if isinstance(key, str) and isinstance(item, str)
        }
