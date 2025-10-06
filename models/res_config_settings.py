from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Sync Configuration
    contact_sync_enabled = fields.Boolean(
        string='Enable Contact Sync',
        config_parameter='contact_sync.enabled',
        default=False
    )
    contact_sync_interval = fields.Integer(
        string='Sync Interval (Minutes)',
        config_parameter='contact_sync.interval',
        default=5,
        help='How often to sync contacts (in minutes)'
    )
    contact_sync_url = fields.Char(
        string='Source Odoo URL',
        config_parameter='contact_sync.source_url',
        help='Example: https://source.odoo.com'
    )
    contact_sync_db = fields.Char(
        string='Source Database',
        config_parameter='contact_sync.source_db'
    )
    contact_sync_username = fields.Char(
        string='Source Username',
        config_parameter='contact_sync.source_username'
    )
    contact_sync_password = fields.Char(
        string='Source Password',
        config_parameter='contact_sync.source_password'
    )

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        # Update cron interval when settings are saved
        self._update_cron_interval()

    def _update_cron_interval(self):
        """Update the cron job interval based on settings"""
        cron = self.env.ref('contact_sync.ir_cron_sync_contacts', raise_if_not_found=False)
        if cron:
            interval = self.contact_sync_interval or 5
            cron.write({
                'interval_number': interval,
                'active': self.contact_sync_enabled
            })

    def action_test_connection(self):
        """Test connection to source Odoo system"""
        import xmlrpc.client
        from odoo.exceptions import UserError
        from odoo import _
        
        try:
            if not all([self.contact_sync_url, self.contact_sync_db, 
                       self.contact_sync_username, self.contact_sync_password]):
                raise UserError(_('Please fill in all connection fields'))
            
            common = xmlrpc.client.ServerProxy(f'{self.contact_sync_url}/xmlrpc/2/common')
            uid = common.authenticate(
                self.contact_sync_db, 
                self.contact_sync_username,
                self.contact_sync_password, 
                {}
            )
            
            if uid:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Connection Successful'),
                        'message': _('Successfully connected to source Odoo system'),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise UserError(_('Authentication failed. Please check credentials.'))
        except Exception as e:
            raise UserError(_('Connection failed: %s') % str(e))

    def action_sync_now(self):
        """Trigger immediate sync"""
        from odoo.exceptions import UserError
        from odoo import _
        
        if not self.contact_sync_enabled:
            raise UserError(_('Please enable Contact Sync first'))
        
        # Get or create sync config from settings
        SyncConfig = self.env['contact.sync.config']
        config = SyncConfig.search([('name', '=', 'Settings Sync Config')], limit=1)
        
        if not config:
            config = SyncConfig.create({
                'name': 'Settings Sync Config',
                'source_url': self.contact_sync_url,
                'source_db': self.contact_sync_db,
                'source_username': self.contact_sync_username,
                'source_password': self.contact_sync_password,
                'active': True,
            })
        else:
            config.write({
                'source_url': self.contact_sync_url,
                'source_db': self.contact_sync_db,
                'source_username': self.contact_sync_username,
                'source_password': self.contact_sync_password,
            })
        
        # Run sync
        config.sync_contacts()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Sync Completed'),
                'message': _('Contact synchronization has been completed'),
                'type': 'success',
                'sticky': False,
            }
        }

