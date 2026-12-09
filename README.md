[README.md](https://github.com/user-attachments/files/36101410/README.md)
<div align="center">

<img src="simulactores/static/simulactores/img/logo-simulactores.svg" alt="Logo de Simulactores" width="160">

# SimGest

### Sistema web de gestión de simulaciones para **Escénica la Semilla S.A. / Simulactores**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.1-092E20?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-7952B3?logo=bootstrap&logoColor=white)
![Curso](https://img.shields.io/badge/SC--702-Universidad%20Fid%C3%A9litas-8C1D2F)

**🌐 [simulactorescr.com](https://simulactorescr.com)**

</div>

---

## 📌 Contenido

1. [Sobre el proyecto](#-sobre-el-proyecto)
2. [Qué hace el sistema](#-qué-hace-el-sistema)
3. [Equipo](#-equipo-de-desarrollo--grupo-2)
4. [Tecnologías](#️-tecnologías)
5. [Cómo ejecutarlo](#️-cómo-ejecutar-el-sistema-desarrollo)
6. [Producción](#-producción)
7. [Base de datos](#️-base-de-datos)
8. [Documentación](#-documentación)
9. [Estructura del repositorio](#-estructura-del-repositorio)

---

## 🎭 Sobre el proyecto

**Simulactores** produce simulaciones clínicas y corporativas con actores profesionales. SimGest reemplaza el manejo manual de solicitudes, actores, horarios y pagos por una plataforma web con roles diferenciados.

Proyecto desarrollado en el curso **SC-702 Diseño y Desarrollo de Sistemas**, Universidad Fidélitas, III Cuatrimestre 2026, como continuación del trabajo iniciado en **SC-603 Análisis y Modelado de Requerimientos**.

---

## ✨ Qué hace el sistema

| Rol | Qué puede hacer |
|---|---|
| 🧑‍💼 **Cliente** | Crear solicitudes de simulación con escuela, fecha, modalidad y documentos; ver el estado de cada solicitud; recibir notificaciones |
| 🎬 **Actor** | Registrar su disponibilidad por franjas, vacaciones y atajos; confirmar simulaciones asignadas; consultar sus horas y pagos |
| 🛠️ **Administrador** | Revisar y aprobar solicitudes, asignar actores, gestionar usuarios, tarifas y pagos, y ver reportes por escuela y por período |
| 💼 **Contador** | Consultar pagos a actores |

### Flujo de una solicitud

```mermaid
flowchart LR
    A([Pendiente]) --> B([En Revisión])
    B --> C([Aprobada])
    C --> D([Actor Asignado])
    D --> E([Confirmada])
    E --> F([Completada])
    A -.-> X([Cancelada])
    B -.-> X
    C -.-> X
    D -.-> X
    E -.-> X
```

El servidor valida las condiciones de cada estado: no se puede saltar un paso. Las solicitudes cuya fecha pasa sin actores se cierran como **Vencidas**.

### Cálculo de pagos

```
Monto = (horas de la simulación + 1 hora de preparación) × tarifa de la modalidad
```

| Modalidad | Tarifa por hora |
|---|---|
| Virtual | ₡5.500 |
| Presencial | ₡6.500 |

Las tarifas las edita solo el administrador, y cada solicitud conserva la tarifa vigente al momento de crearse.

---

## 🧑‍💻 Equipo de Desarrollo — Grupo 2

| Nombre | Rol |
|---|---|
| **Engel García Murillo** | Project Manager / QA |
| **Allison González Aguilar** | UI/UX Designer |
| **Jefry Goleath Arrieta** | Full-Stack Lead |
| **Dayana Castillo Villalobos** | Business Analyst |

**Docente:** MSc. Kimberly Quirós Quirós

---

## 🛠️ Tecnologías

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

> **Requisitos:** Python 3.10 o superior, PostgreSQL 16 y Git.

### 1️⃣ Descargar el proyecto

```bash
git clone https://github.com/Emurillo26/SimGest.git
cd SimGest
```

### 2️⃣ Crear el entorno virtual e instalar dependencias

**Windows (PowerShell)**

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux o macOS**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3️⃣ Crear la base de datos

En PostgreSQL, crear una base de datos vacía (por ejemplo `simgest`) y un usuario con permisos sobre ella. Las tablas **no se crean a mano**: las crean las migraciones del paso 5.

### 4️⃣ Configurar las variables de entorno

Copiar `.env.example` a un archivo llamado `.env` en la raíz del proyecto y completar los valores:

| Variable | Qué es |
|---|---|
| `DB_NAME` | Nombre de la base de datos |
| `DB_USER` | Usuario de PostgreSQL |
| `DB_PASSWORD` | Contraseña de ese usuario |
| `DB_HOST` | Servidor de la base (por ejemplo `localhost`) |
| `DB_PORT` | Puerto (por defecto `5432`) |
| `DEBUG` | `True` en desarrollo |

> ⚠️ El archivo `.env` contiene credenciales: **no se sube a GitHub** ni se comparte.

📧 **Correo:** si no se configuran las variables `EMAIL_*`, los correos del sistema (por ejemplo, los datos de acceso de un usuario nuevo) se muestran en la consola donde corre el servidor. Para envío real, ver `deploy/env.produccion.example`.

### 5️⃣ Crear las tablas y los datos iniciales

```bash
python manage.py migrate
```

Crea las tablas y carga los datos iniciales: roles, categorías, habilidades, escuelas y tarifas.

### 6️⃣ (Opcional) Cargar datos de prueba

```bash
python manage.py cargar_datos_prueba
```

Crea actores, clientes, solicitudes en todos los estados y pagos de ejemplo. Los usuarios de prueba terminan en `@demo.simulactores.test`; la contraseña de demostración está al inicio del archivo `simulactores/management/commands/cargar_datos_prueba.py`.

Para borrar los datos de prueba y recrearlos: `python manage.py cargar_datos_prueba --reset`

### 7️⃣ Iniciar el servidor

```bash
python manage.py runserver
```

Abrir 👉 **http://127.0.0.1:8000**

### ✅ Correr las pruebas automáticas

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

- La base se crea con `python manage.py migrate` (paso 5).
- `SimGest-DB/SimGest_DER_PostgreSQL.sql` es el script SQL del diseño de la base y debe regenerarse desde la base actual antes de la entrega final.

---

## 📄 Documentación

La documentación está en la carpeta `docs/`.

<details>
<summary><b>SC-603 — Análisis y Modelado de Requerimientos</b></summary>

| Documento | Descripción |
|---|---|
| IN01 | Documento de Alcance y Aceptación |
| IN02 | Estudio de Factibilidad |
| AN01 | Especificación de Requerimientos |
| AN02 | Historias de Usuario (migradas a Azure DevOps) |
| DN01 | Documento de Arquitectura de Software |

</details>

<details>
<summary><b>SC-702 — Diseño y Desarrollo de Sistemas</b></summary>

| Documento | Descripción |
|---|---|
| PL01 | Planificación y Preparación de Ambientes |
| Bitácoras de Sprint | Objetivo, backlog, historias e hitos de cada sprint |
| Evaluaciones grupales | Evaluación del aporte de cada integrante en cada sprint |
| Checklist Ambiente | Verificación de instalación por integrante (Python, Django, PostgreSQL, Git, VS Code) |

</details>

---

## 📁 Estructura del repositorio

```
SimGest/
├── simgest/             # Configuración del proyecto Django (settings, urls)
├── simulactores/        # Aplicación principal (modelos, vistas, plantillas, pruebas)
├── SimGest-DB/          # Script SQL de la base de datos (PostgreSQL)
├── SimGest-Mockup/      # Diseño visual / mockup de la aplicación
├── deploy/              # Archivos de despliegue (Gunicorn, Nginx, actualizar.sh)
├── docs/                # Documentación del proyecto
├── .env.example         # Plantilla de variables de entorno (copiar a .env)
├── .gitignore           # Archivos excluidos del control de versiones
├── manage.py            # Utilidad de administración de Django
├── requirements.txt     # Dependencias del proyecto
└── README.md            # Este archivo
```

---

<div align="center">

Hecho con ☕ por el Grupo 2 · SC-702 · Universidad Fidélitas · 2026

</div>
