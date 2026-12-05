#!/usr/bin/env python3
"""Materialize the reviewed OCA/SRX technical-name links under erp/addons/.

Odoo takes an addon's *technical name* from its directory name, but the imported
repos do not agree on layout: some ship the addon in a correctly-named
subdirectory, others put __manifest__.py at the repo root. This script
materialises one directory per addon under the right name, as relative symlinks
so the source of truth stays the imported repo.

This is a physical link map, not the addon inventory. The existing application
component graph validates these links and owns the resolved assembly.
"""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "erp", "addons")

# technical_name -> (source path relative to repo root, in_ozone_distro, name evidence)
ADDONS = {
    # Ozone's odoo_initializer and SSO addons are deliberately absent here:
    # Maven filters their manifests and exports them through deploy/distro.
    # Publishing their raw source here exposes unresolved ${...} versions and
    # prevents Odoo from creating any registry. The other legacy Mekom addons
    # are neither selected nor valid parts of the golden finance surface.
    # OCA 17.0 finance/reporting stack. Every repository is squash-imported at
    # an exact SHA; these links select only the reviewed modules and their source deps.
    "date_range": ("erp/oca/server-ux/date_range", False, "OCA technical directory"),
    "report_xlsx": ("erp/oca/reporting-engine/report_xlsx", False, "OCA technical directory"),
    "report_xlsx_helper": ("erp/oca/reporting-engine/report_xlsx_helper", False, "OCA technical directory"),
    "mis_builder": ("erp/oca/mis-builder/mis_builder", False, "OCA technical directory"),
    "mis_builder_budget": ("erp/oca/mis-builder/mis_builder_budget", False, "OCA technical directory"),
    "account_financial_report": ("erp/oca/account-financial-reporting/account_financial_report", False, "OCA technical directory"),
    "account_tax_balance": ("erp/oca/account-financial-reporting/account_tax_balance", False, "OCA technical directory"),
    "partner_statement": ("erp/oca/account-financial-reporting/partner_statement", False, "OCA technical directory"),
    "mis_builder_cash_flow": ("erp/oca/account-financial-reporting/mis_builder_cash_flow", False, "OCA technical directory"),
    "mis_template_financial_report": ("erp/oca/account-financial-reporting/mis_template_financial_report", False, "OCA technical directory"),
    "account_asset_management": ("erp/oca/account-financial-tools/account_asset_management", False, "OCA technical directory"),
    "account_payroll_sheet_import": ("erp/oca/account-financial-tools/account_payroll_sheet_import", False, "OCA technical directory"),
    "account_credit_control": ("erp/oca/credit-control/account_credit_control", False, "OCA technical directory"),
    "account_financial_risk": ("erp/oca/credit-control/account_financial_risk", False, "OCA technical directory"),
    "sale_financial_risk": ("erp/oca/credit-control/sale_financial_risk", False, "OCA technical directory"),
    "account_due_list": ("erp/oca/account-payment/account_due_list", False, "OCA technical directory"),
    "account_payment_return": ("erp/oca/account-payment/account_payment_return", False, "OCA technical directory"),
    "partner_aging": ("erp/oca/account-payment/partner_aging", False, "OCA technical directory"),
    # SEKMET hospital extensions live in the same addon tree and image.
    "srx_hospital_finance": ("erp/srx-addons/srx_hospital_finance", False, "SEKMET first-party addon"),
    "srx_hospital_claims": ("erp/srx-addons/srx_hospital_claims", False, "SEKMET first-party addon"),
    "srx_l10n_eg_ereceipt": ("erp/srx-addons/srx_l10n_eg_ereceipt", False, "SEKMET first-party addon"),
}

# Reference-only donor source is under source-material/bahmni/erp and is never
# considered while constructing the active Odoo addons path.


def main():
    os.makedirs(OUT, exist_ok=True)
    # Drop links we no longer generate, leave anything else alone.
    for n in os.listdir(OUT):
        p = os.path.join(OUT, n)
        if os.path.islink(p) and n not in ADDONS:
            os.unlink(p); print("removed stale link", n)

    bad = 0
    for name, (src, _distro, _why) in sorted(ADDONS.items()):
        abs_src = os.path.join(ROOT, src)
        if not os.path.isfile(os.path.join(abs_src, "__manifest__.py")):
            print(f"ERROR: {src} has no __manifest__.py", file=sys.stderr); bad += 1; continue
        link = os.path.join(OUT, name)
        target = os.path.relpath(abs_src, OUT)
        if os.path.islink(link):
            if os.readlink(link) == target:
                print(f"  ok      {name} -> {target}"); continue
            os.unlink(link)
        elif os.path.isfile(link):
            # Git uses this representation when core.symlinks is false.
            with open(link, encoding="utf-8") as stream:
                pointer = stream.read()
            if "\n" not in pointer and pointer == target:
                print(f"  ok      {name} -> {target} (Git pointer representation)"); continue
            print(f"ERROR: {link} is not the expected Git link pointer", file=sys.stderr); bad += 1; continue
        elif os.path.exists(link):
            print(f"ERROR: {link} exists and is not a symlink", file=sys.stderr); bad += 1; continue
        os.symlink(target, link)
        print(f"  linked  {name} -> {target}")

    print(f"\n{len(ADDONS)} addons on the path, "
          "resolved inventory owned by deploy/application-component-lock.json")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
