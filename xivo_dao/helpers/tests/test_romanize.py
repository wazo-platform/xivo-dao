# Copyright 2026 The Wazo Authors  (see the AUTHORS file)
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from xivo_dao.helpers.romanize import romanize


class TestRomanize(unittest.TestCase):
    def test_accents_and_scripts_are_romanized(self):
        self.assertEqual(romanize('Émile Straße'), 'Emile Strasse')
        self.assertEqual(romanize('Иванов'), 'Ivanov')

    def test_spaces_added_by_romanization_are_collapsed(self):
        self.assertEqual(romanize('王小明'), 'Wang Xiao Ming')
        self.assertEqual(romanize(' 王  小明 '), 'Wang Xiao Ming')

    def test_none_and_unknown_characters_give_an_empty_string(self):
        self.assertEqual(romanize(None), '')
        self.assertEqual(romanize('\U0001f600'), '')
