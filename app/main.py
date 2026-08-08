"""SDM process entry point."""

from __future__ import annotations

import argparse
import logging
import sys
from types import TracebackType

from app.core.logging_config import configure_logging
from app.core.paths import AppPaths
from app.database.engine import Database
from app.database.repositories.downloads import DownloadRepository
from app.database.repositories.settings import SettingsRepository
from app.services.download_service import DownloadService
from app.services.instance_service import InstanceServer, send_to_running
from app.services.settings_service import SettingsService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Surena Download Manager")
    parser.add_argument("--add-url", default="", help="Open the Add Download dialog with a URL")
    parser.add_argument(
        "--browser-download", action="store_true",
        help="Start a browser-confirmed URL immediately with the default settings",
    )
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    initial_message = (
        {"url": args.add_url, "auto_start": args.browser_download}
        if args.add_url else {"show": True}
    )
    if send_to_running(initial_message):
        return 0
    paths = AppPaths.discover()
    paths.create()
    configure_logging(paths, args.debug)
    logger = logging.getLogger(__name__)

    def unhandled(exc_type: type[BaseException], exc: BaseException, traceback: TracebackType | None) -> None:
        logger.critical("Unhandled application exception", exc_info=(exc_type, exc, traceback))

    sys.excepthook = unhandled
    database = Database(paths.database)
    database.initialize()
    settings = SettingsService(SettingsRepository(database))
    downloads = DownloadService(paths, settings.settings, DownloadRepository(database))
    instance = InstanceServer()
    instance.start()
    try:
        from app.ui.app import SDMApp

        application = SDMApp(downloads, settings, instance)
        if args.add_url:
            def open_initial_url() -> None:
                if args.browser_download:
                    application.start_external_download(args.add_url)
                else:
                    application.open_add(args.add_url)

            application.after(300, open_initial_url)
        logger.info("SDM started")
        application.mainloop()
        logger.info("SDM stopped")
    finally:
        database.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
