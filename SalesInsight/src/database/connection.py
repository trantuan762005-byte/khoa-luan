"""Database connection management for SQL Server (SQLAlchemy + PyODBC) — Phase 9.

Security rules:
    - Credentials are loaded ONLY from environment variables (or local `.env`).
    - Passwords are never hardcoded, logged, echoed in UI status, or leaked in errors.
    - Connection strings are built via SQLAlchemy URL.create() to prevent injection.
    - SQLAlchemy and pyodbc are lazily imported so Local Mode works without them.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from config import BASE_DIR


class DatabaseConnectionError(RuntimeError):
    """Sanitized database connection error (never contains credentials)."""


def load_env_file(env_path: Optional[Path] = None) -> Dict[str, str]:
    """Load key=value pairs from `.env` without overriding existing OS env vars."""
    path = Path(env_path or (BASE_DIR / ".env"))
    loaded: Dict[str, str] = {}
    if not path.exists():
        return loaded

    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=path, override=False)
        return loaded
    except ImportError:
        pass

    # Safe stdlib fallback parser when python-dotenv is not installed
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val
            loaded[key] = val
    return loaded


def _as_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _mask_secret(value: str) -> str:
    return "********" if value else "(chưa cấu hình)"


def _sanitize_error(exc: Exception, password: str) -> str:
    msg = str(exc)
    if password:
        msg = msg.replace(password, "********")
    return msg


@dataclass(frozen=True)
class SQLServerConfig:
    """Environment-driven SQL Server connection settings (no hardcoded secrets)."""

    host: str = ""
    port: str = "1433"
    database: str = ""
    username: str = ""
    password: str = ""
    driver: str = "ODBC Driver 17 for SQL Server"
    trusted_connection: bool = False
    encrypt: bool = True
    trust_server_certificate: bool = False
    timeout_sec: int = 10
    pool_size: int = 5
    max_overflow: int = 10

    @classmethod
    def from_env(cls, env_path: Optional[Path] = None) -> "SQLServerConfig":
        load_env_file(env_path)
        raw_timeout = os.getenv("SQLSERVER_TIMEOUT_SEC", "10").strip()
        raw_pool = os.getenv("SQLSERVER_POOL_SIZE", "5").strip()
        try:
            timeout_sec = max(1, min(120, int(raw_timeout)))
        except ValueError:
            timeout_sec = 10
        try:
            pool_size = max(1, min(30, int(raw_pool)))
        except ValueError:
            pool_size = 5
        return cls(
            host=os.getenv("SQLSERVER_HOST", "").strip(),
            port=os.getenv("SQLSERVER_PORT", "1433").strip() or "1433",
            database=os.getenv("SQLSERVER_DB", "").strip(),
            username=os.getenv("SQLSERVER_USER", "").strip(),
            password=os.getenv("SQLSERVER_PASSWORD", ""),
            driver=os.getenv("SQLSERVER_DRIVER", "ODBC Driver 17 for SQL Server").strip(),
            trusted_connection=_as_bool(os.getenv("SQLSERVER_TRUSTED_CONN"), default=False),
            encrypt=_as_bool(os.getenv("SQLSERVER_ENCRYPT"), default=True),
            trust_server_certificate=_as_bool(os.getenv("SQLSERVER_TRUST_CERT"), default=False),
            timeout_sec=timeout_sec,
            pool_size=pool_size,
        )

    @property
    def is_configured(self) -> bool:
        if not self.host or not self.database:
            return False
        if self.trusted_connection:
            return True
        return bool(self.username and self.password)

    def build_odbc_connect_str(self) -> str:
        """Build ODBC key=value string safely escaping special characters in values."""
        def _escape_odbc(v: str) -> str:
            if any(ch in v for ch in (";", "{", "}", "=")):
                return "{" + v.replace("}", "}}") + "}"
            return v

        server_part = f"{self.host},{self.port}" if self.port and "," not in self.host and "\\" not in self.host else self.host
        parts = [
            f"DRIVER={{{self.driver}}}",
            f"SERVER={_escape_odbc(server_part)}",
            f"DATABASE={_escape_odbc(self.database)}",
            f"Encrypt={'yes' if self.encrypt else 'no'}",
            f"TrustServerCertificate={'yes' if self.trust_server_certificate else 'no'}",
            f"Connection Timeout={self.timeout_sec}",
        ]
        if self.trusted_connection:
            parts.append("Trusted_Connection=yes")
        else:
            parts.append(f"UID={_escape_odbc(self.username)}")
            parts.append(f"PWD={_escape_odbc(self.password)}")
        return ";".join(parts)

    def safe_summary(self) -> Dict[str, Any]:
        """Return UI-safe diagnostic dictionary with zero plaintext credentials."""
        return {
            "configured": self.is_configured,
            "host": self.host or "(chưa cấu hình)",
            "port": self.port,
            "database": self.database or "(chưa cấu hình)",
            "auth_mode": "Windows Trusted" if self.trusted_connection else "SQL Authentication",
            "username": "(Windows Auth)" if self.trusted_connection else (self.username or "(chưa cấu hình)"),
            "password": "(Windows Auth)" if self.trusted_connection else _mask_secret(self.password),
            "driver": self.driver,
            "encrypt": self.encrypt,
            "trust_server_certificate": self.trust_server_certificate,
            "timeout_sec": self.timeout_sec,
        }


class DatabaseConnectionManager:
    """Manages SQLAlchemy Engine & Session lifecycle for SQL Server Mode."""

    def __init__(self, config: Optional[SQLServerConfig] = None) -> None:
        self.config = config or SQLServerConfig.from_env()
        self._engine: Optional[Any] = None
        self._session_factory: Optional[Any] = None
        self._connected: bool = False
        self._last_error: Optional[str] = None

    @property
    def is_connected(self) -> bool:
        return self._connected and self._engine is not None

    @property
    def engine(self) -> Any:
        if not self.is_connected:
            self.connect()
        return self._engine

    def connect(self) -> None:
        """Create pooled SQLAlchemy mssql+pyodbc engine and verify connectivity."""
        if not self.config.is_configured:
            self._connected = False
            self._last_error = (
                "Thiếu biến môi trường SQL Server (SQLSERVER_HOST, SQLSERVER_DB, "
                "SQLSERVER_USER/SQLSERVER_PASSWORD hoặc SQLSERVER_TRUSTED_CONN=true)."
            )
            raise DatabaseConnectionError(self._last_error)

        try:
            import sqlalchemy as sa
            from sqlalchemy.engine import URL
            from sqlalchemy.orm import sessionmaker
        except ImportError as exc:
            self._connected = False
            self._last_error = "Chưa cài đặt thư viện sqlalchemy. Chạy: pip install -r requirements.txt"
            raise DatabaseConnectionError(self._last_error) from exc

        try:
            import pyodbc  # noqa: F401
        except ImportError as exc:
            self._connected = False
            self._last_error = (
                "Chưa cài đặt thư viện pyodbc hoặc ODBC Driver trên hệ điều hành. "
                "Chạy: pip install pyodbc và cài Microsoft ODBC Driver 17/18 for SQL Server."
            )
            raise DatabaseConnectionError(self._last_error) from exc

        try:
            url = URL.create(
                "mssql+pyodbc",
                query={"odbc_connect": self.config.build_odbc_connect_str()},
            )
            engine = sa.create_engine(
                url,
                pool_pre_ping=True,
                pool_size=self.config.pool_size,
                max_overflow=self.config.max_overflow,
                pool_recycle=1800,
                future=True,
            )
            # Live lightweight ping
            with engine.connect() as conn:
                conn.execute(sa.text("SELECT 1"))
            self._engine = engine
            self._session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
            self._connected = True
            self._last_error = None
        except Exception as exc:
            self._connected = False
            if self._engine is not None:
                try:
                    self._engine.dispose()
                except Exception:
                    pass
                self._engine = None
            self._last_error = f"Không thể kết nối SQL Server: {_sanitize_error(exc, self.config.password)}"
            raise DatabaseConnectionError(self._last_error) from exc

    def disconnect(self) -> None:
        """Dispose connection pool cleanly and reset connection state."""
        if self._engine is not None:
            try:
                self._engine.dispose()
            except Exception:
                pass
        self._engine = None
        self._session_factory = None
        self._connected = False

    def check_status(self, live_ping: bool = False) -> Dict[str, Any]:
        """Return safe status metadata without exposing secrets."""
        info = self.config.safe_summary()
        if live_ping and self.config.is_configured:
            try:
                if not self.is_connected:
                    self.connect()
                else:
                    import sqlalchemy as sa

                    with self._engine.connect() as conn:
                        conn.execute(sa.text("SELECT 1"))
                info["connected"] = True
                info["status_note"] = "Kết nối SQL Server hoạt động bình thường."
                info["last_error"] = None
            except DatabaseConnectionError as exc:
                info["connected"] = False
                info["status_note"] = str(exc)
                info["last_error"] = str(exc)
        else:
            info["connected"] = self.is_connected
            if not self.config.is_configured:
                info["status_note"] = "Chưa cấu hình đầy đủ biến môi trường SQL Server (sử dụng Local Mode)."
            elif self.is_connected:
                info["status_note"] = "Đang kết nối SQL Server."
            else:
                info["status_note"] = "Đã cấu hình — chưa mở kết nối."
            info["last_error"] = self._last_error
        return info

    @contextmanager
    def session_scope(self) -> Iterator[Any]:
        """Provide transactional SQLAlchemy Session with automatic commit/rollback."""
        if not self.is_connected:
            self.connect()
        assert self._session_factory is not None
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
