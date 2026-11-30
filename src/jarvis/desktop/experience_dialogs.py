"""Experience dialogs: routine triggers, setup guide and screen questions."""

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from jarvis.desktop.experience_storage import load_triggers, save_trigger
from jarvis.desktop.experience_ui import note, push


class TriggerDialog(QDialog):
    def __init__(self, experience, parent=None):
        super().__init__(parent)
        self.e = experience
        self.setWindowTitle("Déclencheurs des routines")
        self.resize(650, 530)
        layout = QVBoxLayout(self)
        layout.addWidget(
            note(
                "Uniquement lorsque Jarvis est ouvert. Une routine ne démarre jamais le microphone. Si le vocal est arrêté, elle attend dix minutes maximum."
            )
        )
        self.list = QListWidget()
        self.list.setAccessibleName("Déclencheurs enregistrés")
        layout.addWidget(self.list)
        form = QFormLayout()
        self.routine = QComboBox()
        self.routine.setAccessibleName("Routine à déclencher")
        try:
            from jarvis.macros import MacroStore

            for row in MacroStore().list():
                self.routine.addItem(row["name"])
        except Exception:
            pass
        self.kind = QComboBox()
        self.kind.addItem("Chaque jour à une heure locale", "time")
        self.kind.addItem("À l’ouverture d’une application", "application")
        self.value = QLineEdit()
        self.value.setPlaceholderText("09:00 ou nom / identifiant de l’application")
        form.addRow("Routine", self.routine)
        form.addRow("Déclenchement", self.kind)
        form.addRow("Heure ou application", self.value)
        layout.addLayout(form)
        for title, callback in [
            ("Ajouter et activer", self.add),
            ("Activer / désactiver la sélection", self.toggle),
            ("Supprimer la sélection", self.delete),
            ("Fermer", self.close),
        ]:
            layout.addWidget(push(title, callback))
        self.status = note("Les actions gardent les confirmations et le mode sécurité habituels.")
        layout.addWidget(self.status)
        self.reload()

    def reload(self):
        self.list.clear()
        for row in load_triggers(self.e.shell.settings):
            item = QListWidgetItem(
                ("Actif · " if row.get("enabled") else "Désactivé · ")
                + row["routine"]
                + " · "
                + row["value"]
            )
            item.setData(Qt.ItemDataRole.UserRole, row["id"])
            self.list.addItem(item)

    def add(self):
        try:
            save_trigger(
                self.e.shell.settings,
                self.routine.currentText(),
                self.kind.currentData(),
                self.value.text(),
            )
            self.e.reload_triggers()
            self.reload()
            self.status.setText("Déclencheur enregistré et activé.")
        except ValueError as error:
            self.status.setText(str(error))

    def change(self, delete=False):
        item = self.list.currentItem()
        if not item:
            return
        rows = load_triggers(self.e.shell.settings)
        identifier = item.data(Qt.ItemDataRole.UserRole)
        if delete:
            rows = [row for row in rows if row["id"] != identifier]
        else:
            for row in rows:
                if row["id"] == identifier:
                    row["enabled"] = not row.get("enabled", False)
        self.e.shell.settings.setValue("experience/triggers", json.dumps(rows))
        self.e.reload_triggers()
        self.reload()

    def toggle(self):
        self.change()

    def delete(self):
        self.change(True)


class SetupGuide(QDialog):
    def __init__(self, experience, parent=None):
        super().__init__(parent)
        self.e = experience
        self.setWindowTitle("Bien démarrer avec Jarvis")
        self.resize(580, 550)
        layout = QVBoxLayout(self)
        layout.addWidget(
            note(
                "Préparez Jarvis en cinq étapes, dans l’ordre qui vous convient. Aucun test n’ouvre le micro sans votre clic."
            )
        )
        for title, callback in [
            ("1 · Configurer la clé Gemini", self.key),
            ("2 · Autorisations macOS", self.permissions),
            ("3 · Choisir et tester les périphériques", experience.shell.show_settings),
            ("4 · Choisir une voix et écouter un aperçu", experience.shell.show_voices),
            ("5 · Ouvrir Jarvis et essayer une question", experience.shell.show_full),
        ]:
            layout.addWidget(push(title, callback))
        self.status = note(
            "La clé est stockée dans le fichier de configuration privé de Jarvis, jamais affichée dans les journaux."
        )
        layout.addWidget(self.status)
        layout.addWidget(push("Fermer", self.close))

    def key(self):
        from PySide6.QtWidgets import QLineEdit

        value, ok = QInputDialog.getText(
            self, "Clé Gemini", "Clé API Gemini :", QLineEdit.EchoMode.Password
        )
        if not ok:
            return
        from jarvis.desktop.setup_config import save_api_key

        try:
            save_api_key(value)
            self.status.setText(
                "Clé enregistrée. Écoutez un aperçu pour vérifier la connexion à Gemini."
            )
        except ValueError:
            self.status.setText("Format de clé invalide.")
        except OSError:
            self.status.setText("Impossible d’enregistrer la configuration privée.")

    def permissions(self):
        from jarvis.desktop.onboarding import make_onboarding_dialog

        self.e.show_dialog(
            "permissions", make_onboarding_dialog(self.e.shell.settings, parent=self)
        )


class ScreenQuestion(QDialog):
    def __init__(self, experience, parent=None):
        super().__init__(parent)
        self.e = experience
        self.setWindowTitle("Comprendre votre fenêtre")
        self.resize(560, 350)
        layout = QVBoxLayout(self)
        layout.addWidget(
            note(
                "Une capture ponctuelle de l’application choisie sera envoyée à Gemini. Aucun suivi continu de l’écran."
            )
        )
        form = QFormLayout()
        self.app = QLineEdit(experience.last_application)
        self.app.setPlaceholderText("Safari, Terminal, Notes…")
        self.question = QLineEdit()
        self.question.setPlaceholderText("Résume cette page / explique cette erreur…")
        form.addRow("Application à analyser", self.app)
        form.addRow("Votre question", self.question)
        layout.addLayout(form)
        layout.addWidget(push("Analyser cette fenêtre", self.launch))
        self.status = note(
            "Choisissez l’application qui contient le contexte, puis votre question."
        )
        layout.addWidget(self.status)
        layout.addWidget(push("Fermer", self.close))

    def launch(self):
        if not self.app.text().strip() or not self.question.text().strip():
            self.status.setText("Renseignez une application et une question.")
            return
        if not self.e.ready():
            self.status.setText("Démarrez le vocal avant cette analyse.")
            return
        import os

        os.environ["JARVIS_VISION_ENABLED"] = "1"
        if self.e.submit(
            "ask_about_screen",
            {
                "question": self.question.text().strip()[:500],
                "target": "window",
                "app_name": self.app.text().strip()[:180],
            },
        ):
            self.status.setText("Analyse demandée · consultez les cartes de Jarvis.")
