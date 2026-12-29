import os
import queue
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import speaker_node
import tts


def test_say_flow_with_pretend_speaker():
    ctl = mock.MagicMock(speakers={}, casts={}, browser=None, jobs=queue.Queue(),
                         params={'speakers': 'office speaker', 'message_1': 'hi'}, audio_dir='x', persist_dir='x')
    ctl.address = 'controller'
    ctl.server.server_address = ('0.0.0.0', 1234)
    cast = mock.MagicMock()
    cast.cast_info.host = '127.0.0.1'
    cast.status.volume_level = 0.4
    node = mock.MagicMock(speaker_name='office speaker')
    with mock.patch.object(tts, 'find_casts', return_value=({'officespeaker': cast}, None)), \
            mock.patch.object(tts, 'make_audio', return_value='a.mp3'), \
            mock.patch.object(tts, 'announce') as play, \
            mock.patch.object(speaker_node, 'SpeakerNode', return_value=node):
        speaker_node.apply_and_find(ctl)
        speaker_node.say(ctl, node, 1, 30)
    play.assert_called_once_with(cast, 'http://127.0.0.1:1234/a.mp3', 30, True)
    node.setDriver.assert_any_call('SVOL', 40, force=True)


def run_say(side_effect):
    cast = mock.MagicMock()
    cast.cast_info.host = '127.0.0.1'
    cast.status.volume_level = 0.4
    ctl = mock.MagicMock(casts={'officespeaker': cast}, params={'message_1': 'hi'}, typed={}, audio_dir='x')
    ctl.server.server_address = ('0.0.0.0', 1234)
    node = mock.MagicMock(speaker_name='office speaker')
    with mock.patch.object(speaker_node, 'find') as find, \
            mock.patch.object(tts, 'make_audio', return_value='a.mp3'), \
            mock.patch.object(tts, 'announce', side_effect=side_effect) as play:
        speaker_node.say(ctl, node, 1, None)
    states = [c.args[1] for c in node.setDriver.call_args_list if c.args[0] == 'ST']
    return play.call_count, find.call_count, states[-1]


def test_not_ready_is_tried_once_more():
    assert run_say([tts.NotReady('x'), None]) == (2, 1, 1)


def test_not_ready_twice_fails():
    assert run_say([tts.NotReady('x'), tts.NotReady('x')]) == (2, 1, 3)


def test_failure_after_start_is_not_repeated():
    assert run_say(RuntimeError('x')) == (1, 0, 3)
