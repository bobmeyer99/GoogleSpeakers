import json
import logging
import os
import threading
import time

import udi_interface

import tts

_logged = {}


def _once_an_hour(record):
    """Let each connection error into the log once an hour, not over and over."""
    message = record.getMessage()
    now = time.time()
    if now - _logged.get(message, 0) < 3600:
        return False
    _logged[message] = now
    return True


logging.getLogger('pychromecast.socket_client').addFilter(_once_an_hour)


class SpeakerNode(udi_interface.Node):
    id = 'speaker'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Speaker'},
        {'driver': 'SVOL', 'value': 0, 'uom': 51, 'name': 'Volume'},
    ]

    def __init__(self, polyglot, primary, address, name, speaker_name, say_callback):
        super().__init__(polyglot, primary, address, name)
        self.speaker_name = speaker_name
        self.say_callback = say_callback

    def say(self, command):
        volume = None
        for key, value in (command.get('query') or {}).items():
            if key.upper().startswith('VOL'):
                volume = max(0, min(100, int(float(value))))
        self.say_callback(self, int(float(command.get('value') or 1)), volume)

    commands = {'SAY': say}


def all_messages(ctl):
    return tts.messages(getattr(ctl, 'typed', {}), getattr(ctl, 'params', {}))


def set_message_editor(ctl):
    msgs = all_messages(ctl)
    udi_interface.LOGGER.info('Messages loaded: %s', list(msgs))
    if msgs:
        editor = {'id': 'msg', 'ranges': [{'uom': '25', 'subset': ','.join(str(i) for i in msgs),
                                            'names': {str(i): m for i, m in msgs.items()}}]}
        ctl.poly.updateJsonProfile({'editors': [editor]}, {'waitResponse': True})


def apply_and_find(ctl):
    set_message_editor(ctl)
    find(ctl)


def wanted_names(ctl):
    return tts.speaker_names(getattr(ctl, 'params', {}).get('speakers'))


def known_names(ctl):
    try:
        with open(os.path.join(ctl.persist_dir, 'speakers.json')) as f:
            return list(json.load(f))
    except (OSError, ValueError):
        return []


def add_speaker(ctl, name):
    address = tts.address_for(name)
    if address not in ctl.speakers:
        node = SpeakerNode(ctl.poly, ctl.address, address, ctl.poly.getValidName(name), name,
                           lambda nd, i, v: ctl.jobs.put(lambda: say(ctl, nd, i, v)))
        ctl.poly.addNode(node)
        ctl.speakers[address] = node


def answering(casts):
    """Keep only the speakers that really reply; close the others."""
    good, bad = {}, {}
    for key, cast in casts.items():
        try:
            cast.wait(timeout=10)
            good[key] = cast
        except Exception:
            bad[key] = cast
    disconnect(bad)
    return good


def disconnect(casts):
    for cast in casts.values():
        try:
            cast.disconnect(timeout=5)
        except Exception:
            pass


def find(ctl):
    # Close the connections first: they still need the search while they are open.
    disconnect(ctl.casts)
    ctl.casts = {}
    tts.stop_finding(ctl.browser)
    ctl.browser = None
    ctl.casts, ctl.browser = tts.find_casts()
    # A typed list limits the speakers; an empty one means every speaker found.
    names = wanted_names(ctl)
    if not names:
        names = known_names(ctl)
        have = {tts.normalize(n) for n in names}
        names += [c.name for key, c in ctl.casts.items() if key not in have]
        with open(os.path.join(ctl.persist_dir, 'speakers.json'), 'w') as f:
            json.dump(names, f)
    for name in names:
        add_speaker(ctl, name)
    seen = set(ctl.casts)
    ctl.casts = answering(ctl.casts)
    problems = {}
    for node in ctl.speakers.values():
        key = tts.normalize(node.speaker_name)
        cast = ctl.casts.get(key)
        node.setDriver('ST', 1 if cast else 0, force=True)
        if cast:
            try:
                node.setDriver('SVOL', round(cast.status.volume_level * 100), force=True)
            except Exception:
                pass
        else:
            problems[node.speaker_name] = 'not answering' if key in seen else 'not found'
    report(ctl, problems)


def report(ctl, problems):
    """Log only what changed since the last check, and show what is wrong now."""
    before = ctl.__dict__.get('problems') or {}
    for name, problem in problems.items():
        if before.get(name) != problem:
            udi_interface.LOGGER.warning('%s: %s', name, problem)
    for name in before:
        if name not in problems:
            udi_interface.LOGGER.warning('%s: answering again', name)
    ctl.problems = problems
    if problems:
        ctl.poly.Notices['missing'] = ', '.join('%s: %s' % item for item in problems.items())
    elif not ctl.speakers:
        ctl.poly.Notices['missing'] = 'No Google speakers found on the network.'
    else:
        ctl.poly.Notices.delete('missing')


def default_volume(params):
    try:
        return max(0, min(100, int(float(str(params.get('announce_volume')).strip().rstrip('%')))))
    except (ValueError, OverflowError):
        return None


