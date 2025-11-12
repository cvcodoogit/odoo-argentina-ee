from odoo import models, api

class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.constrains('default_code')
    def _check_unique_default_code_variant(self):
        for rec in self:
            code = (rec.default_code or '').strip()
            if not code:
                continue
            norm = code.lower()
            # include archived
            domain = [('id', '!=', rec.id), ('default_code', '!=', False)]
            candidates = self.with_context(active_test=False).search(domain)
            for p in candidates:
                other = (p.default_code or '').strip().lower()
                if other and other == norm:
                    # raise functional error
                    from odoo.exceptions import ValidationError
                    raise ValidationError(
                        "La referencia interna '%s' ya existe en el producto: %s (ID %s)."
                        % (code, p.display_name or p.name, p.id)
                    )
