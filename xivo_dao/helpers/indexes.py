# Copyright 2026 The Wazo Authors  (see the AUTHORS file)
# SPDX-License-Identifier: GPL-3.0-or-later

from sqlalchemy import text
from sqlalchemy.schema import Index


def trigram_index(name: str, expression: str) -> Index:
    return Index(name, text(f'{expression} gin_trgm_ops'), postgresql_using='gin')