def check_group(ctl, group, found):
    """Warn about speakers seen in this group before but not now."""
    path = os.path.join(ctl.persist_dir, 'groups.json')
    try:
        with open(path) as f:
            groups = json.load(f)
    except (OSError, ValueError):
        groups = {}
    known = groups.get(group, [])
    missing = [n for n in known if n not in found]
    if missing:
        udi_interface.LOGGER.warning('Group %s: speaker not found: %s', group, ', '.join(missing))
    new = [n for n in found if n not in known]
    if new:
        groups[group] = known + new
        try:
            with open(path, 'w') as f:
                json.dump(groups, f)
        except OSError:
            udi_interface.LOGGER.warning('Could not save the group speaker list', exc_info=True)


def remembered_members(ctl, group):
    try:
        with open(os.path.join(ctl.persist_dir, 'groups.json')) as f:
            return json.load(f).get(group, [])
    except (OSError, ValueError, AttributeError):
        return []


def say_on_each(ctl, names, filename, volume, resume):
    """Backup for a failed group: speak on its speakers at once. Returns (spoke, failed)."""
    spoke, failed = [], []

    def one(name):
        try:
            cast = ctl.casts.get(tts.normalize(name))
            if cast is None:
                raise RuntimeError('speaker not found on the network')
            url = 'http://%s:%d/%s' % (tts.local_ip(cast.cast_info.host), ctl.server.server_address[1], filename)
            tts.announce(cast, url, volume, resume)
            spoke.append(name)
        except Exception as err:
            udi_interface.LOGGER.warning('Backup message failed on %s: %s', name, err)
            failed.append(name)

    threads = [threading.Thread(target=one, args=(name,)) for name in names]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return spoke, failed


def say(ctl, node, index, volume):
    filename = None
    resume = True
    try:
        text = all_messages(ctl).get(index)
        if not text:
            raise RuntimeError('there is no message number %s in the settings' % index)
        lang = str(getattr(ctl, 'params', {}).get('language') or 'en').strip()
        filename = tts.make_audio(text, lang, ctl.audio_dir)
        params = getattr(ctl, 'params', {})
        if volume is None:
            volume = default_volume(params)
        resume = str(params.get('resume') or 'yes').strip().lower() not in ('no', 'false', 'off', '0')
        key = tts.normalize(node.speaker_name)
        if key not in ctl.casts:
            find(ctl)
        cast = ctl.casts.get(key)
        if cast is None:
            raise RuntimeError('the speaker is not answering')
        node.setDriver('ST', 2, force=True)
        url = 'http://%s:%d/%s' % (tts.local_ip(cast.cast_info.host), ctl.server.server_address[1], filename)
        def group_extra(cast):
            if cast.cast_info.cast_type != 'group':
                return {}
            members = tts.group_members(cast, ctl.casts)
            udi_interface.LOGGER.info('Group %s: %s', node.speaker_name, [m.name for m in members])
            check_group(ctl, node.speaker_name, [m.name for m in members])
            if not members and volume is not None:
                udi_interface.LOGGER.warning('Group speakers unknown, so volume is left as it is.')
            return {'members': members}

        try:
            tts.announce(cast, url, volume, resume, **group_extra(cast))
        except tts.NotReady as err:
            udi_interface.LOGGER.warning('%s was not ready (%s). Reconnecting to try once more.',
                                         node.speaker_name, err)
            time.sleep(5)
            find(ctl)
            cast = ctl.casts.get(key)
            if cast is None:
                raise RuntimeError('the speaker is not answering')
            node.setDriver('ST', 2, force=True)
            url = 'http://%s:%d/%s' % (tts.local_ip(cast.cast_info.host), ctl.server.server_address[1], filename)
            tts.announce(cast, url, volume, resume, **group_extra(cast))
        node.setDriver('ST', 1, force=True)
        if cast.status:
            node.setDriver('SVOL', round(cast.status.volume_level * 100), force=True)
        ctl.poly.Notices.delete('say')
    except Exception as err:
        udi_interface.LOGGER.exception('Say message failed on %s', node.speaker_name)
        # Only groups have remembered members, so single speakers never get here with names.
        names = remembered_members(ctl, node.speaker_name) if filename else []
        if names:
            udi_interface.LOGGER.warning('Group %s failed. Saying the message on each speaker: %s',
                                         node.speaker_name, ', '.join(names))
            spoke, failed = say_on_each(ctl, names, filename, volume, resume)
            if spoke:
                node.setDriver('ST', 1, force=True)
                text = '%s group failed, so the message was said on: %s' % (node.speaker_name, ', '.join(spoke))
                if failed:
                    text += '. Not on: ' + ', '.join(failed)
                udi_interface.LOGGER.warning(text)
                ctl.poly.Notices['say'] = text
                return
        node.setDriver('ST', 3, force=True)
        ctl.poly.Notices['say'] = '%s: %s' % (node.speaker_name, err)
