{
    "name": "SRX Egypt ETA eReceipt",
    "summary": "Idempotent ETA eReceipt queue for hospital POS transactions",
    "version": "17.0.1.1.0",
    "category": "Accounting/Localizations",
    "license": "AGPL-3",
    "author": "SEKMET Contributors",
    "depends": ["l10n_eg_edi_eta", "point_of_sale", "srx_hospital_finance"],
    "data": [
        "security/ir.model.access.csv",
        "data/cron.xml",
        "views/eta_receipt_views.xml",
    ],
    "installable": True,
    "application": False,
}
