# Copyright 2026 The Wazo Authors  (see the AUTHORS file)
# SPDX-License-Identifier: GPL-3.0-or-later

from unidecode import unidecode


def romanize(text: str | None) -> str:
    # unidecode pads some characters with a space ('王' gives 'Wang ')
    return ' '.join(unidecode(text or '').split())
