"""
Usage:
    python manage.py find_leaker --photo ../photo.jpg
    python manage.py find_leaker --photo ../photo.jpg --video 63bd3a43
    python manage.py find_leaker <video_id> "<datetime>"
    python manage.py find_leaker --recent

Examples:
    python manage.py find_leaker --photo ../i5.jpeg
    python manage.py find_leaker bda151ad-7e8c "2026-04-22 13:17"
    python manage.py find_leaker --recent

How it works:
    Reads the timestamp from the photo (EXIF, file time, or OCR of phone clock),
    then finds every session active at that moment.
"""

import os
import re
from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import localtime
from datetime import datetime, timezone, timedelta


def _read_time_from_photo(photo_path):
    """
    Extract when a photo was taken using multiple methods:
    1. EXIF DateTimeOriginal
    2. File modification time
    3. OCR of the phone status bar (reads the clock HH:MM visible on screen)
    Returns (datetime_utc, method_used) or (None, None).
    """
    from PIL import Image, ExifTags
    import pytesseract

    img = Image.open(photo_path)

    # Method 1: EXIF
    try:
        exif = img._getexif() or {}
        for tag_id, value in exif.items():
            tag = ExifTags.TAGS.get(tag_id, '')
            if tag in ('DateTimeOriginal', 'DateTime', 'DateTimeDigitized'):
                dt = datetime.strptime(str(value), '%Y:%m:%d %H:%M:%S')
                return dt.replace(tzinfo=timezone.utc), f'EXIF ({tag})'
    except Exception:
        pass

    # Method 2: OCR the status bar (top ~5% of the image)
    try:
        w, h = img.size
        status_bar = img.crop((0, 0, w, int(h * 0.07)))
        # Upscale for better OCR
        status_bar = status_bar.resize((w * 3, int(h * 0.07) * 3), Image.LANCZOS)
        text = pytesseract.image_to_string(
            status_bar.convert('L'),
            config='--psm 7 --oem 3',
        )
        # Look for HH:MM pattern
        m = re.search(r'(\d{1,2}):(\d{2})', text)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2))
            # Use file date + OCR time
            file_date = datetime.fromtimestamp(
                os.path.getmtime(photo_path), tz=timezone.utc
            )
            dt = file_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
            return dt, f'OCR status bar (lue: {hour:02d}:{minute:02d})'
    except Exception:
        pass

    # Method 3: File modification time
    try:
        mtime = os.path.getmtime(photo_path)
        dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
        return dt, 'horodatage fichier'
    except Exception:
        pass

    return None, None


