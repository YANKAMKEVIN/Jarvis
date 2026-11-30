"""First-run onboarding dialog: one permission per page, then a recap."""

from __future__ import annotations

from jarvis.desktop.onboarding import (
    _STATUS_CHIP,
    PERMISSIONS,
    default_snapshot,
    mark_done,
    onboarding_steps,
    open_settings,
    request_permission,
    step_caption,
)

# Dark theme matching the app, so the dialog is never pale text on a white
# window (QDialog's default background).
_DIALOG_STYLE = """
#onboarding { background: #0c1826; }
#onboarding QLabel { color: #c4d6e8; background: transparent; }
#onboarding QLabel#ob_heading { color: #eef7ff; font-size: 16px; font-weight: 600; }
#onboarding QLabel#ob_intro { color: #91a9c1; font-size: 12px; }
#onboarding QLabel#ob_why { color: #c4d6e8; font-size: 13px; }
#onboarding QLabel#ob_step { color: #7794af; font-size: 10px; font-weight: 600; }
#onboarding QLabel#ob_note { color: #91a9c1; font-size: 12px; }
#onboarding QLabel#ob_recap { color: #c4d6e8; font-size: 12px; }
#onboarding QProgressBar { background: #192c3d; border: 1px solid #314b60; border-radius: 4px; min-height: 6px; max-height: 6px; }
#onboarding QProgressBar::chunk { background: #87d9ff; border-radius: 3px; }
#onboarding QFrame#ob_row { background: rgba(26, 43, 61, 130); border: 1px solid #243a4e; border-radius: 12px; }
#onboarding QPushButton { background: #1a2a3d; border: 1px solid #2b435c; border-radius: 9px; padding: 8px 13px; color: #dce8f6; }
#onboarding QPushButton:hover { background: #243d57; border-color: #517ca2; }
#onboarding QPushButton:pressed { background: #131f2e; }
#onboarding QPushButton:disabled { color: #647b90; background: #152030; }
#onboarding QPushButton#ob_later { background: transparent; border: 1px solid #304659; color: #a7c1d6; }
#onboarding QPushButton#primary { background: #82caff; color: #081421; border: 0; font-weight: 600; padding: 9px 20px; }
#onboarding QPushButton#primary:hover { background: #b8e4ff; }
#onboarding QPushButton#primary:pressed { background: #5fa9de; }
"""


def _chip(status) -> str:
    return _STATUS_CHIP.get(status, "#8fa6bd")


def _header_html(title: str, status_text: str, chip: str) -> str:
    return (
        f"<span style='font-size:20px;font-weight:600;color:#eef7ff'>{title}</span>"
        f"&nbsp;&nbsp;<span style='font-size:12px;color:{chip}'>{status_text}</span>"
    )


