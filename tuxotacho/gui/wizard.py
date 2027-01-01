# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Setup assistant shown at the first start (and from the help menu)."""
from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QWizard, QWizardPage, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QComboBox, QCheckBox, QRadioButton,
    QPushButton, QDoubleSpinBox,
)

from .. import i18n
from ..i18n import _


def note(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setOpenExternalLinks(True)
    return lab


class ReaderPage(QWizardPage):
    """Shows the connected readers and whether a card is inserted; updates every second."""

    def __init__(self, cfg: dict):
        super().__init__()
        self.setTitle(_("Kartenleser"))
        self.setSubTitle(_("Schließe den Kartenleser an und stecke zum Test eine Fahrerkarte. Ausgelesen wird hier "
                           "noch nichts."))
        v = QVBoxLayout(self)
        self.reader = QComboBox()
        self.pref = cfg.get("reader")
        f = QFormLayout()
        f.addRow(_("Kartenleser"), self.reader)
        v.addLayout(f)
        self.status = note("")
        v.addWidget(self.status)
        if sys.platform == "win32":
            hint = _("Die meisten USB-Kartenleser funktionieren unter Windows ohne zusätzlichen Treiber.")
        else:
            hint = _("Unter Linux braucht der Kartenleser den PC/SC-Dienst <code>pcscd</code>. Die Pakete "
                     "(.deb, .rpm) und <code>install.sh</code> richten ihn ein. Bei der AppImage: "
                     "<code>sudo apt install pcscd</code> (bzw. dnf/zypper).")
        v.addWidget(note(f"<span style='color:gray'>{hint}</span>"))
        v.addStretch(1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def initializePage(self):
        self.refresh()
        self.timer.start(1000)

    def cleanupPage(self):
        self.timer.stop()

    def refresh(self):
        from ..card.reader import reader_states, CardError
        try:
            states = reader_states()
        except CardError as e:
            states, err = {}, str(e)
        except Exception as e:   # pyscard missing or broken
            states, err = {}, str(e)
        else:
            err = None
        current = self.reader.currentText() or self.pref
        names = list(states)
        if names != [self.reader.itemText(i) for i in range(self.reader.count())]:
            self.reader.clear()
            self.reader.addItems(names)
            if current in names:
                self.reader.setCurrentText(current)
        name = self.reader.currentText()
        if err:
            self.status.setText(f"<span style='color:#c0392b'>{err}</span>")
        elif not names:
            self.status.setText("<span style='color:#c0392b'>" + _("Kein Kartenleser gefunden. Du kannst trotzdem "
                                "weitermachen und den Leser später anschließen.") + "</span>")
        elif states.get(name):
            self.status.setText("<span style='color:#27ae60'>✔ " + _("Karte erkannt – der Kartenleser funktioniert.")
                                + "</span>")
        else:
            self.status.setText(_("○ Kartenleser gefunden, keine Karte gesteckt."))

    def value(self) -> str | None:
        return self.reader.currentText() or None


class RulesPage(QWizardPage):
    def __init__(self, cfg: dict):
        super().__init__()
        self.setTitle(_("Regelwerk"))
        self.setSubTitle(_("Nach welchen Regeln sollen die Lenk- und Ruhezeiten geprüft werden? Das lässt sich "
                           "später unter Extras › Regelwerke wählen ändern."))
        v = QVBoxLayout(self)
        self.goods = QRadioButton(_("Güterverkehr (Standard)"))
        self.intl = QCheckBox(_("grenzüberschreitender Güterverkehr: zwei reduzierte Wochenruhezeiten "
                              "hintereinander erlaubt (Art. 8 Abs. 6)"))
        self.pax = QRadioButton(_("grenzüberschreitender Personen-Gelegenheitsverkehr: Wochenruhe erst nach "
                                "12×24 Stunden (Art. 8 Abs. 6a)"))
        self.goods.setChecked(cfg.get("transport", "goods") != "passenger_int")
        self.pax.setChecked(cfg.get("transport", "goods") == "passenger_int")
        self.intl.setChecked(cfg.get("international", False))
        self.goods.toggled.connect(self.intl.setEnabled)
        self.intl.setEnabled(self.goods.isChecked())
        v.addWidget(self.goods)
        ind = QHBoxLayout()
        ind.addSpacing(24)
        ind.addWidget(self.intl)
        v.addLayout(ind)
        v.addWidget(self.pax)
        from .app import establishment_combo
        self.establishment = establishment_combo(cfg)
        est = QHBoxLayout()
        est.addSpacing(24)
        est.addWidget(QLabel(_("Sitz des Unternehmens")))
        est.addWidget(self.establishment, 1)
        v.addLayout(est)
        v.addSpacing(12)
        self.arbzg = QCheckBox(_("Arbeitszeitgesetz (ArbZG §§ 3, 4, 21a) – für angestellte Fahrer"))
        self.arbzg.setChecked(cfg.get("check_arbzg", True))
        v.addWidget(self.arbzg)
        v.addStretch(1)

    def values(self) -> dict:
        return {"transport": "passenger_int" if self.pax.isChecked() else "goods",
                "international": self.intl.isChecked() and self.goods.isChecked(),
                "check_arbzg": self.arbzg.isChecked(), "establishment": self.establishment.currentData()}


class PayPage(QWizardPage):
    def __init__(self, cfg: dict):
        super().__init__()
        from ..analysis.wage import PAY_TYPES
        self.setTitle(_("Lohn (freiwillig)"))
        self.setSubTitle(_("Mit deinem Bruttolohn prüft TuxoTacho jeden Monat, ob der Mindestlohn erreicht wird. "
                           "Du kannst das überspringen oder später in der Seitenleiste eintragen."))
        f = QFormLayout(self)
        pay = cfg.get("pay_default") or {}
        self.kind = QComboBox()
        self.kind.addItem(_("nicht prüfen"), "")
        for k, label in PAY_TYPES.items():
            if k:
                self.kind.addItem(label, k)
        self.kind.setCurrentIndex(max(0, self.kind.findData(pay.get("type", ""))))
        f.addRow(_("Art"), self.kind)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 100000)
        self.amount.setDecimals(2)
        self.amount.setSuffix(" €")
        self.amount.setValue(float(pay.get("amount") or 0))
        f.addRow(_("Betrag brutto"), self.amount)
        self.kind.currentIndexChanged.connect(lambda _i: self.amount.setEnabled(bool(self.kind.currentData())))
        self.amount.setEnabled(bool(self.kind.currentData()))
        f.addRow(note("<span style='color:gray'>" + _("Gilt für jede Fahrerkarte, für die noch kein eigener Lohn "
                      "eingetragen ist.") + "</span>"))

    def value(self) -> dict | None:
        if not self.kind.currentData() or not self.amount.value():
            return None
        return {"type": self.kind.currentData(), "amount": round(self.amount.value(), 2)}


class CloudPage(QWizardPage):
    def __init__(self, cfg: dict, parent_window):
        super().__init__()
        self.cfg = cfg
        self.win = parent_window
        self.setTitle(_("Cloud (freiwillig)"))
        self.setSubTitle(_("Das Archiv kann mit Nextcloud, ownCloud oder einem anderen WebDAV-Server abgeglichen "
                           "werden, z. B. um es auf mehreren Rechnern zu haben oder als Sicherung."))
        v = QVBoxLayout(self)
        self.state = note("")
        btn = QPushButton(_("Cloud einrichten …"))
        btn.clicked.connect(self.setup)
        v.addWidget(btn)
        v.addWidget(self.state)
        v.addStretch(1)
        self.cloud = dict(cfg.get("cloud") or {})
        self.show_state()

    def setup(self):
        from .app import CloudDialog
        dlg = CloudDialog(self, {"cloud": self.cloud})
        if dlg.exec():
            self.cloud = dlg.values()
            self.show_state()

    def show_state(self):
        if self.cloud.get("enabled") and self.cloud.get("server"):
            self.state.setText("✔ " + _('Abgleich mit {0} eingerichtet.').format(self.cloud["server"]))
        else:
            self.state.setText(_("Nicht eingerichtet. Das geht auch später unter Extras › Cloud einrichten."))


class FinishPage(QWizardPage):
    def __init__(self, cfg: dict):
        super().__init__()
        self.setTitle(_("Fertig"))
        v = QVBoxLayout(self)
        self.auto = QCheckBox(_("Fahrerkarte beim Stecken sofort auslesen (sonst nur erkennen und anzeigen)"))
        self.auto.setChecked(cfg.get("auto_read", True))
        v.addWidget(self.auto)
        self.mark = QCheckBox(_("Nach dem Auslesen den Download-Vermerk auf die Karte schreiben"))
        self.mark.setChecked(cfg.get("mark_download", True))
        v.addWidget(self.mark)
        self.updates = QCheckBox(_("Beim Start nach einer neuen Version suchen (GitHub)"))
        self.updates.setChecked(cfg.get("update_check", True))
        v.addWidget(self.updates)
        v.addSpacing(12)
        v.addWidget(note(_("Alle Einstellungen findest du später unter Extras › Einstellungen. Diesen Assistenten "
                           "kannst du über Hilfe › Einrichtungsassistent erneut starten.")))
        v.addStretch(1)


class SetupWizard(QWizard):
    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.setWindowTitle(_("TuxoTacho einrichten"))
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage, True)
        self.setButtonText(QWizard.NextButton, _("Weiter >"))
        self.setButtonText(QWizard.BackButton, _("< Zurück"))
        self.setButtonText(QWizard.FinishButton, _("Fertig"))
        self.setButtonText(QWizard.CancelButton, _("Abbrechen"))
        welcome = QWizardPage()
        welcome.setTitle(_("Willkommen bei TuxoTacho"))
        wl = QVBoxLayout(welcome)
        wl.addWidget(note(_("In wenigen Schritten richtest du den Kartenleser und die Auswertung ein. Alles lässt "
                            "sich später ändern, jeder Schritt kann übersprungen werden.")))
        self.lang = QComboBox()
        for code, label in i18n.LANGUAGES.items():
            self.lang.addItem(label, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(cfg.get("language", "auto"))))
        lf = QFormLayout()
        lf.addRow("Sprache / Language", self.lang)
        wl.addLayout(lf)
        wl.addWidget(note("<span style='color:gray'>" + _("Eine andere Sprache gilt, sobald der Assistent abgeschlossen ist.")
                          + "</span>"))
        wl.addStretch(1)
        self.reader = ReaderPage(cfg)
        self.rules = RulesPage(cfg)
        self.pay = PayPage(cfg)
        self.cloud = CloudPage(cfg, parent)
        self.finish = FinishPage(cfg)
        for p in (welcome, self.reader, self.rules, self.pay, self.cloud, self.finish):
            self.addPage(p)
        self.resize(640, 480)

    def apply(self, cfg: dict) -> bool:
        """Write the choices into cfg. Returns True if the language changed (restart needed)."""
        lang_changed = cfg.get("language", "auto") != self.lang.currentData()
        cfg["language"] = self.lang.currentData()
        if self.reader.value():
            cfg["reader"] = self.reader.value()
        cfg.update(self.rules.values())
        pay = self.pay.value()
        if pay:
            cfg["pay_default"] = pay
        else:
            cfg.pop("pay_default", None)
        if self.cloud.cloud:
            cfg["cloud"] = self.cloud.cloud
        cfg["auto_read"] = self.finish.auto.isChecked()
        cfg["mark_download"] = self.finish.mark.isChecked()
        cfg["update_check"] = self.finish.updates.isChecked()
        cfg["wizard_done"] = True
        return lang_changed
