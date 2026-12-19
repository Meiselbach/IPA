# IPA · Plataforma de gestión de actividades para centros educativos

Aplicación web para organizar las actividades IPA de un instituto: el profesorado propone
actividades por ámbito, el alumnado reserva una actividad en cada franja del horario, el
docente pasa lista y las horas se suman al historial de cada alumno. Hecha para un centro
educativo real (cliente), con revisión de requisitos junto al centro.

Esta es la **versión 2**: una reconstrucción completa de la primera versión (NestJS + Prisma +
React, desplegada en Render) como producto **multicentro y seguro**: cada centro solo ve sus
propios datos, garantizado por la base de datos y no solo por el código.

## Qué hace

| Rol | Funciones principales |
|---|---|
| **Alumno** | Horario semanal, reserva de una actividad por franja viendo fecha, aula, docente y ocupación, historial de horas por ámbito, avisos |
| **Docente** | Tablero con sus aulas y franjas, pasar lista, poner una actividad «En curso» y cerrarla como «Acabada», propuestas «A la carta» |
| **Tutor** | Ve a todo el alumnado de su centro; solo actúa sobre su propio grupo (marcado como «El meu grup») |
| **Administrador** | Usuarios (con invitación por correo), grupos y cursos, ámbitos, actividades, aulas, horario, cierres de aula con aviso al alumnado afectado, promoción de curso, informes |

Además:

- Historial del alumno exportable en **PDF**, **XLSX** y **CSV**, e importación de alumnado desde XLSX (todo o nada).
- Interfaz en **catalán**, **castellano** e **inglés**, pensada primero para el móvil (barra inferior, paneles deslizantes, botones de 44 px).
- Datos de demostración **ficticios**: dos centros de prueba generados con `seed_demo`.

## Tecnología

| Parte | Stack |
|---|---|
| Backend | Python 3.14, Django 5.2 LTS + Django Ninja (API tipada, OpenAPI 3.1: 75 rutas, 104 operaciones) |
| Base de datos | PostgreSQL 17 con Row-Level Security (RLS) por centro |
| Frontend | React 19 + TypeScript, Vite 8, Tailwind 4, TanStack Query, react-router, i18next |
| Cliente API | Tipos generados desde el esquema OpenAPI (`openapi-typescript` + `openapi-fetch`) |
| Calidad | pytest (cobertura mínima 85 %), ruff, mypy, Vitest, ESLint, pip-audit, npm audit, Dependabot |

Django sirve también el frontend compilado desde el mismo origen: sin CORS y con cookies propias.

## Seguridad

- **Aislamiento por centro** ([ADR 0003](docs/adr/0003-tenant-isolation.md)): `school_id` en cada tabla, claves foráneas compuestas del mismo centro y políticas RLS en PostgreSQL. Cada petición fija su centro con `SET LOCAL`, y la aplicación se conecta con un rol sin privilegios (`ipa_app`) que no puede saltarse RLS.
- **Permisos denegados por defecto** ([ADR 0004](docs/adr/0004-authorization.md), [matriz de autorización](docs/security/authorization-matrix.md)): cada ruta declara su permiso y su alcance (lo propio, lo que imparte, su grupo o todo el centro).
- **Autenticación** ([ADR 0002](docs/adr/0002-authentication.md)): sesiones en servidor, CSRF, contraseñas con Argon2, enlaces de activación y recuperación de un solo uso, límite de intentos de inicio de sesión.
- Registro de auditoría de solo escritura, cabeceras CSP y validación de la configuración al arrancar (los errores nombran la variable, nunca su valor).

## Pruebas

- **Backend** (`backend/tests/`): autenticación, permisos, aislamiento entre centros por API y por RLS, concurrencia, códigos de error, cobertura de rutas, flujos de trabajo y recorridos completos de cada rol en los dos centros de demo, comprobando en cada paso que el otro centro es invisible.
- **Frontend**: paridad de traducciones entre los tres idiomas y regresión del flujo de inicio de sesión.
- **CI**: el pipeline completo está en [`ci/github-actions-ci.yml`](ci/github-actions-ci.yml) (lint, tipos, migraciones, comprobación de aislamiento, tests sobre PostgreSQL real, deriva de OpenAPI, auditoría de dependencias y búsqueda de secretos). Pendiente de activar: ver [`ci/README.md`](ci/README.md).

