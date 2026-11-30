"""Keyboard-first command palette, daily cockpit, trigger editor and setup guide."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


def note(value):
    label = QLabel(value)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def push(title, callback):
    button = QPushButton(title)
    button.setAccessibleName(title)
    button.clicked.connect(callback)
    return button


class CommandPalette(QDialog):
    def __init__(self, experience, parent=None):
        super().__init__(parent)
        self.experience = experience
        self.actions = experience.commands()
        self.setWindowTitle("Commandes Jarvis · ⌘K")
        self.resize(580, 480)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher une commande…")
        self.search.setAccessibleName("Rechercher une commande")
        self.list = QListWidget()
        self.list.setAccessibleName("Commandes disponibles")
        layout.addWidget(self.search)
        layout.addWidget(self.list)
        self.hint = note(
            "Entrée pour lancer · Échap pour fermer · aucune action avant votre choix."
        )
        layout.addWidget(self.hint)
        layout.addWidget(push("Exécuter la sélection", self.execute))
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.execute)
        self.list.itemActivated.connect(self.execute)
        self.filter("")
        self.search.setFocus()

    def filter(self, text):
        self.list.clear()
        for index, (name, _) in enumerate(self.actions):
            if text.casefold() in name.casefold():
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, index)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def execute(self, *_):
        item = self.list.currentItem()
        if not item:
            return
        callback = self.actions[item.data(Qt.ItemDataRole.UserRole)][1]
        self.close()
        callback()


class ExperienceDialog(QDialog):
    def __init__(self, experience, parent=None):
        super().__init__(parent)
        self.experience = experience
        self.setWindowTitle("Jarvis au quotidien")
        self.resize(760, 700)
        layout = QVBoxLayout(self)
        layout.addWidget(note("Votre compagnon, vos habitudes"))
        tabs = QTabWidget()
        layout.addWidget(tabs)
        home = QWidget()
        home_layout = QVBoxLayout(home)
        for name, callback in experience.commands()[:10]:
            home_layout.addWidget(push(name, callback))
        home_layout.addStretch()
        tabs.addTab(home, "Actions")
        preferences = QWidget()
        form = QFormLayout(preferences)
        options = experience.options
        self.combos = {}
        choices = {
            "tone": (
                "Ton",
                [("Naturel", "balanced"), ("Chaleureux", "warm"), ("Joueur", "playful")],
            ),
            "detail": (
                "Réponses",
                [("Courtes", "short"), ("Adaptées", "normal"), ("Détaillées", "detailed")],
            ),
            "initiative": (
                "Initiative",
                [("Sur demande", "reactive"), ("Suggestions utiles", "suggest")],
            ),
            "theme": (
                "Thème",
                [
                    ("Nuit bleue", "night"),
                    ("Aube cuivrée", "dawn"),
                    ("Contraste élevé", "contrast"),
                ],
            ),
            "font_size": (
                "Taille des textes",
                [("Standard", 13), ("Grande", 15), ("Très grande", 17)],
            ),
        }
        for key, (title, values) in choices.items():
            combo = QComboBox()
            combo.setAccessibleName(title)
            for label, value in values:
                combo.addItem(label, value)
            combo.setCurrentIndex(combo.findData(getattr(options, key)))
            self.combos[key] = combo
            form.addRow(title, combo)
            combo.currentIndexChanged.connect(
                lambda _, k=key, w=combo: experience.set_option(k, w.currentData())
            )
        self.checks = {}
        for key, title in [
            ("quiet", "Réponses écrites · haut-parleur silencieux"),
            ("headphones", "Je porte un casque · autoriser l’interruption vocale"),
            ("history", "Conserver les résultats d’outils sur ce Mac · 30 jours"),
            ("tracking", "Réagir au curseur"),
            ("articulated", "Humanoïdes articulés · style dessiné 2D"),
        ]:
            check = QCheckBox(title)
            check.setChecked(getattr(options, key))
            check.setAccessibleName(title)
            self.checks[key] = check
            form.addRow(check)
            check.toggled.connect(lambda value, k=key: experience.set_option(k, value))
        reduced = QCheckBox("Réduire les mouvements")
        self.reduced = reduced
        reduced.setChecked(experience.c.reduced_motion)
        reduced.toggled.connect(experience.shell.full.set_reduced_motion)
        form.addRow(reduced)
        briefing = QLineEdit(options.briefing)
        briefing.setMaxLength(180)
        form.addRow("Sujets du briefing", briefing)
        briefing.editingFinished.connect(lambda: experience.set_option("briefing", briefing.text()))
        form.addRow(
            note(
                "Le mode dessiné articulé concerne NovaBot, Neo Guide, Digital Avatar, Synth Companion et Holo Face. Les autres apparences gardent leurs visuels actuels."
            )
        )
        form.addRow(
            note(
                "Le mode écrit affiche uniquement les prochaines réponses dans cette fenêtre, en mémoire vive. Aucune conversation n’est enregistrée sur disque. Avec des haut-parleurs, l’anti-écho reste actif ; l’interruption vocale simultanée est réservée au casque."
            )
        )
        preferences_scroll = QScrollArea()
        preferences_scroll.setWidgetResizable(True)
        preferences_scroll.setWidget(preferences)
        tabs.addTab(preferences_scroll, "Préférences")
        replies = QWidget()
        reply_layout = QVBoxLayout(replies)
        reply_layout.addWidget(
            note("Réponses du mode discret · cinq dernières réponses, effacées en quittant Jarvis")
        )
        self.replies = QPlainTextEdit()
        self.replies.setReadOnly(True)
        self.replies.setAccessibleName("Réponses écrites en mémoire vive")
        reply_layout.addWidget(self.replies)
        reply_layout.addWidget(push("Effacer ces réponses", experience.clear_replies))
        tabs.addTab(replies, "Réponses écrites")
        self.progress = note(experience.c.request_status)
        layout.addWidget(self.progress)
        layout.addWidget(push("Fermer", self.close))
        experience.c.changed.connect(self.render)
        self.render()

    def render(self):
        for key, combo in self.combos.items():
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(getattr(self.experience.options, key)))
            combo.blockSignals(False)
        for key, check in self.checks.items():
            check.blockSignals(True)
            check.setChecked(getattr(self.experience.options, key))
            check.blockSignals(False)
        self.reduced.blockSignals(True)
        self.reduced.setChecked(self.experience.c.reduced_motion)
        self.reduced.blockSignals(False)
        self.progress.setText(self.experience.c.request_status)
        self.replies.setPlainText("\n\n".join(self.experience.c.quiet_replies))


# Re-exported last: the split module imports names defined above.
from jarvis.desktop.experience_dialogs import (  # noqa: E402
    ScreenQuestion as ScreenQuestion,
    SetupGuide as SetupGuide,
    TriggerDialog as TriggerDialog,
)
