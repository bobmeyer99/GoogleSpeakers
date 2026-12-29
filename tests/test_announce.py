import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tts

URL = 'http://1.2.3.4:5/a.mp3'


def pretend(app_id, state='PLAYING', content='http://radio/x', stream='LIVE'):
    cast = mock.MagicMock()
    cast.status.app_id = app_id
    cast.status.volume_level = 0.36
    status = cast.media_controller.status
    status.player_state = state
    status.content_id = content
    status.stream_type = stream
    status.content_type = 'audio/mpeg'
    status.media_metadata = {}
    return cast


def run(cast, finished=True, **kwargs):
    with mock.patch.object(tts, 'use_media_app'), mock.patch.object(tts.time, 'sleep'), \
            mock.patch.object(tts, 'play_and_wait', return_value=finished):
        tts.announce(cast, URL, **kwargs)


def test_volume_restored_and_radio_restarted():
    cast = pretend(tts.MEDIA_APP)
    run(cast, volume=60)
    assert cast.set_volume.call_args_list == [mock.call(0.6), mock.call(0.36)]
    assert cast.media_controller.play_media.call_args[0] == ('http://radio/x', 'audio/mpeg')


def test_other_apps_and_takeovers_are_not_resumed():
    for cast, finished in ((pretend('SPOTIFY'), True), (pretend(tts.MEDIA_APP), False)):
        run(cast, finished)
        cast.media_controller.play_media.assert_not_called()
        cast.set_volume.assert_not_called()


def test_volume_restored_when_playback_fails():
    cast = pretend(tts.MEDIA_APP)
    with mock.patch.object(tts, 'use_media_app'), mock.patch.object(tts.time, 'sleep'), \
            mock.patch.object(tts, 'play_and_wait', side_effect=RuntimeError('x')):
        try:
            tts.announce(cast, URL, 80)
        except RuntimeError:
            pass
    assert cast.set_volume.call_args_list[-1] == mock.call(0.36)


def test_group_volumes_restored_per_speaker():
    group, a, b = pretend(tts.MEDIA_APP), pretend(None), pretend(None)
    a.status.volume_level, b.status.volume_level = 0.2, 0.7
    run(group, volume=50, members=[a, b])
    assert a.set_volume.call_args_list == [mock.call(0.5), mock.call(0.2)]
    assert b.set_volume.call_args_list == [mock.call(0.5), mock.call(0.7)]
    group.set_volume.assert_not_called()


def test_group_members_matched_by_id():
    group, a, b = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
    a.uuid, b.uuid = 'aa-11', 'bb-22'
    a.cast_info.cast_type = b.cast_info.cast_type = 'audio'
    controller, status = mock.MagicMock(members=['AA11']), mock.MagicMock()
    group.__dict__['member_asker'] = (controller, status)
    assert tts.group_members(group, {'a': a, 'b': b}) == [a]
