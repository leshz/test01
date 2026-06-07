from dotenv import load_dotenv

load_dotenv()

from .base import *

DEBUG = True
SESSION_COOKIE_SECURE = False

DATABASES['default'].update({'OPTIONS': {}})
