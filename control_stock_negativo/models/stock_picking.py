# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class StockPicking(models.Model):
    _inherit = "stock.picking"

    # Si ya tenés un booleano de Studio (x_studio_acepta_stock_negativo),
    # este campo propio no molesta. El wizard primero intenta escribir el de Studio.
    accept_negative_ok = fields.Boolean(
        string="Acepta validar con stock negativo",
        help="Marcado cuando el usuario acepta validar con stock insuficiente desde el wizard."
    )

    # Se marca en True cuando TODAS las líneas con demanda tienen stock suficiente
    # en su ubicación origen exacta (y lote si corresponde).
    stock_ok = fields.Boolean(
        string="Stock OK",
        help="Marcado automáticamente cuando todas las líneas con demanda tienen stock suficiente en su ubicación origen."
    )

    # ---------- Helpers ----------

    def _quant_available_at_location(self, product, location, company, lot=False):
        """Stock FÍSICO en la ubicación EXACTA (sin sububicaciones) y por lote si aplica."""
        Quant = self.env["stock.quant"].sudo()
        domain = [
            ("product_id", "=", product.id),
            ("location_id", "=", location.id),   # EXACTA
            ("company_id", "=", company.id),
        ]
        if lot:
            domain.append(("lot_id", "=", lot.id))
        qty = 0.0
        for q in Quant.search(domain):
            qty += (q.quantity or 0.0)
        return qty

    # ---------- Acción principal ----------

    def action_check_shortages_and_open_wizard(self):
        """
        Revisa stock por línea (ubicación ORIGEN exacta + producto + lote).
        - Si hay faltantes: pone stock_ok=False y abre wizard con Aceptar/Cancelar.
        - Si NO hay faltantes: pone stock_ok=True y muestra notificación “Stock OK”.
        NO valida automáticamente.
        """
        self.ensure_one()
        picking = self

        shortages = []
        lines_checked = 0  # cantidad de líneas con demanda (>0) que realmente evaluamos

        for line in picking.move_line_ids:
            src = line.location_id
            product = line.product_id
            lot = line.lot_id

            # Odoo 18 usa 'quantity'; por compatibilidad, si no está, usamos 'qty_done'
            qty_to_consume = line.quantity if "quantity" in line._fields else (line.qty_done or 0.0)
            if not qty_to_consume or qty_to_consume <= 0.0:
                continue  # nada que consumir en esta línea

            lines_checked += 1

            # Solo chequeamos contra stock físico si la ubicación origen es interna
            if not src or src.usage != "internal":
                # Para ubicaciones no internas (proveedor, producción, etc.) no generamos faltante local
                continue

            # Convertir a UoM base del producto (coherente con stock.quant)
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

        # Si no se chequeó ninguna línea con demanda, informamos y no tocamos el flag
        if lines_checked == 0:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Sin cantidades a consumir"),
                    "message": _("No hay cantidades positivas en las líneas para verificar."),
                    "sticky": False,
                    "type": "info",
                },
            }

        # Caso OK: todas las líneas con demanda tienen stock suficiente
        if not shortages:
            try:
                if "stock_ok" in self._fields:
                    self.write({"stock_ok": True})
                    self.write({"accept_negative_ok": True})
            except Exception:
                # No bloquear por errores de escritura del flag
                pass
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Stock OK"),
                    "message": _("Todas las líneas con demanda tienen stock suficiente."),
                    "sticky": False,
                    "type": "success",
                },
            }

        # Caso con faltantes: marcar stock_ok=False y abrir wizard con el detalle
        try:
            if "stock_ok" in self._fields:
                self.write({"stock_ok": False})
        except Exception:
            pass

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

        wiz = Wiz.create({
            "picking_id": picking.id,
            "line_ids": wiz_lines_vals,
            "note": _(
                "Se detectaron líneas con stock insuficiente.\n"
                "¿Deseás continuar y marcar que aceptás validar con stock negativo?"
            ),
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.negative.confirm.wizard",
            "view_mode": "form",
            "res_id": wiz.id,
            "target": "new",
        }

