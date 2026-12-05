import functools
import logging
from os.path import basename

from ..utils.registry import registry
from ..utils.data_files_utils import data_files
from ..utils.config import config
from odoo import modules as modules

_logger = logging.getLogger(__name__)


class BaseLoader:
    def __init__(self):
        self._external_id_cache = None

    model_name = None
    fields = None
    test = False
    allowed_file_extensions = [".csv"]
    field_mapping = None
    folder = None
    filters = {}
    field_rules = {}
    EXTERNAL_ID_LOOKUP_CHUNK = 1000

    def apply_rules(self, record=None, rules=None):

        if rules is None:
            rules = {}
        if record is None:
            record = {}

        # all rules should be registered here
        _rules_register = {
            "NO_UPDATE": self._no_update_rule,
            "EXTERNAL_TO_INTERNAL_ID": self._external_to_internal_id_rule,
        }

        for rule_field, rule_name in rules.items():
            record = _rules_register.get(rule_name)(record, rule_field)

        return record

    def load_files(self, relevant_folder, model_name):
        return data_files.get_files(
            relevant_folder, allowed_extensions=self.allowed_file_extensions, model_name=model_name)

    def load_file(self, file_):
        if not file_:
            return []

        env = registry.env
        if self.model_name not in env:
            _logger.warning("Model '" + self.model_name + "' not found.")
            return False

        model = env["base_import.import"]
        import_wizard = model.create(
            {
                "res_model": self.model_name,
                "file": file_,
                "file_type": "text/csv",
            }
        )
        result = import_wizard.execute_import(
            self.fields, [], {"quoting": '"', "separator": ",", "has_headers": True}
        )

        if not isinstance(result, dict):
            _logger.error(
                "Initializer import returned an invalid result for model '%s'.",
                self.model_name,
            )
            return False

        messages = result.get("messages")
        if not isinstance(messages, list):
            _logger.error(
                "Initializer import returned an incomplete result for model '%s'.",
                self.model_name,
            )
            return False

        if messages:
            error_count = sum(
                1
                for message in messages
                if isinstance(message, dict) and message.get("type") == "error"
            )
            warning_count = sum(
                1
                for message in messages
                if isinstance(message, dict) and message.get("type") == "warning"
            )
            _logger.error(
                "Initializer import rejected for model '%s': messages=%d, "
                "errors=%d, warnings=%d, other=%d.",
                self.model_name,
                len(messages),
                error_count,
                warning_count,
                len(messages) - error_count - warning_count,
            )
            return False

        imported_ids = result.get("ids")
        if not isinstance(imported_ids, list):
            _logger.error(
                "Initializer import returned an incomplete success result for model '%s'.",
                self.model_name,
            )
            return False

        return True

    def _validate_mapping(self, mapping, file_header):
        validated_mapping = {}
        if not mapping:
            for key in file_header:
                validated_mapping[key] = key
        else:
            for field in mapping.items():
                if field[1] in file_header:
                    validated_mapping[field[0]] = field[1]
                else:
                    validated_mapping = {}
                    _logger.warning("Skipping file import, Field '" + field[1] + "' is missing")
                    break
        return validated_mapping

    def _pre_process(self, file_, mapping, filters_):
        self._external_id_cache = None
        if not isinstance(filters_, dict):
            filters_ = {}
        mapped_dict = []
        if not file_:
            return []
        if (not isinstance(file_, dict)) and (not isinstance(file_, list)):
            return file_
        file_header = file_[0].keys()
        mapping = self._validate_mapping(mapping, file_header)
        if not mapping:
            return []
        for dict_line in file_:
            mapped_row = {}
            to_map = False

            if (not filters_):
                to_map = True

            # Do not map row if filters applies
            for filter_key, filter_value in filters_.items():
                if filter_key in dict_line.keys():
                    filter_value = (
                        [filter_value]
                        if not isinstance(filter_value, list)
                        else filter_value
                    )
                    if dict_line[filter_key] in filter_value:
                        to_map = True

            # If the Line is not filtered out then we apply the mapping and add it
            if to_map:
                for key, value in mapping.items():
                    if value in dict_line.keys():
                        mapped_row[key] = dict_line.pop(value)
                
            if mapped_row:
                mapped_dict.append(mapped_row)

        if not mapped_dict:
            return []

        if self.field_rules:
            self._prime_rule_external_ids(mapped_dict, self.field_rules)
            mapped_dict = [
                self.apply_rules(mapped_row, self.field_rules)
                for mapped_row in mapped_dict
            ]

        # A rule such as NO_UPDATE can intentionally remove a field from only
        # the rows whose records already exist. A CSV import has one header for
        # every row, so mixing those rows with new records either raises in
        # DictWriter or incorrectly clears the protected field. Keep rows with
        # the same effective field set in one import batch instead.
        grouped_rows = {}
        for mapped_row in mapped_dict:
            fields = tuple(mapped_row.keys())
            grouped_rows.setdefault(fields, []).append(mapped_row)

        self.fields = next(iter(grouped_rows))
        if len(grouped_rows) == 1:
            return data_files.build_csv(mapped_dict)
        return [
            (fields, data_files.build_csv(rows))
            for fields, rows in grouped_rows.items()
        ]

    @staticmethod
    def _split_external_id(record_id):
        if not isinstance(record_id, str) or "." not in record_id:
            raise ValueError("Initializer rules require module-qualified external IDs")
        module, name = record_id.split(".", 1)
        if not module or not name:
            raise ValueError("Initializer rules require module-qualified external IDs")
        return module, name

    def _load_external_ids(self, record_ids):
        external_ids = {
            record_id
            for record_id in record_ids
            if isinstance(record_id, str) and record_id
        }
        if not external_ids:
            return {}

        pairs = sorted(self._split_external_id(record_id) for record_id in external_ids)
        cr = registry.cursor
        resolved = {}
        # PostgreSQL parses a row-value IN list recursively; one statement for a
        # whole catalogue exceeds its stack depth, so look the pairs up in chunks.
        for start in range(0, len(pairs), self.EXTERNAL_ID_LOOKUP_CHUNK):
            chunk = pairs[start:start + self.EXTERNAL_ID_LOOKUP_CHUNK]
            placeholders = ", ".join(["(%s, %s)"] * len(chunk))
            parameters = [value for pair in chunk for value in pair]
            query = (
                "SELECT module, name, res_id FROM ir_model_data "
                f"WHERE (module, name) IN ({placeholders});"
            )
            cr.execute(query, parameters)
            resolved.update(
                {
                    f"{row['module']}.{row['name']}": row["res_id"]
                    for row in cr.dictfetchall()
                }
            )
        return resolved

    def _prime_rule_external_ids(self, records, rules):
        external_ids = set()
        for record in records:
            for rule_field, rule_name in rules.items():
                if rule_name == "NO_UPDATE":
                    external_ids.add(record.get("id"))
                elif rule_name == "EXTERNAL_TO_INTERNAL_ID":
                    value = record.get(rule_field)
                    if isinstance(value, str):
                        external_id = data_files.extract_reference(value)
                        if external_id:
                            external_ids.add(external_id)
        self._external_id_cache = self._load_external_ids(external_ids)

    def _record_exist(self, record_id):
        if self._external_id_cache is None:
            self._external_id_cache = self._load_external_ids([record_id])
        res_id = self._external_id_cache.get(record_id)
        return [{"res_id": res_id}] if res_id is not None else False

    # Rule to delete a field that shouldn't be updated if found, from the record
    def _no_update_rule(self, record=None, field=None):
        if record is None:
            record = {}
        updated_record = dict(record)
        if not self._record_exist(record.get("id")):
            return record
        if field in record:
            updated_record.pop(field)
            return updated_record
        return record

    # Rule to replace a record referenced by external id with its internal id
    def _external_to_internal_id_rule(self, record=None, field=None):
        if record is None:
            record = {}
        updated_record = dict(record)
        field_origin_value = record.get(field)
        external_id = data_files.extract_reference(field_origin_value)
        if not external_id:
            return updated_record
        result = self._record_exist(external_id)
        if result:
            field_value = data_files.replace_reference(field_origin_value, str(result[0].get('res_id')))
            updated_record[field] = field_value
        return updated_record

    @staticmethod
    def _split_translations(file_content):
        """Removes `<field>:<lang>` columns, such as `name:ar_001`, and returns them as (id, field, lang, value).

        The native CSV import writes a translatable field in one language only, so the other languages are written
        afterwards on the same records through Odoo's own translation of that field.
        """
        translations = []
        if not isinstance(file_content, list):
            return translations
        for row in file_content:
            if not isinstance(row, dict):
                continue
            for column in [key for key in row if isinstance(key, str) and ":" in key]:
                field, lang = column.split(":", 1)
                value = row.pop(column)
                if field and lang and value:
                    translations.append((row.get("id"), field, lang, value))
        return translations

    def _write_translations(self, translations):
        env = registry.env
        for record_id, field, lang, value in translations:
            if not record_id:
                raise RuntimeError(
                    "Initializer translation for model " + self.model_name + " needs an external id"
                )
            record = env.ref(record_id, raise_if_not_found=False)
            if record is None or record._name != self.model_name:
                raise RuntimeError(
                    "Initializer translation target " + record_id + " is not a " + self.model_name
                )
            record.with_context(lang=lang).write({field: value})

    def load_(self):
        _logger.info("Loading files for model: " + self.model_name)
        for file_ in self.load_files(self.folder, self.model_name):
            file_content = data_files.get_file_content(file_, self.allowed_file_extensions)
            translations = self._split_translations(file_content)
            mapped_file = self._pre_process(file_content, self.field_mapping, self.filters)
            if (
                isinstance(mapped_file, list)
                and mapped_file
                and isinstance(mapped_file[0], tuple)
            ):
                import_batches = mapped_file
            else:
                import_batches = [(self.fields, mapped_file)]

            for fields, batch in import_batches:
                self.fields = fields
                if not self.load_file(batch):
                    raise RuntimeError(
                        "Initializer import failed for model "
                        + self.model_name
                        + " from "
                        + basename(file_)
                    )
            self._write_translations(translations)

            _logger.info("File loaded successfully: " + basename(file_))
            # The checksum marks the file as applied, so it must not outlive a
            # rolled-back import: write it only once the transaction commits.
            registry.cursor.postcommit.add(
                functools.partial(
                    data_files.create_checksum_file,
                    data_files.get_checksum_path(file_, self.model_name),
                    data_files.md5(file_),
                )
            )
