# Video Platform with Bunny.net

A Django REST API for uploading and managing videos using Bunny.net streaming service with PostgreSQL for metadata storage.

## Features

- Video upload to Bunny.net streaming
- Metadata storage in PostgreSQL
- CRUD operations for video management
- Automatic status updates from Bunny.net
- CORS support for Next.js frontend

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure environment variables:
```bash
cp .env.example .env
# Edit .env with your configuration
```

3. Run database migrations:
```bash
python manage.py makemigrations
python manage.py migrate
```

4. Create superuser (optional):
```bash
python manage.py createsuperuser
```

5. Start the development server:
```bash
python manage.py runserver
```

## API Endpoints

### Video Upload
- `POST /api/videos/upload/` - Upload a video
  - Form data: `title`, `description`, `video`

### Video CRUD
- `GET /api/videos/` - List all videos
- `GET /api/videos/{id}/` - Get specific video
- `PUT /api/videos/{id}/update/` - Update video metadata
- `DELETE /api/videos/{id}/delete/` - Delete video
- `POST /api/videos/{id}/refresh/` - Refresh video status

## Required Environment Variables

- `BUNNY_API_KEY` - Your Bunny.net API key
- `BUNNY_LIBRARY_ID` - Your Bunny.net library ID
- `DB_NAME` - PostgreSQL database name
- `DB_USER` - PostgreSQL username
- `DB_PASSWORD` - PostgreSQL password
- `DB_HOST` - PostgreSQL host
- `DB_PORT` - PostgreSQL port

## Next.js Integration

The API is configured to work with a Next.js frontend running on `http://localhost:3000`.
