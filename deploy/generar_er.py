#!/usr/bin/env python3
"""
Genera el diagrama entidad-relación (ER) leyendo directamente la base
PostgreSQL (information_schema / pg_catalog). No usa los modelos de Django.

Uso (desde la raíz del proyecto, con el entorno virtual activado):

    python deploy/generar_er.py                  # compacto: PK, FK y campos principales
    python deploy/generar_er.py --completo       # todas las columnas
    python deploy/generar_er.py --todas          # incluye tablas internas de Django (auth_*, django_*)
    python deploy/generar_er.py --salida /tmp/er # carpeta de salida (por defecto: ./er_salida)

Lee DB_NAME, DB_USER, DB_PASSWORD, DB_HOST y DB_PORT del archivo .env
(o de variables de entorno), igual que el sistema.

Genera:
    SimGest_ER.dot   fuente Graphviz
    SimGest_ER.mmd   Mermaid (se puede pegar en https://mermaid.live)
    SimGest_ER.png   imagen   (solo si Graphviz está instalado: sudo apt install graphviz)
    SimGest_ER.svg   vectorial (idem)
"""
import argparse
import os
import shutil
import subprocess
import sys
from collections import defaultdict
from html import escape

try:
    from decouple import AutoConfig
    config = AutoConfig(search_path=os.getcwd())
except Exception:  # sin python-decouple: solo variables de entorno
    def config(clave, default=None, cast=None):
        v = os.environ.get(clave, default)
        return cast(v) if (cast and v is not None) else v

try:
    import psycopg2
except ImportError:
    sys.exit('Falta psycopg2. Active el entorno virtual: pip install -r requirements.txt')

PREFIJO = 'simulactores_'
INTERNAS = ('django_', 'auth_')

Q_TABLAS = """
    SELECT table_name FROM information_schema.tables
    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
    ORDER BY table_name"""
Q_COLUMNAS = """
    SELECT table_name, column_name, data_type, is_nullable
    FROM information_schema.columns WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position"""
Q_PK = """
    SELECT tc.table_name, kcu.column_name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
      ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
    WHERE tc.table_schema = 'public' AND tc.constraint_type = 'PRIMARY KEY'"""
Q_FK = """
    SELECT cl.relname AS tabla, a.attname AS columna, rf.relname AS referencia,
           (SELECT EXISTS (SELECT 1 FROM pg_index i
                           WHERE i.indrelid = c.conrelid AND i.indisunique
                             AND i.indnatts = 1 AND i.indkey[0] = a.attnum)) AS unica
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_class rf ON rf.oid = c.confrelid
    JOIN pg_namespace n ON n.oid = cl.relnamespace
    JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
    WHERE c.contype = 'f' AND n.nspname = 'public'
    ORDER BY cl.relname, a.attname"""


def leer_esquema(cx):
    cur = cx.cursor()
    cur.execute(Q_TABLAS); tablas = [r[0] for r in cur.fetchall()]
    cols = defaultdict(list)
    cur.execute(Q_COLUMNAS)
    for t, c, tipo, nulo in cur.fetchall():
        cols[t].append((c, tipo, nulo == 'YES'))
    pks = defaultdict(set)
    cur.execute(Q_PK)
    for t, c in cur.fetchall():
        pks[t].add(c)
    fks = []
    cur.execute(Q_FK)
    for t, c, ref, unica in cur.fetchall():
        fks.append((t, c, ref, bool(unica)))
    return tablas, cols, pks, fks


def nombre(t, quitar=True):
    return t[len(PREFIJO):] if quitar and t.startswith(PREFIJO) else t


def filtrar(tablas, fks, todas):
    if not todas:
        tablas = [t for t in tablas if not t.startswith(INTERNAS)]
    s = set(tablas)
    return tablas, [f for f in fks if f[0] in s and f[2] in s]


def columnas_visibles(t, cols, pks, fks, completo, maximo=6):
    fkcols = {c for (tt, c, _, _) in fks if tt == t}
    todas = cols[t]
    if completo:
        return todas
    clave = [x for x in todas if x[0] in pks[t] or x[0] in fkcols]
    otras = [x for x in todas if x not in clave][:max(0, maximo - len(clave))]
    return [x for x in todas if x in clave or x in otras]


