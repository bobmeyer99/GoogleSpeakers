"""Speech audio, the small web server the speakers fetch it from, and casting."""
import functools
import hashlib
import http.server
import logging
import os
import socket
import threading
import time
import types

LOGGER = logging.getLogger(__name__)


def normalize(name):
    """'Alex\u2019s speaker' and 'alexs Speaker' compare equal."""
    return ''.join(c for c in str(name).lower() if c.isalnum())


def speaker_names(text):
    names, seen = [], set()
    for part in str(text or '').split(','):
        key = normalize(part)
        if key and key not in seen:
            seen.add(key)
            names.append(part.strip())
    return names


def messages(typed, params=None):
    """Numbered messages from the settings list: {number: text}."""
    rows = (typed or {}).get('messages') or []
    if isinstance(rows, dict):
        rows = [rows] if 'text' in rows else list(rows.values())
    out = {}
    for row in rows:
        try:
            number = int(float(row.get('number')))
            text = str(row.get('text') or '').strip()
        except (AttributeError, TypeError, ValueError, OverflowError):
            continue
        if number >= 1 and text and number not in out:
            out[number] = text
    if not out:
        # Settings saved by an earlier version used message_1, message_2, ...
        for key, value in (params or {}).items():
            number = key[8:] if key.startswith('message_') else ''
            if number.isdigit() and str(value or '').strip():
                out[int(number)] = str(value).strip()
    return dict(sorted(out.items()))


def address_for(name):
    return normalize(name).encode('ascii', 'ignore').decode()[:14] or hashlib.md5(name.encode()).hexdigest()[:14]


def make_audio(text, lang, folder):
    from gtts import gTTS
    os.makedirs(folder, exist_ok=True)
    filename = hashlib.sha1(('%s|%s' % (lang, text)).encode()).hexdigest() + '.mp3'
    path = os.path.join(folder, filename)
    if not os.path.exists(path):
        partial = path + '.part'
        gTTS(text=text, lang=lang, timeout=15).save(partial)
        os.replace(partial, path)
    return filename


def _log_download(self, format, *args):
    LOGGER.debug('%s ' + format, self.address_string(), *args)


def _log_problem(self, format, *args):
    LOGGER.warning('%s ' + format, self.address_string(), *args)


# Normal downloads are not errors, so keep them out of the error log.
_AudioHandler = type('_AudioHandler', (http.server.SimpleHTTPRequestHandler,),
                     {'log_message': _log_download, 'log_error': _log_problem})


