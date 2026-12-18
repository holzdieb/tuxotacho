# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
import os

# The tests compare German texts, so they always run with the German catalogue.
os.environ["TUXOTACHO_LANG"] = "de"