def make_onboarding_dialog(
    settings,
    snapshot: dict | None = None,
    request=request_permission,
    open_settings_fn=open_settings,
    parent=None,
):
    """Build the first-run onboarding walkthrough.

    settings: a QSettings-like object (marked done on finish). snapshot/request/
    open_settings_fn are injectable so tests drive the dialog without touching
    TCC. Returns a QDialog. Call .exec() (blocking) or .show().

    One permission per page, the microphone first; `dialog.rows` maps each
    permission key to its widgets, `dialog.go(index)` moves between pages and
    `dialog.finish_button` (on the last page) marks the onboarding done.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QDialog,
        QFrame,
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
        QStackedWidget,
        QVBoxLayout,
    )

    steps = onboarding_steps(snapshot if snapshot is not None else default_snapshot())

    dialog = QDialog(parent)
    dialog.setObjectName("onboarding")
    dialog.setWindowTitle("Jarvis — autorisations")
    dialog.setModal(True)
    dialog.setStyleSheet(_DIALOG_STYLE)
    dialog.setMinimumSize(500, 430)
    dialog.rows = {}
    dialog.steps = steps

    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(22, 20, 22, 18)
    outer.setSpacing(12)

    heading = QLabel("Bienvenue. Préparons Jarvis, une autorisation à la fois.")
    heading.setObjectName("ob_heading")
    heading.setWordWrap(True)
    outer.addWidget(heading)
    intro = QLabel(
        "Seul le micro compte pour commencer. Le reste peut attendre : rien n'est "
        "obligatoire, chaque action reste sur demande, et tout se règle à tout "
        "moment dans Réglages Système."
    )
    intro.setObjectName("ob_intro")
    intro.setWordWrap(True)
    outer.addWidget(intro)

    progress = QProgressBar()
    progress.setRange(0, len(steps))
    progress.setTextVisible(False)
    progress.setAccessibleName("Avancement de l'accueil")
    outer.addWidget(progress)
    step_label = QLabel()
    step_label.setObjectName("ob_step")
    outer.addWidget(step_label)

    pages = QStackedWidget()
    recap = {}

    for item in steps[:-1]:
        row = QFrame()
        row.setObjectName("ob_row")
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(18, 16, 18, 16)
        row_layout.setSpacing(10)

        header = QLabel(_header_html(item["title"], item["status_text"], _chip(item["status"])))
        header.setTextFormat(Qt.TextFormat.RichText)
        row_layout.addWidget(header)

        why = QLabel(item["why"])
        why.setObjectName("ob_why")
        why.setWordWrap(True)
        row_layout.addWidget(why)

        note = QLabel(item["note"])
        note.setObjectName("ob_note")
        note.setWordWrap(True)
        row_layout.addWidget(note)
        row_layout.addStretch()

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        request_button = None
        if item["status"] is not True:
            label = "Demander l'autorisation" if item["requestable"] else "Ouvrir les Réglages"
            request_button = QPushButton(label)

            def _make_request(
                key=item["key"], title=item["title"], header=header, requestable=item["requestable"]
            ):
                def handler():
                    if requestable:
                        request(key)
                        header.setText(
                            _header_html(title, "demande envoyée · vérifiez Réglages", "#e8b971")
                        )
                        recap[key].setText(f"{title} · demande envoyée")
                    else:
                        spec = {s.key: s for s in PERMISSIONS}[key]
                        open_settings_fn(spec.settings_url)

                return handler

            request_button.clicked.connect(_make_request())
            buttons.addWidget(request_button)

        settings_button = QPushButton("Réglages Système")

        def _make_open(url=item["settings_url"]):
            return lambda: open_settings_fn(url)

        settings_button.clicked.connect(_make_open())
        buttons.addWidget(settings_button)
        buttons.addStretch()
        row_layout.addLayout(buttons)

        pages.addWidget(row)
        dialog.rows[item["key"]] = {
            "title": header,
            "request": request_button,
            "settings": settings_button,
            "note": note,
        }

    # Last page: where each permission stands, and what to try first.
    done = QFrame()
    done.setObjectName("ob_row")
    done_layout = QVBoxLayout(done)
    done_layout.setContentsMargins(18, 16, 18, 16)
    done_layout.setSpacing(7)
    done_title = QLabel(_header_html("Tout est prêt", "", "#7fd1a6"))
    done_title.setTextFormat(Qt.TextFormat.RichText)
    done_layout.addWidget(done_title)
    for item in steps[:-1]:
        line = QLabel(f"{item['title']} · {item['status_text']}")
        line.setObjectName("ob_recap")
        done_layout.addWidget(line)
        recap[item["key"]] = line
    done_layout.addStretch()
    trial = QLabel(
        "Pour un premier essai : démarrez Jarvis, puis dites « Quelle heure est-il ? ». "
        "macOS demandera alors l'accès au micro."
    )
    trial.setObjectName("ob_why")
    trial.setWordWrap(True)
    done_layout.addWidget(trial)
    pages.addWidget(done)
    outer.addWidget(pages, 1)

    back = QPushButton("Précédent")
    later = QPushButton("Plus tard")
    later.setObjectName("ob_later")
    later.setToolTip("Passer cette autorisation : macOS la demandera au premier usage.")
    forward = QPushButton("Suivant")
    forward.setObjectName("primary")
    finish = QPushButton("Terminer")
    finish.setObjectName("primary")

    def go(index):
        index = max(0, min(index, len(steps) - 1))
        step = steps[index]
        last = index == len(steps) - 1
        pages.setCurrentIndex(index)
        progress.setValue(index + 1)
        step_label.setText(step_caption(index, steps).upper())
        back.setEnabled(index > 0)
        # "Plus tard" only where there is something to postpone.
        later.setVisible(not last and not step["essential"] and step.get("status") is not True)
        forward.setVisible(not last)
        finish.setVisible(last)
        (finish if last else forward).setDefault(True)

    def _finish():
        mark_done(settings)
        dialog.accept()

    back.clicked.connect(lambda: go(pages.currentIndex() - 1))
    later.clicked.connect(lambda: go(pages.currentIndex() + 1))
    forward.clicked.connect(lambda: go(pages.currentIndex() + 1))
    finish.clicked.connect(_finish)
    dialog.finish_button = finish
    dialog.back_button, dialog.later_button, dialog.next_button = back, later, forward
    dialog.pages, dialog.progress, dialog.step_label, dialog.go = pages, progress, step_label, go

    footer = QHBoxLayout()
    footer.addWidget(back)
    footer.addStretch()
    footer.addWidget(later)
    footer.addWidget(forward)
    footer.addWidget(finish)
    outer.addLayout(footer)
    go(0)
    return dialog