def start_server(folder):
    """Serve only the audio folder, on a free port."""
    os.makedirs(folder, exist_ok=True)
    handler = functools.partial(_AudioHandler, directory=folder)
    server = http.server.ThreadingHTTPServer(('0.0.0.0', 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def local_ip(remote_host):
    """The eisy address a speaker at remote_host can reach."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((remote_host, 8009))
        return s.getsockname()[0]


def find_casts():
    import pychromecast
    import zeroconf
    # Another eisy service holds the normal mDNS port, so ask for direct replies.
    # Search only on the home network; the loopback address cannot send this.
    try:
        interfaces = [local_ip('224.0.0.251')]
    except OSError:
        interfaces = zeroconf.InterfaceChoice.All
    zc = zeroconf.Zeroconf(interfaces=interfaces, unicast=True, ip_version=zeroconf.IPVersion.V4Only)
    casts, browser = pychromecast.get_chromecasts(timeout=10, zeroconf_instance=zc)
    # Speakers and speaker groups; TVs and video Chromecasts are left out.
    return {normalize(c.name): c for c in casts if c.cast_info.cast_type in ('audio', 'group')}, (browser, zc)


def _group_listener():
    done = threading.Event()
    ignore = lambda *args: None
    return types.SimpleNamespace(done=done, multizone_status_received=done.set, multizone_member_added=ignore,
                                 multizone_member_removed=ignore, multizone_playback_session_updated=ignore)


def group_members(group, casts):
    """The speakers in a group, or an empty list if the group does not say."""
    from pychromecast.controllers.multizone import MultizoneController
    try:
        group.wait(timeout=10)
        asker = group.__dict__.get('member_asker')
        if asker is None:
            asker = (MultizoneController(group.uuid), _group_listener())
            asker[0].register_listener(asker[1])
            group.register_handler(asker[0])
            group.member_asker = asker
        controller, status = asker
        status.done.clear()
        controller.update_members()
        if not status.done.wait(5):
            return []
        wanted = {str(u).replace('-', '').lower() for u in controller.members}
    except Exception:
        return []
    members = []
    for cast in casts.values():
        if cast.cast_info.cast_type == 'audio' and str(cast.uuid).replace('-', '').lower() in wanted:
            try:
                cast.wait(timeout=5)
                members.append(cast)
            except Exception:
                pass
    return members


def stop_finding(handle):
    if handle:
        browser, zc = handle
        browser.stop_discovery()
        zc.close()


MEDIA_APP = 'CC1AD845'  # Google's basic media player


def _refresh(media):
    """Ask the speaker for its current media status and wait briefly."""
    done = threading.Event()
    try:
        media.update_status(callback_function=lambda *args: done.set())
        done.wait(3)
    except Exception:
        pass


def snapshot(cast, own_prefix):
    """What can be started again afterwards, or None. Only plain web links can."""
    if cast.status is None or cast.status.app_id != MEDIA_APP:
        return None
    media = cast.media_controller
    _refresh(media)
    status = media.status
    url = str(status.content_id or '')
    if status.player_state not in ('PLAYING', 'BUFFERING', 'PAUSED'):
        return None
    if not url.startswith(('http://', 'https://')) or url.startswith(own_prefix):
        return None
    live = status.stream_type != 'BUFFERED'
    return {'url': url, 'content_type': status.content_type or 'audio/mpeg',
            'stream_type': status.stream_type or 'LIVE',
            'current_time': None if live else status.adjusted_current_time,
            'metadata': dict(status.media_metadata or {}) or None,
            'autoplay': status.player_state != 'PAUSED'}


def use_media_app(cast):
    """Switch to the basic player, so the message is not handed to another app."""
    if cast.status and cast.status.app_id == MEDIA_APP:
        return
    cast.start_app(MEDIA_APP)
    end = time.time() + 10
    while time.time() < end:
        if cast.status and cast.status.app_id == MEDIA_APP:
            return
        time.sleep(0.25)
    raise RuntimeError('the speaker did not get ready')


def play_and_wait(cast, url, limit=90):
    """Play url to the end. False if something else took over the speaker."""
    media = cast.media_controller
    media.play_media(url, 'audio/mp3', stream_type='BUFFERED')
    started = False
    start_by = time.time() + 15
    end = time.time() + limit
    while time.time() < end:
        status = media.status
        if cast.status and cast.status.app_id not in (None, MEDIA_APP):
            return False
        if status.content_id == url:
            if status.player_state in ('PLAYING', 'BUFFERING'):
                started = True
            elif status.player_state == 'IDLE':
                if status.idle_reason == 'FINISHED':
                    return True
                if status.idle_reason == 'ERROR':
                    raise RuntimeError('the speaker could not play the audio')
                if started:
                    return False
        elif started:
            return False
        if not started and time.time() > start_by:
            raise RuntimeError('the speaker did not start playing')
        time.sleep(0.25)
        if int((end - time.time()) * 4) % 8 == 0:
            _refresh(media)
    raise RuntimeError('the message did not finish')


# The speaker failed before any sound, so it is safe to try again.
NotReady = type('NotReady', (RuntimeError,), {})


def announce(cast, url, volume=None, resume=True, members=None):
    """Say url, then put the volume back and restart what was playing."""
    try:
        cast.wait(timeout=10)
        own_prefix = url.rsplit('/', 1)[0] + '/'
        previous = snapshot(cast, own_prefix) if resume else None
        # A group gets its volume set speaker by speaker, so each one can be put back.
        targets = [cast] if members is None else members
        old_volumes = [(t, t.status.volume_level) for t in targets if t.status]
        use_media_app(cast)
    except Exception as err:
        raise NotReady(str(err)) from err
    changed = []
    finished = False
    try:
        if volume is not None and old_volumes:
            for target, old in old_volumes:
                changed.append((target, old))
                target.set_volume(volume / 100.0)
            time.sleep(0.5)
        finished = play_and_wait(cast, url)
    finally:
        for target, old in changed:
            try:
                target.set_volume(old)
            except Exception:
                LOGGER.warning('Could not put a speaker volume back', exc_info=True)
        if changed:
            time.sleep(0.5)
    if previous and finished:
        cast.media_controller.play_media(previous.pop('url'), previous.pop('content_type'), **previous)