def generar_dot(tablas, cols, pks, fks, completo):
    fkcols = defaultdict(set)
    for t, c, _, _ in fks:
        fkcols[t].add(c)
    d = ['digraph ER {',
         'rankdir=TB; nodesep=0.3; ranksep=0.7; splines=true; bgcolor=white; pad=0.2;',
         'node [shape=plain, fontname="Liberation Sans", fontsize=12];',
         'edge [fontname="Liberation Sans", fontsize=10, color="#475569", dir=both, arrowtail=crow, arrowhead=tee];']
    for t in tablas:
        filas = []
        for c, tipo, nulo in columnas_visibles(t, cols, pks, fks, completo):
            marca = ' PK' if c in pks[t] else (' FK' if c in fkcols[t] else '')
            filas.append('<TR><TD ALIGN="LEFT" BORDER="0" CELLPADDING="2">%s%s'
                         ' <FONT COLOR="#64748b" POINT-SIZE="9">%s</FONT></TD></TR>'
                         % (escape(c), marca, escape(tipo)))
        total = len(cols[t])
        if not completo and total > len(columnas_visibles(t, cols, pks, fks, completo)):
            filas.append('<TR><TD ALIGN="LEFT" BORDER="0"><I>…</I></TD></TR>')
        d.append('"%s" [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" COLOR="#334155">'
                 '<TR><TD BGCOLOR="#bfdbfe" CELLPADDING="5"><B>%s</B></TD></TR><HR/>%s</TABLE>>];'
                 % (t, escape(nombre(t)), ''.join(filas)))
    for t, c, ref, unica in fks:
        cola = 'tee' if unica else 'crow'
        d.append('"%s" -> "%s" [arrowtail=%s, label="%s"];' % (t, ref, cola, escape(c)))
    d.append('}')
    return '\n'.join(d)


def generar_mermaid(tablas, cols, pks, fks, completo):
    fkcols = defaultdict(set)
    for t, c, _, _ in fks:
        fkcols[t].add(c)
    m = ['erDiagram']
    for t, c, ref, unica in fks:
        rel = '||--||' if unica else '}o--||'
        m.append('    %s %s %s : "%s"' % (nombre(t), rel, nombre(ref), c))
    for t in tablas:
        m.append('    %s {' % nombre(t))
        for c, tipo, _ in columnas_visibles(t, cols, pks, fks, completo):
            tipo = tipo.replace(' ', '_')
            marca = ' PK' if c in pks[t] else (' FK' if c in fkcols[t] else '')
            m.append('        %s %s%s' % (tipo, c, marca))
        m.append('    }')
    return '\n'.join(m)


def main():
    ap = argparse.ArgumentParser(description='Genera el diagrama ER desde PostgreSQL')
    ap.add_argument('--completo', action='store_true', help='mostrar todas las columnas')
    ap.add_argument('--todas', action='store_true', help='incluir tablas internas de Django')
    ap.add_argument('--salida', default='er_salida', help='carpeta de salida')
    a = ap.parse_args()

    try:
        cx = psycopg2.connect(dbname=config('DB_NAME'), user=config('DB_USER'),
                              password=config('DB_PASSWORD'), host=config('DB_HOST', default='localhost'),
                              port=config('DB_PORT', default='5432'))
    except Exception as e:
        sys.exit('No se pudo conectar a PostgreSQL: %s\nRevise el archivo .env (DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT).' % e)

    tablas, cols, pks, fks = leer_esquema(cx)
    cx.close()
    tablas, fks = filtrar(tablas, fks, a.todas)
    if not tablas:
        sys.exit('La base no tiene tablas en el esquema public. ¿Corrió python manage.py migrate?')

    os.makedirs(a.salida, exist_ok=True)
    dot = os.path.join(a.salida, 'SimGest_ER.dot')
    open(dot, 'w', encoding='utf-8').write(generar_dot(tablas, cols, pks, fks, a.completo))
    open(os.path.join(a.salida, 'SimGest_ER.mmd'), 'w', encoding='utf-8').write(
        generar_mermaid(tablas, cols, pks, fks, a.completo))
    print('Tablas: %d · relaciones: %d' % (len(tablas), len(fks)))
    print('Generado:', dot, 'y SimGest_ER.mmd')

    if shutil.which('dot'):
        for fmt, extra in (('png', ['-Gdpi=170']), ('svg', [])):
            subprocess.run(['dot', '-T' + fmt] + extra + [dot, '-o',
                           os.path.join(a.salida, 'SimGest_ER.' + fmt)], check=True)
        print('Imágenes: SimGest_ER.png y SimGest_ER.svg en', a.salida)
    else:
        print('Graphviz no está instalado: sudo apt install graphviz  (y vuelva a correr el script),')
        print('o pegue SimGest_ER.mmd en https://mermaid.live para obtener la imagen.')


if __name__ == '__main__':
    main()
