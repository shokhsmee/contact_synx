import xmlrpc.client
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SyncConfig(models.Model):
    _name = 'contact.sync.config'
    _description = 'Contact Sync Configuration'

    name = fields.Char(string='Configuration Name', required=True)
    source_url = fields.Char(string='Source Odoo URL', required=True, 
                             help='Example: https://source.odoo.com')
    source_db = fields.Char(string='Source Database', required=True)
    source_username = fields.Char(string='Source Username', required=True)
    source_password = fields.Char(string='Source Password', required=True)
    active = fields.Boolean(string='Active', default=True)
    last_sync_date = fields.Datetime(string='Last Sync Date', readonly=True)
    sync_status = fields.Text(string='Last Sync Status', readonly=True)
    company_ids = fields.Many2many('res.company', string='Companies to Sync',
                                   help='Leave empty to sync all companies')

    def test_connection(self):
        """Test connection to source Odoo system"""
        self.ensure_one()
        try:
            common = xmlrpc.client.ServerProxy(f'{self.source_url}/xmlrpc/2/common')
            uid = common.authenticate(self.source_db, self.source_username, 
                                     self.source_password, {})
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

    def sync_contacts(self):
        """Sync contacts from source Odoo system"""
        self.ensure_one()
        
        if not self.active:
            _logger.info('Sync config %s is inactive, skipping sync', self.name)
            return
        
        try:
            # Connect to source Odoo
            common = xmlrpc.client.ServerProxy(f'{self.source_url}/xmlrpc/2/common')
            uid = common.authenticate(self.source_db, self.source_username, 
                                     self.source_password, {})
            
            if not uid:
                raise UserError(_('Authentication failed'))
            
            models_proxy = xmlrpc.client.ServerProxy(f'{self.source_url}/xmlrpc/2/object')
            
            # Define fields to sync
            fields_to_read = [
                'name', 'email', 'phone', 'mobile', 'street', 'street2',
                'city', 'zip', 'country_id', 'state_id', 'website',
                'vat', 'company_type', 'is_company', 'parent_id',
                'function', 'comment', 'ref'
            ]
            
            # Build domain for company filter
            domain = []
            if self.company_ids:
                domain = [('company_id', 'in', self.company_ids.ids)]
            
            # Search contacts from source
            contact_ids = models_proxy.execute_kw(
                self.source_db, uid, self.source_password,
                'res.partner', 'search', [domain]
            )
            
            if not contact_ids:
                status_msg = f'Sync completed at {fields.Datetime.now()}\nNo contacts found to sync.'
                self.write({
                    'last_sync_date': fields.Datetime.now(),
                    'sync_status': status_msg
                })
                _logger.info('No contacts found to sync')
                return
            
            # Read contact data
            contacts = models_proxy.execute_kw(
                self.source_db, uid, self.source_password,
                'res.partner', 'read', [contact_ids], {'fields': fields_to_read}
            )
            
            synced_count = 0
            updated_count = 0
            error_count = 0
            
            for contact_data in contacts:
                try:
                    # Prepare contact values
                    vals = self._prepare_contact_values(contact_data)
                    
                    # Check if contact exists in destination system by sync_ref
                    existing_partner = self.env['res.partner'].search([
                        ('sync_ref', '=', str(contact_data['id']))
                    ], limit=1)
                    
                    if existing_partner:
                        # Update existing contact
                        existing_partner.write(vals)
                        updated_count += 1
                    else:
                        # Check if similar contact exists by email to avoid duplicates
                        if contact_data.get('email'):
                            duplicate = self.env['res.partner'].search([
                                ('email', '=', contact_data['email'])
                            ], limit=1)
                            if duplicate:
                                # Link existing contact with sync_ref
                                duplicate.write({
                                    'sync_ref': str(contact_data['id']),
                                    **vals
                                })
                                updated_count += 1
                                continue
                        
                        # Create new contact
                        vals['sync_ref'] = str(contact_data['id'])
                        self.env['res.partner'].create(vals)
                        synced_count += 1
                        
                except Exception as e:
                    _logger.error('Error syncing contact %s: %s', 
                                contact_data.get('name', 'Unknown'), str(e))
                    error_count += 1
            
            # Update sync status
            status_msg = f"""Sync completed at {fields.Datetime.now()}
- New contacts: {synced_count}
- Updated contacts: {updated_count}
- Errors: {error_count}
- Total processed: {len(contacts)}"""
            
            self.write({
                'last_sync_date': fields.Datetime.now(),
                'sync_status': status_msg
            })
            
            _logger.info('Contact sync completed: %s new, %s updated, %s errors',
                        synced_count, updated_count, error_count)
            
        except Exception as e:
            error_msg = f'Sync failed at {fields.Datetime.now()}: {str(e)}'
            self.write({'sync_status': error_msg})
            _logger.error('Contact sync failed: %s', str(e))
            raise

    def _prepare_contact_values(self, contact_data):
        """Prepare contact values for creation/update"""
        vals = {
            'name': contact_data.get('name', ''),
            'email': contact_data.get('email', False),
            'phone': contact_data.get('phone', False),
            'mobile': contact_data.get('mobile', False),
            'website': contact_data.get('website', False),
            'vat': contact_data.get('vat', False),
            'company_type': contact_data.get('company_type', 'person'),
            'is_company': contact_data.get('is_company', False),
            'function': contact_data.get('function', False),
            'comment': contact_data.get('comment', False),
            'ref': contact_data.get('ref', False),
        }
        
        # Handle address fields - Street
        if contact_data.get('street'):
            vals['street'] = contact_data['street']
        
        if contact_data.get('street2'):
            vals['street2'] = contact_data['street2']
        
        # Handle City
        if contact_data.get('city'):
            vals['city'] = contact_data['city']
        
        # Handle ZIP
        if contact_data.get('zip'):
            vals['zip'] = contact_data['zip']
        
        # Handle Country - IMPORTANT: Must be set before state
        if contact_data.get('country_id') and contact_data['country_id']:
            country_name = contact_data['country_id'][1] if isinstance(contact_data['country_id'], (list, tuple)) else contact_data['country_id']
            
            # Try to find country by name
            country = self.env['res.country'].search([
                ('name', '=', country_name)
            ], limit=1)
            
            # If not found, try by code (for cases like "US", "UZ", etc.)
            if not country and len(str(country_name)) <= 3:
                country = self.env['res.country'].search([
                    ('code', '=ilike', country_name)
                ], limit=1)
            
            if country:
                vals['country_id'] = country.id
                _logger.info('Mapped country: %s -> %s', country_name, country.name)
            else:
                _logger.warning('Country not found: %s', country_name)
        
        # Handle State - Only if country is set
        if contact_data.get('state_id') and contact_data['state_id'] and vals.get('country_id'):
            state_name = contact_data['state_id'][1] if isinstance(contact_data['state_id'], (list, tuple)) else contact_data['state_id']
            
            # Search for state by name and country
            state = self.env['res.country.state'].search([
                ('name', '=', state_name),
                ('country_id', '=', vals['country_id'])
            ], limit=1)
            
            # If not found, try case-insensitive search
            if not state:
                state = self.env['res.country.state'].search([
                    ('name', 'ilike', state_name),
                    ('country_id', '=', vals['country_id'])
                ], limit=1)
            
            if state:
                vals['state_id'] = state.id
                _logger.info('Mapped state: %s -> %s', state_name, state.name)
            else:
                _logger.warning('State not found: %s for country_id %s', state_name, vals['country_id'])
        
        return vals

    @api.model
    def cron_sync_contacts(self):
        """Cron job to sync contacts from all active configurations"""
        # Check if sync is enabled in settings
        ICP = self.env['ir.config_parameter'].sudo()
        sync_enabled = ICP.get_param('contact_sync.enabled', 'False') == 'True'
        
        if not sync_enabled:
            _logger.info('Contact sync is disabled in settings')
            return
        
        # Get settings-based config
        config = self.search([('name', '=', 'Settings Sync Config')], limit=1)
        if config and config.active:
            try:
                config.sync_contacts()
            except Exception as e:
                _logger.error('Settings sync failed: %s', str(e))
        
        # Sync other active configurations
        configs = self.search([('active', '=', True), ('name', '!=', 'Settings Sync Config')])
        for config in configs:
            try:
                config.sync_contacts()
            except Exception as e:
                _logger.error('Cron sync failed for config %s: %s', 
                            config.name, str(e))
