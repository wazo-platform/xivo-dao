# Copyright 2026 The Wazo Authors  (see the AUTHORS file)
# SPDX-License-Identifier: GPL-3.0-or-later

from hamcrest import (
    assert_that,
    contains_exactly,
    contains_inanyorder,
    contains_string,
    equal_to,
    not_,
)
from sqlalchemy import text

from xivo_dao.alchemy.extension import Extension
from xivo_dao.alchemy.linefeatures import LineFeatures
from xivo_dao.alchemy.userfeatures import UserFeatures as User
from xivo_dao.resources.user import dao as user_dao
from xivo_dao.resources.user.search import (
    PROVISIONING_CODE_SEARCH_COLUMN,
    config,
    user_search,
)
from xivo_dao.tests.test_dao import DAOTestCase


class TestSearchTerm(DAOTestCase):
    def assert_finds(self, users, term, **parameters):
        result = user_dao.search(
            search=term, tenant_uuids=[self.default_tenant.uuid], **parameters
        )
        assert_that(
            [user.uuid for user in result.items],
            contains_inanyorder(*[user.uuid for user in users]),
            f'term {term!r}',
        )
        assert_that(result.total, equal_to(len(users)), f'term {term!r}')

    def test_latin_accents_and_case_are_ignored(self):
        user = self.add_user(firstname='Émile', lastname='Straße')
        self.add_user(firstname='Bob')

        for term in ('Émile', 'emile', 'EMILE', 'É', 'mile str', 'strasse'):
            self.assert_finds([user], term)

    def test_non_latin_and_romanized_names_find_each_other(self):
        cyrillic = self.add_user(firstname='Дмитрий', lastname='Иванов')
        latin = self.add_user(firstname='Dmitrii', lastname='Ivanov')
        self.add_user(firstname='Alice')

        for term in ('Иванов', 'иванов', 'Ivanov', 'дмитрий', 'Dmitrii Ivanov'):
            self.assert_finds([cyrillic, latin], term)

    def test_split_chinese_names_and_their_romanized_form_find_each_other(self):
        split = self.add_user(firstname='王', lastname='小明')
        romanized = self.add_user(firstname='Wang', lastname='Xiao Ming')
        self.add_user(firstname='Alice')

        for term in ('Wang Xiao Ming', '王 小明', '王小明'):
            self.assert_finds([split, romanized], term)

    def test_term_romanized_to_nothing_does_not_match_every_user(self):
        user = self.add_user(firstname='Alice', userfield='\U0001f600')
        self.add_user(firstname='Bob')

        self.assert_finds([user], '\U0001f600')
        self.assert_finds([], '\u200b')

    def test_other_scripts_are_found_as_typed(self):
        for name in ('王', 'משה', 'محمد', 'Γιώργος', 'José 王'):
            user = self.add_user(firstname=name)
            self.assert_finds([user], name)
            self.session.delete(user)

    def test_caller_id_and_description_are_romanized(self):
        user = self.add_user(
            firstname='Alice', callerid='"Иванов"', description='Straße'
        )

        self.assert_finds([user], 'ivanov')
        self.assert_finds([user], 'strasse')

    def test_identifiers_are_searched(self):
        user = self.add_user(
            firstname='Alice',
            userfield='CC-42',
            email='first@example.com',
            mobilephonenumber='+15145550123',
            preprocess_subroutine='my-subroutine',
            outcallerid='outgoing',
            loginclient='my-login',
            subscription_type=7,
        )
        self.add_user(firstname='Bob')

        for term in (
            'cc-4',
            'FIRST@',
            '5145550',
            'my-sub',
            'outgo',
            'my-log',
            '7',
        ):
            self.assert_finds([user], term)

    def test_identifiers_are_found_with_pasted_invisible_characters(self):
        user = self.add_user(mobilephonenumber='+15145550123')

        self.assert_finds([user], '\u202a+15145550123\u202c')

    def test_non_ascii_identifiers_are_found_as_typed(self):
        user = self.add_user(userfield='Montréal')

        self.assert_finds([user], 'montréal')

    def test_exten_and_provisioning_code_of_main_line(self):
        user_line = self.add_user_line_with_exten(exten='8001')
        user_line.line.provisioningid = 123456
        secondary_extension = self.add_extension(exten='8002')
        self.add_line_extension(
            line_id=user_line.line_id,
            extension_id=secondary_extension.id,
            main_extension=False,
        )
        secondary_line = self.add_line(provisioningid=654321)
        self.add_user_line(
            user_id=user_line.user_id, line_id=secondary_line.id, main_line=False
        )

        self.assert_finds([user_line.user], '8001')
        self.assert_finds([user_line.user], '12345')
        self.assert_finds([], '8002')
        self.assert_finds([], '65432')

    def test_exten_with_line_presence_view(self):
        user_line = self.add_user_line_with_exten(exten='8001')
        self.add_user_line_with_exten(exten='8002')

        self.assert_finds([user_line.user], '8001', view='line_presence')

    def test_search_uses_the_trigram_indexes(self):
        query = user_search._filter(self.session.query(User.id), 'Émile')
        plan = self._explain(query)

        assert_that(plan, not_(contains_string('Seq Scan on userfeatures')))
        for index in User.__table__.indexes:
            if index.name.endswith('_trgm'):
                assert_that(plan, contains_string(index.name))

    def test_exten_and_provisioning_code_use_the_trigram_indexes(self):
        exten = self._explain(
            self.session.query(Extension.id).filter(Extension.exten.ilike('%1000%'))
        )
        provisioning_code = self._explain(
            self.session.query(LineFeatures.id).filter(
                PROVISIONING_CODE_SEARCH_COLUMN.ilike('%1000%')
            )
        )

        assert_that(exten, contains_string('extensions__idx__exten_trgm'))
        assert_that(
            provisioning_code, contains_string('linefeatures__idx__provisioningid_trgm')
        )

    def _explain(self, query):
        # the tables are almost empty: only check that the indexes can be used
        self.session.execute(text('SET LOCAL enable_seqscan = off'))
        self.session.execute(text('SET LOCAL enable_indexscan = off'))
        sql = query.statement.compile(
            self.session.get_bind(), compile_kwargs={'literal_binds': True}
        )
        rows = self.session.connection().exec_driver_sql(f'EXPLAIN {sql}')
        return '\n'.join(row[0] for row in rows)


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
