{
    "name": "SRX Hospital Claims",
    "summary": "Coverage, eligibility, authorization, claims, remittance and denial workflows",
    "version": "17.0.1.3.0",
    "category": "Accounting",
    "license": "AGPL-3",
    "author": "SEKMET Contributors",
    "depends": ["srx_hospital_finance"],
    "data": [
        "security/ir.model.access.csv",
        "views/claims_views.xml",
    ],
    "installable": True,
    "application": True,
    "post_init_hook": "post_init_hook",
}
