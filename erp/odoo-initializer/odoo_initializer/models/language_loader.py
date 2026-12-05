import logging

from ..utils.registry import registry

from .base_loader import BaseLoader

_logger = logging.getLogger(__name__)


class LanguageLoader(BaseLoader):
    folder = "language"
    model_name = "base.language.install"
    allowed_file_extensions = ".xml"
    filters = {}

    def load_file(self, file_):
        if not file_:
            return []
        env = registry.env
        model = env[self.model_name]
        language_codes = list(
            dict.fromkeys(lang.text for lang in file_ if getattr(lang, "text", None))
        )
        if not language_codes:
            return True
        languages = env["res.lang"].search(
            [("code", "in", language_codes), ("active", "=", False)]
        )
        if languages:
            model.create({"lang_ids": languages.ids}).lang_install()
        return True
