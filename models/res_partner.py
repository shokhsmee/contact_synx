from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    sync_ref = fields.Char(string='Sync Reference', 
                           help='Reference ID from source system',
                           index=True, copy=False)
