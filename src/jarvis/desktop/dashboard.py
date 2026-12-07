"""The single "Tableau de bord" window: one tab per view of Jarvis.

- Jarvis: what the assistant itself did (missions, tools, wakes, alerts) and
  the latest Claude Code sessions;
- Tokens and Machine: the two dashboards of `charts.py`, embedded as they are;
- Alertes: the history of the insights raised, kept across restarts.

Like `charts.py`, the builders are pure view code fed with plain payloads; the
loaders read the stores on a background thread.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis.desktop.charts import (
    _BG,
    _MUTED,
    _PANEL,
    _TEXT,
    METRICS_REFRESH_MS,
    MetricsWindow,
    TextScaledWindow,
    UsageWindow,
)

DAY = 24 * 3600
WEEK = 7 * DAY

TABS = (
    ("jarvis", "Jarvis"),
    ("usage", "Tokens"),
    ("metrics", "Machine"),
    ("alerts", "Alertes"),
    ("journal", "Journal"),
)


class _JarvisLoader(QObject):
    done = Signal(list, list, dict, list)
    failed = Signal(str)

    def run(self) -> None:
        try:
            from jarvis.activity import default_store
            from jarvis.capabilities.usage import UsageCapability
            from jarvis.memory.store import MemoryStore

            now = time.time()
            journal = default_store()
            missions = [
                {"at": m.at, "goal": m.goal, "status": m.status, "step_count": m.step_count}
                for m in MemoryStore().recent_missions(50)
            ]
            tools = journal.top("tool", since=now - WEEK, limit=8)
            midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
            counts = {
                "tools_today": journal.count("tool", since=midnight),
                "tools_week": journal.count("tool", since=now - WEEK),
                "wakes_today": journal.count("wake", since=midnight),
                "wakes_week": journal.count("wake", since=now - WEEK),
                "alerts_week": journal.count("alert", since=now - WEEK),
            }
            from jarvis.schedule.agent import scheduler_agent_missing

            counts["scheduler_missing"] = int(scheduler_agent_missing())
            try:
                sessions = UsageCapability().recent_sessions(6).data.get("sessions", [])
            except Exception:
                sessions = []  # the Claude index is a bonus, never a blocker
        except Exception as error:  # pragma: no cover - defensive
            self.failed.emit(str(error))
            return
        self.done.emit(missions, tools, counts, sessions)


class _AlertsLoader(QObject):
    done = Signal(list)
    failed = Signal(str)

    def run(self) -> None:
        try:
            from jarvis.activity import default_store

            alerts = default_store().recent("alert", 100)
        except Exception as error:  # pragma: no cover - defensive
            self.failed.emit(str(error))
            return
        self.done.emit(alerts)


class _LoadedPage(TextScaledWindow):
    """A tab whose content is read off the UI thread, refreshed every 30 s
    while it is the visible tab."""

    loading_text = "Chargement…"
    error_text = "Lecture impossible."

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setStyleSheet(f"QMainWindow {{ background: {_BG}; }}")
        self._thread: QThread | None = None
        self._loader: QObject | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(METRICS_REFRESH_MS)
        self._timer.timeout.connect(lambda: self.reload(quiet=True))
        self.reload()

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def make_loader(self) -> QObject:
        raise NotImplementedError

    def reload(self, quiet: bool = False) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        if not quiet:
            self.setCentralWidget(self._message(self.loading_text))
        self._thread = QThread(self)
        self._loader = self.make_loader()
        self._loader.moveToThread(self._thread)
        self._thread.started.connect(self._loader.run)
        self._loader.done.connect(self._populate)
        self._loader.failed.connect(self._show_error)
        self._loader.done.connect(self._thread.quit)
        self._loader.failed.connect(self._thread.quit)
        self._thread.start()

    def _populate(self, *payload) -> None:
        raise NotImplementedError

    def _show_error(self, message: str) -> None:
        self.setCentralWidget(self._message(f"{self.error_text}\n{message}"))

    @staticmethod
    def _message(text: str) -> QLabel:
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet(f"color: {_MUTED}; font-size: 15px;")
        return label


def _journal_page():
    from jarvis.desktop.journal_page import JournalPage

    return JournalPage()


class JarvisPage(_LoadedPage):
    loading_text = "Lecture de l'activité de Jarvis…"
    error_text = "Activité de Jarvis indisponible."

    def make_loader(self) -> QObject:
        return _JarvisLoader()

    def _populate(self, missions: list, tools: list, counts: dict, sessions: list) -> None:
        now = time.time()
        self.setCentralWidget(
            make_jarvis_dashboard(missions, tools, counts, sessions, now=now, updated_at=now)
        )


class AlertsPage(_LoadedPage):
    loading_text = "Lecture des alertes…"
    error_text = "Historique des alertes indisponible."

    def make_loader(self) -> QObject:
        return _AlertsLoader()

    def _populate(self, alerts: list) -> None:
        self.setCentralWidget(make_alerts_dashboard(alerts))


class DashboardWindow(QMainWindow):
    """One window, four tabs. `show_tab(key)` opens it on a given view."""

    def __init__(self, parent: QWidget | None = None, tab: str = "jarvis"):
        super().__init__(parent)
        self.setWindowTitle("Jarvis · Tableau de bord")
        self.resize(940, 880)
        self.setStyleSheet(f"QMainWindow {{ background: {_BG}; }}")
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            f"QTabWidget::pane {{ border: none; background: {_BG}; top: 0; }}"
            f"QTabWidget::tab-bar {{ left: 10px; }}"
            f"QTabBar {{ background: {_BG}; }}"
            "QTabBar::tab { padding: 8px 18px; margin: 6px 2px 0 2px; border: none; "
            f"border-radius: 12px; color: {_MUTED}; background: transparent; font-size: 13px; }}"
            f"QTabBar::tab:selected {{ color: {_TEXT}; background: {_PANEL}; }}"
            f"QTabBar::tab:hover:!selected {{ color: {_TEXT}; }}"
        )
        self._pages: dict[str, QWidget] = {}
        self._factories = {
            "jarvis": JarvisPage,
            "usage": UsageWindow,
            "metrics": MetricsWindow,
            "alerts": AlertsPage,
            "journal": _journal_page,
        }
        for key, label in TABS:
            holder = QWidget()
            QVBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
            holder.setObjectName(f"tab_{key}")
            self.tabs.addTab(holder, label)
        self.tabs.currentChanged.connect(self._ensure_current)
        self.setCentralWidget(self.tabs)
        self.show_tab(tab)

    def show_tab(self, key: str) -> None:
        keys = [k for k, _ in TABS]
        index = keys.index(key) if key in keys else 0
        if self.tabs.currentIndex() == index:
            self._ensure_current(index)
        else:
            self.tabs.setCurrentIndex(index)

    def page(self, key: str) -> QWidget | None:
        return self._pages.get(key)

    def reload(self) -> None:
        """Re-read the visible tab (the others refresh when they are shown)."""
        key = TABS[self.tabs.currentIndex()][0]
        page = self._pages.get(key)
        if page is not None:
            page.reload()

    def _ensure_current(self, index: int) -> None:
        # Pages are built on first view: opening the window on "Jarvis" never
        # pays for a cold token index.
        key = TABS[index][0]
        if key in self._pages:
            return
        page = self._factories[key]()
        page.setWindowFlags(Qt.WindowType.Widget)
        self.tabs.widget(index).layout().addWidget(page)
        self._pages[key] = page


# Re-exported last: the split module imports names defined above.
from jarvis.desktop.dashboard_views import (  # noqa: E402
    _MISSION_STATUS as _MISSION_STATUS,
    _rows_panel as _rows_panel,
    _scrolling as _scrolling,
    ago as ago,
    duration as duration,
    make_alerts_dashboard as make_alerts_dashboard,
    make_jarvis_dashboard as make_jarvis_dashboard,
    pretty_tool as pretty_tool,
)
