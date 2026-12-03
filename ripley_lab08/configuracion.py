"""La conexión a MySQL se lee del ambiente, sin claves en el código."""
import os
from urllib.parse import quote_plus

def url_base() -> str:
    env=os.environ.get('RIPLEY_DB_URL')
    if env:
        return env
    host=os.getenv('RIPLEY_DB_HOST','127.0.0.1')
    port=int(os.getenv('RIPLEY_DB_PORT','3306'))
    usuario=os.getenv('RIPLEY_DB_USER','root')
    clave=os.getenv('RIPLEY_DB_PASSWORD','')
    nombre=os.getenv('RIPLEY_DB_NAME','ripley_db')
    return f'mysql+pymysql://{quote_plus(usuario)}:{quote_plus(clave)}@{host}:{port}/{nombre}?charset=utf8mb4'
