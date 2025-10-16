# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

class StockNegativeConfirmWizard(models.TransientModel):
    _name = "stock.negative.confirm.wizard"
    _description = "Confirmación de validación con stock negativo"

    picking_id = fields.Many2one("stock.picking", required=True, ondelete="cascade")
    note = fields.Text(readonly=True)
    line_ids = fields.One2many("stock.negative.confirm.wizard.line", "wizard_id", string="Faltantes")

    def action_accept(self):
        """Botón ACEPTAR: marcar flag en picking y dejar traza en chatter."""
        self.ensure_one()
        picking = self.picking_id.sudo()
        # Intentar usar el campo de Studio si existe; si no, usar el propio
        if "x_studio_acepta_stock_negativo" in picking._fields:
            picking.write({"x_studio_acepta_stock_negativo": True})
        else:
            picking.write({"accept_negative_ok": True})
            picking.write({"stock_ok": True})
        # Traza con detalle de faltantes
        body_lines = []
        for ln in self.line_ids:
            lot_txt = f" (lote: {ln.lot_id.name})" if ln.lot_id else ""
            body_lines.append(
                f"- {ln.product_id.display_name} en {ln.location_id.display_name}{lot_txt} | "
                f"Físico: {ln.available:g} | Necesario: {ln.needed:g} | Falta: {ln.deficit:g}"
            )
        body = _("El usuario aceptó validar con stock negativo.\n\n") + "\n".join(body_lines)
        picking.message_post(body=body, message_type="comment", subtype_xmlid="mail.mt_note")
        return {"type": "ir.actions.act_window_close"}

    def action_cancel(self):
        return {"type": "ir.actions.act_window_close"}


class StockNegativeConfirmWizardLine(models.TransientModel):
    _name = "stock.negative.confirm.wizard.line"
    _description = "Líneas del wizard de stock insuficiente"

    wizard_id = fields.Many2one("stock.negative.confirm.wizard", required=True, ondelete="cascade")
    product_id = fields.Many2one("product.product", string="Producto", required=True)
    location_id = fields.Many2one("stock.location", string="Ubicación origen", required=True)
    lot_id = fields.Many2one("stock.lot", string="Lote/Serie")
    available = fields.Float(string="Físico", digits="Product Unit of Measure")
    needed = fields.Float(string="Necesario", digits="Product Unit of Measure")
    deficit = fields.Float(string="Falta", digits="Product Unit of Measure")
