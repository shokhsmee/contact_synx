{
    'name': 'Contact Sync',
    'version': '18.0.1.0.0',
    'category': 'Tools',
    'summary': 'Sync contacts between two Odoo systems',
    'description': """
        This module syncs contacts from another Odoo system.
        - Connects to external Odoo via XML-RPC
        - Syncs contacts every 5 minutes via cron job
        - Tracks sync status and last sync date
    """,
    'author': 'Shohjahon Obruyev',
    'depends': ['base', 'contacts'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'views/sync_config_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}