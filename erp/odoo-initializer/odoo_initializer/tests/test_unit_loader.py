from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo import tests
from odoo.tests import logging

from ..models import BaseLoader
from ..models.language_loader import LanguageLoader
from ..utils.data_files_utils import data_files
from ..utils.registry import registry

_logger = logging.getLogger(__name__)


class TestLoader(tests.TransactionCase):
    _test_model = "res.groups"

    def setUp(self):
        super(TestLoader, self).setUp()
        registry.initialize(self.cursor())

    @staticmethod
    def _get_groups():
        return [
            {"id": "group_test_1", "name": "test_1", "comment": "other"},
            {"id": "group_test_2", "name": "test_2", "comment": "filter"},
            {"id": "group_test_3", "name": "test_3", "comment": "other"},
        ]

    def test_validate_mapping_should_return_empty_if_not_valid(self):
        # Setup
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        field_mapping = {
            "lst_price": "not_odoo_price",
            "product_variant_ids/categ_id/id": "odoo_category",
            "type": "odoo_type",
        }
        file_header = ["odoo_price", "odoo_category", "odoo_type"]

        # Replay
        validated_mapping = test_loader._validate_mapping(field_mapping, file_header)

        # Verify
        assert validated_mapping == {}
        registry.clear()

    def test_validate_mapping_should_return_same_if_valid(self):
        # Setup
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        field_mapping = {
            "lst_price": "odoo_price",
            "product_variant_ids/categ_id/id": "odoo_category",
            "type": "odoo_type",
        }
        file_header = ["odoo_price", "odoo_category", "odoo_type"]

        # Replay
        validated_mapping = test_loader._validate_mapping(field_mapping, file_header)

        # Verify
        assert validated_mapping == {
            "lst_price": "odoo_price",
            "product_variant_ids/categ_id/id": "odoo_category",
            "type": "odoo_type",
        }
        registry.clear()

    def test_filter_applied(self):
        # Setup
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        test_loader.filters = {"comment": "filter"}

        # Replay
        filtered_groups = test_loader._pre_process(
            self._get_groups(), None, test_loader.filters
        )

        # Verify
        assert "other" not in filtered_groups
        registry.clear()

    def test_import_messages_fail_closed_without_checksum(self):
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        test_loader.fields = ["id", "name"]

        import_wizard = MagicMock()
        import_wizard.execute_import.return_value = {
            "ids": [],
            "messages": [
                {
                    "type": "error",
                    "message": "deliberately omitted from loader output",
                    "record": 1,
                }
            ],
        }
        import_model = MagicMock()
        import_model.create.return_value = import_wizard
        import_env = MagicMock()
        import_env.__contains__.return_value = True
        import_env.__getitem__.return_value = import_model

        with (
            patch.object(registry, "env", import_env),
            patch.object(
                test_loader,
                "load_files",
                return_value=["/initializer/product_variant/failed.csv"],
            ),
            patch.object(
                data_files,
                "get_file_content",
                return_value=[{"id": "init.failed", "name": "failed"}],
            ),
            patch.object(
                test_loader,
                "_pre_process",
                return_value="id,name\ninit.failed,failed\n",
            ),
            patch.object(data_files, "md5", return_value="failed-import-md5"),
            patch.object(data_files, "create_checksum_file") as create_checksum,
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Initializer import failed for model res.groups from failed.csv",
            ):
                test_loader.load_()

        create_checksum.assert_not_called()
        registry.clear()

    def test_no_update_rule_chunks_a_catalogue_sized_external_id_lookup(self):
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        test_loader.field_rules = {"lst_price": "NO_UPDATE"}
        cursor = MagicMock()
        cursor.dictfetchall.return_value = []
        # The bound is the behaviour under test, so it is a literal here.
        chunk = 1000
        record_count = 2 * chunk + 1

        with patch.object(registry, "cursor", cursor):
            test_loader._pre_process(
                [
                    {"id": f"init.drug_{number}", "name": f"drug {number}", "lst_price": "1"}
                    for number in range(record_count)
                ],
                None,
                None,
            )

        # PostgreSQL rejects one row-value IN list for a whole catalogue with
        # "stack depth limit exceeded"; every statement must stay bounded.
        self.assertEqual(cursor.execute.call_count, 3)
        seen = set()
        for call in cursor.execute.call_args_list:
            query, parameters = call.args
            pair_count = query.count("(%s, %s)")
            self.assertLessEqual(pair_count, chunk)
            self.assertEqual(len(parameters), 2 * pair_count)
            seen.update(zip(parameters[::2], parameters[1::2]))
        self.assertEqual(len(seen), record_count)
        registry.clear()

    def test_checksum_is_written_only_after_the_import_commits(self):
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        test_loader.fields = ["id", "name"]

        import_wizard = MagicMock()
        import_wizard.execute_import.return_value = {"ids": [1], "messages": []}
        import_model = MagicMock()
        import_model.create.return_value = import_wizard
        import_env = MagicMock()
        import_env.__contains__.return_value = True
        import_env.__getitem__.return_value = import_model
        cursor = MagicMock()

        with (
            patch.object(registry, "env", import_env),
            patch.object(registry, "cursor", cursor),
            patch.object(
                test_loader,
                "load_files",
                return_value=["/initializer/product_variant/loaded.csv"],
            ),
            patch.object(
                data_files,
                "get_file_content",
                return_value=[{"id": "init.loaded", "name": "loaded"}],
            ),
            patch.object(
                test_loader,
                "_pre_process",
                return_value="id,name\ninit.loaded,loaded\n",
            ),
            patch.object(data_files, "md5", return_value="loaded-import-md5"),
            patch.object(
                data_files, "get_checksum_path", return_value="/checksums/loaded"
            ),
            patch.object(data_files, "create_checksum_file") as create_checksum,
        ):
            test_loader.load_()

            # A checksum marks the file as applied. Written before the commit,
            # it outlives a rolled-back start and the retry silently skips the
            # file; so it is written by the commit, and a rollback discards it.
            create_checksum.assert_not_called()
            cursor.postcommit.add.assert_called_once()
            cursor.postcommit.add.call_args.args[0]()
            create_checksum.assert_called_once_with(
                "/checksums/loaded", "loaded-import-md5"
            )
        registry.clear()

    def test_no_update_rule_batches_external_id_lookup(self):
        test_loader = BaseLoader()
        test_loader.model_name = self._test_model
        test_loader.field_rules = {"comment": "NO_UPDATE"}
        cursor = MagicMock()
        cursor.dictfetchall.return_value = [
            {"module": "init", "name": "group_test_1", "res_id": 101},
            {"module": "init", "name": "group_test_2", "res_id": 102},
        ]

        with patch.object(registry, "cursor", cursor):
            test_loader._pre_process(
                [
                    {
                        "id": "init.group_test_1",
                        "name": "test_1",
                        "comment": "protected",
                    },
                    {
                        "id": "init.group_test_2",
                        "name": "test_2",
                        "comment": "protected",
                    },
                    {
                        "id": "init.group_test_3",
                        "name": "test_3",
                        "comment": "new",
                    },
                ],
                None,
                None,
            )

        cursor.execute.assert_called_once()
        query, parameters = cursor.execute.call_args.args
        self.assertIn("(module, name) IN", query)
        self.assertEqual(
            set(zip(parameters[::2], parameters[1::2])),
            {
                ("init", "group_test_1"),
                ("init", "group_test_2"),
                ("init", "group_test_3"),
            },
        )
        registry.clear()

    def test_language_loader_batches_search_and_install(self):
        language_model = MagicMock()
        inactive_languages = MagicMock()
        inactive_languages.ids = [11, 12]
        language_model.search.return_value = inactive_languages
        installer_model = MagicMock()
        env = MagicMock()
        env.__getitem__.side_effect = {
            "res.lang": language_model,
            "base.language.install": installer_model,
        }.__getitem__

        with patch.object(registry, "env", env):
            LanguageLoader().load_file(
                [SimpleNamespace(text="en_US"), SimpleNamespace(text="ar_001")]
            )

        language_model.search.assert_called_once_with(
            [("code", "in", ["en_US", "ar_001"]), ("active", "=", False)]
        )
        installer_model.create.assert_called_once_with({"lang_ids": [11, 12]})
        installer_model.create.return_value.lang_install.assert_called_once_with()
        registry.clear()

    def test_translated_columns_are_split_from_the_import_and_written_per_language(self):
        rows = [
            {"id": "init.cardiology", "name": "Cardiology Consultation", "name:ar_001": "كشف القلب"},
            {"id": "init.urology", "name": "Urology Consultation", "name:ar_001": ""},
        ]

        translations = BaseLoader._split_translations(rows)

        self.assertEqual(translations, [("init.cardiology", "name", "ar_001", "كشف القلب")])
        self.assertEqual(
            rows,
            [
                {"id": "init.cardiology", "name": "Cardiology Consultation"},
                {"id": "init.urology", "name": "Urology Consultation"},
            ],
        )

        record = MagicMock()
        record._name = "product.product"
        env = MagicMock()
        env.ref.return_value = record
        loader = BaseLoader()
        loader.model_name = "product.product"
        with patch.object(registry, "env", env):
            loader._write_translations(translations)

        env.ref.assert_called_once_with("init.cardiology", raise_if_not_found=False)
        record.with_context.assert_called_once_with(lang="ar_001")
        record.with_context.return_value.write.assert_called_once_with({"name": "كشف القلب"})
        registry.clear()
