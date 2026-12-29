"""ChargeScope：GB/T 27930.2—2024 离线回放工具。"""

import os

PROJECT = 'ChargeScope'
AUTHOR = 'Miki-Hunter'
REPOSITORY = 'https://github.com/Miki-Hunter/ChargeScope'
ATTRIBUTION = f'{PROJECT} · 作者 {AUTHOR}'
__version__ = os.environ.get('CHARGESCOPE_BUILD_VERSION','1.0.0').lstrip('vV')
RELEASE_VERSION = f'V{__version__}'
RELEASE_TAG = f'v{__version__}'
