# Think Together

**Think Together** is a Django-based research collaboration platform that connects students with researchers. It provides role-specific dashboards, research publishing and discovery, saved papers, collaboration requests, direct messaging, notifications, profiles, password recovery, subscription billing, and institutional inquiry workflows.

The project is ready for local development and supports SQLite for local use or PostgreSQL for production.

## Table of Contents

- [Features](#features)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Database Model](#database-model)
- [User Roles and Workflows](#user-roles-and-workflows)
- [Application Routes](#application-routes)
- [Project Structure](#project-structure)
- [Local Setup](#local-setup)
- [Environment Variables](#environment-variables)
- [Running the Application](#running-the-application)
- [Django Admin](#django-admin)
- [Billing and Subscriptions](#billing-and-subscriptions)
- [Testing](#testing)
- [Production Deployment](#production-deployment)
- [Security and Configuration Notes](#security-and-configuration-notes)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## Features

### Shared

- Student and researcher account roles
- Separate role-aware dashboards and navigation
- Public landing page and public research browsing
- Editable user profiles and profile pictures
- In-app notifications with read/unread state
- Direct user-to-user messaging
- Password reset using a time-limited six-digit code
- Responsive base templates and theme support
- Custom 403, 404, and 500 pages
- Django administration interface

### Student Features

- Create, edit, delete, and monitor student projects
- Search published research by keyword
- Save and remove research posts
- Browse researchers
- Send collaboration requests to researchers or specific research posts
- Review collaboration request status
- View and manage billing plans
- Access a role-specific student dashboard

### Researcher Features

- Create, edit, archive, and delete research posts
- Publish draft or archived posts
- Attach files and add comma-separated tags
- Track views for published research
- Accept or reject student collaboration requests
- Search and browse researchers
- Send and receive direct messages
- Access a role-specific researcher dashboard

### Billing and Administration

- Seeded Free, Pro, and Institutional plans
- Free plan created automatically for new users
- Active content limits and storage limits
- SSLCommerz checkout integration
- Payment success, failure, cancellation, and IPN callbacks
- Transaction, subscription, and institutional inquiry records
- Administrator controls for users, plans, subscriptions, transactions, and inquiries

## Technology Stack

| Area | Technology |
|---|---|
| Language | Python 3.12+ |
| Web framework | Django 5.2 |
| Database | SQLite locally, PostgreSQL in production |
| Database adapter | psycopg 3 |
| Templates | Django Template Language |
| Front end | HTML, CSS, JavaScript |
| Static files | Django staticfiles, WhiteNoise |
| Media storage | Django local filesystem storage |
| Production server | Gunicorn |
| Payment gateway | SSLCommerz |
| Deployment | Render configuration included |

## System Architecture

```mermaid
flowchart TD
    Browser[Web Browser] --> Django[Django Application]
    Django --> Auth[Django Authentication]
    Django --> Accounts[Accounts Module]
    Django --> Student[Student Panel]
    Django --> Research[Research Panel]
    Django --> Admin[Django Admin]

    Accounts --> DB[(SQLite / PostgreSQL)]
    Student --> DB
    Research --> DB
    Auth --> DB

    Django --> Media[Media Files]
    Django --> Static[Static Files]
    Django --> Email[SMTP / Console Email]
    Django --> SSL[SSLCommerz Gateway]
    SSL --> Django
```

### Request Flow

```mermaid
sequenceDiagram
    actor User
    participant Browser
    participant Django
    participant Auth
    participant Views
    participant ORM
    participant Database

    User->>Browser: Open URL
    Browser->>Django: HTTP request
    Django->>Auth: Authenticate session
    Auth-->>Django: User and role
    Django->>Views: Route to view
    Views->>ORM: Read or write data
    ORM->>Database: SQL operation
    Database-->>ORM: Query result
    ORM-->>Views: Python objects
    Views-->>Django: Template or redirect
    Django-->>Browser: HTTP response
    Browser-->>User: Rendered page
```

### Module Relationships

```mermaid
flowchart LR
    Accounts[accounts<br/>Users, notifications,<br/>plans, billing] --> Student[studentpanel<br/>Projects, saves,<br/>messages]
    Accounts --> Research[researchpanel<br/>Posts, collaborations,<br/>messages]
    Student --> Research
```

## Database Model

```mermaid
erDiagram
    CUSTOM_USER ||--o| SUBSCRIPTION : has
    CUSTOM_USER ||--o{ NOTIFICATION : receives
    CUSTOM_USER ||--o{ PASSWORD_RESET_CODE : owns
    CUSTOM_USER ||--o{ PROJECT : creates
    CUSTOM_USER ||--o{ SAVED_RESEARCH : saves
    CUSTOM_USER ||--o{ MESSAGE : sends
    CUSTOM_USER ||--o{ MESSAGE : receives
    CUSTOM_USER ||--o{ RESEARCH_POST : publishes
    CUSTOM_USER ||--o{ COLLABORATION : participates
    CUSTOM_USER ||--o{ BILLING_TRANSACTION : pays
    CUSTOM_USER ||--o{ INSTITUTIONAL_INQUIRY : submits
    PLAN ||--o{ SUBSCRIPTION : assigned
    PLAN ||--o{ BILLING_TRANSACTION : billed
    RESEARCH_POST ||--o{ SAVED_RESEARCH : saved_as

    CUSTOM_USER {
        int id
        string username
        string email
        string role
        text bio
        image profile_picture
    }

    PROJECT {
        int id
        int student_id
        string title
        text description
        string field
        string status
    }

    RESEARCH_POST {
        int id
        int researcher_id
        string title
        text abstract
        text content
        string field
        string tags
        string status
        file attachment
        int views_count
    }

    COLLABORATION {
        int id
        int student_id
        int researcher_id
        string topic
        text message
        string status
    }

    MESSAGE {
        int id
        int sender_id
        int receiver_id
        text content
        bool is_read
    }

    NOTIFICATION {
        int id
        int recipient_id
        int sender_id
        string notification_type
        string title
        text message
        bool is_read
    }

    PLAN {
        int id
        string name
        string slug
        decimal price_bdt
        string billing_interval
        bigint storage_limit_bytes
        int max_active_content
        bool is_active
    }

    SUBSCRIPTION {
        int id
        int user_id
        int plan_id
        string status
        datetime current_period_end
    }

    BILLING_TRANSACTION {
        int id
        int user_id
        int plan_id
        string merchant_transaction_id
        decimal amount_bdt
        string status
    }
```

## User Roles and Workflows

### Student Journey

```mermaid
flowchart TD
    Signup[Sign up as student] --> Login[Log in]
    Login --> Dashboard[Student dashboard]
    Dashboard --> Projects[Manage projects]
    Dashboard --> Browse[Browse published research]
    Browse --> Save[Save research]
    Browse --> Request[Request collaboration]
    Dashboard --> Messages[Message researcher]
    Dashboard --> Billing[Choose or review plan]
    Request --> Status[Track collaboration status]
```

### Researcher Journey

```mermaid
flowchart TD
    Signup[Sign up as researcher] --> Login[Log in]
    Login --> Dashboard[Researcher dashboard]
    Dashboard --> Create[Create research post]
    Create --> Draft[Save draft]
    Create --> Publish[Publish research]
    Dashboard --> Collaborations[Review collaboration requests]
    Collaborations --> Accept[Accept]
    Collaborations --> Reject[Reject]
    Dashboard --> Messages[Message students]
    Dashboard --> Profile[Manage profile]
```

### Password Reset Journey

```mermaid
sequenceDiagram
    actor User
    participant App
    participant Email

    User->>App: Submit registered email
    App->>App: Create hashed six-digit code
    App->>Email: Send reset code
    Email-->>User: Verification code
    User->>App: Submit email, code, and new password
    App->>App: Verify code, expiry, and attempts
    App-->>User: Password reset complete
```

Codes expire after 10 minutes and are removed after successful reset or five failed verification attempts.

## Application Routes

| Area | Base path | Main endpoints |
|---|---|---|
| Public | `/` | Landing page |
| Public research | `/accounts/explore/` | Published research search and browsing |
| Public paper | `/papers/<id>/` | Research post details |
| Accounts | `/accounts/` | Sign up and authentication |
| Password reset | `/accounts/password-reset/` | Request, confirm, and complete reset |
| Profile | `/accounts/profile/` | User profile |
| Notifications | `/accounts/notifications/` | Notification list and actions |
| Student panel | `/student/` | Dashboard, projects, saved posts, searches, messaging |
| Student billing | `/student/plans/` | Plans and checkout |
| Research panel | `/research/` | Dashboard, posts, collaborations, messaging |
| Administration | `/admin/` | Django admin |

### Key URL Namespaces

```text
accounts:signup
accounts:login
accounts:logout
accounts:profile
accounts:password_reset
accounts:notifications

studentpanel:dashboard
studentpanel:create_project
studentpanel:search_research
studentpanel:saved_research
studentpanel:messages
studentpanel:plans_billing

researchpanel:dashboard
researchpanel:create_research
researchpanel:my_research
researchpanel:collaborations
researchpanel:messages
```

## Project Structure

```text
Think Together/
├── accounts/                 # Authentication, profiles, notifications, plans, billing
│   ├── migrations/
│   ├── management/commands/
│   ├── billing.py
│   ├── models.py
│   ├── services.py
│   ├── sslcommerz.py
│   └── views.py
├── researchpanel/            # Research posts and collaborations
├── studentpanel/             # Student projects, saved research, messaging
├── templates/
│   ├── accounts/
│   ├── base/
│   ├── researchpanel/
│   └── studentpanel/
├── static/css/               # Stylesheets
├── media/                    # Uploaded profile pictures and research files
├── thinktogether/
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── build.sh                  # Render build script
├── manage.py
├── render.yaml               # Render service and PostgreSQL configuration
├── requirements.txt
├── runtime.txt
├── Procfile
└── README.md
```

## Local Setup

### Prerequisites

- Python 3.12 or newer
- `pip`
- SQLite, included with Python
- PostgreSQL only if you choose to use `DATABASE_URL`
- An SSLCommerz sandbox or live account only for payment testing
- Gmail App Password only if SMTP email delivery is required

### Windows Setup

```powershell
cd "C:\path\to\ThinkTogether_Launch_Ready\Final ThinkTogether project"

py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

Copy-Item .env.example .env
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py runserver
```

If PowerShell blocks virtual-environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### macOS and Linux Setup

```bash
cd "/path/to/Final ThinkTogether project"

python3 -m venv venv
source venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

cp .env.example .env
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

## Environment Variables

Start by copying `.env.example` to `.env`. A restart of the Django server is required after changes.

| Variable | Required locally | Default or behavior | Purpose |
|---|---:|---|---|
| `DEBUG` | No | `true` | Enables development behavior and console email |
| `SECRET_KEY` | Production only | Built-in development key | Cryptographic signing key |
| `ALLOWED_HOSTS` | Production | Localhost in debug mode | Hosts allowed to serve the application |
| `USE_HTTPS_PROXY` | Production | `false` | Enables proxy HTTPS headers |
| `CSRF_TRUSTED_ORIGINS` | Production | Empty | Trusted HTTPS origins for CSRF |
| `EMAIL_HOST` | No | Empty | SMTP server; empty uses console email in debug mode |
| `EMAIL_PORT` | No | `587` | SMTP port |
| `EMAIL_USE_TLS` | No | `true` | Enables STARTTLS |
| `EMAIL_USE_SSL` | No | `false` | Enables SMTP SSL |
| `EMAIL_HOST_USER` | With SMTP | Empty | SMTP username |
| `EMAIL_HOST_PASSWORD` | With SMTP | Empty | Gmail App Password or SMTP password |
| `DEFAULT_FROM_EMAIL` | No | SMTP user or localhost | Sender address |
| `SSLCOMMERZ_STORE_ID` | With payments | Empty | Payment gateway store ID |
| `SSLCOMMERZ_STORE_PASSWORD` | With payments | Empty | Payment gateway store password |
| `SSLCOMMERZ_IS_SANDBOX` | With payments | `true` | Uses sandbox when enabled |
| `PAYMENT_CALLBACK_BASE_URL` | With payments | Empty | Public HTTPS callback origin |
| `DATABASE_URL` | No | Empty | PostgreSQL or other supported database URL |

Generate a secure local or production secret key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

## Running the Application

### Development Server

```bash
python manage.py runserver
```

```text
http://127.0.0.1:8000/
```

### Useful Commands

```bash
# Apply database migrations
python manage.py migrate

# Create a migration after model changes
python manage.py makemigrations

# Check migration and model consistency
python manage.py makemigrations --check --dry-run

# Run Django system checks
python manage.py check

# Collect static files for production
python manage.py collectstatic --noinput

# Create an administrator account
python manage.py createsuperuser

# Run all tests
python manage.py test
```

The Django test suite is the canonical local test command.

## Django Admin

Start the server, create a superuser, and open:

```text
http://127.0.0.1:8000/admin/
```

Administrators can manage:

- Users and account roles
- Notifications
- Billing plans
- Subscriptions
- Billing transactions
- Institutional inquiries

Seeded billing plans are installed by migration `0004_plan_subscription_institutionalinquiry_and_more`.

## Billing and Subscriptions

The database migration seeds three plans:

| Plan | Price | Storage | Active content |
|---|---:|---:|---:|
| Free | ৳0 forever | 100 MB | 1 active project or research post |
| Pro Researcher | ৳200 monthly | 10 GB | Unlimited |
| University Institutional | Custom | Unlimited | Unlimited |

The subscription service assigns the Free plan to users and automatically switches an expired paid subscription back to Free.

### SSLCommerz Configuration

Set these variables for real payment testing:

```text
SSLCOMMERZ_STORE_ID
SSLCOMMERZ_STORE_PASSWORD
SSLCOMMERZ_IS_SANDBOX=true
PAYMENT_CALLBACK_BASE_URL=https://your-public-host.example
```

`localhost` and plain `http://` callback addresses are not accepted by SSLCommerz. Use a public HTTPS tunnel or deployed HTTPS service for local callback testing.

Payment routes include:

```text
/student/plans/payment/success/
/student/plans/payment/fail/
/student/plans/payment/cancel/
/student/plans/payment/ipn/
```

Subscription renewal is manual; the application does not automatically charge cards.

## Testing

Run the complete test suite:

```bash
python manage.py test
```

The suite covers account, notification, profile, password reset, student panel, and research panel behavior.

Example focused test runs:

```bash
python manage.py test accounts
python manage.py test studentpanel
python manage.py test researchpanel
```

For accurate password-reset tests, configure a test email backend or use the project's locmem test settings. Local debug mode uses a console email backend when SMTP is not configured.

## Production Deployment

### Render

The repository includes `render.yaml` and `build.sh` for a Render deployment.

The Render configuration provisions:

- A Python web service named `thinktogether`
- A PostgreSQL database named `thinktogether-db`
- Gunicorn with three workers
- Generated Django `SECRET_KEY`
- HTTPS proxy handling
- Automatic database migrations during build

Build command:

```bash
./build.sh
```

Start command:

```bash
gunicorn thinktogether.wsgi:application --bind 0.0.0.0:$PORT --workers 3
```

Before deploying, update `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and the Render service hostname if they differ from the values in `render.yaml`.

### General Production Requirements

Set at minimum:

```text
DEBUG=false
SECRET_KEY=<long-random-value>
ALLOWED_HOSTS=<your-domain>
CSRF_TRUSTED_ORIGINS=https://<your-domain>
USE_HTTPS_PROXY=true
DATABASE_URL=<postgresql-url>
```

Then run:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
```

## Security and Configuration Notes

- Never commit `.env`, credentials, App Passwords, SSLCommerz secrets, or `SECRET_KEY`.
- Keep `DEBUG=false` in production.
- Use HTTPS and a valid production domain.
- Store media on persistent or external storage in production; local ephemeral storage may lose uploads.
- Configure a persistent PostgreSQL database for deployed environments.
- Review CSRF trusted origins behind any reverse proxy.
- Password reset codes are hashed in the database and expire after 10 minutes.
- Logout and notification state-changing operations use POST requests.
- Role checks protect role-specific student and researcher workflows.
- SSLCommerz credentials must be sandbox credentials for sandbox callback testing.

## Troubleshooting

### `ModuleNotFoundError` or missing packages

Activate the virtual environment and reinstall dependencies:

```bash
python -m pip install -r requirements.txt
```

### Database migration errors

Verify the database and migration state:

```bash
python manage.py showmigrations
python manage.py migrate
python manage.py makemigrations --check --dry-run
```

### Static files are missing

Run:

```bash
python manage.py collectstatic --noinput
```

For production, ensure WhiteNoise is installed and `DEBUG=false`.

### Password reset email is not delivered

Confirm:

- `EMAIL_HOST` is set
- `EMAIL_HOST_USER` contains a valid account
- `EMAIL_HOST_PASSWORD` contains a Gmail App Password
- `EMAIL_USE_TLS` or `EMAIL_USE_SSL` matches the SMTP provider

In local debug mode, leaving `EMAIL_HOST` empty prints reset codes to the server console.

### Payment checkout is unavailable

Confirm that:

- SSLCommerz store credentials are present
- The sandbox flag matches the credential type
- `PAYMENT_CALLBACK_BASE_URL` is public and uses HTTPS
- The IPN callback is configured in the SSLCommerz merchant panel

### Production HTTP 400 or CSRF errors

Review:

```text
ALLOWED_HOSTS
CSRF_TRUSTED_ORIGINS
USE_HTTPS_PROXY
```

Ensure domain names match the deployed HTTPS origin exactly.

## Contributing

1. Fork the repository.
2. Create a dedicated feature branch.
3. Keep migrations, forms, views, templates, and routes consistent.
4. Add or update Django tests for behavior changes.
5. Run `python manage.py test` before submitting.
6. Run `python manage.py makemigrations --check --dry-run`.

## License

No license has been included in this repository. Add a license file before redistributing or publishing the project.
