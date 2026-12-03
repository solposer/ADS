"""Genera SQLite local de demostración a partir de los scripts MySQL originales.
No modifica MySQL. Se utiliza solo para demostración o pruebas offline.
"""
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parent

def separar_sql(contenido: str):
    """Divide CREATE/INSERT sin cortar textos entre comillas ni comentarios SQL."""
    buffer = []
    comilla = None
    comentario = False
    i = 0
    while i < len(contenido):
        c = contenido[i]
        sig = contenido[i+1] if i+1 < len(contenido) else ''
        if comentario:
            if c == "\n":
                comentario = False
                buffer.append(c)
            i += 1
            continue
        if comilla:
            buffer.append(c)
            if c == "\\":
                if sig:
                    buffer.append(sig)
                    i += 2
                    continue
            if c == comilla:
                if sig == comilla:
                    buffer.append(sig)
                    i += 2
                    continue
                comilla = None
            i += 1
            continue
        if c == "-" and sig == "-" and (i+2 == len(contenido) or contenido[i+2].isspace()):
            comentario = True
            i += 2
            continue
        if c == "#":
            comentario = True
            i += 1
            continue
        if c in ("'", '"', '`'):
            comilla = c
            buffer.append(c)
            i += 1
            continue
        if c == ";":
            sentencia = "".join(buffer).strip()
            if sentencia:
                yield sentencia
            buffer.clear()
            i += 1
            continue
        buffer.append(c)
        i += 1
    if comilla:
        raise ValueError("El archivo SQL contiene una cadena sin cerrar.")
    sentencia = "".join(buffer).strip()
    if sentencia:
        yield sentencia



def generar(ruta=None):
    destino = Path(ruta) if ruta else ROOT / 'ripley_demo.db'
    ddl = (ROOT / 'base_datos/01_creacion_mysql.sql').read_text(encoding='utf-8')
    inserts = (ROOT / 'base_datos/02_insercion_mysql.sql').read_text(encoding='utf-8')
    if destino.exists():
        raise FileExistsError('El archivo de demostración ya existe; no se sobreescribe: '+str(destino))
    tablas = re.findall(r'CREATE TABLE\s+(\w+)\s*\((.*?)\)\s*ENGINE=InnoDB\s*;', ddl, flags=re.S|re.I)
    if len(tablas) != 20:
        raise ValueError(f'Se esperaban 20 tablas, encontradas {len(tablas)}')
    estructura=[]
    for nombre,cuerpo in tablas:
        cuerpo = re.sub(r'\bINT\s+AUTO_INCREMENT\s+PRIMARY KEY\b', 'INTEGER PRIMARY KEY AUTOINCREMENT', cuerpo, flags=re.I)
        estructura.append(f'CREATE TABLE {nombre} ({cuerpo});')
    try:
        cn=sqlite3.connect(destino)
        cn.execute('PRAGMA foreign_keys=ON')
        cn.executescript('\n'.join(estructura))
        # Sentencias INSERT generadas en el laboratorio anterior.
        sql_inserts=[q for q in separar_sql(inserts) if q.upper().startswith('INSERT INTO')]
        if len(sql_inserts) < 20:
            raise ValueError(f'La inserción debe tener 20 bloques, se encontraron {len(sql_inserts)}')
        cn.executescript(';\n'.join(sql_inserts)+';')
        problemas=cn.execute('PRAGMA foreign_key_check').fetchall()
        if problemas:raise ValueError(f'Claves foráneas incorrectas: {problemas[:5]}')
        datos={t[0]:cn.execute(f'SELECT COUNT(*) FROM {t[0]}').fetchone()[0] for t in tablas}
        if any(v<=0 for v in datos.values()):raise ValueError(f'Tablas vacías: {datos}')
        print('DEMO CREADA', destino, 'TABLAS',len(datos),'REGISTROS',sum(datos.values()))
        cn.close()
        return destino
    except Exception:
        cn.close()
        if destino.exists():destino.unlink()
        raise

if __name__=='__main__':generar()
