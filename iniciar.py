"""Iniciador visual del Laboratorio 10.
Modo demostración offline y modo MySQL conectado. Nunca elimina datos sin confirmación.
"""
from pathlib import Path
from urllib.parse import quote_plus
import argparse
import os
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk,messagebox

from server import crear_servidor,ROOT
from generar_demo import generar, separar_sql

class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Ripley Perú · Laboratorio 10')
        self.geometry('600x545');self.resizable(False,False)
        self.configure(bg='#f6f3fb')
        self.url=None
        tk.Label(self,text='RIPLEY    /    CENTRO LOGÍSTICO',fg='white',bg='#321654',pady=22,
                 font=('Arial',17,'bold')).pack(fill='x')
        form=ttk.Frame(self,padding=24);form.pack(fill='both',expand=True)
        ttk.Label(form,text='Iniciar la plataforma de gestión y dashboards',font=('Arial',12,'bold')).pack(anchor='w',pady=(0,14))
        self.modo=tk.StringVar(value='demo')
        ttk.Radiobutton(form,text='Modo demostración (base local, funciona sin MySQL)',variable=self.modo,value='demo',command=self.toggle).pack(anchor='w',pady=3)
        ttk.Radiobutton(form,text='Conectar a MySQL (base ripley_db del proyecto)',variable=self.modo,value='mysql',command=self.toggle).pack(anchor='w',pady=3)
        self.mysqlpanel=ttk.Frame(form);self.mysqlpanel.pack(fill='x',pady=(16,6))
        defaults=[('Servidor','host','127.0.0.1'),('Puerto','port','3306'),('Usuario','user','root'),('Contraseña','password',''),('Base de datos','database','ripley_db')]
        self.entries={}
        for label,key,value in defaults:
            row=ttk.Frame(self.mysqlpanel);row.pack(fill='x',pady=4)
            ttk.Label(row,text=label,width=19).pack(side='left')
            var=tk.StringVar(value=value);self.entries[key]=var
            ttk.Entry(row,textvariable=var,show='*' if key=='password' else '').pack(side='left',fill='x',expand=True)
        ttk.Button(form,text='ABRIR SISTEMA',command=self.abrir).pack(fill='x',pady=(15,7))
        ttk.Button(form,text='Inicializar 20 tablas y datos en MySQL',command=self.cargar).pack(fill='x')
        ttk.Label(form,text='La inicialización sobrescribe las tablas de ripley_db solo con confirmación.',
                  foreground='#9b4860',font=('Arial',9)).pack(anchor='w',pady=10)
        self.toggle()

    def toggle(self):
        if self.modo.get()=='demo':
            for child in self.mysqlpanel.winfo_children():child.pack_forget()
        else:
            for child in self.mysqlpanel.winfo_children():child.pack(fill='x',pady=4)

    def datos(self):
        d={k:v.get().strip() for k,v in self.entries.items()}
        if d['database']!='ripley_db':raise ValueError('La base del proyecto debe llamarse ripley_db.')
        if not d['port'].isdigit() or int(d['port'])<1 or int(d['port'])>65535:raise ValueError('Puerto inválido.')
        if not d['host'] or not d['user']:raise ValueError('Indique servidor y usuario.')
        return d

    def mysql_url(self):
        d=self.datos()
        return f"mysql+pymysql://{quote_plus(d['user'])}:{quote_plus(d['password'])}@{d['host']}:{d['port']}/{d['database']}?charset=utf8mb4"

    def abrir(self):
        try:
            if self.modo.get()=='mysql':self.url=self.mysql_url()
            else:
                if not (ROOT/'ripley_demo.db').exists():generar()
                self.url='sqlite:///'+str(ROOT/'ripley_demo.db')
            # Prueba la conexión antes de cerrar la ventana.
            from server import Aplicacion
            db=Aplicacion(self.url);db.bd.cerrar()
            self.destroy()
        except Exception as exc:messagebox.showerror('No se pudo iniciar',str(exc),parent=self)

    def cargar(self):
        try:
            if self.modo.get()!='mysql':
                raise ValueError('Seleccione la opción MySQL antes de inicializar.')
            d=self.datos()
            if not messagebox.askyesno('Confirmar reemplazo de base','Se recrearán las 20 tablas de ripley_db y se reemplazarán sus registros. ¿Continuar?',parent=self):return
            import pymysql
            cn=pymysql.connect(host=d['host'],user=d['user'],password=d['password'],port=int(d['port']),charset='utf8mb4',autocommit=True,connect_timeout=8)
            try:
                with cn.cursor() as cur:
                    # Nunca reiniciar la operación si ya se cargaron históricos del futuro Lab.
                    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name='insumo_historico'",(d['database'],))
                    if cur.fetchone()[0]:
                        cur.execute('SELECT COUNT(*) FROM ripley_db.insumo_historico')
                        if cur.fetchone()[0]>0:
                            raise ValueError('Ya existen insumos históricos. Exporte y respalde los datos antes de reiniciar la base de prácticas.')
                    for archivo in ('01_creacion_mysql.sql','02_insercion_mysql.sql'):
                        sql=(ROOT/'base_datos'/archivo).read_text(encoding='utf-8-sig')
                        for sent in separar_sql(sql):cur.execute(sent)
            finally:cn.close()
            from server import Aplicacion
            x=Aplicacion(self.mysql_url());x.bd.cerrar()
            messagebox.showinfo('Base lista','20 tablas con datos sintéticos. Ahora puede abrir la plataforma en MySQL.',parent=self)
        except Exception as exc:messagebox.showerror('Inicialización',str(exc),parent=self)

def servir(url,port=8765):
    srv=crear_servidor(url,port)
    print('Ripley Lab 10: http://127.0.0.1:'+str(port))
    threading.Timer(.6,lambda:webbrowser.open('http://127.0.0.1:'+str(port))).start()
    try:srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:srv.server_close()

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--demo',action='store_true');a.add_argument('--port',type=int,default=8765)
    args=a.parse_args()
    if args.demo:
        servir('sqlite:///'+str(ROOT/'ripley_demo.db'),args.port)
    else:
        gui=Launcher();gui.mainloop()
        if gui.url:servir(gui.url,args.port)
