from odoo import models, api

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.constrains('default_code')
    def _check_unique_default_code_template(self):
        # Validar también al editar desde la plantilla
        for rec in self:
            code = (rec.default_code or '').strip()
            if not code:
                continue
            norm = code.lower()
            # Buscar en variantes, incluyendo archivados
            Product = self.env['product.product'].with_context(active_test=False)
            candidates = Product.search([('default_code', '!=', False)])
            for p in candidates:
                # Evitar colisionar con sus propias variantes
                if p.product_tmpl_id.id == rec.id:
                    continue
                other = (p.default_code or '').strip().lower()
                if other and other == norm:
                    from odoo.exceptions import ValidationError
                    raise ValidationError(
                        "La referencia interna '%s' ya existe en el producto: %s (ID %s)."
                        % (code, p.display_name or p.name, p.id)
                    )
