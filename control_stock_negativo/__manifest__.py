# -*- coding: utf-8 -*-
{
    "name": "Control Stock Negativo",
    "summary": "Valida Sock Negativo en Stock.Picking",
    "version": "18.0.1.0.0",
    "author": "Dynetis",
    "website": "",
    "license": "LGPL-3",
    "depends": ["stock", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "views/stock_negative_confirm_wizard_views.xml",
        "views/stock_picking_views.xml",
    ],
    "application": False,
    "installable": True,
}
