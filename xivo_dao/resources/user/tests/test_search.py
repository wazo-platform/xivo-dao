# Copyright 2026 The Wazo Authors  (see the AUTHORS file)
# SPDX-License-Identifier: GPL-3.0-or-later

from hamcrest import assert_that, contains_exactly, equal_to

from xivo_dao.resources.user import dao as user_dao
from xivo_dao.resources.user.search import config
from xivo_dao.tests.test_dao import DAOTestCase


class TestSort(DAOTestCase):
    def assert_order(self, users, **parameters):
        result = user_dao.search(tenant_uuids=[self.default_tenant.uuid], **parameters)
        assert_that(
            [user.uuid for user in result.items],
            contains_exactly(*[user.uuid for user in users]),
        )
        return result

    def test_names_sort_without_accents_nor_case(self):
        boris = self.add_user(firstname='Борис', lastname='b')
        alice = self.add_user(firstname='Alice', lastname='C')
        alberto = self.add_user(firstname='Ãlberto', lastname='Á')

        for order in ('firstname', 'fullname'):
            self.assert_order([alberto, alice, boris], order=order)
            self.assert_order([boris, alice, alberto], order=order, direction='desc')
        self.assert_order([alberto, boris, alice])
        self.assert_order([alice, boris, alberto], direction='desc')

    def test_empty_values_sort_last(self):
        empty = self.add_user(firstname='a', callerid='')
        filled = self.add_user(
            firstname='b',
            lastname='b',
            description='b',
            callerid='"b"',
            mobilephonenumber='1',
            musiconhold='b',
            outcallerid='b',
            loginclient='b',
        )

        for order in (
            'lastname',
            'description',
            'caller_id',
            'mobile_phone_number',
            'music_on_hold',
            'outgoing_caller_id',
            'username',
        ):
            self.assert_order([filled, empty], order=order)
            self.assert_order([empty, filled], order=order, direction='desc')

    def test_sort_by_exten(self):
        second = self.add_user_line_with_exten(exten='1002')
        first = self.add_user_line_with_exten(exten='1001')
        without_exten = self.add_user()

        self.assert_order([first.user, second.user, without_exten], order='exten')

    def test_equal_values_sort_by_lastname(self):
        second = self.add_user(firstname='Alice', lastname='b')
        first = self.add_user(firstname='Alice', lastname='Á')

        self.assert_order([first, second], order='firstname')
        self.assert_order([first, second], order='firstname', direction='desc')

    def test_pages_do_not_overlap_when_values_are_equal(self):
        users = [self.add_user(firstname='Alice', lastname='Same') for _ in range(5)]

        for offset, user in enumerate(sorted(users, key=lambda user: user.id)):
            result = self.assert_order([user], order='lastname', limit=1, offset=offset)
            assert_that(result.total, equal_to(5))

    def test_every_advertised_order_works(self):
        user = self.add_user()

        for order in config._columns:
            self.assert_order([user], order=order)
