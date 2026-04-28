"""
Usage:
    python manage.py detect_watermark <image_path>
    python manage.py detect_watermark <image_path> --save-flag
    python manage.py detect_watermark --list-flagged

Simulates receiving a leaked video frame and identifying the user who filmed it.
"""

import os
from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import localtime


class Command(BaseCommand):
    help = 'Detect forensic watermark in a filmed video frame and identify the user.'

    def add_arguments(self, parser):
        parser.add_argument(
            'image_path',
            nargs='?',
            type=str,
            help='Path to the image (screenshot or frame from filmed video)',
        )
        parser.add_argument(
            '--save-flag',
            action='store_true',
            help='Mark the detected session as screen-recorded in the database',
        )
        parser.add_argument(
            '--list-flagged',
            action='store_true',
            help='List all sessions flagged as screen-recorded',
        )

    def handle(self, *args, **options):
        if options['list_flagged']:
            self._list_flagged()
            return

        image_path = options.get('image_path')
        if not image_path:
            raise CommandError('Provide an image path or use --list-flagged')

        if not os.path.isfile(image_path):
            raise CommandError(f'File not found: {image_path}')

        self.stdout.write('')
        self.stdout.write(self.style.WARNING('━' * 55))
        self.stdout.write(self.style.WARNING('   FORENSIC WATERMARK DETECTION'))
        self.stdout.write(self.style.WARNING('━' * 55))
        self.stdout.write(f'  Image : {image_path}')
        self.stdout.write('')

        # Run OCR detection
        try:
            from watermark_detect import extract_watermark
        except ImportError:
            raise CommandError(
                'pytesseract/Pillow not installed.\n'
                'Run: pip install pytesseract Pillow\n'
                'And: sudo apt-get install tesseract-ocr'
            )

        self.stdout.write('  Analyse OCR en cours...')
        with open(image_path, 'rb') as f:
            image_bytes = f.read()

        result = extract_watermark(image_bytes)

        if result is None:
            self.stdout.write('')
            self.stdout.write(self.style.ERROR('  RESULTAT : Aucun watermark detecte'))
            self.stdout.write('  → Image trop floue, texte trop petit, ou pas de watermark')
            self.stdout.write(self.style.WARNING('━' * 55))
            self.stdout.write('')
            return

        user_id, session_code = result
        watermark_text = f'WM:U{user_id}-{session_code}'

        self.stdout.write(self.style.SUCCESS(f'  Watermark lu : {watermark_text}'))
        self.stdout.write('')

        # Lookup in DB
        from videos.models import WatermarkSession
        from django.contrib.auth.models import User

        session = WatermarkSession.objects.filter(
            user_id=user_id,
            watermark_code=session_code,
        ).select_related('user').first()

        if session:
            u = session.user
            started = localtime(session.started_at).strftime('%Y-%m-%d %H:%M:%S')
            ended = localtime(session.ended_at).strftime('%Y-%m-%d %H:%M:%S') if session.ended_at else 'En cours'

            self.stdout.write(self.style.ERROR('  UTILISATEUR IDENTIFIE :'))
            self.stdout.write(f'  ┌─────────────────────────────────────────┐')
            self.stdout.write(f'  │  ID         : {u.id}')
            self.stdout.write(f'  │  Username   : {u.username}')
            self.stdout.write(f'  │  Email      : {u.email}')
            self.stdout.write(f'  │  Watermark  : {watermark_text}')
            self.stdout.write(f'  │  Video ID   : {session.video_id}')
            self.stdout.write(f'  │  Session    : #{session.id}')
            self.stdout.write(f'  │  Debut      : {started}')
            self.stdout.write(f'  │  Fin        : {ended}')
            self.stdout.write(f'  │  IP device  : {session.ip_address or "inconnue"}')
            self.stdout.write(f'  └─────────────────────────────────────────┘')

            if options['save_flag'] and not session.screen_recorded:
                session.screen_recorded = True
                session.save(update_fields=['screen_recorded'])
                self.stdout.write('')
                self.stdout.write(self.style.WARNING('  Session marquee comme "filmee" en base de donnees.'))
        else:
            self.stdout.write(self.style.WARNING('  Watermark detecte mais session introuvable en base.'))
            self.stdout.write(f'  user_id      : {user_id}')
            self.stdout.write(f'  session_code : {session_code}')

        self.stdout.write(self.style.WARNING('━' * 55))
        self.stdout.write('')

    def _list_flagged(self):
        from videos.models import WatermarkSession

        sessions = WatermarkSession.objects.filter(
            screen_recorded=True
        ).select_related('user')

        self.stdout.write('')
        self.stdout.write(self.style.WARNING('━' * 55))
        self.stdout.write(self.style.WARNING('   SESSIONS FLAGGEES (screen_recorded=True)'))
        self.stdout.write(self.style.WARNING('━' * 55))

        if not sessions.exists():
            self.stdout.write('  Aucune session flaggee.')
        else:
            for s in sessions:
                started = localtime(s.started_at).strftime('%Y-%m-%d %H:%M:%S')
                self.stdout.write(
                    f'  [{started}]  {s.user.username} (ID={s.user.id})'
                    f'  |  {s.watermark_text}'
                    f'  |  video: {s.video_id[:12]}...'
                    f'  |  IP: {s.ip_address}'
                )

        self.stdout.write(self.style.WARNING('━' * 55))
        self.stdout.write('')
