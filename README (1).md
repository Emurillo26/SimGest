# SimGest

Sistema web de gestión de simulaciones desarrollado para **Escénica la Semilla S.A. / Simulactores**, empresa dedicada a la producción de simulaciones clínicas y corporativas con actores profesionales.

Proyecto desarrollado en el marco del curso **SC-702 Diseño y Desarrollo de Sistemas**, Universidad Fidélitas, III Cuatrimestre 2026 (continuación del proyecto iniciado en SC-603 Análisis y Modelado de Requerimientos).

Sitio en línea: https://simulactorescr.com

---

## 🧑‍💻 Equipo de Desarrollo — Grupo 2

| Nombre | Rol |
|---|---|
| Engel García Murillo | Project Manager / QA |
| Allison González Aguilar | UI/UX Designer |
| Jefry Goleath Arrieta | Full-Stack Lead |
| Dayana Castillo Villalobos | Business Analyst |

---

## 🛠️ Stack Tecnológico

| Capa | Tecnología |
|---|---|
| Backend | Python 3 / Django 5.1 |
| Frontend | Bootstrap 5 |
| Base de datos | PostgreSQL 16 |
| Reportes | ReportLab (PDF) y openpyxl (Excel) |
| Servidor de producción | Gunicorn + Nginx |
| Entorno de desarrollo | pgAdmin 4 / VS Code |
| Control de versiones | Git / GitHub |
| Gestión de proyecto | Azure DevOps (Boards, Backlogs, Sprints) |

---

## ▶️ Cómo ejecutar el sistema (desarrollo)

### 1. Requisitos

- Python 3.11 o superior
- PostgreSQL 16 (con pgAdmin 4 si se desea)
- Git

### 2. Descargar el proyecto

```bash
git clone https://github.com/Emurillo26/SimGest.git
cd SimGest
```

### 3. Crear el entorno virtual e instalar las dependencias

Windows (PowerShell):

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux o macOS:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Crear la base de datos

En PostgreSQL, crear una base de datos vacía (por ejemplo `simgest`) y un usuario con permisos sobre ella. Las tablas **no se crean a mano**: las crean las migraciones del paso 6.

### 5. Configurar las variables de entorno

Copiar `.env.example` a un archivo llamado `.env` en la raíz del proyecto y completar los valores:

| Variable | Qué es |
|---|---|
| `DB_NAME` | Nombre de la base de datos |
| `DB_USER` | Usuario de PostgreSQL |
| `DB_PASSWORD` | Contraseña de ese usuario |
| `DB_HOST` | Servidor de la base (por ejemplo `localhost`) |
| `DB_PORT` | Puerto (por defecto `5432`) |
| `DEBUG` | `True` en desarrollo |

El archivo `.env` contiene credenciales: **no se sube a GitHub** ni se comparte.

Correo electrónico: si no se configuran las variables `EMAIL_*`, los correos del sistema (por ejemplo los datos de acceso de un usuario nuevo) se muestran en la consola donde corre el servidor. Para envío real, ver `deploy/env.produccion.example`.

### 6. Crear las tablas y los datos iniciales

```bash
python manage.py migrate
```

Esto crea las tablas y carga los datos iniciales (roles, categorías, habilidades, escuelas y tarifas).

### 7. (Opcional) Cargar datos de prueba

```bash
python manage.py cargar_datos_prueba
```

Crea actores, clientes, solicitudes en todos los estados y pagos de ejemplo. Los usuarios de prueba terminan en `@demo.simulactores.test`; la contraseña de demostración está definida al inicio del archivo `simulactores/management/commands/cargar_datos_prueba.py`. Para borrar los datos de prueba y volver a crearlos: `python manage.py cargar_datos_prueba --reset`.

### 8. Iniciar el servidor

```bash
python manage.py runserver
```

Abrir http://127.0.0.1:8000 en el navegador.

### 9. Correr las pruebas automáticas

```bash
python manage.py test simulactores --noinput
```

---

## 🚀 Producción

Los archivos de despliegue están en la carpeta `deploy/`:

| Archivo | Para qué sirve |
|---|---|
| `env.produccion.example` | Plantilla de variables de entorno del servidor |
| `gunicorn-simgest.service` | Servicio de Gunicorn |
| `nginx-simgest.conf` | Configuración de Nginx |
| `actualizar.sh` | Actualiza el servidor: descarga cambios, instala dependencias, corre migraciones, recolecta archivos estáticos y reinicia Gunicorn |

---

## 🗄️ Base de datos

- La base se crea con `python manage.py migrate` (paso 6).
- `SimGest-DB/SimGest_DER_PostgreSQL.sql` es el script SQL del diseño de la base y debe regenerarse desde la base actual antes de la entrega final.

---

## 📄 Documentación

### SC-603 — Análisis y Modelado de Requerimientos
| Documento | Descripción |
|---|---|
| IN01 | Documento de Alcance y Aceptación |
| IN02 | Estudio de Factibilidad |
| AN01 | Especificación de Requerimientos |
| AN02 | Historias de Usuario (migradas a Azure DevOps) |
| DN01 | Documento de Arquitectura de Software |

### SC-702 — Diseño y Desarrollo de Sistemas
| Documento | Descripción |
|---|---|
| PL01 | Planificación y Preparación de Ambientes |
| Bitácoras de Sprint | Objetivo, backlog, historias e hitos de cada sprint |
| Checklist Ambiente | Verificación de instalación por integrante (Python, Django, PostgreSQL, Git, VS Code) |

La documentación está en la carpeta `docs/`.

---

## 👩‍🏫 Docente

MSc. Kimberly Quirós Quirós — SC-702 Diseño y Desarrollo de Sistemas

---

## 📁 Estructura del Repositorio

```
SimGest/
├── simgest/                  # Configuración del proyecto Django (settings, urls)
├── simulactores/             # Aplicación principal (modelos, vistas, plantillas, pruebas)
├── SimGest-DB/               # Script SQL de la base de datos (PostgreSQL)
├── SimGest-Mockup/           # Diseño visual / mockup de la aplicación
├── deploy/                   # Archivos de despliegue (Gunicorn, Nginx, actualizar.sh)
├── docs/                     # Documentación del proyecto
├── .env.example              # Plantilla de variables de entorno (copiar a .env)
├── .gitignore                # Archivos y carpetas excluidos del control de versiones
├── manage.py                 # Utilidad de administración de Django
├── requirements.txt          # Dependencias del proyecto
└── README.md                 # Este archivo
```
