import json
import os

import udi_interface

import tts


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


def disconnect(casts):
    for cast in casts.values():
        try:
            cast.disconnect(timeout=5)
        except Exception:
            pass


def find(ctl):
    tts.stop_finding(ctl.browser)
    ctl.browser = None
    disconnect(ctl.casts)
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
    missing = []
    for node in ctl.speakers.values():
        found = tts.normalize(node.speaker_name) in ctl.casts
        node.setDriver('ST', 1 if found else 0, force=True)
        if found:
            cast = ctl.casts[tts.normalize(node.speaker_name)]
            try:
                cast.wait(timeout=5)
                node.setDriver('SVOL', round(cast.status.volume_level * 100), force=True)
            except Exception:
                pass
        else:
            missing.append(node.speaker_name)
    if missing:
        ctl.poly.Notices['missing'] = 'Speaker not found: ' + ', '.join(missing)
    elif not ctl.speakers:
        ctl.poly.Notices['missing'] = 'No Google speakers found on the network.'
    else:
        ctl.poly.Notices.delete('missing')


def default_volume(params):
    try:
        return max(0, min(100, int(float(str(params.get('announce_volume')).strip().rstrip('%')))))
    except (ValueError, OverflowError):
        return None


def say(ctl, node, index, volume):
    try:
        text = all_messages(ctl).get(index)
        if not text:
            raise RuntimeError('there is no message number %s in the settings' % index)
        key = tts.normalize(node.speaker_name)
        if key not in ctl.casts:
            find(ctl)
        cast = ctl.casts.get(key)
        if cast is None:
            raise RuntimeError('speaker not found on the network')
        node.setDriver('ST', 2, force=True)
        lang = str(getattr(ctl, 'params', {}).get('language') or 'en').strip()
        filename = tts.make_audio(text, lang, ctl.audio_dir)
        url = 'http://%s:%d/%s' % (tts.local_ip(cast.cast_info.host), ctl.server.server_address[1], filename)
        params = getattr(ctl, 'params', {})
        if volume is None:
            volume = default_volume(params)
        resume = str(params.get('resume') or 'yes').strip().lower() not in ('no', 'false', 'off', '0')
        def group_extra(cast):
            if cast.cast_info.cast_type != 'group':
                return {}
            members = tts.group_members(cast, ctl.casts)
            udi_interface.LOGGER.info('Group %s: %s', node.speaker_name, [m.name for m in members])
            if not members and volume is not None:
                udi_interface.LOGGER.warning('Group speakers unknown, so volume is left as it is.')
            return {'members': members}

        try:
            tts.announce(cast, url, volume, resume, **group_extra(cast))
        except tts.NotReady as err:
            udi_interface.LOGGER.warning('%s was not ready (%s). Reconnecting to try once more.',
                                         node.speaker_name, err)
            find(ctl)
            cast = ctl.casts.get(key)
            if cast is None:
                raise RuntimeError('speaker not found on the network')
            node.setDriver('ST', 2, force=True)
            url = 'http://%s:%d/%s' % (tts.local_ip(cast.cast_info.host), ctl.server.server_address[1], filename)
            tts.announce(cast, url, volume, resume, **group_extra(cast))
        node.setDriver('ST', 1, force=True)
        if cast.status:
            node.setDriver('SVOL', round(cast.status.volume_level * 100), force=True)
        ctl.poly.Notices.delete('say')
    except Exception as err:
        udi_interface.LOGGER.exception('Say message failed on %s', node.speaker_name)
        node.setDriver('ST', 3, force=True)
        ctl.poly.Notices['say'] = '%s: %s' % (node.speaker_name, err)