## Puesta en marcha en local

Requisitos: PostgreSQL 17 (con ICU), Python 3.14 con [uv](https://docs.astral.sh/uv/) y Node 22 o superior.

1. **Base de datos.** Como superusuario, crea los roles `ipa_owner` (migraciones) e `ipa_app` (aplicación). Las contraseñas se pasan como variables y no quedan en el fichero:

   ```bash
   psql -v owner_password="$OWNER_PW" -v app_password="$APP_PW" -v dbname=ipa -f db/bootstrap-roles.sql
   ```

2. **Backend.** Copia la configuración de ejemplo y rellena los valores:

   ```bash
   cd backend
   cp .env.example .env      # SECRET_KEY, DATABASE_URL (ipa_app), MIGRATION_DATABASE_URL (ipa_owner)...
   uv sync
   uv run python manage.py migrate
   uv run python manage.py seed_demo --replace
   ```

   `seed_demo` crea dos centros ficticios y escribe las cuentas de demo en `backend/.local/demo-credentials.txt` (excluido de git).

3. **Frontend compilado y servido por Django** (como en producción):

   ```bash
   cd frontend && npm ci && npm run build && cd ../backend
   FRONTEND_DIST_DIR=../frontend/dist PUBLIC_BASE_URL=http://127.0.0.1:8000 \
     uv run python manage.py runserver 127.0.0.1:8000
   ```

   Abre <http://127.0.0.1:8000>. Con `EMAIL_MODE=file` los correos (invitaciones, recuperación) se guardan en `backend/.local/emails`.

   Para desarrollar el frontend con recarga en caliente, deja Django en marcha y ejecuta `npm run dev` en `frontend/`: Vite abre <http://localhost:5173> y redirige `/api` al backend.

**Tests:**

```bash
cd backend && uv run pytest
cd frontend && npm test
```

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/adr/`](docs/adr/) | Las 8 decisiones de arquitectura: framework, autenticación, aislamiento, permisos, migración, despliegue, límites de la IA e idiomas |
| [`docs/security/authorization-matrix.md`](docs/security/authorization-matrix.md) | Qué puede hacer cada rol y con qué alcance |
| [`docs/migration/`](docs/migration/) | Inventario de funciones de la versión 1, matriz de migración y diferencias adoptadas |
| [`docs/project/`](docs/project/) | Registro de cada sesión de trabajo (qué se hizo, qué se comprobó y qué no) y backlog |
| [`AGENTS.md`](AGENTS.md) | Reglas para los agentes de IA: comandos, arquitectura, forma de trabajar y datos |

## Autor

Lukas Meiselbach.

## Cómo se ha desarrollado

Con **Claude Code** como asistente, con estas reglas:

- **Yo decido, la IA implementa.** Las decisiones de arquitectura están en los ADR y las reglas de trabajo para el agente en [`AGENTS.md`](AGENTS.md): capas, permisos, aislamiento entre escuelas, idiomas y qué datos nunca puede tocar.
- **Nada entra sin pruebas.** Lint, tipado estricto (mypy y TypeScript), tests contra PostgreSQL real con RLS, comprobación de aislamiento y del contrato OpenAPI. Los errores se arreglan con un test que antes fallaba.
- **Trazabilidad.** Cada sesión termina con un registro en [`docs/project/progress-log.txt`](docs/project/progress-log.txt): qué se hizo, qué comandos se ejecutaron y qué **no** se pudo comprobar. Los commits llevan `Co-Authored-By` cuando los ha escrito la IA.
- **Datos.** Solo datos sintéticos; la IA no lee credenciales ni datos personales (ADR 0007).