class Command(BaseCommand):
    help = 'Identify who filmed a video — reads timestamp from the photo automatically.'

    def add_arguments(self, parser):
        parser.add_argument('video_id', nargs='?', help='Video ID or Bunny video ID')
        parser.add_argument('leak_time', nargs='?',
                            help='When the video was filmed, e.g. "2026-04-22 13:17"')
        parser.add_argument('--photo', type=str,
                            help='Path to the photo/screenshot of the filmed video')
        parser.add_argument('--video', type=str, default='',
                            help='Filter by video ID (optional with --photo)')
        parser.add_argument('--window', type=int, default=15,
                            help='Time window ±minutes around the leak time (default: 15)')
        parser.add_argument('--recent', action='store_true',
                            help='Show the 20 most recent sessions across all videos')

    def handle(self, *args, **options):
        if options['recent']:
            self._show_recent()
            return

        # ── Mode --photo : read timestamp automatically from the image ────────
        if options.get('photo'):
            photo_path = options['photo']
            if not os.path.isfile(photo_path):
                raise CommandError(f'File not found: {photo_path}')

            self.stdout.write('')
            self.stdout.write(self.style.WARNING('━' * 60))
            self.stdout.write(self.style.WARNING('   ANALYSE DE LA PHOTO'))
            self.stdout.write(self.style.WARNING('━' * 60))
            self.stdout.write(f'  Fichier : {photo_path}')

            # ── Step 1: try OCR to read watermark code directly from pixels ──
            self.stdout.write('  Tentative OCR watermark...')
            ocr_result = self._try_ocr_watermark(photo_path)
            if ocr_result:
                return  # identified directly, no timestamp needed

            self.stdout.write('  OCR: watermark non lisible, passage au mode temporel...')
            self.stdout.write('')

            # ── Step 2: fall back to timestamp cross-referencing ──────────────
            self.stdout.write('  Lecture de l\'heure...')
            leak_dt, method = _read_time_from_photo(photo_path)

            if leak_dt is None:
                raise CommandError(
                    'Impossible de lire l\'heure depuis la photo.\n'
                    'Utilise: python manage.py find_leaker <video_id> "YYYY-MM-DD HH:MM"'
                )

            self.stdout.write(self.style.SUCCESS(
                f'  Heure detecee : {leak_dt.strftime("%Y-%m-%d %H:%M")} UTC  (source: {method})'
            ))
            self.stdout.write('')

            video_id = options.get('video') or ''
            window   = options['window']
            t_from   = leak_dt - timedelta(minutes=window)
            t_to     = leak_dt + timedelta(minutes=window)
            self._find_suspects(video_id, leak_dt, t_from, t_to, window)
            return

        # ── Mode manuel : video_id + datetime ─────────────────────────────────
        video_id = options.get('video_id')
        leak_time_str = options.get('leak_time')

        if not video_id or not leak_time_str:
            raise CommandError(
                'Usage:\n'
                '  python manage.py find_leaker --photo ../photo.jpg\n'
                '  python manage.py find_leaker <video_id> "YYYY-MM-DD HH:MM"'
            )

        try:
            leak_dt = datetime.strptime(leak_time_str.strip(), '%Y-%m-%d %H:%M')
            leak_dt = leak_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            raise CommandError(
                f'Format invalide: "{leak_time_str}". Utilise "YYYY-MM-DD HH:MM"'
            )

        window = options['window']
        t_from = leak_dt - timedelta(minutes=window)
        t_to   = leak_dt + timedelta(minutes=window)
        self._find_suspects(video_id, leak_dt, t_from, t_to, window)

    def _try_ocr_watermark(self, photo_path):
        """
        Attempt to read WM:U{id}-{code} directly from the photo pixels via OCR.
        Returns True and prints the identified user if successful, False otherwise.
        """
        try:
            from watermark_detect import extract_watermark
        except ImportError:
            return False

        with open(photo_path, 'rb') as f:
            image_bytes = f.read()

        result = extract_watermark(image_bytes)
        if result is None:
            return False

        user_id, session_code = result
        watermark_text = f'WM:U{user_id}-{session_code}'

        self.stdout.write(self.style.SUCCESS(f'  Watermark lu (OCR) : {watermark_text}'))
        self.stdout.write('')

        from videos.models import WatermarkSession
        session = WatermarkSession.objects.filter(
            user_id=user_id,
            watermark_code=session_code,
        ).select_related('user').first()

        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write(self.style.WARNING('   IDENTIFICATION PAR OCR WATERMARK'))
        self.stdout.write(self.style.WARNING('━' * 60))

        if session:
            u = session.user
            from django.utils.timezone import localtime
            started = localtime(session.started_at).strftime('%Y-%m-%d %H:%M:%S')
            ended   = localtime(session.ended_at).strftime('%H:%M:%S') if session.ended_at else 'En cours'
            self.stdout.write(self.style.ERROR(f'  COUPABLE IDENTIFIE :'))
            self.stdout.write('')
            self.stdout.write(f'  ┌─────────────────────────────────────────────┐')
            self.stdout.write(f'  │  Utilisateur : {u.username} (ID={u.id})')
            self.stdout.write(f'  │  Email       : {u.email}')
            self.stdout.write(f'  │  Watermark   : {watermark_text}')
            self.stdout.write(f'  │  Session     : #{session.id}  {started} → {ended}')
            self.stdout.write(f'  │  Video ID    : {session.video_id}')
            self.stdout.write(f'  │  IP device   : {session.ip_address or "inconnue"}')
            self.stdout.write(f'  │  Device      : {session.device_info[:50] if session.device_info else "inconnu"}')
            self.stdout.write(f'  └─────────────────────────────────────────────┘')
        else:
            self.stdout.write(self.style.WARNING(
                f'  Watermark detecte ({watermark_text}) mais session introuvable en base.'
            ))

        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write('')
        return True

    def _find_suspects(self, video_id, leak_dt, t_from, t_to, window):
        from videos.models import WatermarkSession

        from django.db.models import Q
        # Match sessions that were active during the leak window
        sessions = WatermarkSession.objects.filter(
            video_id__icontains=str(video_id),
            started_at__lte=t_to,
        ).filter(
            Q(ended_at__isnull=True) | Q(ended_at__gte=t_from)
        ).select_related('user').order_by('started_at')

        self.stdout.write('')
        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write(self.style.WARNING('   RECHERCHE DE FUITES — IDENTIFICATION'))
        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write(f'  Video ID    : {video_id}')
        self.stdout.write(f'  Heure fuite : {leak_dt.strftime("%Y-%m-%d %H:%M")} UTC')
        self.stdout.write(f'  Fenetre     : ±{window} min  ({t_from:%H:%M} → {t_to:%H:%M})')
        self.stdout.write('')

        suspects = list(sessions)

        if not suspects:
            self.stdout.write(self.style.SUCCESS(
                '  Aucune session active à ce moment. '
                'Vérifiez l\'ID vidéo ou élargissez la fenêtre avec --window.'
            ))
        else:
            self.stdout.write(
                self.style.ERROR(f'  {len(suspects)} SUSPECT(S) IDENTIFIE(S) :')
            )
            self.stdout.write('')
            for s in suspects:
                started  = localtime(s.started_at).strftime('%Y-%m-%d %H:%M:%S')
                ended    = localtime(s.ended_at).strftime('%H:%M:%S') if s.ended_at else 'En cours'
                flagged  = ' ⚠ SCREEN-RECORD DETECTE' if s.screen_recorded else ''
                self.stdout.write(
                    f'  ┌─────────────────────────────────────────────┐'
                )
                self.stdout.write(f'  │  Utilisateur : {s.user.username} (ID={s.user.id})')
                self.stdout.write(f'  │  Email       : {s.user.email}')
                self.stdout.write(f'  │  Watermark   : {s.watermark_text}')
                self.stdout.write(f'  │  Session     : #{s.id}  {started} → {ended}')
                self.stdout.write(f'  │  IP device   : {s.ip_address or "inconnue"}')
                self.stdout.write(f'  │  Device      : {s.device_info[:50] if s.device_info else "inconnu"}')
                if s.screen_recorded:
                    self.stdout.write(self.style.ERROR(f'  │  ⚠  ENREGISTREMENT ECRAN DETECTE'))
                self.stdout.write(f'  └─────────────────────────────────────────────┘')
                self.stdout.write('')

        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write('')

    def _show_recent(self):
        from videos.models import WatermarkSession

        sessions = WatermarkSession.objects.select_related('user').order_by('-started_at')[:20]
        self.stdout.write('')
        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write(self.style.WARNING('   20 SESSIONS LES PLUS RECENTES'))
        self.stdout.write(self.style.WARNING('━' * 60))
        for s in sessions:
            started = localtime(s.started_at).strftime('%Y-%m-%d %H:%M')
            flag    = ' ⚠' if s.screen_recorded else ''
            self.stdout.write(
                f'  [{started}]  {s.user.username:15s} (ID={s.user.id})'
                f'  {s.watermark_text}  video={s.video_id[:12]}...{flag}'
            )
        self.stdout.write(self.style.WARNING('━' * 60))
        self.stdout.write('')
