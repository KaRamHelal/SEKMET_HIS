import logging
import os

from .models.ir_actions_act_window import IrActionsActWindowLoader
from .models.ir_model_fields_loader import IrModelFieldsLoader
from .models.ir_model_fields_selection_loader import IrModelFieldsSelectionLoader
from .models.ir_ui_view_loader import IrUiViewLoader
from .models.oauth_loader import OAuthLoader
from .models.stock_location_route_loader import StockLocationRouteLoader
from .models.stock_picking_type_loader import StockPickingTypeLoader
from .models.ir_model_loader import IrModelLoader
from .utils import config
from .utils.registry import registry
from .utils.models_import import ModelsImport

from .models.country_loader import CountryLoader
from .models.partner_loader import PartnerLoader
from .models.company_loader import CompanyLoader
from .models.company_property_loader import CompanyPropertyLoader
from .models.stock_location_loader import StockLocationLoader
from .models.payment_term_loader import PaymentTermLoader
from .models.price_list_loader import PriceListLoader
from .models.account_loader import AccountLoader
from .models.journal_loader import JournalLoader
from .models.fiscal_position_loader import FiscalPositionLoader
from .models.product_category_loader import ProductCategoryLoader
from .models.product_loader import ProductLoader
from .models.product_variant_loader import ProductVariantLoader
from .models.system_parameter_loader import SystemParameterLoader
from .models.default_value_loader import DefaultValueLoader
from .models.currency_loader import CurrencyLoader
from .models.language_loader import LanguageLoader
from .models.decimal_precision_loader import DecimalPrecisionLoader
from .models.uom_loader import UOMLoader
from .models.setting_loader import SettingLoader
from .models.tax_loader import TaxLoader
from .models.warehouse_loader import WarehouseLoader
from .models.bom_loader import BomLoader
from .models.cash_rounding import CashRoundingLoader

_logger = logging.getLogger(__name__)


def apply_deployment_user_credentials():
    login = os.environ.get("ODOO_USER")
    password = os.environ.get("ODOO_PASSWORD")

    if not login and not password:
        _logger.info("Odoo deployment user credentials are not configured; skipping")
        return
    if not login or not password:
        raise RuntimeError("ODOO_USER and ODOO_PASSWORD must be configured together")

    user = registry.env.ref("base.user_admin", raise_if_not_found=False)
    if not user or len(user) != 1:
        raise RuntimeError("canonical Odoo application user base.user_admin is absent")

    user.sudo().write({"login": login, "password": password})
    _logger.info("Applied deployment credentials to canonical Odoo application user")


def start_init(cr):
    _logger.info("start initialization process")

    # loaders are ordered based on dependency to each others: partners carry
    # a language, pricelist rules reference product categories.

    registered_loaders = [
        SettingLoader,
        LanguageLoader,
        CurrencyLoader,
        CountryLoader,
        FiscalPositionLoader,
        PartnerLoader,
        CompanyLoader,
        AccountLoader,
        JournalLoader,
        PaymentTermLoader,
        UOMLoader,
        StockLocationLoader,
        ProductCategoryLoader,
        PriceListLoader,
        DefaultValueLoader,
        CompanyPropertyLoader,
        SystemParameterLoader,
        DecimalPrecisionLoader,
        TaxLoader,
        WarehouseLoader,
        BomLoader,
        CashRoundingLoader,
        OAuthLoader,
        StockPickingTypeLoader,
        StockLocationRouteLoader,
        IrActionsActWindowLoader,
        IrModelFieldsLoader,
        IrModelFieldsSelectionLoader,
        IrModelLoader,
        IrUiViewLoader,
        ProductVariantLoader,
        ProductLoader
    ]

    registry.initialize(cr)
    apply_deployment_user_credentials()
    for registered_loader in registered_loaders:
        loader = registered_loader()
        loader.load_()

        config.init = False

    _logger.info("load Initializer configurable loaders file")

    configurable_loaders = ModelsImport().get_iniz_config_file_models()

    for config_loader in configurable_loaders:
        loader = config_loader
        loader.load_()

    registry.clear()
    _logger.info("initialization done")
