[한국어](README.ko.md) · **English**

# flask-starter

**Build internal tools and admin dashboards with Flask and PostgreSQL.** This Flask starter template gives you login, user management, file uploads and database migrations in one project. Jinja renders pages on the server, and the standalone Tailwind CSS CLI builds your styles without Node.js or npm.

[Try the demo](https://flask.socialofpeach.com/en/demo) · [Quickstart tutorial](https://flask.socialofpeach.com/en/quickstart) · [Architecture](https://flask.socialofpeach.com/en/architecture) · [Compare Flask and FastAPI](https://flask.socialofpeach.com/en/compare) · [Build a task manager](https://flask.socialofpeach.com/en/tutorials/task-manager)

[![Template CI](https://github.com/al8bright/flask-starter/actions/workflows/template-ci.yml/badge.svg?branch=main)](https://github.com/al8bright/flask-starter/actions/workflows/template-ci.yml)
[![Python 3.13+](https://img.shields.io/badge/Python-3.13%2B-3776AB)](skeleton/scripts/versions.env)
[![Flask 3](https://img.shields.io/badge/Flask-3-000)](skeleton/requirements.txt)
[![Template license MIT](https://img.shields.io/badge/Template-MIT-blue)](LICENSE)
[![Generated code MIT-0](https://img.shields.io/badge/Generated_code-MIT--0-15803d)](#license)

## What you can build

Start with a staff portal, a back office or a small operations dashboard. The generated app already has a public home page and an admin area. You can sign in, publish an announcement and see it on the home page before writing any application code.

[![The announcement editor in a generated Orders app, with publishing controls and file attachments](https://flask.socialofpeach.com/static/img/demo/editor.png)](https://flask.socialofpeach.com/en/demo)

[Try the admin demo](https://flask.socialofpeach.com/en/demo) to explore the dashboard and user management screens, then publish and pin a sample announcement in your browser. No sign-in required.

| Included | What it does |
| --- | --- |
| [Authentication](https://flask.socialofpeach.com/en/features/authentication) | Stores sessions in PostgreSQL, limits failed logins and lets admins revoke sessions |
| [Admin dashboard](https://flask.socialofpeach.com/en/features/admin-dashboard) | Shows users, active sessions, announcements, banners and migration status |
| Content management | Supports drafts, rich text, attachments, image uploads and scheduled banners |
| [Jinja and htmx](https://flask.socialofpeach.com/en/features/htmx) | Uses Jinja for full pages and htmx for interactions such as search and inline edits |
| [PostgreSQL](https://flask.socialofpeach.com/en/features/postgresql) and tests | Includes SQLAlchemy 2 models, Alembic migrations, pytest, Ruff and GitHub Actions |

**Language and time zone** — The generated UI and setup messages are in Korean. The examples below translate the labels you need. The app uses Korea Standard Time (UTC+9) and sets the database time zone to `Asia/Seoul`.

## Quickstart

Install Git, Python 3.13 or later, PostgreSQL (16+ recommended) and the `psql` client. Start PostgreSQL and use a development account that can create databases. The first run needs internet access to download Python packages and the Tailwind CLI.

### 1. Get the template

Start in an empty workspace. Both shells use the same clone command.

```sh
git clone https://github.com/al8bright/flask-starter.git
cd flask-starter
```

### 2. Create your app

Choose one command. It creates an `Orders` folder **next to** `flask-starter`. Keep your terminal in `flask-starter` until setup finishes.

**macOS or Linux**

```bash
./scaffold.sh --name Orders --target ../Orders
```

**Windows PowerShell**

```powershell
.\scaffold.ps1 -Name Orders -Target ..\Orders
```

Enter your PostgreSQL connection details at the prompts. Press Enter to accept a value in brackets. The defaults are `localhost`, port `5432`, user `postgres` and database `orders`. Choose an unused database name. Type the database password at the hidden prompt.

The script creates `.env` and `.venv`, installs dependencies, creates the database, applies migrations and builds CSS. Wait for **모든 단계 완료** (all steps complete). If it exits with code 2, see [Troubleshooting](#troubleshooting).

### 3. Start Flask

In the same terminal, switch to the generated app. These examples use port 5001 to match the [tutorial](https://flask.socialofpeach.com/en/quickstart).

**macOS or Linux**

```bash
cd ../Orders
.venv/bin/python -m flask --app app.main run --port 5001
```

**Windows PowerShell**

```powershell
Set-Location ..\Orders
.\.venv\Scripts\python -m flask --app app.main run --port 5001
```

### 4. Sign in and publish your first announcement

1. Open [the local login page](http://localhost:5001/login). Enter `admin` in **아이디** (username) and the random password from setup in **비밀번호** (password). You can also find it under `DEFAULT_ADMIN_PASSWORD` in `Orders/.env`.
2. Click **로그인** (sign in). On the dashboard, look for **DB 정상** (database OK) and a migration revision.
3. Open [New announcement](http://localhost:5001/admin/notices/new). Fill in **제목** (title) and **본문** (body). Check **게시** (publish) and click **저장** (save).
4. Visit [the public home page](http://localhost:5001/) to see your announcement. Leave **게시** unchecked to save a draft instead.

Press Ctrl+C in the terminal to stop the development server. Keep `.env` out of Git.

## Build a task manager

Follow the [task manager tutorial](https://flask.socialofpeach.com/en/tutorials/task-manager) to add a feature to your generated app. Use the table below to find the equivalent code for announcements.

### Where to make your first change

The generator copies [`skeleton/`](skeleton/) into your new project. Edit the files in `Orders/`. The links here show their originals.

| To change | Start here |
| --- | --- |
| Public home page | [`app/templates/public/home.html`](skeleton/app/templates/public/home.html) |
| Admin navigation | [`app/templates/admin/_layout.html`](skeleton/app/templates/admin/_layout.html) |
| Announcement workflow | [Routes](skeleton/app/web/admin/notices.py) · [Validation](skeleton/app/schemas/notice.py) · [Service](skeleton/app/services/notice_service.py) |
| Database schema | [Models](skeleton/app/models/) · [Alembic migrations](skeleton/alembic/versions/) |

When editing Tailwind classes, run `./scripts/tailwind.sh --watch` on macOS or Linux, or `.\scripts\tailwind.ps1 -Watch` in PowerShell, from a second terminal in `Orders/`.

The generated project also includes [AGENTS.md](skeleton/AGENTS.md), [CLAUDE.md](skeleton/CLAUDE.md) and [task guides](skeleton/.claude/skills/) for working with tools such as Codex and Claude Code. These files are optional.

## How fast did the first page render?

[![Median local Chrome LCP over five runs per app. Flask and Jinja 64 ms, FastAPI and React 120 ms, FastAPI and Next.js 352 ms](.github/images/lcp.png)](https://flask.socialofpeach.com/en/benchmark)

I loaded the same five announcements in three apps on one machine. Each run used a fresh browser context and a warm server. The separate Lighthouse desktop simulations put Next.js first by median LCP. These measurements cover the first page of those apps. They don't estimate API throughput or real visitor experience.

[See the setup and all 15 runs](https://flask.socialofpeach.com/en/benchmark) · [Download the CSV](https://flask.socialofpeach.com/static/data/benchmark.csv) · [Read the analysis](https://socialofpeach.com/en/posts/flask-react-nextjs-lcp-benchmark)

## Troubleshooting

- **No PostgreSQL connection** — Check that the server is running, `psql` is installed and the database role can create a database. On macOS the role may match your local username.
- **Exit code 2** — The project exists, but one or more steps failed. Read **결과 요약** (results summary) and run the suggested commands from `Orders/`. Running the generator again can overwrite files.
- **Port 5001 is busy** — Change the run command to `--port 5002` and open [localhost:5002/login](http://localhost:5002/login).

## Deployment and updates

Before deploying, replace the development credentials and `SECRET_KEY`, disable the development admin seed, and review the [Linux deployment example](skeleton/deploy/README.md) for Gunicorn, systemd and nginx.

Generated projects are independent copies. To check for upstream changes, compare the commit recorded in `.flask-starter` with the [changelog](CHANGELOG.md). Report vulnerabilities privately using the [security policy](SECURITY.md).

## License

The template scripts, tools and documentation use the [MIT License](LICENSE). The generated project uses [MIT No Attribution (MIT-0)](README.ko.md#라이선스). Bundled htmx uses the Zero-Clause BSD license.
