# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

class StockPicking(models.Model):
    _inherit = "stock.picking"

    # Campo propio por si no existiera el de Studio.
    accept_negative_ok = fields.Boolean(
        string="Acepta validar con stock negativo",
        help="Marcado cuando el usuario acepta validar con stock insuficiente desde el wizard."
    )

    stock_ok = fields.Boolean(
        string="Stock OK",
        help="Marcado automáticamente cuando todas las líneas del picking tienen stock suficiente en su ubicación origen."
    )

    def _quant_available_at_location(self, product, location, company, lot=False):
        """Stock FÍSICO en la ubicación EXACTA (sin sububicaciones)."""
        Quant = self.env["stock.quant"].sudo()
        domain = [
            ("product_id", "=", product.id),
            ("location_id", "=", location.id),
            ("company_id", "=", company.id),
        ]
        if lot:
            domain.append(("lot_id", "=", lot.id))
        qty = 0.0
        for q in Quant.search(domain):
            qty += (q.quantity or 0.0)
        return qty

    def action_check_shortages_and_open_wizard(self):
        """Botón/Acción: revisa stock por línea. Si hay faltantes, abre wizard con Aceptar/Cancelar.
        Si no hay faltantes, notifica. NO valida automáticamente.
        """
        self.ensure_one()
        picking = self

        # Construir faltantes por línea (ubicación ORIGEN exacta + producto + lote)
        shortages = []
        for line in picking.move_line_ids:
            src = line.location_id
            if not src or src.usage != "internal":
                continue

            product = line.product_id
            lot = line.lot_id
            # Odoo 18 usa line.quantity; fallback a qty_done por seguridad
            qty_to_consume = line.quantity if "quantity" in line._fields else (line.qty_done or 0.0)
            if not qty_to_consume or qty_to_consume <= 0.0:
                continue

            # Convertir a UoM base del producto (coherente con quants)
            qty_base = line.product_uom_id._compute_quantity(
                qty_to_consume, product.uom_id, rounding_method="HALF-UP"
            )
            available = self._quant_available_at_location(product, src, picking.company_id, lot)

            if qty_base > (available + 1e-6):
                shortages.append({
                    "product": product,
                    "location": src,
                    "lot": lot,
                    "available": available,
                    "needed": qty_base,
                    "deficit": qty_base - available,
                })

        if not shortages:
            # Sin faltantes → marcar Stock OK y avisar
            try:
                self.write({'stock_ok': True})
            except Exception:
                pass
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Stock OK"),
                    "message": _("Todas las líneas tienen stock suficiente en su ubicación origen."),
                    "sticky": False,
                    "type": "success",
                },
            }

        # Crear wizard y líneas
        Wiz = self.env["stock.negative.confirm.wizard"].sudo()
        wiz_lines_vals = []
        for item in shortages:
            wiz_lines_vals.append((0, 0, {
                "product_id": item["product"].id,
                "location_id": item["location"].id,
                "lot_id": item["lot"].id if item["lot"] else False,
                "available": item["available"],
                "needed": item["needed"],
                "deficit": item["deficit"],
            }))

                    # Hay faltantes: aseguramos Stock OK en False
        try:
            self.write({'stock_ok': False})
        except Exception:
            pass

        wiz = Wiz.create({
            "picking_id": picking.id,
            "line_ids": wiz_lines_vals,
            "note": _("Se detectaron líneas con stock insuficiente.\n"
                        "¿Deseás continuar y marcar que aceptás validar con stock negativo?"),
        })

        # Abrir el wizard modal
        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.negative.confirm.wizard",
            "view_mode": "form",
            "res_id": wiz.id,
            "target": "new",
        }
